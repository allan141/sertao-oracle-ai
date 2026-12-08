import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .domain import POLICY, REGIONS, Region, Status
from .storage import Decision, Store
from .weather import DATASET

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
        "base-uri 'none'; frame-ancestors 'none'; form-action 'self'; object-src 'none'"
    ),
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


class RegionSummary(BaseModel):
    region: Region
    latest: Decision | None


class PublicSystem(BaseModel):
    weather_provider: str = "Open-Meteo"
    weather_dataset: str = DATASET
    policy_version: int = POLICY.version
    network: str = "testnet"
    gemini_model: str | None
    gemini_configured: bool
    explanation_actions: bool


class DashboardSummary(BaseModel):
    regions: list[RegionSummary]
    decision_counts: dict[Status, int]
    system: PublicSystem


def install_dashboard(app: FastAPI, store: Store, *, model: str, gemini_configured: bool,
                      explanation_actions: bool) -> None:
    app.mount("/dashboard/assets", StaticFiles(directory=ROOT / "frontend/assets"), name="dashboard-assets")

    @app.get("/dashboard", include_in_schema=False, response_class=FileResponse)
    def dashboard_page() -> FileResponse:
        return FileResponse(ROOT / "frontend/index.html", headers=DASHBOARD_HEADERS)

    @app.get("/api/v1/dashboard/summary")
    def dashboard_summary() -> DashboardSummary:
        public_model = model if re.fullmatch(r"gemini-[0-9][a-z0-9.-]{1,54}", model) else None
        return DashboardSummary(
            regions=[RegionSummary(region=region, latest=store.latest(region.id)) for region in REGIONS.values()],
            decision_counts=store.status_counts(),
            system=PublicSystem(gemini_model=public_model, gemini_configured=gemini_configured,
                                explanation_actions=explanation_actions),
        )

    @app.get("/api/v1/dashboard/upgrade-evidence", response_class=FileResponse)
    def upgrade_evidence() -> FileResponse:
        return FileResponse(ROOT / "deployments/testnet-climate-v2.json", media_type="application/json",
                            headers={"X-Content-Type-Options": "nosniff"})
