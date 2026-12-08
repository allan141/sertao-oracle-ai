from __future__ import annotations

import secrets
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

from .domain import REGIONS, Problem, Week

if TYPE_CHECKING:
    from .artifacts import Deployment
    from .storage import Decision, Store


PROGRAM = "sertao-demo"
RULE_VERSION = 1
LEASE_SECONDS = 120
MAX_ATTEMPTS = 5
Kind = Literal["indicator", "benefit"]
State = Literal["Pending", "Processing", "Confirmed", "Reconciled", "Blocked", "Failed", "Unknown"]
SCHEMA_V3 = """
CREATE TABLE demo_beneficiaries (
    id TEXT PRIMARY KEY CHECK (length(id) = 64),
    region_id INTEGER NOT NULL REFERENCES regions,
    program TEXT NOT NULL CHECK (program = 'sertao-demo'),
    created_at TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    UNIQUE (region_id, program)
);
CREATE TABLE automation_jobs (
    id TEXT PRIMARY KEY CHECK (length(id) = 64),
    decision_id INTEGER NOT NULL REFERENCES decisions,
    beneficiary_id TEXT NOT NULL REFERENCES demo_beneficiaries,
    week_start TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount BETWEEN 1 AND 1000000),
    rule_version INTEGER NOT NULL CHECK (rule_version > 0),
    contract_id TEXT NOT NULL,
    wasm_hash TEXT NOT NULL,
    artifact_revision TEXT NOT NULL,
    created_at TEXT NOT NULL,
    ready_at REAL NOT NULL,
    lease_token TEXT,
    lease_until REAL,
    UNIQUE (beneficiary_id, week_start)
);
CREATE TABLE automation_operations (
    job_id TEXT NOT NULL REFERENCES automation_jobs,
    kind TEXT NOT NULL CHECK (kind IN ('indicator', 'benefit')),
    state TEXT NOT NULL CHECK (state IN ('Pending', 'Processing', 'Confirmed', 'Reconciled', 'Blocked', 'Failed', 'Unknown')),
    attempts INTEGER NOT NULL DEFAULT 0,
    reconciliation_checks INTEGER NOT NULL DEFAULT 0,
    code TEXT NOT NULL DEFAULT 'queued',
    tx_hash TEXT,
    ledger INTEGER,
    fee_stroops INTEGER,
    operator TEXT,
    PRIMARY KEY (job_id, kind)
);
CREATE TABLE automation_events (
    id INTEGER PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES automation_jobs,
    kind TEXT NOT NULL CHECK (kind IN ('indicator', 'benefit')),
    at TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    state TEXT NOT NULL,
    code TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    tx_hash TEXT,
    ledger INTEGER,
    fee_stroops INTEGER,
    operator TEXT
);
CREATE INDEX automation_events_by_job ON automation_events (job_id, id);
CREATE INDEX automation_jobs_by_ready ON automation_jobs (ready_at, created_at, id);
"""
SCHEMA_V4 = """
ALTER TABLE automation_operations ADD COLUMN execution_revision TEXT;
ALTER TABLE automation_operations ADD COLUMN execution_wasm_hash TEXT;
ALTER TABLE automation_events ADD COLUMN execution_revision TEXT;
ALTER TABLE automation_events ADD COLUMN execution_wasm_hash TEXT;
"""


class Beneficiary(BaseModel):
    id: str
    region_id: int
    program: str


class Operation(BaseModel):
    kind: Kind
    state: State
    attempts: int
    reconciliation_checks: int
    code: str
    tx_hash: str | None
    ledger: int | None
    fee_stroops: int | None
    operator: str | None
    execution_revision: str | None = None
    execution_wasm_hash: str | None = None


class AutomationJob(BaseModel):
    id: str
    decision_id: int
    beneficiary_id: str
    week_start: date
    amount: int
    rule_version: int
    contract_id: str
    wasm_hash: str
    artifact_revision: str
    created_at: datetime
    operations: list[Operation] = Field(default_factory=list)


class AutomationEvent(BaseModel):
    id: int
    kind: Kind
    at: datetime
    correlation_id: str
    state: State
    code: str
    attempt: int
    tx_hash: str | None
    ledger: int | None
    fee_stroops: int | None
    operator: str | None
    execution_revision: str | None = None
    execution_wasm_hash: str | None = None


class EventPage(BaseModel):
    items: list[AutomationEvent]
    next_offset: int | None


class AutomationListItem(AutomationJob):
    region_id: int


class AutomationPage(BaseModel):
    items: list[AutomationListItem]
    limit: int
    offset: int
    next_offset: int | None
    confirmed_benefits: int
    last_activity: AutomationEvent | None


@dataclass(frozen=True)
class Lease:
    job_id: str
    token: str
    correlation_id: str


class Queue:
    def __init__(self, store: Store):
        self.store = store

    def enroll(self, region_id: int, now: datetime, correlation: str) -> Beneficiary:
        if region_id not in REGIONS:
            raise Problem("unknown_region", 404)
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM demo_beneficiaries WHERE region_id = ? AND program = ?",
                             (region_id, PROGRAM)).fetchone()
            if row is None:
                identity = secrets.token_hex(32)
                db.execute("INSERT INTO demo_beneficiaries VALUES (?, ?, ?, ?, ?)",
                           (identity, region_id, PROGRAM, now.isoformat(), correlation))
                return Beneficiary(id=identity, region_id=region_id, program=PROGRAM)
            return Beneficiary.model_validate(dict(row))

    def beneficiary(self, identity: str) -> Beneficiary:
        with self.store.connection() as db:
            row = db.execute("SELECT * FROM demo_beneficiaries WHERE id = ?", (identity,)).fetchone()
        if row is None:
            raise Problem("beneficiary_not_found", 404)
        return Beneficiary.model_validate(dict(row))

    @staticmethod
    def key(beneficiary: Beneficiary, week: Week) -> str:
        return sha256(f"{beneficiary.program}:{beneficiary.id}:{week.start_day}:{week.end_day}".encode()).hexdigest()

    def enqueue(self, decision: Decision, beneficiary: Beneficiary, deployment: Deployment,
                amount: int, now: datetime, correlation: str) -> AutomationJob:
        job_id = self.key(beneficiary, Week(decision.week_start))
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = self.load(db, job_id)
            if existing is not None:
                return existing
            db.execute("""INSERT INTO automation_jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)""",
                       (job_id, decision.id, beneficiary.id, decision.week_start.isoformat(), amount, RULE_VERSION,
                        deployment.contract_id, deployment.wasm_hash, deployment.revision, now.isoformat(),
                        now.timestamp()))
            for kind in ("indicator", "benefit"):
                db.execute("INSERT INTO automation_operations (job_id, kind, state) VALUES (?, ?, 'Pending')",
                           (job_id, kind))
                self.event(db, job_id, kind, now, correlation)
            return self.require(db, job_id)

    @staticmethod
    def load(db: sqlite3.Connection, job_id: str) -> AutomationJob | None:
        row = db.execute("SELECT * FROM automation_jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        operations = db.execute("SELECT * FROM automation_operations WHERE job_id = ? ORDER BY kind DESC",
                                (job_id,)).fetchall()
        return AutomationJob.model_validate(dict(row) | {"operations": [dict(op) for op in operations]})

    def require(self, db: sqlite3.Connection, job_id: str) -> AutomationJob:
        job = self.load(db, job_id)
        if job is None:
            raise Problem("automation_not_found", 404)
        return job

    def job(self, job_id: str) -> AutomationJob:
        with self.store.connection() as db:
            return self.require(db, job_id)

    def existing(self, job_id: str) -> AutomationJob | None:
        with self.store.connection() as db:
            return self.load(db, job_id)

    def history(self, job_id: str, limit: int, offset: int) -> EventPage:
        with self.store.connection() as db:
            self.require(db, job_id)
            rows = db.execute("SELECT * FROM automation_events WHERE job_id = ? ORDER BY id LIMIT ? OFFSET ?",
                              (job_id, limit + 1, offset)).fetchall()
        return EventPage(items=[AutomationEvent.model_validate(dict(row)) for row in rows[:limit]],
                         next_offset=offset + limit if len(rows) > limit else None)

    def page(self, limit: int, offset: int, decision_id: int | None = None) -> AutomationPage:
        with self.store.connection() as db:
            db.execute("BEGIN")
            jobs = db.execute("""SELECT j.*, d.region_id FROM automation_jobs j
                                 JOIN decisions d ON d.id = j.decision_id
                                 WHERE (? IS NULL OR j.decision_id = ?)
                                 ORDER BY j.created_at DESC, j.id DESC LIMIT ? OFFSET ?""",
                              (decision_id, decision_id, limit + 1, offset)).fetchall()
            counts = db.execute("""SELECT count(*) FROM automation_operations
                                  WHERE kind = 'benefit' AND state IN ('Confirmed', 'Reconciled')""").fetchone()[0]
            recent = db.execute("""SELECT * FROM automation_events WHERE state IN ('Confirmed', 'Reconciled')
                                   ORDER BY id DESC LIMIT 1""").fetchone()
            operations: dict[str, list[dict]] = {job["id"]: [] for job in jobs[:limit]}
            if operations:
                placeholders = ", ".join("?" for _ in operations)
                rows = db.execute(f"""SELECT * FROM automation_operations WHERE job_id IN ({placeholders})
                                      ORDER BY kind DESC""", tuple(operations)).fetchall()
                for row in rows:
                    operations[row["job_id"]].append(dict(row))
        return AutomationPage(
            items=[AutomationListItem.model_validate(dict(job) | {"operations": operations[job["id"]]})
                   for job in jobs[:limit]],
            limit=limit, offset=offset, next_offset=offset + limit if len(jobs) > limit else None,
            confirmed_benefits=counts, last_activity=AutomationEvent.model_validate(dict(recent)) if recent else None,
        )

    def claim(self, now: datetime, review_job: str | None = None) -> Lease | None:
        at = now.timestamp()
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            # One leased job per SQLite database avoids racing an operator's account sequence.
            if db.execute("SELECT 1 FROM automation_jobs WHERE lease_until > ? LIMIT 1", (at,)).fetchone():
                return None
            row = db.execute("""
                SELECT j.id FROM automation_jobs j
                JOIN automation_operations i ON i.job_id = j.id AND i.kind = 'indicator'
                JOIN automation_operations b ON b.job_id = j.id AND b.kind = 'benefit'
                WHERE (
                    (? IS NULL AND j.ready_at <= ? AND (
                        i.state IN ('Pending', 'Processing', 'Unknown')
                        OR (i.state IN ('Confirmed', 'Reconciled') AND b.state IN ('Pending', 'Processing', 'Unknown'))
                    ))
                    OR (j.id = ? AND (i.state = 'Unknown' OR b.state = 'Unknown'))
                )
                ORDER BY (i.state = 'Unknown' OR b.state = 'Unknown') DESC, j.ready_at, j.created_at, j.id
                LIMIT 1
                """, (review_job, at, review_job)).fetchone()
            if row is None:
                return None
            lease = Lease(row["id"], secrets.token_hex(16), secrets.token_hex(16))
            db.execute("UPDATE automation_jobs SET lease_token = ?, lease_until = ? WHERE id = ?",
                       (lease.token, at + LEASE_SECONDS, lease.job_id))
            return lease

    @staticmethod
    def renew(db: sqlite3.Connection, lease: Lease, now: datetime) -> None:
        at = now.timestamp()
        updated = db.execute(
            "UPDATE automation_jobs SET lease_until = ? WHERE id = ? AND lease_token = ? AND lease_until > ?",
            (at + LEASE_SECONDS, lease.job_id, lease.token, at))
        if not updated.rowcount:
            raise Problem("automation_lease_lost")

    def guard(self, lease: Lease, now: datetime) -> None:
        with self.store.connection() as db:
            self.renew(db, lease, now)

    def release(self, lease: Lease, now: datetime, delay: float) -> None:
        with self.store.connection() as db:
            db.execute("""UPDATE automation_jobs SET lease_token = NULL, lease_until = NULL, ready_at = ?
                          WHERE id = ? AND lease_token = ?""", (now.timestamp() + delay, lease.job_id, lease.token))

    @staticmethod
    def event(db: sqlite3.Connection, job_id: str, kind: Kind, now: datetime, correlation: str) -> None:
        db.execute("""INSERT INTO automation_events
                      (job_id, kind, at, correlation_id, state, code, attempt, tx_hash, ledger, fee_stroops, operator,
                       execution_revision, execution_wasm_hash)
                      SELECT job_id, kind, ?, ?, state, code, attempts, tx_hash, ledger, fee_stroops, operator,
                             execution_revision, execution_wasm_hash
                      FROM automation_operations WHERE job_id = ? AND kind = ?""",
                   (now.isoformat(), correlation, job_id, kind))

    def record(self, lease: Lease, operation: Operation, now: datetime) -> None:
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self.renew(db, lease, now)
            db.execute("""UPDATE automation_operations SET state = ?, attempts = ?, reconciliation_checks = ?,
                          code = ?, tx_hash = ?,
                          ledger = ?, fee_stroops = ?, operator = ?, execution_revision = ?, execution_wasm_hash = ?
                          WHERE job_id = ? AND kind = ?""",
                       (operation.state, operation.attempts, operation.reconciliation_checks, operation.code,
                        operation.tx_hash, operation.ledger, operation.fee_stroops, operation.operator,
                        operation.execution_revision, operation.execution_wasm_hash,
                        lease.job_id, operation.kind))
            self.event(db, lease.job_id, operation.kind, now, lease.correlation_id)
