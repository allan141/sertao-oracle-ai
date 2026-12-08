import argparse
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from random import uniform
from time import sleep

import httpx
from stellar_sdk import scval, xdr

from .artifacts import ArtifactResolver, Deployment, published_program_contract
from .automation import expected_benefit, validate_decision
from .automation_store import (
    MAX_ATTEMPTS,
    RULE_VERSION,
    AutomationJob,
    Beneficiary,
    Lease,
    Operation,
    Queue,
)
from .chain import (
    ChainStatus,
    OnChainBenefit,
    OnChainIndicator,
    benefit_key,
    indicator_key,
)
from .domain import Problem, Week, utc_now
from .stellar_writer import CliSigner, StellarWriter, verify_roles, verify_write_window
from .storage import Store

COMPLETED = ("Confirmed", "Reconciled")
TRANSIENT = {"rpc_timeout", "rpc_transport_error", "rpc_http_error", "rpc_error", "write_simulation_failed"}
UPGRADE_PAUSES = {
    "artifact_stale", "artifact_ahead_of_contract", "artifact_changed_during_read",
    "artifact_changed_during_operation", "contract_ttl_too_close",
    "artifact_missing", "artifact_unreadable", "artifact_invalid",
}
MAX_RECONCILIATIONS = 5


@dataclass(frozen=True)
class Intent:
    job: AutomationJob
    beneficiary: Beneficiary
    week: Week
    indicator: OnChainIndicator
    benefit: OnChainBenefit


class Worker:
    def __init__(self, queue: Queue, chain: StellarWriter, signer: CliSigner,
                 clock: Callable[[], datetime] = utc_now, wait: Callable[[float], None] = sleep,
                 *, program_contract: str | None = None):
        self.queue = queue
        self.chain = chain
        self.signer = signer
        self.clock = clock
        self.wait = wait
        self.program_contract = program_contract

    def update(self, lease: Lease, operation: Operation, **fields) -> Operation:
        updated = operation.model_copy(update=fields)
        self.queue.record(lease, updated, self.clock())
        return updated

    @staticmethod
    def pin(expected: Deployment, current: Deployment) -> None:
        if expected.revision != current.revision:
            raise Problem("artifact_changed_during_operation")

    def intent(self, job: AutomationJob) -> Intent:
        beneficiary = self.queue.beneficiary(job.beneficiary_id)
        decision, indicator = validate_decision(self.queue.store, job.decision_id, beneficiary, self.clock())
        week = Week(decision.week_start)
        benefit = expected_benefit(indicator, beneficiary)
        if (job.week_start != week.start or job.id != self.queue.key(beneficiary, week)
                or job.rule_version != RULE_VERSION or job.amount != benefit.amount):
            raise Problem("automation_intent_mismatch")
        return Intent(job, beneficiary, week, indicator, benefit)

    def compare(self, intent: Intent, operation: Operation, deployment: Deployment) -> bool | None:
        if operation.kind == "indicator":
            indicator = self.chain.indicator(intent.beneficiary.region_id, intent.week)
            self.pin(deployment, indicator.deployment)
            return None if indicator.indicator is None else indicator.indicator == intent.indicator
        benefit = self.chain.benefit(intent.beneficiary.id, intent.week)
        self.pin(deployment, benefit.deployment)
        return None if benefit.benefit is None else benefit.benefit == intent.benefit

    def validate_target(self, job: AutomationJob) -> ChainStatus:
        deployment = self.chain.artifacts.resolve()
        if self.program_contract is not None and deployment.contract_id != self.program_contract:
            raise Problem("program_contract_mismatch")
        original = (deployment.revision, deployment.wasm_hash) == (job.artifact_revision, job.wasm_hash)
        if (deployment.contract_id != job.contract_id
                or (not original and not deployment.upgraded_from(job.wasm_hash))):
            raise Problem("automation_artifact_changed")
        status = self.chain.status()
        self.pin(deployment, status.deployment)
        if not original and status.version != 2:
            raise Problem("automation_upgrade_version_incompatible")
        verify_roles(status)
        return status

    @staticmethod
    def arguments(intent: Intent, operation: Operation) -> list[xdr.SCVal]:
        if operation.kind == "benefit":
            return [benefit_key(intent.beneficiary.id, intent.week), scval.to_uint32(intent.benefit.region_id),
                    scval.to_int128(intent.benefit.amount)]
        value = intent.indicator
        return [indicator_key(intent.beneficiary.region_id, intent.week), scval.to_struct({
            "rain_centi_mm": scval.to_uint32(value.rain_centi_mm), "dry_days": scval.to_uint32(value.dry_days),
            "risk": scval.to_vec([scval.to_symbol(value.risk)]), "policy_version": scval.to_uint32(value.policy_version),
            "evidence_ref": scval.to_bytes(bytes.fromhex(value.evidence_ref)),
        })]

    def reconcile(self, lease: Lease, intent: Intent, operation: Operation, deployment: Deployment, *,
                  rejected: str | None = None, retryable: bool = False, await_receipt: bool = False) -> Operation:
        tx_hash = operation.tx_hash
        if tx_hash is None:
            raise Problem("automation_missing_transaction_hash")
        try:
            receipt = self.chain.receipt(tx_hash)
        except Problem:
            match = self.compare(intent, operation, deployment)
            if match is None:
                raise
            state = "Reconciled" if match else "Blocked"
            code = "matching_record_verified" if match else f"{operation.kind}_conflict"
            return self.update(lease, operation, state=state, code=code)
        match = self.compare(intent, operation, deployment)
        ledger = receipt.ledger
        fee = receipt.fee_stroops if receipt.fee_stroops is not None else operation.fee_stroops
        if match is False:
            return self.update(lease, operation, state="Blocked", code=f"{operation.kind}_conflict",
                               ledger=ledger, fee_stroops=fee)
        if match:
            if receipt.state == "SUCCESS":
                return self.update(lease, operation, state="Confirmed", code="transaction_and_record_verified",
                                   ledger=ledger, fee_stroops=fee)
            if await_receipt and receipt.state == "NOT_FOUND":
                return self.update(lease, operation, state="Unknown", code="matching_record_receipt_pending")
            return self.update(lease, operation, state="Reconciled", code="matching_record_verified",
                               ledger=ledger, fee_stroops=fee)
        if receipt.state == "FAILED":
            return self.update(lease, operation, state="Failed", code="transaction_failed_on_chain",
                               ledger=ledger, fee_stroops=fee)
        if rejected and receipt.state == "NOT_FOUND":
            if retryable and operation.attempts < MAX_ATTEMPTS:
                self.update(lease, operation, code=rejected)
                return self.update(lease, operation, state="Pending", code="retry_after_definitive_rejection",
                                   tx_hash=None, fee_stroops=None, operator=None,
                                   execution_revision=None, execution_wasm_hash=None)
            return self.update(lease, operation, state="Failed", code=rejected)
        code = "verified_transaction_record_unavailable" if receipt.state == "SUCCESS" else "transaction_unresolved"
        return self.update(lease, operation, state="Unknown", code=code, ledger=ledger, fee_stroops=fee)

    def step(self, lease: Lease, job: AutomationJob, operation: Operation, *, review_only: bool) -> Operation:
        try:
            if operation.state == "Unknown":
                operation = self.update(lease, operation, reconciliation_checks=operation.reconciliation_checks + 1,
                                        code="reconciliation_started")
                intent = self.intent(job)
                status = self.validate_target(job)
                return self.reconcile(lease, intent, operation, status.deployment)
            if review_only:
                return operation
            if operation.attempts >= MAX_ATTEMPTS:
                return self.update(lease, operation, state="Failed", code="retry_limit_reached")
            operation = self.update(lease, operation, state="Processing", attempts=operation.attempts + 1,
                                    code="preflight_started")
            intent = self.intent(job)
            status = self.validate_target(job)
            deployment = status.deployment
            match = self.compare(intent, operation, deployment)
            if match is not None:
                state = "Reconciled" if match else "Blocked"
                code = "matching_record_verified" if match else f"{operation.kind}_conflict"
                return self.update(lease, operation, state=state, code=code,
                                   execution_revision=deployment.revision, execution_wasm_hash=deployment.wasm_hash)
            if operation.kind == "benefit":
                indicator_op = job.operations[0]
                if self.compare(intent, indicator_op, deployment) is not True:
                    raise Problem("indicator_verification_lost")
            else:
                benefit_match = self.compare(intent, job.operations[1], deployment)
                if benefit_match is not None:
                    raise Problem("indicator_verification_lost" if benefit_match else "benefit_conflict")
            verify_write_window(status)
            operator = status.operators.climate if operation.kind == "indicator" else status.operators.benefits
            args = self.arguments(intent, operation)
            try:
                unsigned = self.chain.prepare(deployment, operation.kind, operator, args, operation.attempts)
            except Problem as exc:
                if exc.code in ("unexpected_write_executable", "write_simulation_failed"):
                    self.pin(deployment, self.chain.artifacts.resolve())
                    self.pin(deployment, self.validate_target(job).deployment)
                raise
            signed = self.signer.sign(operation.kind, operator, unsigned)
            self.pin(deployment, self.chain.artifacts.resolve())
            current = self.validate_target(job)
            self.pin(deployment, current.deployment)
            verify_write_window(current)
            self.pin(deployment, self.chain.artifacts.resolve())
            operation = self.update(lease, operation, state="Unknown", code="intent_persisted_before_send",
                                    tx_hash=signed.hash_hex(), fee_stroops=signed.transaction.fee, operator=operator,
                                    execution_revision=deployment.revision, execution_wasm_hash=deployment.wasm_hash)
            submission = self.chain.submit(signed)
            operation = self.update(lease, operation, code=submission.code)
            if submission.state in ("retryable", "rejected"):
                return self.reconcile(lease, intent, operation, deployment, rejected=submission.code,
                                      retryable=submission.state == "retryable")
            for interval in (1.0, 2.0, 3.0):
                self.queue.guard(lease, self.clock())
                self.wait(interval)
                operation = self.reconcile(lease, intent, operation, deployment, await_receipt=interval < 3.0)
                if operation.state != "Unknown":
                    break
            return operation
        except Problem as exc:
            if exc.code == "automation_lease_lost":
                raise
            if exc.code in UPGRADE_PAUSES:
                if operation.state == "Unknown":
                    return self.update(lease, operation, code=exc.code,
                                       reconciliation_checks=max(0, operation.reconciliation_checks - 1))
                return self.update(lease, operation, state="Pending", code=exc.code,
                                   attempts=max(0, operation.attempts - 1))
            if operation.state == "Unknown":
                return self.update(lease, operation, code=exc.code)
            if exc.code in TRANSIENT:
                state = "Pending" if operation.attempts < MAX_ATTEMPTS else "Failed"
            else:
                state = "Blocked"
            return self.update(lease, operation, state=state, code=exc.code)

    def run_once(self, review_job: str | None = None) -> AutomationJob | None:
        lease = self.queue.claim(self.clock(), review_job)
        if lease is None:
            return None
        delay = 0.0
        try:
            job = self.queue.job(lease.job_id)
            for operation in job.operations:
                if operation.state in COMPLETED:
                    continue
                if operation.state in ("Blocked", "Failed"):
                    break
                updated = self.step(lease, job, operation, review_only=review_job is not None)
                if updated.state in ("Pending", "Unknown"):
                    count = max(updated.attempts, updated.reconciliation_checks)
                    backoff = 10.0 if updated.code in UPGRADE_PAUSES else 2.0**min(count, 6)
                    delay = min(60.0, backoff + uniform(0.0, 1.0))
                    if updated.reconciliation_checks >= MAX_RECONCILIATIONS:
                        delay = float("inf")
                if updated.state not in COMPLETED or review_job is not None:
                    break
            return self.queue.job(lease.job_id)
        finally:
            self.queue.release(lease, self.clock(), delay)


def main() -> None:
    parser = argparse.ArgumentParser(description="Process Sertão Oracle automation on Stellar Testnet.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="Process one bounded batch.")
    mode.add_argument("--watch", action="store_true", help="Poll the SQLite queue until stopped.")
    mode.add_argument("--reconcile", metavar="JOB_ID", help="Recheck one Unknown job without sending.")
    parser.add_argument("--limit", type=int, default=1, choices=range(1, 11))
    args = parser.parse_args()
    if args.reconcile and not re.fullmatch(r"[0-9a-f]{64}", args.reconcile):
        parser.error("expected a hexadecimal job ID")
    from .main import Settings

    try:
        config = Settings.from_env()
        store = Store(config.sqlite_path)
        store.initialize()
        artifacts = ArtifactResolver(config.artifact_path)
        with httpx.Client(timeout=4, follow_redirects=False, trust_env=False,
                          limits=httpx.Limits(max_connections=2, max_keepalive_connections=2)) as client:
            worker = Worker(Queue(store), StellarWriter(client, artifacts), CliSigner.from_env(),
                            program_contract=published_program_contract())
            while True:
                for _ in range(1 if args.reconcile else args.limit):
                    result = worker.run_once(args.reconcile)
                    if result is None:
                        break
                    for operation in result.operations:
                        print(result.id, operation.kind, operation.state, operation.code)
                if not args.watch:
                    return
                sleep(2)
    except KeyboardInterrupt:
        return
    except (Problem, sqlite3.Error, ValueError, OSError, RuntimeError) as exc:
        parser.exit(1, f"{exc.code if isinstance(exc, Problem) else 'worker_configuration_or_database_error'}\n")


if __name__ == "__main__":
    main()
