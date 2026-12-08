import json

import httpx
from fastapi.testclient import TestClient

from backend.app.artifacts import ArtifactResolver
from backend.app.automation_store import Queue
from backend.app.domain import evaluate
from backend.app.main import Settings, create_app
from backend.app.storage import Store
from backend.app.transport import decode_json
from backend.app.weather import normalize


def no_network(request):
    raise AssertionError(f"Dashboard GET unexpectedly performed upstream I/O: {request.method}")


def test_dashboard_serves_only_static_assets_and_public_evidence(tmp_path):
    config = Settings(sqlite_path=tmp_path / "dashboard.sqlite3", token="test-local-token-never-serialized",
                      gemini_key="test-provider-key-never-serialized", gemini_model="secret-shaped-invalid-model")
    with TestClient(create_app(config, transport=httpx.MockTransport(no_network))) as client:
        html = client.get("/dashboard")
        assert html.status_code == 200
        assert html.headers["cache-control"] == "no-store"
        assert html.headers["referrer-policy"] == "no-referrer"
        csp = html.headers["content-security-policy"]
        assert "connect-src 'self'" in csp and "frame-ancestors 'none'" in csp and "'unsafe-inline'" not in csp
        assert config.token not in html.text and config.gemini_key not in html.text
        for name in ("dashboard.mjs", "dashboard.css", "caatinga.jpg", "icons.svg"):
            response = client.get("/dashboard/assets/" + name)
            assert response.status_code == 200
            assert response.content
        assert client.get("/dashboard/assets/.env").status_code == 404
        assert client.get("/dashboard/assets/../index.html").status_code == 404
        settings = client.get("/api/v1/dashboard/summary")
        assert settings.json()["system"]["gemini_model"] is None
        assert settings.json()["system"]["gemini_configured"] is True
        assert config.token not in settings.text and config.gemini_key not in settings.text
        assert settings.json()["decision_counts"] == {}
        assert all(item["latest"] is None for item in settings.json()["regions"])
        evidence = client.get("/api/v1/dashboard/upgrade-evidence").json()
        assert evidence["versions"]["after"]["logical"] == 2
        assert evidence["preserved"]["benefit"]["record"]["amount"] == 200


def test_dashboard_reads_weather_and_paginated_operations_from_sqlite(tmp_path, artifact_path, region, week, clock,
                                                               weather_body):
    path = tmp_path / "demo.sqlite3"
    store = Store(path)
    store.initialize()
    raw = json.dumps(weather_body).encode()
    snapshot = normalize(region, week, raw, decode_json(raw), clock())
    metrics, eligibility, reasons = evaluate(week, snapshot.days)
    decision = store.record(region.id, week, eligibility, reasons, "analysis", metrics=metrics, snapshot=snapshot)
    queue = Queue(store)
    beneficiary = queue.enroll(region.id, clock(), "synthetic-enrollment")
    job = queue.enqueue(decision, beneficiary, ArtifactResolver(artifact_path).resolve(), 200, clock(), "automation")
    lease = queue.claim(clock())
    assert lease is not None
    benefit = next(op for op in job.operations if op.kind == "benefit")
    queue.record(lease, benefit.model_copy(update={"state": "Reconciled", "code": "matching_record_verified"}),
                 clock())
    config = Settings(sqlite_path=path, artifact_path=artifact_path, gemini_model="gemini-3.5-flash-lite")
    with TestClient(create_app(config, transport=httpx.MockTransport(no_network))) as client:
        data = client.get("/api/v1/dashboard/summary").json()
        assert data["decision_counts"] == {"Eligible": 1}
        stored = next(item["latest"] for item in data["regions"] if item["region"]["id"] == region.id)
        assert stored["metrics"]["rain_centi_mm"] == 0
        assert stored["metrics"]["risk"] == "Severe"
        assert stored["status"] == "Eligible"
        assert data["system"]["gemini_model"] == config.gemini_model
        assert data["system"]["explanation_actions"] is False

        endpoint = "/api/v1/blockchain/automation"
        page = client.get(endpoint, params={"limit": 1, "decision_id": decision.id}).json()
        assert page["items"][0]["id"] == job.id
        assert page["items"][0]["region_id"] == region.id
        assert page["confirmed_benefits"] == 1
        assert page["last_activity"]["state"] == "Reconciled"
        assert "lease_token" not in page["items"][0] and lease.token not in json.dumps(page)
        off_page = client.get(endpoint, params={"limit": 1, "offset": 1}).json()
        assert off_page["items"] == [] and off_page["confirmed_benefits"] == 1
        assert client.get(endpoint, params={"decision_id": 99}).json()["items"] == []
        assert client.get(endpoint, params={"limit": 101}).status_code == 422
        assert client.get(endpoint, params={"decision_id": 0}).status_code == 422
        assert client.get(endpoint + "/" + job.id).json()["id"] == job.id
        rejected = client.post(f"/api/v1/decisions/{decision.id}/explain", json={"language": "pt-BR"})
        assert rejected.json()["detail"]["code"] == "explanation_disabled"
