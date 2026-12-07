from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .domain import Metrics, Policy, Risk, Status


Language = Literal["pt-BR", "en"]
Completeness = Literal["complete", "pending", "blocked"]
Factor = Literal["rainfall", "dry_spell", "temperature", "coverage"]
NextStep = Literal["view_evidence", "review_policy", "check_next_window"]
EvidenceHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
ShortText = Annotated[str, Field(min_length=1, max_length=360)]

PROMPT_VERSION = "climate-explainer-v1"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


class ExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Language = "pt-BR"


class ExplanationPlan(BaseModel):
    # Model output is a selection of known clauses, never displayable prose.
    model_config = ConfigDict(extra="forbid", strict=True)

    decision_id: int = Field(gt=0)
    language: Language
    eligibility_status: Literal["Eligible", "Ineligible"]
    policy_version: int = Field(gt=0)
    evidence_reference: EvidenceHash
    headline_focus: Literal["risk", "decision"]
    summary_focus: Literal["evidence", "decision"]
    risk_factors: list[Factor] = Field(min_length=2, max_length=4)
    recommended_next_steps: list[NextStep] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def complete_plan(self):
        if (len(set(self.risk_factors)) != len(self.risk_factors)
                or not {"rainfall", "dry_spell"} <= set(self.risk_factors)
                or len(set(self.recommended_next_steps)) != len(self.recommended_next_steps)):
            raise ValueError("invalid explanation selections")
        return self


class EvidenceReference(BaseModel):
    sha256: EvidenceHash
    provider: Literal["Open-Meteo"] = "Open-Meteo"
    requested_model: Literal["era5"] = "era5"
    reported_model: Literal["era5"] | None = None
    collected_at: datetime


class ExplanationContext(BaseModel):
    decision_id: int
    region_id: int
    municipality: str
    state: str
    week_start_utc: date
    end_exclusive_utc: date
    eligibility_status: Status
    completeness: Completeness
    metrics: Metrics | None
    reason_codes: list[str]
    policy: Policy
    evidence: EvidenceReference | None


class TokenUsage(BaseModel):
    prompt_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)


class Explanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision_id: int
    language: Language
    headline: Annotated[str, Field(min_length=1, max_length=140)]
    summary: Annotated[str, Field(min_length=1, max_length=700)]
    risk_factors: list[ShortText] = Field(min_length=1, max_length=4)
    policy_explanation: ShortText
    evidence_reference: EvidenceReference | None
    limitations: list[ShortText] = Field(min_length=1, max_length=3)
    recommended_next_steps: list[ShortText] = Field(min_length=1, max_length=3)
    eligibility_status: Status
    risk: Risk | None
    policy_version: int
    prompt_version: str
    generation_source: Literal["gemini", "deterministic_fallback"]
    model: str | None
    generated_at: datetime
    latency_ms: int = Field(ge=0)
    error_code: str | None = Field(max_length=60)
    usage: TokenUsage | None = None


class ExplanationPage(BaseModel):
    items: list[Explanation]
    limit: int
    offset: int
    next_offset: int | None
