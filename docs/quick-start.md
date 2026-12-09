# Reproduce the local demonstration on Windows

Git and Python 3.14 are needed for the local API. Node.js 24.11.1 and Rust 1.100.1 are used by the offline checks. Run these commands in PowerShell.

```powershell
git clone https://github.com/allan141/sertao-oracle-ai.git
Set-Location sertao-oracle-ai
git fsck --full
py -3.14 -m venv .venv
./.venv/Scripts/python.exe -m pip install --only-binary=:all: -r backend/requirements.lock
./.venv/Scripts/python.exe -m pip check
./.venv/Scripts/python.exe -m scripts.verify_repository --history
```

## Browse without credentials

```powershell
New-Item -ItemType Directory -Force target/demo | Out-Null
$env:SQLITE_PATH = 'target/demo/local.sqlite3'
Remove-Item Env:BACKEND_LOCAL_TOKEN, Env:GEMINI_API_KEY -ErrorAction SilentlyContinue
./.venv/Scripts/python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open `http://127.0.0.1:8000/dashboard`. From another PowerShell window:

```powershell
$base = 'http://127.0.0.1:8000'
Invoke-RestMethod "$base/health"
Invoke-RestMethod "$base/ready"
Invoke-RestMethod "$base/api/v1/dashboard/summary"
Invoke-RestMethod "$base/api/v1/blockchain/status"
Invoke-RestMethod "$base/api/v1/blockchain/indicators/2611101?week_start=2026-11-23"
```

`/ready` checks the local database and artifact. The blockchain endpoints read Testnet without signing. The upgrade evidence tab shows the published historical record even if Testnet reads are temporarily unavailable.

## Import an actual historical week and explain it

Stop the server with Ctrl+C. Run this block from the same PowerShell window. It creates an ephemeral token for local weather and explanation requests. Start the server again with the command at the end of the block.

```powershell
$env:BACKEND_LOCAL_TOKEN = ./.venv/Scripts/python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
$headers = @{ 'X-Local-Token' = $env:BACKEND_LOCAL_TOKEN }
$base = 'http://127.0.0.1:8000'
Start-Process -FilePath (Resolve-Path .venv/Scripts/python.exe).Path `
  -ArgumentList '-m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log' `
  -WindowStyle Hidden -PassThru | Set-Variable -Name demoServer
```

Once `/ready` responds, run the requests in that same shell. The selected week begins on Monday, 23 November 2026, and uses the real Open-Meteo ERA5 archive. Verify the returned status and evidence before relying on the result. An outage or incomplete evidence can return `Blocked`.

```powershell
Invoke-RestMethod "$base/ready"
$decision = Invoke-RestMethod "$base/api/v1/climate/regions/2611101/analyze" -Method Post `
  -ContentType 'application/json' -Headers $headers -Body '{"week_start":"2026-11-23"}'
Invoke-RestMethod "$base/api/v1/climate/regions/2611101/history"
foreach ($language in 'pt-BR', 'en') {
  $requestBody = @{ language = $language } | ConvertTo-Json -Compress
  $explanation = Invoke-RestMethod "$base/api/v1/decisions/$($decision.id)/explain" -Method Post `
    -ContentType 'application/json' -Headers $headers -Body $requestBody
  $explanation | Select-Object language, generation_source, headline
}
Stop-Process -InputObject $demoServer
Remove-Item Env:BACKEND_LOCAL_TOKEN
```

With Gemini unconfigured, the source reads `deterministic_fallback`. For optional Gemini generation, set a personal Gemini Developer API key before starting the server. PowerShell 7 supports `$env:GEMINI_API_KEY = Read-Host 'Gemini API key' -MaskInput`. Remove the variable after stopping the process. A database with existing explanations may reuse them. See the agent guide for interpreting generation source and provider errors. [Gemini setup](ai-agent.md)

## Open the original demo records

The public clone starts with an empty local history. The historical job, receipts and 13 local events require an authorized copy of the original demonstration database. A new assessment recreates a weather decision from the archive, while the original published indicator, benefit and upgrade receipts remain independently verifiable in the evidence index.

Create a consistent copy with SQLite's backup API from an authorized source. Run with the service stopped and use a fresh destination. The read-only source connection includes committed WAL changes.

```powershell
$sourceDb = Read-Host 'Path to the original SQLite database or its backup'
$demoCopy = 'target/demo/historical-copy.sqlite3'
if (Test-Path -LiteralPath $demoCopy) { throw 'Choose a fresh destination for the demo copy' }
./.venv/Scripts/python.exe -c "import sqlite3,sys; from pathlib import Path; src=sqlite3.connect(Path(sys.argv[1]).resolve().as_uri()+'?mode=ro',uri=True); dst=sqlite3.connect(sys.argv[2]); src.backup(dst); assert dst.execute('PRAGMA integrity_check').fetchone()==('ok',); assert not dst.execute('PRAGMA foreign_key_check').fetchall(); dst.close(); src.close()" $sourceDb $demoCopy
$env:SQLITE_PATH = $demoCopy
./.venv/Scripts/python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The signed worker is a separate process. Its dedicated Testnet operator keys, chain reconciliation and submission commands belong to the operator runbook. The demo above only launches FastAPI. [Operator runbook](blockchain-automation.md) · [Evidence index](evidence-index.md)

## Run the checks

```powershell
New-Item -ItemType Directory -Force target | Out-Null
./.venv/Scripts/python.exe -m pip install --only-binary=:all: ruff==0.17.6 mypy==2.4.1
./.venv/Scripts/python.exe -m ruff check --config backend/pyproject.toml backend/app backend/tests scripts/verify_repository.py
./.venv/Scripts/python.exe -m mypy --follow-imports=silent backend/app
./.venv/Scripts/python.exe -m pytest -p no:cacheprovider -q -c backend/pyproject.toml backend/tests --basetemp target/pytest-demo
npm.cmd ci --ignore-scripts --no-audit --no-fund
npm.cmd run test:dashboard
npm.cmd audit --ignore-scripts
```

The checked-in workflow builds both locked Rust sources, runs Rustfmt and Clippy, and tests upgrade compatibility with both WASMs. The contract guide covers the Rust toolchain and local validation. [CI workflow](../.github/workflows/ci.yml) · [Contract tests](climate-contract.md)

The official demonstration shows the saved fallback and the original Testnet receipts. Use the public evidence index to verify the historical records independently of any local SQLite copy. [Official video](https://drive.google.com/file/d/1HrWunVgrtA6wkH-XOf-iC0Lrp4zf8Mom/view?usp=sharing) · [Evidence index](evidence-index.md)
