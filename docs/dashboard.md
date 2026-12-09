# Operational dashboard

Sertão Oracle AI serves the dashboard at `/dashboard` from the same FastAPI process as the API. The interface uses HTML, CSS, native JavaScript modules, local SVGs and a small local illustration. It requires no frontend build, CDN or browser wallet. It opens in Brazilian Portuguese and can switch to English. Numbers and dates follow the displayed language. Week bounds and audit timestamps use UTC.

## Start on Windows

From the repository root with the [Python 3.14 environment](backend.md#install-and-run-on-windows) activated, start FastAPI and open `http://127.0.0.1:8000/dashboard`.

```powershell
./.venv/Scripts/python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

The default SQLite file is `sertao-oracle.sqlite3`. Set `SQLITE_PATH` before starting the API to inspect another local database. To demonstrate the original benefit, reuse a SQLite-consistent backup of the Phase 05 database. It contains the original opaque beneficiary ID, eligible decision, job and events. An empty database renders empty states. The historical upgrade screen still shows the published evidence with its original dates.

## Screens

| Screen | Data shown |
| --- | --- |
| Overview | Regions, the latest saved assessment per region, counts of eligible and ineligible decisions, settled fictional benefits and the last observed operation |
| Climate monitoring | UTC weeks, rainfall, longest dry spell, maximum temperature, risk, eligibility, policy, hashes and paginated assessment history |
| AI insights | Saved explanations by decision and language, generation source, factors, policy, evidence, limitations, model and latency |
| Blockchain operations | Live Testnet contract data, paginated jobs and operations, public receipts and the indicator and benefit records for the chosen job |
| Audit trail | Weather and policy evidence, saved decisions and explanations, durable job events and the historical upgrade |
| Contract upgrade | Published v1 and v2 hashes, original contract ID, Testnet receipt, preserved Petrolina records and the controlled stale-artifact window |
| System status | Public provider and model settings, API liveness, local readiness and latest Testnet verification |

The rainfall and dry-spell comparison includes only saved assessments with complete metrics. The system labels archived ERA5 weeks and separates local event timestamps, on-chain record checks and historical release evidence.

## API and refresh

`GET /api/v1/dashboard/summary` provides the latest decisions, aggregate counts and allowlisted public settings. `GET /api/v1/blockchain/automation` lists jobs with bounded `limit` and `offset` and accepts an optional `decision_id` filter. Confirmed benefit counts include local `Confirmed` and `Reconciled` states across all jobs. Opening a job reads its matching record and event endpoints. `GET /api/v1/dashboard/upgrade-evidence` serves the committed Phase 06 JSON as a historical reference. The remaining views use the existing decisions, climate history, explanations, blockchain and health routes.

The interface refreshes manually or every 60 seconds while visible. Changing a region, decision, explanation language or page cancels obsolete reads. Late responses are discarded. A failed chain read preserves the last verified result with a status message, while local climate data remains available. Recovery refreshes the active view without a page reload. The client bounds its result cache, and the backend caps page sizes. [Backend API](backend.md#api)

## Local authorization

The dashboard runs in read mode when loaded. The sole dashboard action that writes data is the explicitly confirmed explanation request for a saved decision and selected language. It uses the existing authenticated endpoint, which may reuse an equivalent saved explanation. Set `BACKEND_LOCAL_TOKEN` in the backend process, enter it in the confirmation dialog, and submit. The token is cleared from the form on submission and held only for the request. A request in flight suppresses duplicate submissions. `GEMINI_API_KEY` stays in the backend process. The dashboard displays whether an explanation came from Gemini or the deterministic fallback. [Explanation agent](ai-agent.md)

The backend serves the HTML with a same-origin Content Security Policy. API values become text nodes. Receipt and explorer links use a validated transaction hash and fixed HTTPS Testnet destinations on Horizon and Stellar Expert. Blockchain enrollment, job creation and upgrades are handled through their existing protected workflows. [Security](security.md)

## Verify

```powershell
./.venv/Scripts/python.exe -m pytest -q -c backend/pyproject.toml backend/tests
npm.cmd run test:dashboard
./.venv/Scripts/python.exe -m pip check
```

`tests/frontend/browser.mjs` drives a real, isolated Chromium process through DevTools. It expects a loopback API, the original Phase 05 benefit in a disposable copy of the database and the Phase 06 v1 artifact retained for the stale-window check. Start the API with a fresh local token and an artifact copy under `target/phase07`. Leave Gemini unconfigured for the fallback exercise.

```powershell
# Set $sourceDb to the path of the original Phase 05 SQLite backup.
New-Item -ItemType Directory -Force target/phase07 | Out-Null
$python = (Resolve-Path './.venv/Scripts/python.exe').Path
$env:SQLITE_PATH = 'target/phase07/dashboard-test.sqlite3'
& $python -c 'import sqlite3,sys; sqlite3.connect(sys.argv[1]).backup(sqlite3.connect(sys.argv[2]))' $sourceDb $env:SQLITE_PATH
Copy-Item -LiteralPath caatinga.artifacts.json -Destination target/phase07/dashboard.artifacts.json
git show 5f53c8f:caatinga.artifacts.json | Set-Content -Encoding utf8 target/phase07/v1.artifacts.json
$env:CAATINGA_ARTIFACTS_PATH = 'target/phase07/dashboard.artifacts.json'
$env:BACKEND_LOCAL_TOKEN = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24))
$env:GEMINI_API_KEY = $null
$backend = Start-Process -FilePath $python -ArgumentList '-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port','8787' -WindowStyle Hidden -PassThru

# Wait until the API reports readiness at http://127.0.0.1:8787/ready, then run Chromium.
$env:DASHBOARD_TEST_TOKEN = $env:BACKEND_LOCAL_TOKEN
$env:DASHBOARD_TEST_URL = 'http://127.0.0.1:8787'
$env:DASHBOARD_TEST_BROWSER = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
$env:DASHBOARD_TEST_ARTIFACT = (Resolve-Path 'target/phase07/dashboard.artifacts.json').Path
$env:DASHBOARD_TEST_V1_ARTIFACT = (Resolve-Path 'target/phase07/v1.artifacts.json').Path
$env:DASHBOARD_CAPTURE_DIR = 'target/phase07/screens'
try { node tests/frontend/browser.mjs }
finally { Stop-Process -Id $backend.Id }
```

The browser run reads real v2 Testnet state and checks the artifact mismatch using an intentionally retained v1 copy. It also injects controlled RPC, quota, unknown-job and empty-history responses to verify interface behavior. Screenshots use only the live API and persisted demo data.

## Observed run

Chrome was exercised at 1440 × 1000, 820 × 1024 and 390 × 844, including keyboard access and the mobile menu. The demonstration kept the original Petrolina decision for 23–29 November 2026 UTC, the verified `Severe` and `Eligible` status, the original benefit of 200 fictional units and all 13 automation events. Real Open-Meteo ERA5 analyses for Salgueiro and Juazeiro were persisted in the disposable copy for the regional comparison.

The dashboard displayed the live v2 executable, the original benefit and the public v1 to v2 upgrade record. During the controlled stale and invalid artifact windows, local climate data stayed visible. The dashboard recovered against the live Testnet after the artifact was restored. An invalid local token was rejected. Both Portuguese and English explanations came from the deterministic backend fallback with Gemini unconfigured for this run. The browser sent no blockchain writes.

![Overview in Chrome at 1440 by 1000](assets/dashboard/desktop.jpg)

The 2026-12-09 gallery shows the English interface in eight desktop and mobile views. The latest mobile capture uses a 414 CSS pixel viewport. [English gallery](../README.md#dashboard-preview)

![English mobile Overview showing the monitored municipalities and verified Testnet status](assets/dashboard/mobile.jpg)

## Illustration

The local banner `frontend/assets/caatinga.jpg` is illustrative and carries no measurement. It was generated using the built-in ImageGen tool with this prompt.

> Use case: photorealistic-natural. Asset type: local dashboard banner for a climate risk tool for northeastern Brazil, purely illustrative. Generate a wide, horizontal documentary landscape of the Brazilian Caatinga in a dry season near the interior of Pernambuco. Real native thorn scrub, occasional low cacti, exposed dusty ochre soil, distant dry rocky hills and a quiet, dusky sky. Keep the interesting terrain on the mid-right. Blue-charcoal twilight, restrained desaturated earth tones, natural fine texture. The left side is darker and low contrast to sit under light UI text, with a gentle natural transition to the right. No text, logo, infographic, chart, watermarks, overlays or people.
