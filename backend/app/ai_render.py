from decimal import Decimal

from .ai_models import ExplanationContext, ExplanationPlan, Language
from .weather import canonical_decimal

LABELS = {
    "Eligible": ("Elegível no programa demonstrativo", "Eligible in the demo program"),
    "Ineligible": ("Não elegível no programa demonstrativo", "Ineligible in the demo program"),
    "Pending": ("Avaliação pendente", "Assessment pending"),
    "Blocked": ("Avaliação bloqueada", "Assessment blocked"),
    "Low": ("Baixo", "Low"), "Moderate": ("Moderado", "Moderate"),
    "High": ("Alto", "High"), "Severe": ("Severo", "Severe"),
}

MISSING = {
    "week_not_mature": ("A semana ainda está dentro da janela de publicação do ERA5.",
                        "The week is still within the ERA5 publication window."),
    "weather_incomplete": ("Faltam observações válidas para completar a semana.",
                           "Valid observations are missing from the week."),
    "weather_timeout": ("A consulta meteorológica excedeu o tempo limite.", "The weather request timed out."),
    "weather_http_error": ("O serviço meteorológico retornou um erro HTTP.", "The weather service returned an HTTP error."),
    "weather_transport_error": ("O serviço meteorológico estava inacessível.", "The weather service was unreachable."),
    "rain_outside_contract_range": ("A chuva acumulada ficou fora dos limites aceitos pelo sistema.",
                                    "The rainfall total fell outside the system's accepted range."),
}

NEXT_STEPS = {
    "view_evidence": ("Consulte no histórico as métricas e a referência de evidência desta semana.",
                      "Open the history to review this week's metrics and evidence reference."),
    "review_policy": ("Consulte a versão da política usada na avaliação.",
                      "Review the policy version used for the assessment."),
    "check_next_window": ("Consulte a próxima semana completa quando o ERA5 estiver disponível.",
                           "Review the next complete week when ERA5 data is available."),
    "retry_data": ("Consulte o status da coleta e reavalie quando os dados estiverem completos.",
                   "Check the collection status and reassess when the data is complete."),
}


FALLBACK_NOTES = {
    "gemini_key_missing": ("Explicação local: Gemini está sem chave configurada.",
                           "Local explanation: no Gemini key is configured."),
    "gemini_quota_exceeded": ("Explicação local: a cota do Gemini foi atingida.",
                              "Local explanation: the Gemini quota was reached."),
    "gemini_timeout": ("Explicação local: a consulta ao Gemini excedeu o tempo limite.",
                       "Local explanation: the Gemini request timed out."),
    "decision_incomplete": ("Explicação local para uma avaliação ainda sem dados completos.",
                            "Local explanation for an assessment without complete data."),
}


def render(context: ExplanationContext, language: Language, plan: ExplanationPlan | None, error: str | None) -> dict:
    portuguese = language == "pt-BR"
    index = 0 if portuguese else 1
    status = LABELS[context.eligibility_status][index]
    place = f"{context.municipality} ({context.state})"
    policy = context.policy
    period = f"{context.week_start_utc}–{context.end_exclusive_utc} UTC"

    def number(value: Decimal) -> str:
        text = canonical_decimal(value)
        return text.replace(".", ",") if portuguese else text

    limitations = [
        ("ERA5 é uma reanálise histórica em grade. A resolução regional não mede condições de uma fazenda."
         if portuguese else "ERA5 is a historical gridded reanalysis. Its regional resolution cannot measure conditions on a farm."),
        ("A política é demonstrativa e não oferece pagamento, previsão ou cobertura de seguro."
         if portuguese else "The demo policy provides no payment, forecast or insurance coverage."),
    ]
    if error:
        limitations.append(FALLBACK_NOTES.get(error, ("Explicação local baseada nos registros validados.",
                                                      "Local explanation based on verified records."))[index])
    metrics = context.metrics
    if context.completeness != "complete" or metrics is None:
        note = next((MISSING[code][index] for code in context.reason_codes if code in MISSING),
                    "Os dados disponíveis não permitiram validar a avaliação."
                    if portuguese else "The available data did not support a valid assessment.")
        summary = f"{status} em {place} ({period}, fim exclusivo). {note}" if portuguese else (
            f"{status} in {place} ({period}, end exclusive). {note}")
        explanation = (f"A política {policy.version} requer uma semana completa e validada para classificar risco e elegibilidade."
                       if portuguese else f"Policy {policy.version} requires a complete, validated week to classify risk and eligibility.")
        steps = ["check_next_window" if context.eligibility_status == "Pending" else "retry_data"]
        headline, factors = status, [note]
    else:
        rain = number(Decimal(metrics.rain_centi_mm) / 100)
        maximum = number(metrics.max_c)
        dry_below = number(policy.dry_below_mm)
        facts = {
            "rainfall": f"Chuva total arredondada: {rain} mm." if portuguese else f"Rounded rainfall total: {rain} mm.",
            "dry_spell": (f"Maior sequência: {metrics.dry_days} dias secos (cada dia abaixo de {dry_below} mm)."
                          if portuguese else f"Longest dry spell: {metrics.dry_days} days (each day below {dry_below} mm)."),
            "temperature": (f"Temperatura máxima no período: {maximum} °C, como contexto."
                            if portuguese else f"Period maximum temperature: {maximum} °C, for context."),
            "coverage": (f"Cobertura: {metrics.coverage_days} de 7 dias."
                         if portuguese else f"Coverage: {metrics.coverage_days} of 7 days."),
        }
        # Threshold descriptions come from the persisted policy, never from rounded display metrics.
        if metrics.risk == "Low":
            rule = ("a semana completa ficou abaixo das condições de risco moderado, alto e severo" if portuguese
                    else "the complete week did not meet the moderate, high or severe risk conditions")
        else:
            risk = metrics.risk.lower()
            maximum_rain = number(getattr(policy, f"{risk}_max_rain_mm"))
            minimum_dry = getattr(policy, f"{risk}_min_dry_days")
            join = ("ou" if risk == "moderate" else "e") if portuguese else ("or" if risk == "moderate" else "and")
            rule = (f"a classificação exige até {maximum_rain} mm {join} pelo menos {minimum_dry} dias secos consecutivos"
                    if portuguese else f"this classification requires at most {maximum_rain} mm {join} at least {minimum_dry} consecutive dry days")
        explanation = (f"Política {policy.version}: {rule}. Riscos alto e severo são elegíveis no programa demonstrativo."
                       if portuguese else f"Policy {policy.version}: {rule}. High and severe risks are eligible in the demo program.")
        risk_headline = f"Risco {LABELS[metrics.risk][index].lower()} em {place}" if portuguese else (
            f"{LABELS[metrics.risk][index]} risk in {place}")
        decision_sentence = f"{status}. {risk_headline}."
        evidence_sentence = (f"Semana de {period} (fim exclusivo). {facts['rainfall']} {facts['dry_spell']}"
                             if portuguese else f"Week {period} (end exclusive). {facts['rainfall']} {facts['dry_spell']}")
        headline = status if plan and plan.headline_focus == "decision" else risk_headline
        summary = (f"{evidence_sentence} {decision_sentence}" if plan and plan.summary_focus == "evidence"
                   else f"{decision_sentence} {evidence_sentence}")
        factors = [facts[factor] for factor in (plan.risk_factors if plan else tuple(facts))]
        steps = list(plan.recommended_next_steps) if plan else ["view_evidence", "review_policy"]
    return {"headline": headline, "summary": summary, "risk_factors": factors, "policy_explanation": explanation,
            "limitations": limitations, "recommended_next_steps": [NEXT_STEPS[step][index] for step in steps]}
