import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from time import sleep

import httpx
from pydantic import BaseModel

from .domain import Observation, Problem, Region, Week
from .transport import RemoteFailure, request_json

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
DATASET = "era5"
UNITS = {"time": "iso8601", "precipitation_sum": "mm", "temperature_2m_max": "°C", "temperature_2m_mean": "°C"}
VARIABLES = tuple(key for key in UNITS if key != "time")


class Evidence(BaseModel):
    sha256: str
    raw_sha256: str
    provider: str = "Open-Meteo"
    requested_model: str = DATASET
    reported_model: str | None = None
    requested_latitude: Decimal
    requested_longitude: Decimal
    returned_latitude: Decimal
    returned_longitude: Decimal
    variables: tuple[str, ...] = VARIABLES
    units: dict[str, str]
    timezone: str = "GMT"
    week_start: date
    end_exclusive: date
    collected_at: datetime


@dataclass(frozen=True)
class Snapshot:
    evidence: Evidence
    raw: bytes
    days: tuple[Observation, ...]


def canonical_decimal(value: Decimal) -> str:
    if value == 0:
        return "0"
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def checked_number(value: object, low: int, high: int) -> Decimal:
    if type(value) is not Decimal and type(value) is not int:
        raise Problem("weather_invalid_number")
    number = Decimal(value)
    exponent = number.as_tuple().exponent
    if not isinstance(exponent, int) or not low <= number <= high or exponent < -12:
        raise Problem("weather_invalid_number")
    return number


def normalize(region: Region, week: Week, raw: bytes, data: dict, collected_at: datetime) -> Snapshot:
    offset = data.get("utc_offset_seconds")
    if type(offset) is not int or offset != 0 or data.get("timezone") not in ("GMT", "UTC"):
        raise Problem("weather_timezone_mismatch")
    units, daily = data.get("daily_units"), data.get("daily")
    if not isinstance(units, dict) or any(units.get(key) != unit for key, unit in UNITS.items()):
        raise Problem("weather_unit_mismatch")
    if not isinstance(daily, dict) or daily.get("time") != [day.isoformat() for day in week.dates]:
        raise Problem("weather_incomplete")
    columns = [daily.get(key) for key in VARIABLES]
    if any(not isinstance(column, list) or len(column) != len(week.dates) or None in column for column in columns):
        raise Problem("weather_incomplete")
    days: list[Observation] = []
    for day, (rain, maximum, mean) in zip(week.dates, zip(*columns, strict=True), strict=True):
        observation = Observation(day=day, rain_mm=checked_number(rain, 0, 10_000),
                                  max_c=checked_number(maximum, -100, 70), mean_c=checked_number(mean, -100, 70))
        if observation.mean_c > observation.max_c:
            raise Problem("weather_inconsistent_temperature")
        days.append(observation)
    latitude = checked_number(data.get("latitude"), -90, 90)
    longitude = checked_number(data.get("longitude"), -180, 180)
    if abs(latitude - region.latitude) > Decimal("0.5") or abs(longitude - region.longitude) > Decimal("0.5"):
        raise Problem("weather_coordinates_mismatch")
    model = data.get("model")
    if model is not None and (not isinstance(model, str) or not 1 <= len(model) <= 80):
        raise Problem("weather_invalid_model")
    if model and model.casefold() != DATASET:
        raise Problem("weather_model_mismatch")

    provenance = {
        "format": "sertao-weather-v1", "provider": "Open-Meteo", "requested_model": DATASET,
        "reported_model": model, "region_id": region.id,
        "requested": [canonical_decimal(region.latitude), canonical_decimal(region.longitude)],
        "returned": [canonical_decimal(latitude), canonical_decimal(longitude)],
        "timezone": "GMT", "units": UNITS,
        "days": [[item.day.isoformat(), *map(canonical_decimal, (item.rain_mm, item.max_c, item.mean_c))] for item in days],
    }
    canonical = json.dumps(provenance, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    evidence = Evidence(sha256=sha256(canonical).hexdigest(), raw_sha256=sha256(raw).hexdigest(),
                        reported_model=model, requested_latitude=region.latitude, requested_longitude=region.longitude,
                        returned_latitude=latitude, returned_longitude=longitude, collected_at=collected_at, units=UNITS,
                        week_start=week.start, end_exclusive=week.end)
    return Snapshot(evidence, raw, tuple(days))


def collect(client: httpx.Client, region: Region, week: Week, clock: Callable[[], datetime]) -> Snapshot:
    params = {
        "latitude": str(region.latitude), "longitude": str(region.longitude), "models": DATASET,
        "timezone": "GMT", "temperature_unit": "celsius", "precipitation_unit": "mm",
        "daily": ",".join(VARIABLES), "start_date": week.start.isoformat(),
        "end_date": (week.end - timedelta(days=1)).isoformat(),
    }
    for attempt in range(3):
        try:
            raw, data = request_json(client, "GET", ARCHIVE_URL, params=params, max_bytes=64 * 1024)
        except RemoteFailure as exc:
            if not exc.retryable or attempt == 2:
                raise Problem(f"weather_{exc.code}") from exc
            sleep(0.25 * 2**attempt)
        else:
            return normalize(region, week, raw, data, clock())
    raise AssertionError("retry loop must return or raise")
