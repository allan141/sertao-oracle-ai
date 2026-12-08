import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from pydantic import BaseModel

from .ai_store import SCHEMA_V2
from .automation_store import SCHEMA_V3, SCHEMA_V4
from .domain import POLICY, REGIONS, Metrics, Policy, Problem, Status, Week, utc_now
from .weather import Evidence, Snapshot


class Decision(BaseModel):
    id: int
    region_id: int
    week_start: date
    end_exclusive: date
    start_day: int
    end_day: int
    policy_version: int
    status: Status
    reasons: list[str]
    metrics: Metrics | None
    evidence: Evidence | None
    created_at: datetime


class DecisionPage(BaseModel):
    items: list[Decision]
    limit: int
    offset: int
    next_offset: int | None


SCHEMA = """
CREATE TABLE IF NOT EXISTS regions (
    id INTEGER PRIMARY KEY CHECK (id > 0), definition TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policies (
    version INTEGER PRIMARY KEY CHECK (version > 0), definition TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
    sha256 TEXT PRIMARY KEY CHECK (length(sha256) = 64),
    region_id INTEGER NOT NULL REFERENCES regions,
    week_start TEXT NOT NULL,
    raw BLOB NOT NULL,
    evidence TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observations (
    snapshot_sha256 TEXT NOT NULL REFERENCES snapshots,
    day TEXT NOT NULL,
    rain_mm TEXT NOT NULL, max_c TEXT NOT NULL, mean_c TEXT NOT NULL,
    PRIMARY KEY (snapshot_sha256, day)
);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY,
    region_id INTEGER NOT NULL REFERENCES regions,
    week_start TEXT NOT NULL,
    policy_version INTEGER NOT NULL REFERENCES policies,
    input_key TEXT NOT NULL,
    snapshot_sha256 TEXT REFERENCES snapshots,
    status TEXT NOT NULL CHECK (status IN ('Pending', 'Eligible', 'Ineligible', 'Blocked')),
    reasons TEXT NOT NULL,
    metrics TEXT,
    created_at TEXT NOT NULL,
    last_observed_at TEXT NOT NULL,
    UNIQUE (region_id, week_start, policy_version, input_key),
    CHECK ((status IN ('Eligible', 'Ineligible') AND metrics IS NOT NULL AND snapshot_sha256 IS NOT NULL)
        OR (status IN ('Pending', 'Blocked') AND metrics IS NULL)),
    CHECK (policy_version > 0)
);
CREATE INDEX IF NOT EXISTS decisions_by_region ON decisions (region_id, week_start DESC, last_observed_at DESC);
CREATE TABLE IF NOT EXISTS audit_events (
    correlation_id TEXT PRIMARY KEY,
    operation TEXT NOT NULL,
    at TEXT NOT NULL,
    outcome TEXT NOT NULL,
    decision_id INTEGER REFERENCES decisions,
    artifact_revision TEXT,
    response TEXT
);
"""

SELECT_DECISIONS = """
SELECT decisions.*, snapshots.evidence FROM decisions
LEFT JOIN snapshots ON snapshots.sha256 = decisions.snapshot_sha256
"""


class Store:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=3)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1, 2, 3, 4):
                raise RuntimeError("unsupported SQLite schema version")
            for migration in (SCHEMA, SCHEMA_V2, SCHEMA_V3, SCHEMA_V4)[version:]:
                # Individual statements keep migration and its version marker in one transaction.
                for statement in migration.strip().rstrip(";").split(";"):
                    db.execute(statement)
            if version < 4:
                db.execute("PRAGMA user_version = 4")
            for region in REGIONS.values():
                db.execute("INSERT INTO regions VALUES (?, ?) ON CONFLICT DO NOTHING", (region.id, region.model_dump_json()))
            db.execute("INSERT INTO policies VALUES (?, ?) ON CONFLICT DO NOTHING", (POLICY.version, POLICY.model_dump_json()))
            saved_policy = db.execute("SELECT definition FROM policies WHERE version = ?", (POLICY.version,)).fetchone()
            if saved_policy["definition"] != POLICY.model_dump_json():
                raise RuntimeError("climate policy changed without a version increase")

    def ready(self) -> bool:
        with self.connection() as db:
            return db.execute("SELECT count(*) FROM regions").fetchone()[0] == len(REGIONS)

    @staticmethod
    def _decision(row: sqlite3.Row) -> Decision:
        # The persisted civil date is the canonical key; UTC Unix bounds are derived from it.
        try:
            week = Week(date.fromisoformat(row["week_start"]))
            return Decision(id=row["id"], region_id=row["region_id"], week_start=week.start, end_exclusive=week.end,
                            start_day=week.start_day, end_day=week.end_day, policy_version=row["policy_version"],
                            status=row["status"], reasons=json.loads(row["reasons"]),
                            metrics=Metrics.model_validate_json(row["metrics"]) if row["metrics"] else None,
                            evidence=Evidence.model_validate_json(row["evidence"]) if row["evidence"] else None,
                            created_at=row["created_at"])
        except (ValueError, TypeError, Problem) as exc:
            raise Problem("stored_data_invalid") from exc

    def record(self, region_id: int, week: Week, status: Status, reasons: list[str], correlation: str,
               *, metrics: Metrics | None = None, snapshot: Snapshot | None = None) -> Decision:
        start = week.start.isoformat()
        evidence_hash = snapshot.evidence.sha256 if snapshot else None
        input_key = evidence_hash if metrics else f"{status}:{','.join(reasons)}:{evidence_hash or ''}"
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            observed = utc_now().isoformat()
            if snapshot:
                created = db.execute("INSERT INTO snapshots VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                                     (evidence_hash, region_id, start, snapshot.raw, snapshot.evidence.model_dump_json()))
                if created.rowcount:
                    db.executemany("INSERT INTO observations VALUES (?, ?, ?, ?, ?)",
                                   [(evidence_hash, day.day.isoformat(), str(day.rain_mm), str(day.max_c), str(day.mean_c))
                                    for day in snapshot.days])
            db.execute("""INSERT INTO decisions (region_id, week_start, policy_version, input_key,
                       snapshot_sha256, status, reasons, metrics, created_at, last_observed_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT (region_id, week_start, policy_version, input_key)
                       DO UPDATE SET last_observed_at = excluded.last_observed_at""",
                       (region_id, start, POLICY.version, input_key, evidence_hash, status, json.dumps(reasons),
                        metrics.model_dump_json() if metrics else None, observed, observed))
            row = db.execute(SELECT_DECISIONS + " WHERE decisions.region_id = ? AND decisions.week_start = ? "
                             "AND decisions.policy_version = ? AND decisions.input_key = ?",
                             (region_id, start, POLICY.version, input_key)).fetchone()
            decision = self._decision(row)
            db.execute("INSERT INTO audit_events VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (correlation, "climate_analysis", utc_now().isoformat(), status, decision.id, None, None))
            return decision

    def decision(self, decision_id: int) -> Decision | None:
        with self.connection() as db:
            row = db.execute(SELECT_DECISIONS + " WHERE decisions.id = ?", (decision_id,)).fetchone()
            return self._decision(row) if row else None

    def policy(self, version: int) -> Policy | None:
        with self.connection() as db:
            row = db.execute("SELECT definition FROM policies WHERE version = ?", (version,)).fetchone()
            return Policy.model_validate_json(row["definition"]) if row else None

    def latest(self, region_id: int) -> Decision | None:
        with self.connection() as db:
            row = db.execute(SELECT_DECISIONS + " WHERE decisions.region_id = ? "
                             "ORDER BY week_start DESC, last_observed_at DESC, id DESC LIMIT 1", (region_id,)).fetchone()
            return self._decision(row) if row else None

    def status_counts(self) -> dict[Status, int]:
        with self.connection() as db:
            return dict(db.execute("SELECT status, count(*) FROM decisions GROUP BY status").fetchall())

    def history(self, limit: int, offset: int, region_id: int | None = None) -> DecisionPage:
        query = SELECT_DECISIONS
        args: tuple[int, ...] = ()
        if region_id is not None:
            query += " WHERE decisions.region_id = ?"
            args = (region_id,)
        with self.connection() as db:
            rows = db.execute(query + " ORDER BY last_observed_at DESC, decisions.id DESC LIMIT ? OFFSET ?",
                              (*args, limit + 1, offset)).fetchall()
            return DecisionPage(items=[self._decision(row) for row in rows[:limit]], limit=limit, offset=offset,
                                next_offset=offset + limit if len(rows) > limit else None)

    def audit_chain(self, correlation: str, operation: str, outcome: str, revision: str | None,
                    response: BaseModel | None = None) -> None:
        with self.connection() as db:
            db.execute("INSERT INTO audit_events VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (correlation, operation, utc_now().isoformat(), outcome, None, revision,
                        response.model_dump_json() if response else None))
