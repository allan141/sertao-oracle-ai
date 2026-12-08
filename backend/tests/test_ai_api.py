import httpx
import pytest

from backend.app.main import Settings, create_app

pytestmark = pytest.mark.anyio
TOKEN = "unit-test-only-placeholder-token"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_local_api_protection_bilingual_history_and_no_blockchain(tmp_path, artifact_path, weather_body, clock):
    calls = []

    def provide(request):
        calls.append(request)
        assert request.method == "GET" and request.url.host == "archive-api.open-meteo.com"
        return httpx.Response(200, json=weather_body)

    app = create_app(Settings(tmp_path / "api.sqlite3", artifact_path, TOKEN),
                     transport=httpx.MockTransport(provide), clock=clock)
    headers = {"X-Local-Token": TOKEN}
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        assert (await client.get("/ready")).status_code == 200
        created = await client.post("/api/v1/climate/regions/2611101/analyze", json={"week_start": "2025-01-06"}, headers=headers)
        assert created.status_code == 200
        decision = created.json()
        prefix = f"/api/v1/decisions/{decision['id']}"
        assert (await client.get(f"{prefix}/explanations")).json()["items"] == []
        assert (await client.post(f"{prefix}/explain", json={})).status_code == 401
        for body in ({"language": "pt"}, {"language": "en", "prompt": "fixture"}):
            assert (await client.post(f"{prefix}/explain", headers=headers, json=body)).status_code == 422
        oversized = await client.post(f"{prefix}/explain", headers=headers, json={"language": "en", "prompt": "x" * 2000})
        assert oversized.status_code == 413 and oversized.json()["detail"]["code"] == "explanation_payload_too_large"
        assert (await client.post("/api/v1/decisions/999/explain", headers=headers, json={})).status_code == 404
        first = await client.post(f"{prefix}/explain", headers=headers, json={})
        second = await client.post(f"{prefix}/explain", headers=headers, json={"language": "en"})
        assert first.status_code == second.status_code == 200
        assert first.headers["X-Request-ID"] and second.headers["X-Request-ID"]
        assert first.json()["language"] == "pt-BR" and second.json()["language"] == "en"
        assert second.json()["error_code"] == "gemini_key_missing"
        page = (await client.get(f"{prefix}/explanations?language=en&limit=1")).json()
        assert page["items"] == [second.json()] and page["next_offset"] is None
        assert (await client.get("/api/v1/decisions/999/explanations")).status_code == 404
        assert (await client.get(prefix)).json() == decision
    assert len(calls) == 1


async def test_explanation_writes_disabled_without_local_token(tmp_path, artifact_path):
    app = create_app(Settings(tmp_path / "api.sqlite3", artifact_path))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.post("/api/v1/decisions/1/explain", json={})
        assert response.status_code == 503
        assert response.json()["detail"]["code"] == "explanation_disabled"
