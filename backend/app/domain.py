from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import groupby
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Problem(Exception):
    def __init__(self, code: str, status: int = 503):
        super().__init__(code)
        self.code = code
        self.status = status


class Region(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    name: str
    state: str
    latitude: Decimal
    longitude: Decimal


REGIONS = {
    region.id: region
    for region in (
        Region(id=2611101, name="Petrolina", state="PE", latitude=Decimal("-9.39"), longitude=Decimal("-40.50")),
        Region(id=2612208, name="Salgueiro", state="PE", latitude=Decimal("-8.07"), longitude=Decimal("-39.12")),
        Region(id=2918407, name="Juazeiro", state="BA", latitude=Decimal("-9.41"), longitude=Decimal("-40.51")),
    )
}

EPOCH = date(1970, 1, 1)


@dataclass(frozen=True)
class Week:
    start: date

    def __post_init__(self) -> None:
        if self.start.weekday() != 0 or not EPOCH <= self.start <= date.max - timedelta(days=14):
            raise Problem("week_must_start_on_monday_after_unix_epoch", 422)

    @property
    def end(self) -> date:
        return self.start + timedelta(days=7)

    @property
    def dates(self) -> tuple[date, ...]:
        return tuple(self.start + timedelta(days=offset) for offset in range(7))

    @property
    def start_day(self) -> int:
        return (self.start - EPOCH).days

    @property
    def end_day(self) -> int:
        return (self.end - EPOCH).days

    def available(self, today: date) -> bool:
        if self.start > today:
            raise Problem("future_week", 422)
        return today >= self.end + timedelta(days=7)


class Policy(BaseModel):
    model_config = ConfigDict(frozen=True)

    version: int = 1
    dry_below_mm: Decimal = Decimal("1")
    severe_max_rain_mm: Decimal = Decimal("2")
    severe_min_dry_days: int = 7
    high_max_rain_mm: Decimal = Decimal("5")
    high_min_dry_days: int = 5
    moderate_max_rain_mm: Decimal = Decimal("15")
    moderate_min_dry_days: int = 3


POLICY = Policy()
Risk = Literal["Low", "Moderate", "High", "Severe"]
Status = Literal["Pending", "Eligible", "Ineligible", "Blocked"]


class Observation(BaseModel):
    day: date
    rain_mm: Decimal
    max_c: Decimal
    mean_c: Decimal


class Metrics(BaseModel):
    rain_centi_mm: int
    dry_days: int
    max_c: Decimal
    coverage_days: int
    risk: Risk


def evaluate(week: Week, days: tuple[Observation, ...], policy: Policy = POLICY) -> tuple[Metrics, Status, list[str]]:
    if tuple(item.day for item in days) != week.dates:
        raise Problem("weather_incomplete")
    rain = sum((item.rain_mm for item in days), Decimal(0))
    # Grouping preserves contiguous dry spells rather than counting all dry days.
    spells = groupby(days, key=lambda item: item.rain_mm < policy.dry_below_mm)
    dry_days = max((sum(1 for _ in spell) for dry, spell in spells if dry), default=0)
    scaled = int((rain * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    if not 0 <= scaled <= 1_000_000:
        raise Problem("rain_outside_contract_range")
    if rain <= policy.severe_max_rain_mm and dry_days >= policy.severe_min_dry_days:
        risk: Risk = "Severe"
    elif rain <= policy.high_max_rain_mm and dry_days >= policy.high_min_dry_days:
        risk = "High"
    elif rain <= policy.moderate_max_rain_mm or dry_days >= policy.moderate_min_dry_days:
        risk = "Moderate"
    else:
        risk = "Low"
    eligible = risk in ("High", "Severe")
    return (
        Metrics(rain_centi_mm=scaled, dry_days=dry_days, max_c=max(item.max_c for item in days),
                coverage_days=len(days), risk=risk),
        "Eligible" if eligible else "Ineligible",
        ["complete_utc_week", f"risk_{risk.lower()}", "threshold_met" if eligible else "threshold_not_met"],
    )


def utc_now() -> datetime:
    return datetime.now(UTC)
