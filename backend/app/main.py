import hmac
import re
import sqlite3
from asyncio import Semaphore, timeout
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import DecimalException
from os import getenv
from pathlib import Path
from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, Query, Request
from fastapi import Path as ApiPath
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    ValidationError,
    field_validator,
)

from .ai_agent import ExplanationAgent
from .ai_models import (
    DEFAULT_MODEL,
    ExplainRequest,
    Explanation,
    ExplanationPage,
    Language,
)
from .artifacts import ArtifactResolver
from .automation import request_automation
from .automation_store import (
    AutomationJob,
    AutomationPage,
    Beneficiary,
    EventPage,
    Queue,
)
from .chain import (
    RPC_URL,
    TESTNET_PASSPHRASE,
    ChainBenefit,
    ChainIndicator,
    ChainReader,
    ChainStatus,
)
from .dashboard import install_dashboard
from .domain import REGIONS, Problem, Region, Week, evaluate, utc_now
from .gemini import Gemini
from .storage import Decision, DecisionPage, Store
from .transport import decode_json
from .weather import collect

ROOT = Path(__file__).resolve().parents[2]
MAX_JSON_BYTES = 512
MAX_POSTS = 4
MAX_CHAIN_READS = 4
RPC_READ_PATHS = ("/api/v1/blockchain/status", "/api/v1/blockchain/indicators/", "/api/v1/blockchain/benefits/")


def valid_token(token: str) -> bool:
    return re.fullmatch(r"[!-~]{24,512}", token) is not None


@dataclass(frozen=True)
class Settings:
    sqlite_path: Path = ROOT / "sertao-oracle.sqlite3"
    artifact_path: Path = ROOT / "caatinga.artifacts.json"
    token: str | None = field(default=None, repr=False)
    gemini_key: str | None = field(default=None, repr=False)
    gemini_model: str = DEFAULT_MODEL

    def __post_init__(self):
        if self.token and not valid_token(self.token):
            raise ValueError("BACKEND_LOCAL_TOKEN must have 24 to 512 visible ASCII characters")

    @classmethod
    def from_env(cls):
        if (getenv("STELLAR_NETWORK", "testnet") != "testnet" or getenv("STELLAR_RPC_URL", RPC_URL) != RPC_URL
                or getenv("STELLAR_NETWORK_PASSPHRASE", TESTNET_PASSPHRASE) != TESTNET_PASSPHRASE):
            raise ValueError("only the official Stellar Testnet RPC is supported")
        return cls(sqlite_path=ROOT / getenv("SQLITE_PATH", "sertao-oracle.sqlite3"),
                   artifact_path=ROOT / getenv("CAATINGA_ARTIFACTS_PATH", "caatinga.artifacts.json"),
                   token=getenv("BACKEND_LOCAL_TOKEN"), gemini_key=getenv("GEMINI_API_KEY"),
                   gemini_model=getenv("GEMINI_MODEL") or DEFAULT_MODEL)


class Health(BaseModel):
    status: str


class Readiness(Health):
    artifact_revision: str


class RegionClimate(BaseModel):
    region: Region
    latest: Decision | None


class Analyze(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_start: date

    @field_validator("week_start", mode="before")
    @classmethod
    def iso_calendar_date(cls, value):
        if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
            raise ValueError("expected YYYY-MM-DD")
        return value


LocalToken = Annotated[str | None, Depends(APIKeyHeader(name="X-Local-Token", auto_error=False))]
PositiveId = Annotated[int, ApiPath(ge=1, le=2_147_483_647)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=10_000)]
OpaqueId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class AutomationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beneficiary_id: OpaqueId


def bounded_payload[Model: BaseModel](model: type[Model], operation: str, authorize: Callable):
    async def read(request: Request, _: Annotated[None, Depends(authorize)]) -> Model:
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if media_type != "application/json":
            raise Problem("invalid_request", 422)
        size_error = Problem(f"{operation}_payload_too_large", 413)
        size = request.headers.get("content-length")
        if size and size.isascii() and size.isdecimal() and (len(size) > 8 or int(size) > MAX_JSON_BYTES):
            raise size_error
        raw = bytearray()
        try:
            async with timeout(5):
                async for chunk in request.stream():
                    if len(raw) + len(chunk) > MAX_JSON_BYTES:
                        raise size_error
                    raw.extend(chunk)
        except TimeoutError as exc:
            raise Problem("request_body_timeout", 408) from exc
        try:
            return model.model_validate(decode_json(bytes(raw)))
        except (ValueError, DecimalException, RecursionError) as exc:
            raise Problem("invalid_request", 422) from exc
    return read


def json_body(model: type[BaseModel]) -> dict:
    return {"requestBody": {"required": True, "content": {"application/json": {"schema": model.model_json_schema()}}}}


def create_app(settings: Settings | None = None, *, transport: httpx.BaseTransport | None = None,
               clock: Callable[[], datetime] = utc_now) -> FastAPI:
    config = settings or Settings.from_env()
    store = Store(config.sqlite_path)
    queue = Queue(store)
    artifacts = ArtifactResolver(config.artifact_path)
    agent = ExplanationAgent(store, Gemini(config.gemini_key, config.gemini_model))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.initialize()
        app.state.post_slots = Semaphore(MAX_POSTS)
        app.state.chain_slots = Semaphore(MAX_CHAIN_READS)
        with httpx.Client(transport=transport, timeout=4, follow_redirects=False, trust_env=False,
                          limits=httpx.Limits(max_connections=8, max_keepalive_connections=4)) as client:
            app.state.client = client
            app.state.chain = ChainReader(client, artifacts)
            yield

    app = FastAPI(title="Sertão Oracle AI", version="0.4.0", lifespan=lifespan)
    install_dashboard(app, store, model=config.gemini_model, gemini_configured=bool(config.gemini_key),
                      explanation_actions=bool(config.token))

    @app.middleware("http")
    async def correlate(request: Request, call_next):
        request.state.correlation = uuid4().hex
        slots = None
        if request.method == "POST":
            slots = request.app.state.post_slots
        elif request.method == "GET" and request.url.path.startswith(RPC_READ_PATHS):
            slots = request.app.state.chain_slots
        if slots is None:
            response = await call_next(request)
        elif slots.locked():
            response = await report_problem(request, Problem("local_capacity_exceeded", 429))
            response.headers["Retry-After"] = "1"
        else:
            async with slots:
                response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.correlation
        return response

    @app.exception_handler(Problem)
    async def report_problem(request: Request, exc: Problem):
        return JSONResponse({"detail": {"code": exc.code, "request_id": request.state.correlation}}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def report_invalid_request(request: Request, exc: RequestValidationError):
        del exc
        return await report_problem(request, Problem("invalid_request", 422))

    @app.exception_handler(sqlite3.Error)
    async def report_database_error(request: Request, exc: sqlite3.Error):
        del exc
        return await report_problem(request, Problem("database_unavailable"))

    @app.exception_handler(ValidationError)
    async def report_invalid_persisted_data(request: Request, exc: ValidationError):
        del exc
        return await report_problem(request, Problem("stored_data_invalid"))

    def region_or_404(region_id: int) -> Region:
        if region_id not in REGIONS:
            raise Problem("unknown_region", 404)
        return REGIONS[region_id]

    def require_token(request: Request, token: str | None, operation: str) -> None:
        if not config.token:
            raise Problem(f"{operation}_disabled", 503)
        if (not token or not valid_token(token) or len(request.headers.getlist("x-local-token")) != 1
                or not hmac.compare_digest(token, config.token)):
            raise Problem(f"{operation}_unauthorized", 401)

    def authorize(request: Request, token: LocalToken) -> None:
        require_token(request, token, "analysis")

    def authorize_explanation(request: Request, token: LocalToken) -> None:
        require_token(request, token, "explanation")

    def authorize_automation(request: Request, token: LocalToken) -> None:
        require_token(request, token, "automation")

    analyze_payload = bounded_payload(Analyze, "analysis", authorize)
    explain_payload = bounded_payload(ExplainRequest, "explanation", authorize_explanation)
    automation_payload = bounded_payload(AutomationRequest, "automation", authorize_automation)

    @app.get("/health")
    def health() -> Health:
        return Health(status="ok")

    @app.get("/ready")
    def ready() -> Readiness:
        if not store.ready():
            raise Problem("database_not_ready")
        return Readiness(status="ready", artifact_revision=artifacts.resolve().revision)

    @app.get("/api/v1/regions")
    def regions() -> list[Region]:
        return list(REGIONS.values())

    @app.get("/api/v1/climate/regions/{region_id}")
    def region_climate(region_id: PositiveId) -> RegionClimate:
        region = region_or_404(region_id)
        return RegionClimate(region=region, latest=store.latest(region.id))

    @app.get("/api/v1/climate/regions/{region_id}/history")
    def region_history(region_id: PositiveId, limit: Limit = 20, offset: Offset = 0) -> DecisionPage:
        return store.history(limit, offset, region_or_404(region_id).id)

    @app.post("/api/v1/climate/regions/{region_id}/analyze", openapi_extra=json_body(Analyze))
    def analyze(request: Request, region_id: PositiveId,
                payload: Annotated[Analyze, Depends(analyze_payload)]) -> Decision:
        region = region_or_404(region_id)
        week = Week(payload.week_start)
        correlation = request.state.correlation
        if not week.available(clock().date()):
            return store.record(region.id, week, "Pending", ["week_not_mature"], correlation)
        snapshot = None
        try:
            snapshot = collect(request.app.state.client, region, week, clock)
            metrics, status, reasons = evaluate(week, snapshot.days)
        except Problem as exc:
            return store.record(region.id, week, "Blocked", [exc.code], correlation, snapshot=snapshot)
        return store.record(region.id, week, status, reasons, correlation, snapshot=snapshot, metrics=metrics)

    @app.get("/api/v1/decisions")
    def decisions(limit: Limit = 20, offset: Offset = 0) -> DecisionPage:
        return store.history(limit, offset)

    @app.get("/api/v1/decisions/{decision_id}")
    def decision(decision_id: PositiveId) -> Decision:
        stored = store.decision(decision_id)
        if stored is None:
            raise Problem("decision_not_found", 404)
        return stored

    @app.post("/api/v1/decisions/{decision_id}/explain", openapi_extra=json_body(ExplainRequest))
    def explain_decision(request: Request, decision_id: PositiveId,
                         payload: Annotated[ExplainRequest, Depends(explain_payload)]) -> Explanation:
        return agent.explain(decision(decision_id), payload.language, request.state.correlation)

    @app.get("/api/v1/decisions/{decision_id}/explanations")
    def explanations(decision_id: PositiveId, language: Language | None = None,
                     limit: Limit = 20, offset: Offset = 0) -> ExplanationPage:
        decision(decision_id)
        return agent.results.history(decision_id, language, limit, offset)

    def audit_read(request: Request, operation: str, read):
        try:
            result = read()
        except Problem as exc:
            store.audit_chain(request.state.correlation, operation, exc.code, artifacts.last_good_revision)
            raise
        store.audit_chain(request.state.correlation, operation, "ok", result.deployment.revision, result)
        return result

    @app.get("/api/v1/blockchain/status")
    def blockchain_status(request: Request) -> ChainStatus:
        return audit_read(request, "chain_status", request.app.state.chain.status)

    @app.get("/api/v1/blockchain/indicators/{region_id}")
    def blockchain_indicator(request: Request, region_id: PositiveId, week_start: date) -> ChainIndicator:
        region = region_or_404(region_id)
        if request.query_params["week_start"] != week_start.isoformat():
            raise Problem("invalid_request", 422)
        week = Week(week_start)
        if week.end > clock().date():
            raise Problem("week_not_closed", 422)
        return audit_read(request, "chain_indicator", lambda: request.app.state.chain.indicator(region.id, week))

    @app.post("/api/v1/blockchain/beneficiaries/{region_id}", dependencies=[Depends(authorize_automation)])
    def enroll_beneficiary(request: Request, region_id: PositiveId) -> Beneficiary:
        return queue.enroll(region_id, clock(), request.state.correlation)

    @app.post("/api/v1/decisions/{decision_id}/automation", status_code=202, openapi_extra=json_body(AutomationRequest))
    def automate(request: Request, decision_id: PositiveId,
                 payload: Annotated[AutomationRequest, Depends(automation_payload)]) -> AutomationJob:
        return request_automation(queue, artifacts, decision_id, payload.beneficiary_id, clock(),
                                  request.state.correlation)

    @app.get("/api/v1/blockchain/automation/{job_id}")
    def automation_status(job_id: OpaqueId) -> AutomationJob:
        return queue.job(job_id)

    @app.get("/api/v1/blockchain/automation")
    def automation_jobs(limit: Limit = 20, offset: Offset = 0,
                        decision_id: Annotated[int | None, Query(ge=1, le=2_147_483_647)] = None) -> AutomationPage:
        return queue.page(limit, offset, decision_id)

    @app.get("/api/v1/blockchain/automation/{job_id}/history")
    def automation_history(job_id: OpaqueId, limit: Limit = 20, offset: Offset = 0) -> EventPage:
        return queue.history(job_id, limit, offset)

    @app.get("/api/v1/blockchain/benefits/{beneficiary_id}")
    def blockchain_benefit(request: Request, beneficiary_id: OpaqueId, week_start: date) -> ChainBenefit:
        beneficiary = queue.beneficiary(beneficiary_id)
        if request.query_params["week_start"] != week_start.isoformat():
            raise Problem("invalid_request", 422)
        week = Week(week_start)
        if week.end > clock().date():
            raise Problem("week_not_closed", 422)
        return audit_read(request, "chain_benefit", lambda: request.app.state.chain.benefit(beneficiary.id, week))

    return app


app = create_app()
