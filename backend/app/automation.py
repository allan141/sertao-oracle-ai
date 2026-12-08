from datetime import datetime

from .artifacts import ArtifactResolver
from .automation_store import PROGRAM, AutomationJob, Beneficiary, Queue
from .chain import OnChainBenefit, OnChainIndicator
from .domain import REGIONS, Problem, Week, evaluate
from .storage import Decision, Store
from .transport import decode_json
from .weather import normalize

AMOUNTS = {"High": 100, "Severe": 200}


def validate_decision(store: Store, decision_id: int, beneficiary: Beneficiary,
                      now: datetime) -> tuple[Decision, OnChainIndicator]:
    try:
        decision = store.decision(decision_id)
        if decision is None:
            raise Problem("decision_not_found", 404)
        region = REGIONS.get(decision.region_id)
        if (region is None or decision.region_id != beneficiary.region_id or beneficiary.program != PROGRAM
                or len(beneficiary.id) != 64 or not any(bytes.fromhex(beneficiary.id))):
            raise Problem("beneficiary_region_or_program_mismatch", 409)
        week = Week(decision.week_start)
        if decision.status != "Eligible":
            raise Problem("decision_not_eligible", 409)
        if not week.available(now.date()):
            raise Problem("week_not_mature", 409)
        evidence = decision.evidence
        policy = store.policy(decision.policy_version)
        if (decision.metrics is None or evidence is None or policy is None
                or policy.version != decision.policy_version or not 1 <= policy.version <= 2**32 - 1):
            raise Problem("decision_evidence_or_policy_missing", 409)
        with store.connection() as db:
            saved = db.execute("SELECT * FROM snapshots WHERE sha256 = ?", (evidence.sha256,)).fetchone()
            observations = db.execute("""SELECT day, rain_mm, max_c, mean_c FROM observations
                                         WHERE snapshot_sha256 = ? ORDER BY day""", (evidence.sha256,)).fetchall()
        if (saved is None or saved["region_id"] != region.id or saved["week_start"] != week.start.isoformat()
                or type(saved["raw"]) is not bytes or len(saved["raw"]) > 64 * 1024):
            raise Problem("decision_evidence_mismatch", 409)
        snapshot = normalize(region, week, saved["raw"], decode_json(saved["raw"]), evidence.collected_at)
        expected = [(day.day.isoformat(), str(day.rain_mm), str(day.max_c), str(day.mean_c)) for day in snapshot.days]
        metrics, status, reasons = evaluate(week, snapshot.days, policy)
        if (snapshot.evidence != evidence or [tuple(row) for row in observations] != expected
                or (metrics, status, reasons) != (decision.metrics, decision.status, decision.reasons)
                or metrics.risk not in AMOUNTS or not any(bytes.fromhex(evidence.sha256))):
            raise Problem("decision_evidence_mismatch", 409)
        return decision, OnChainIndicator(rain_centi_mm=metrics.rain_centi_mm, dry_days=metrics.dry_days,
                                          policy_version=policy.version, risk=metrics.risk,
                                          evidence_ref=evidence.sha256)
    except (ValueError, ArithmeticError, RecursionError) as exc:
        raise Problem("decision_evidence_invalid", 409) from exc


def expected_benefit(indicator: OnChainIndicator, beneficiary: Beneficiary) -> OnChainBenefit:
    return OnChainBenefit(region_id=beneficiary.region_id, amount=AMOUNTS[indicator.risk],
                          policy_version=indicator.policy_version)


def request_automation(queue: Queue, artifacts: ArtifactResolver, decision_id: int, identity: str,
                       now: datetime, correlation: str) -> AutomationJob:
    beneficiary = queue.beneficiary(identity)
    decision, indicator = validate_decision(queue.store, decision_id, beneficiary, now)
    existing = queue.existing(queue.key(beneficiary, Week(decision.week_start)))
    if existing is not None:
        return existing
    return queue.enqueue(decision, beneficiary, artifacts.resolve(), AMOUNTS[indicator.risk], now, correlation)
