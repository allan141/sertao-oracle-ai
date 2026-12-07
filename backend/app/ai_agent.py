import re
from time import perf_counter_ns

from pydantic import ValidationError

from .ai_models import (
    PROMPT_VERSION,
    Completeness,
    EvidenceReference,
    Explanation,
    ExplanationContext,
    ExplanationPlan,
    Language,
)
from .ai_render import MISSING, render
from .ai_store import ExplanationStore
from .domain import REGIONS, Problem, utc_now
from .gemini import Gemini, GeminiFailure
from .storage import Decision, Store
from .transport import decode_json

REASONS = frozenset(MISSING) | {
    "complete_utc_week", "risk_low", "risk_moderate", "risk_high", "risk_severe", "threshold_met", "threshold_not_met",
    "weather_content_type", "weather_response_too_large", "weather_invalid_json", "weather_timezone_mismatch",
    "weather_unit_mismatch", "weather_invalid_number", "weather_inconsistent_temperature",
    "weather_coordinates_mismatch", "weather_invalid_model", "weather_model_mismatch",
}


def verified_evidence(decision: Decision) -> EvidenceReference | None:
    evidence = decision.evidence
    if (evidence is None or evidence.provider != "Open-Meteo" or evidence.requested_model != "era5"
            or evidence.week_start != decision.week_start or evidence.end_exclusive != decision.end_exclusive
            or re.fullmatch(r"[0-9a-f]{64}", evidence.sha256) is None):
        return None
    return EvidenceReference(sha256=evidence.sha256, collected_at=evidence.collected_at,
                             reported_model="era5" if evidence.reported_model and evidence.reported_model.casefold() == "era5" else None)


def read_context(store: Store, decision: Decision) -> ExplanationContext:
    region = REGIONS.get(decision.region_id)
    policy = store.policy(decision.policy_version)
    if region is None or policy is None or policy.version != decision.policy_version:
        raise Problem("explanation_context_unavailable")
    completeness: Completeness = "complete"
    if decision.status == "Pending":
        completeness = "pending"
    elif decision.status == "Blocked":
        completeness = "blocked"
    elif decision.metrics is None or decision.metrics.coverage_days != 7:
        raise Problem("explanation_context_unavailable")
    return ExplanationContext(
        decision_id=decision.id, region_id=region.id, municipality=region.name, state=region.state,
        week_start_utc=decision.week_start, end_exclusive_utc=decision.end_exclusive,
        eligibility_status=decision.status, completeness=completeness, metrics=decision.metrics,
        reason_codes=list(dict.fromkeys(code for code in decision.reasons if code in REASONS)),
        policy=policy, evidence=verified_evidence(decision),
    )


def validate_plan(text: str, context: ExplanationContext, language: Language) -> ExplanationPlan:
    try:
        raw = text.encode("utf-8")
        if len(raw) > 4096:
            raise GeminiFailure("gemini_output_limit")
        plan = ExplanationPlan.model_validate(decode_json(raw))
    except (ValueError, ArithmeticError, RecursionError):
        raise GeminiFailure("gemini_invalid_response") from None
    if (plan.decision_id != context.decision_id or plan.language != language
            or plan.eligibility_status != context.eligibility_status or plan.policy_version != context.policy.version
            or context.evidence is None or plan.evidence_reference != context.evidence.sha256):
        raise GeminiFailure("gemini_grounding_mismatch")
    return plan


class ExplanationAgent:
    def __init__(self, store: Store, gemini: Gemini):
        self.store = store
        self.results = ExplanationStore(store)
        self.gemini = gemini

    def explain(self, decision: Decision, language: Language, correlation: str) -> Explanation:
        context = read_context(self.store, decision)
        error = self.gemini.configuration_error()
        if context.completeness != "complete":
            error = "decision_incomplete"
        elif context.evidence is None:
            error = "evidence_unverified"
        model = self.gemini.model if error is None else None
        cache_key = f"{context.decision_id}:{language}:{PROMPT_VERSION}:{model or error}"
        cached = self.results.claim(correlation, context.decision_id, language, PROMPT_VERSION, cache_key, model)
        if cached is not None:
            return cached

        start = perf_counter_ns()
        plan, usage = None, None
        if model:
            try:
                text, usage = self.gemini.generate(context, language)
                plan = validate_plan(text, context, language)
            except GeminiFailure as exc:
                error = exc.code
            except ValidationError:
                error = "gemini_invalid_response"

        rendered = render(context, language, plan, error)
        result = Explanation(
            decision_id=context.decision_id, language=language, eligibility_status=context.eligibility_status,
            evidence_reference=context.evidence, risk=context.metrics.risk if context.metrics else None,
            policy_version=context.policy.version, prompt_version=PROMPT_VERSION,
            generation_source="gemini" if plan else "deterministic_fallback", model=model,
            error_code=error, usage=usage, generated_at=utc_now(), latency_ms=(perf_counter_ns() - start) // 1_000_000,
            **rendered,
        )
        self.results.finish(correlation, cache_key, result)
        return result
