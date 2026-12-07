import sqlite3

import httpx
import pytest

from backend.app.main import Settings, create_app


pytestmark = pytest.mark.anyio
TOKEN = "unit-test-only-placeholder-token"
ANALYZE = "/api/v1/climate/regions/2611101/analyze"
INPUT = {"week_start": "2025-01-06"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def api(tmp_path, artifact_path, weather_body, clock):
    calls = []

    def provide(request):
        calls.append(request)
        return httpx.Response(200, json=weather_body)

    settings = Settings(tmp_path / "api.sqlite3", artifact_path, TOKEN)
    app = create_app(settings, transport=httpx.MockTransport(provide), clock=clock)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            yield client, calls, settings.sqlite_path


async def test_start_health_readiness_regions_and_openapi(api, artifact_path):
    client, calls, _ = api
    assert (await client.get("/health")).json() == {"status": "ok"}
    assert (await client.get("/ready")).status_code == 200
    assert len((await client.get("/api/v1/regions")).json()) == 3
    assert (await client.get("/api/v1/climate/regions/1")).status_code == 404
    assert (await client.get("/openapi.json")).json()["paths"][ANALYZE.replace("2611101", "{region_id}")]["post"]["security"]
    artifact_path.write_text("{}", encoding="utf-8")
    assert (await client.get("/ready")).status_code == 503
    assert (await client.get("/health")).status_code == 200
    assert not calls


async def test_post_auth_validation_and_pending_never_fetch(api):
    client, calls, _ = api
    assert (await client.post(ANALYZE, json=INPUT)).status_code == 401
    for body in ({"week_start": "2025-02-03"}, {"week_start": "2025-01-07"}, {"week_start": 1736121600},
                 {"week_start": "2025-01-06", "url": "https://attacker.invalid"}):
        assert (await client.post(ANALYZE, json=body, headers={"X-Local-Token": TOKEN})).status_code == 422
    pending = await client.post(ANALYZE, json={"week_start": "2025-01-27"}, headers={"X-Local-Token": TOKEN})
    assert pending.json()["status"] == "Pending"
    assert pending.json()["metrics"] is None and not calls


async def test_sqlite_repeat_pagination_and_audit(api, weather_body):
    client, calls, db_path = api

    async def analyze():
        return await client.post(ANALYZE, json=INPUT, headers={"X-Local-Token": TOKEN})

    first = await analyze()
    weather_body["generationtime_ms"] = 1.25
    retry = await analyze()
    assert first.status_code == retry.status_code == 200
    assert first.json() == retry.json()
    assert first.headers["X-Request-ID"] != retry.headers["X-Request-ID"]
    payload = first.json()
    assert payload["status"] == "Eligible" and payload["evidence"]["raw_sha256"]
    assert len(calls) == 2

    weather_body["daily"]["precipitation_sum"][0] = None
    blocked = await analyze()
    assert blocked.json()["status"] == "Blocked" and blocked.json()["evidence"] is None
    page = (await client.get("/api/v1/decisions?limit=1")).json()
    assert page["items"][0]["status"] == "Blocked" and page["next_offset"] == 1
    assert (await client.get("/api/v1/decisions?limit=101")).status_code == 422
    assert (await client.get(f"/api/v1/decisions/{payload['id']}")).json() == payload
    assert (await client.get("/api/v1/decisions/999")).status_code == 404
    assert len((await client.get("/api/v1/climate/regions/2611101/history")).json()["items"]) == 2
    assert (await client.get("/api/v1/climate/regions/2611101")).json()["latest"]["status"] == "Blocked"
    weather_body["daily"]["precipitation_sum"][0] = 0
    assert (await analyze()).json() == payload
    assert (await client.get("/api/v1/climate/regions/2611101")).json()["latest"] == payload
    with sqlite3.connect(db_path) as db:
        assert db.execute("SELECT count(*) FROM policies").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM snapshots").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM observations").fetchone()[0] == 7
        assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM audit_events").fetchone()[0] == 4


async def test_writes_disabled_by_default(tmp_path, artifact_path, clock):
    def unexpected(_):
        pytest.fail("unexpected external call")

    app = create_app(Settings(tmp_path / "api.sqlite3", artifact_path),
                     transport=httpx.MockTransport(unexpected), clock=clock)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post(ANALYZE, json=INPUT)).json()["detail"]["code"] == "analysis_disabled"
