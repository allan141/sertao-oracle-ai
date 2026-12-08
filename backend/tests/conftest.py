import json
from datetime import UTC, date, datetime

import pytest
from stellar_sdk import StrKey

from backend.app.domain import REGIONS, Week


@pytest.fixture
def week():
    return Week(date(2025, 1, 6))


@pytest.fixture
def clock():
    return lambda: datetime(2025, 1, 27, 12, tzinfo=UTC)


@pytest.fixture
def region():
    return REGIONS[2611101]


@pytest.fixture
def weather_body(week):
    return {
        "latitude": -9.5, "longitude": -40.5, "timezone": "GMT", "utc_offset_seconds": 0,
        "generationtime_ms": 0.1,
        "daily_units": {"time": "iso8601", "precipitation_sum": "mm", "temperature_2m_max": "°C", "temperature_2m_mean": "°C"},
        "daily": {"time": [day.isoformat() for day in week.dates], "precipitation_sum": [0] * 7,
                  "temperature_2m_max": [35] * 7, "temperature_2m_mean": [28] * 7},
    }


@pytest.fixture
def identities():
    return [StrKey.encode_ed25519_public_key(bytes([index]) * 32) for index in (1, 2, 3)]


@pytest.fixture
def artifact(identities):
    return {"project": "fixture", "version": 2, "networks": {"testnet": {"contracts": {"climate": {
        "contractId": StrKey.encode_contract(bytes([4]) * 32), "wasmHash": "ab" * 32,
        "deployedAt": "2025-01-01T00:00:00Z", "sourcePath": "contracts/climate",
        "wasmPath": "contracts/target/example.wasm", "resolvedDeployArgs": {"admin": identities[0]},
    }}}}}


@pytest.fixture
def artifact_path(tmp_path, artifact):
    path = tmp_path / "caatinga.artifacts.json"
    path.write_text(json.dumps(artifact), encoding="utf-8")
    return path
