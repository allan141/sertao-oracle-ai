import json
from datetime import date
from decimal import Decimal

import httpx
import pytest

from backend.app.domain import POLICY, Problem, Week, evaluate
from backend.app.transport import decode_json
from backend.app.weather import collect, normalize


def snapshot(region, week, body, clock):
    raw = json.dumps(body).encode()
    return normalize(region, week, raw, decode_json(raw), clock())


@pytest.mark.parametrize(("rain", "risk", "eligible", "spell"), [
    ([0, 0, 0, 0, 0, 0, 0], "Severe", "Eligible", 7),
    ([0, 0, 0, 0, 0, 2, 3], "High", "Eligible", 5),
    ([0, 0, 4, 0, 0, 4, 0], "Moderate", "Ineligible", 2),
    ([2, 2, 2, 2, 2, 2, 4], "Low", "Ineligible", 0),
])
def test_reproducible_risk_and_contiguous_days(region, week, weather_body, clock, rain, risk, eligible, spell):
    weather_body["daily"]["precipitation_sum"] = rain
    days = snapshot(region, week, weather_body, clock).days
    result = evaluate(week, days)
    assert result == evaluate(week, days, POLICY.model_copy())
    metrics, status, reasons = result
    assert (metrics.risk, status, metrics.dry_days) == (risk, eligible, spell)
    assert metrics.rain_centi_mm == sum(rain) * 100
    assert metrics.coverage_days == 7 and "complete_utc_week" in reasons


def test_fractional_rounding_policy_changes_and_evidence(region, week, weather_body, clock):
    weather_body["daily"]["precipitation_sum"][0] = 0.005
    first = snapshot(region, week, weather_body, clock)
    assert evaluate(week, first.days)[0].rain_centi_mm == 1
    revised = POLICY.model_copy(update={"version": 2, "dry_below_mm": Decimal("0.001")})
    assert evaluate(week, first.days, revised)[0].dry_days == 6
    weather_body["generationtime_ms"] = 0.9
    second = snapshot(region, week, weather_body, clock)
    assert first.evidence.sha256 == second.evidence.sha256
    assert first.evidence.raw_sha256 != second.evidence.raw_sha256
    weather_body["daily"]["precipitation_sum"][0] = 0.006
    assert first.evidence.sha256 != snapshot(region, week, weather_body, clock).evidence.sha256


def test_canonical_week_epoch_and_maturity():
    week = Week(date(1970, 1, 5))
    assert (week.start_day, week.end_day) == (4, 11)
    assert not week.available(date(1970, 1, 12))
    assert week.available(date(1970, 1, 19))
    with pytest.raises(Problem, match="future_week"):
        week.available(date(1970, 1, 4))
    with pytest.raises(Problem, match="week_must_start"):
        Week(date(1970, 1, 6))


@pytest.mark.parametrize(("mutation", "error"), [
    (lambda body: body["daily"]["time"].pop(), "weather_incomplete"),
    (lambda body: body["daily"]["time"].__setitem__(0, "2024-12-30"), "weather_incomplete"),
    (lambda body: body["daily"]["time"].__setitem__(1, body["daily"]["time"][0]), "weather_incomplete"),
    (lambda body: body["daily"]["precipitation_sum"].__setitem__(0, None), "weather_incomplete"),
    (lambda body: body["daily"]["precipitation_sum"].__setitem__(0, -1), "weather_invalid_number"),
    (lambda body: body["daily"]["temperature_2m_mean"].__setitem__(0, 50), "weather_inconsistent_temperature"),
    (lambda body: body["daily_units"].__setitem__("precipitation_sum", "inch"), "weather_unit_mismatch"),
    (lambda body: body.__setitem__("utc_offset_seconds", -10800), "weather_timezone_mismatch"),
    (lambda body: body.__setitem__("latitude", 60), "weather_coordinates_mismatch"),
    (lambda body: body.__setitem__("model", "era5_land"), "weather_model_mismatch"),
])
def test_rejects_bad_weather(region, week, weather_body, clock, mutation, error):
    mutation(weather_body)
    with pytest.raises(Problem, match=error):
        snapshot(region, week, weather_body, clock)


@pytest.mark.parametrize("bad", (b'{"x": NaN}', b'{"x": Infinity}', b'{"x": 1, "x": 2}'))
def test_rejects_nonfinite_and_ambiguous_json(bad):
    with pytest.raises(ValueError):
        decode_json(bad)


@pytest.mark.parametrize(("kind", "requests", "error"), [
    ("timeout", 3, "weather_timeout"),
    ("network", 3, "weather_transport_error"),
    ("429", 3, "weather_http_error"),
    ("400", 1, "weather_http_error"),
    ("content_type", 1, "weather_content_type"),
    ("size", 1, "weather_response_too_large"),
    ("syntax", 1, "weather_invalid_json"),
    ("truncated", 1, "weather_invalid_json"),
])
def test_bounded_retry_and_payloads(region, week, clock, monkeypatch, kind, requests, error):
    calls = []
    backoff = []
    monkeypatch.setattr("backend.app.weather.sleep", backoff.append)

    def handler(request):
        calls.append(request)
        assert request.url.host == "archive-api.open-meteo.com"
        assert request.url.params["end_date"] == "2025-01-12"
        if kind == "timeout":
            raise httpx.ReadTimeout("mock")
        if kind == "network":
            raise httpx.ConnectError("mock")
        if kind in ("429", "400"):
            return httpx.Response(int(kind))
        if kind == "content_type":
            return httpx.Response(200, text="{}", headers={"content-type": "text/html"})
        if kind == "truncated":
            return httpx.Response(200, content=b'{"daily":', headers={"content-type": "application/json"})
        return httpx.Response(200, content=b"x" * (65_537 if kind == "size" else 1),
                              headers={"content-type": "application/json"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client, pytest.raises(Problem, match=error):
        collect(client, region, week, clock)
    assert len(calls) == requests
    assert backoff == ([0.25, 0.5] if requests == 3 else [])
