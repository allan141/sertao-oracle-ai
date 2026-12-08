import asyncio
import sqlite3

import httpx
import pytest

from backend.app.main import MAX_JSON_BYTES, MAX_POSTS, Settings, create_app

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
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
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
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        assert (await client.post(ANALYZE, json=INPUT)).json()["detail"]["code"] == "analysis_disabled"


@pytest.mark.parametrize("endpoint", [ANALYZE, "/api/v1/decisions/1/explain", "/api/v1/decisions/1/automation"])
async def test_json_post_checks_auth_before_reading_and_bounds_stream(api, endpoint):
    client, calls, _ = api

    async def untouched():
        pytest.fail("A rejected token must not consume the request stream")
        yield b"{}"  # pragma: no cover

    response = await client.post(endpoint, content=untouched(), headers={"Content-Type": "application/json"})
    assert response.status_code == 401
    duplicate_headers = [("X-Local-Token", TOKEN), ("X-Local-Token", TOKEN), ("Content-Type", "application/json")]
    assert (await client.post(endpoint, content=untouched(), headers=duplicate_headers)).status_code == 401

    async def oversized():
        yield b" " * MAX_JSON_BYTES
        yield b" "

    valid = {"X-Local-Token": TOKEN, "Content-Type": "application/json"}
    assert (await client.post(endpoint, headers=valid, content=oversized())).status_code == 413
    assert (await client.post(endpoint, headers=valid, content=b"{")).status_code == 422
    assert (await client.post(endpoint, headers={**valid, "Content-Type": "text/plain"}, content=b"{}")).status_code == 422
    assert not calls


@pytest.mark.parametrize("invalid", ["short", "a b" * 10, "a" * 513])
async def test_malformed_token_disallowed_in_configuration_and_requests(api, invalid):
    client, _, _ = api
    with pytest.raises(ValueError, match="visible ASCII"):
        Settings(token=invalid)
    assert (await client.post(ANALYZE, json=INPUT, headers={"X-Local-Token": invalid})).status_code == 401


async def test_capacity_limit_preserves_reads_and_releases_slots(api):
    client, calls, _ = api
    arrived, release = asyncio.Event(), asyncio.Event()
    active = 0

    async def wait_to_complete():
        nonlocal active
        active += 1
        if active == MAX_POSTS:
            arrived.set()
        yield b'{"week_start":'
        await release.wait()
        yield b'"2025-01-27"}'

    headers = {"X-Local-Token": TOKEN, "Content-Type": "application/json"}
    requests = [asyncio.create_task(client.post(ANALYZE, content=wait_to_complete(), headers=headers))
                for _ in range(MAX_POSTS)]
    try:
        await asyncio.wait_for(arrived.wait(), 3)
        busy = await client.post(ANALYZE, json=INPUT, headers=headers)
        assert busy.status_code == 429 and busy.headers["Retry-After"] == "1"
        assert (await client.get("/api/v1/dashboard/summary")).status_code == 200
    finally:
        release.set()
        replies = await asyncio.gather(*requests)
    assert {reply.json()["status"] for reply in replies} == {"Pending"}
    assert len({reply.json()["id"] for reply in replies}) == 1
    assert (await client.post(ANALYZE, json=INPUT, headers=headers)).status_code == 200
    assert len(calls) == 1


async def test_unavailable_database_does_not_expose_sqlite_errors_or_stop_health(api, monkeypatch):
    client, calls, _ = api

    def unavailable(*_args, **_kwargs):
        raise sqlite3.OperationalError("internal fixture storage detail")

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", unavailable)
        response = await client.get("/api/v1/decisions")
        assert response.status_code == 503
        assert response.json()["detail"]["code"] == "database_unavailable"
        assert "internal fixture" not in response.text
        assert (await client.get("/health")).status_code == 200
    assert (await client.get("/api/v1/decisions")).status_code == 200
    assert not calls


async def test_unreadable_decision_is_sanitized_and_does_not_stop_other_reads(api):
    client, _, db_path = api
    initial = await client.post(ANALYZE, json=INPUT, headers={"X-Local-Token": TOKEN})
    assert initial.status_code == 200
    decision_id = initial.json()["id"]
    with sqlite3.connect(db_path) as db:
        db.execute("UPDATE decisions SET reasons = ? WHERE id = ?", ("fixture: invalid JSON", decision_id))
    response = await client.get(f"/api/v1/decisions/{decision_id}")
    assert response.status_code == 503 and response.json()["detail"]["code"] == "stored_data_invalid"
    assert "fixture" not in response.text
    assert (await client.get("/api/v1/regions")).status_code == 200


async def test_header_auth_has_no_cross_origin_grant_and_ids_are_bounded(api):
    client, calls, _ = api
    preflight = await client.options(ANALYZE, headers={
        "Origin": "https://example.invalid",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-local-token",
    })
    assert "Access-Control-Allow-Origin" not in preflight.headers
    assert "Access-Control-Allow-Credentials" not in preflight.headers
    for value in ("0", "-1", "2147483648", "unknown"):
        response = await client.get(f"/api/v1/decisions/{value}")
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_request"
    assert not calls
