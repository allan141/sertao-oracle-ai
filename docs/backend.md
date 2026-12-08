# Climate backend

The local FastAPI service imports historical Open-Meteo data, evaluates a deterministic demonstration policy, and writes an audit trail to SQLite. It reads public Soroban state from the Caatinga deployment and queues eligible decisions for a separate transaction worker. The policy has no model or transaction dependency. [Automation demo](blockchain-automation.md#windows-demo)

## Install and run on Windows

From the repository root in PowerShell, use Python 3.14. Phase 03 verified Python 3.14.0 and binary wheels for all pinned dependencies. The `py` launcher reported Python 3.14 as the only installed version. The virtual environment and SQLite files are ignored by Git.

```powershell
py -3.14 -m venv .venv
./.venv/Scripts/python.exe -m pip install --only-binary=:all: -r backend/requirements.lock
./.venv/Scripts/python.exe -m pip check
./.venv/Scripts/python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Use `http://127.0.0.1:8000/dashboard` for the operational dashboard, `/docs` for the OpenAPI UI and `/openapi.json` for its schema. Keep the service on loopback. Set `BACKEND_LOCAL_TOKEN` before launch to enable protected operations. Generate a random value with `secrets.token_urlsafe(32)` and give it privately to your local client as the `X-Local-Token` header. The token requires at least 24 bytes. The defaults use `caatinga.artifacts.json` and local `sertao-oracle.sqlite3`. Relative configured paths resolve from the repository root. [Dashboard guide](dashboard.md)

## API

| Method and route | Behavior |
| --- | --- |
| `GET /health` | Process liveness |
| `GET /ready` | SQLite and active artifact readiness without network traffic |
| `GET /dashboard` | Bilingual dashboard from local HTML, CSS, JS and image assets |
| `GET /api/v1/dashboard/summary` | Latest decision per region, local decision counts and public settings |
| `GET /api/v1/dashboard/upgrade-evidence` | Published Phase 06 evidence, identified as historical |
| `GET /api/v1/regions` | Configured public demonstration regions |
| `GET /api/v1/climate/regions/{region_id}` | Region and latest observed decision for its most recent evaluated week |
| `GET /api/v1/climate/regions/{region_id}/history` | Paginated decision history for a region |
| `POST /api/v1/climate/regions/{region_id}/analyze` | Evaluate one canonical week and persist the result. Requires `X-Local-Token`. |
| `GET /api/v1/decisions` | Paginated decision history |
| `GET /api/v1/decisions/{decision_id}` | Stored decision, metrics and evidence metadata |
| `POST /api/v1/decisions/{decision_id}/explain` | Generate or reuse a bilingual explanation for an existing decision. Requires `X-Local-Token`. |
| `GET /api/v1/decisions/{decision_id}/explanations` | Paginated, sanitized explanation history, with an optional language filter |
| `GET /api/v1/blockchain/status` | Artifact revision, live protocol, TTLs, contract version and roles |
| `GET /api/v1/blockchain/indicators/{region_id}?week_start=YYYY-MM-DD` | Public indicator lookup for a closed canonical week |
| `POST /api/v1/blockchain/beneficiaries/{region_id}` | Select or enroll the region's synthetic beneficiary. Requires `X-Local-Token`. |
| `POST /api/v1/decisions/{decision_id}/automation` | Queue an eligible decision with a JSON `beneficiary_id`. Requires `X-Local-Token`. |
| `GET /api/v1/blockchain/automation` | Paginated local jobs, total confirmed benefits and last observed activity, with optional `decision_id` filtering |
| `GET /api/v1/blockchain/automation/{job_id}` | Frozen intent, status and public receipt metadata for both operations |
| `GET /api/v1/blockchain/automation/{job_id}/history` | Paginated operation events in audit order |
| `GET /api/v1/blockchain/benefits/{beneficiary_id}?week_start=YYYY-MM-DD` | Testnet benefit lookup for a locally enrolled synthetic beneficiary |

Protected POSTs accept a single local token header. Analysis, explanation and automation require JSON within 512 bytes. The server checks the token before it reads the body. Oversized requests return 413, slow bodies return 408, and saturated POST or RPC-read pools return 429 with `Retry-After`. Local reads such as decision history have a separate path. [Security validation](security-validation.md)

History accepts `limit` (1–100, default 20) and `offset` (0–10,000, default 0). Records are ordered by their most recent assessment attempt. The next offset is returned when there are more items. Responses include `X-Request-ID`. API validation returns `422`, unknown local records return `404`, and infrastructure errors return `503` with a stable error code. A processed analysis attempt returns its recorded `Pending`, `Blocked`, `Eligible`, or `Ineligible` state. An unavailable provider produces `Blocked`, with the sanitized cause in `reasons`.

## Regions, data and canonical weeks

| ID | Municipality | Approximate latitude and longitude |
| --- | --- | --- |
| `2611101` | Petrolina, PE | `-9.39, -40.50`. [IBGE municipal map](https://geoftp.ibge.gov.br/cartas_e_mapas/mapas_para_fins_de_levantamentos_estatisticos/censo_demografico_2022/mapas_municipais_estatisticos/PE/petrolina_2611101/petrolina_2611101_mme_a0.pdf) |
| `2612208` | Salgueiro, PE | `-8.07, -39.12`. [Municipality profile](https://salgueiro.pe.gov.br/municipio/salgueiro-em-numeros.html) |
| `2918407` | Juazeiro, BA | `-9.41, -40.51`. [IBGE municipal map](https://geoftp.ibge.gov.br/cartas_e_mapas/mapas_municipais/colecao_de_mapas_municipais/2020/BA/juazeiro/2918407_MM.pdf) |

These public municipality locations select grid cells. ERA5 provides modeled regional reanalysis at approximately 25 km resolution. The returned grid coordinates can differ from the requested coordinates. Petrolina and Juazeiro can share the returned grid location. A grid value does not measure conditions at an individual farm. [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)

Requests select ERA5 and daily `precipitation_sum` in mm and `temperature_2m_max` and `temperature_2m_mean` in Celsius. The archive provider's optional model field and the requested model are stored separately. Both civil date labels and day boundaries use `GMT` (UTC), so the UTC Monday-to-Monday interval maps directly to Soroban Unix days since `1970-01-01`. At UTC−03:00 the UTC midnight boundary falls at 21:00 on the preceding civil date. Accept only Monday starts. Request the seven inclusive archive dates ending Sunday, and represent the on-chain end as the following Monday, exclusive. The seven-day window and Monday alignment prevent alternative overlapping windows. Allow another seven UTC days after the end before evaluating to account for ERA5 publication latency.

The importer checks status, content type, a 64 KiB response limit, JSON structure, units, time zone, exact daily dates, finite numeric values, coordinates and full coverage. The returned coordinates must be within 0.5 degrees on each axis. Reject incomplete data, negative rainfall, mismatched units or dates, and inconsistent temperatures. Legitimate zero rainfall remains zero. Up to three attempts are allowed for eligible transient statuses, timeouts and connection failures, with 250 ms and 500 ms backoff. HTTP calls use four-second HTTPX timeouts and streaming checks an elapsed deadline while consuming the body. RPC calls use the same timeouts and a 512 KiB response limit without automatic retries.

## Policy 1

Evaluate a complete, mature UTC week. A dry day has **less than 1 mm** of precipitation. Use Decimal totals and convert rainfall to hundredths of a millimeter with half-up rounding for Soroban. Record the maximum daily maximum temperature and the number of valid days. Evaluate rules in this order.

| Risk | Deterministic rule | Decision |
| --- | --- | --- |
| Severe | At most 2 mm and seven consecutive dry days | Eligible |
| High | At most 5 mm and at least five consecutive dry days | Eligible |
| Moderate | At most 15 mm or at least three consecutive dry days | Ineligible |
| Low | Remaining complete weeks | Ineligible |

`Pending` means the week is not mature. `Blocked` means evidence was unavailable, invalid, or outside supported bounds. `Eligible` and `Ineligible` apply to the demonstration program's regional rule for the week. This heuristic provides neither a verified forecast nor an actuarial threshold. It grants no payout. Temperature is retained as context and does not affect policy 1 eligibility. Stable reason codes and policy version accompany every decision.

## Persistence, evidence and retries

SQLite initializes at startup with WAL, foreign keys and indexed queries. `regions` and `policies` store the configured regions and versioned policies. `snapshots` and `observations` store original weather bytes, hashes and normalized values. `decisions` stores the metrics and outcome. `audit_events` stores request correlations and lookup results. Schema 2 adds `explanations` and `explanation_attempts`. Schema 3 adds synthetic enrollment, the durable transaction queue and operation history. Schema 4 adds execution revision and WASM hash fields to operations and history. [Explanation agent](ai-agent.md) · [Automation persistence](blockchain-automation.md#queue-and-reconciliation)

The canonical evidence key is SHA-256 over UTF-8 JSON in the `sertao-weather-v1` format. Keys are sorted, separators are compact, and Unicode is preserved. It covers the format tag, provider, requested and reported models, region, requested and returned coordinates, GMT time zone, units and each ordered date and measurement. Decimal values use plain strings without trailing fractional zeroes or negative zero. The raw SHA-256 is computed on the unchanged provider response body. Collection time and volatile provider metadata do not alter the canonical evidence key. Semantically equivalent replies reuse the first stored original response and metadata.

A write transaction saves the snapshot, its observations, the decision and the audit event together. A unique key scopes decisions to the region, Monday, policy version and evidence or failure reason. Reprocessing the same inputs returns the same decision and adds a new correlated audit event. Changes in provider evidence create a separate revision. The canonical region/week and evidence keys support reconciliation in later phases. A benefits worker will need its own stable recipient-period idempotency and must not treat an assessment retry as a new grant.

## Stellar reads and failure modes

The resolver reads `networks.testnet.contracts.climate` from the official Caatinga registry. It accepts schema 1 or 2 and verifies StrKey checksums, WASM hash format, deployment and history dates and Testnet scope. The raw artifact SHA-256 identifies the revision. Each lookup checks the bounded file contents. A changed valid revision replaces the in-memory cache under a lock, while an invalid revision stops the lookup and preserves the last valid revision for audit. [Caatinga artifact specification](https://github.com/Dione-b/caatinga/blob/74b257840e065a4f51f5278fa395c119cc670e41/docs/artifacts-spec.md)

The fixed Testnet RPC is checked for its passphrase and a compatible protocol. The reader checks instance and WASM TTL, validates the executable against the artifact and accepts exactly logical versions 1 and 2. It uses the original role getters on v1 and `get_contract_info` on v2 to verify the roles against the artifact. A chain lookup rechecks the revision and live executable after unsigned simulation. During an upgrade, responses distinguish `artifact_stale`, `artifact_ahead_of_contract` and `artifact_changed_during_read`. Local decisions, jobs and history remain readable. [Upgrade timeline](contract-upgrade.md#before-during-and-after) · [Stellar simulateTransaction](https://developers.stellar.org/docs/data/apis/rpc/api-reference/methods/simulateTransaction)

`absent` requires a valid Soroban `Void` result from the optional indicator or benefit getter against a live, matching deployment. RPC or decode failures, a stale artifact, an inaccessible instance and evidence of TTL expiration have separate error codes. A missing instance and missing recorded admin account signal a suspected Testnet reset. A missing entry of uncertain cause stays inconclusive.

## Commands and observed integration

With the server running and the client's `BACKEND_LOCAL_TOKEN` set to the same local value, run in PowerShell.

```powershell
$api = 'http://127.0.0.1:8000'
Invoke-RestMethod "$api/ready"
Invoke-RestMethod "$api/api/v1/climate/regions/2611101/analyze" -Method Post `
  -ContentType 'application/json' -Headers @{'X-Local-Token' = $env:BACKEND_LOCAL_TOKEN} `
  -Body '{"week_start":"2026-11-23"}'
Invoke-RestMethod "$api/api/v1/blockchain/status"
Invoke-RestMethod "$api/api/v1/blockchain/indicators/2611101?week_start=2026-11-23"
```

The live verification used 23–29 November 2026 UTC inclusive, corresponding to on-chain bounds `[20780, 20787)`. These values were collected on 7 December 2026 with a local Uvicorn process and temporary SQLite storage.

| Region | ERA5 total rain | Longest dry spell | Max temperature | Policy 1 result |
| --- | --- | --- | --- | --- |
| Petrolina | 0 mm | 7 days | 39.2 °C | Severe, Eligible |
| Salgueiro | 0 mm | 7 days | 39.2 °C | Severe, Eligible |
| Juazeiro | 0 mm | 7 days | 39.3 °C | Severe, Eligible |

The artifact resolved the Phase 02 Testnet contract, and the live RPC at ledger `6131093` returned protocol 30, logical version 1 and the same admin and operator addresses published in the [Phase 02 evidence](../deployments/testnet-climate-v1.json). The Petrolina indicator lookup returned explicit `absent`. Reprocessing Petrolina kept the same decision ID. The database held 3 distinct snapshots, 21 daily observations, 3 decisions and 6 audit events. The canonical Petrolina evidence hash was `56382f3818edd4c33efef1d5bbfaade63b333be8a4e6cdbd3afc4ed63dec7a3a`. Network availability, archive revisions, TTL and resets can change later results.

Run the offline suite separately from the live commands.

```powershell
./.venv/Scripts/python.exe -m pytest backend -q
```

Tests use local SQLite and in-process HTTP and XDR fixtures. They cover API authentication, canonical weeks, provider validation and retry limits, rule repeatability, persistence, artifact reload and the difference between explicit absence and RPC failure.
