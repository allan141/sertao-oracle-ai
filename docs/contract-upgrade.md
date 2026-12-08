# Climate contract v1 to v2 on Stellar Testnet

Climate v2 adds `get_contract_info()`, a public read returning the logical version, administrator and both operators. The contract keeps the indicator and benefit encodings, storage keys, existing entrypoints, permissions and duplicate guards. The in-place upgrade replaces the executable on the existing instance. Its constructor runs only during initial deployment. [Stellar in-place upgrade model](https://developers.stellar.org/docs/build/smart-contracts/example-contracts/upgradeable-contract)

## Prepare and inspect

Use the published [Caatinga artifact](../caatinga.artifacts.json), the official Stellar Testnet and the existing administrator alias. Keep a copy of the v1 artifact and WASM in an ignored directory. Make a SQLite-consistent backup using `sqlite3.Connection.backup`. Keep the original synthetic enrollment, decision, jobs and events.

These Windows commands assume Caatinga 3.14.1, Stellar CLI 28 and the Rust tools in the [deployment guide](caatinga-deployment.md#toolchain-and-identities). Use the v1 check before switching the executable. Use `Test-ClimateDeployment.ps1 -ExpectedVersion 2` to verify the already-upgraded deployment.

```powershell
$env:XDG_CONFIG_HOME = Join-Path $env:LOCALAPPDATA 'MangueBytes/sertao-oracle-ai'
$env:STELLAR_NO_CACHE = 'true'
$ctg = (Resolve-Path './node_modules/.bin/ctg.cmd').Path
New-Item -ItemType Directory -Force target/climate-upgrade-evidence | Out-Null
./scripts/Test-ClimateDeployment.ps1 -ExpectedVersion 1
Copy-Item caatinga.artifacts.json target/climate-upgrade-evidence/v1.artifacts.json
$artifact = Get-Content -Raw caatinga.artifacts.json | ConvertFrom-Json
$climate = $artifact.networks.testnet.contracts.climate
stellar --no-cache contract fetch --id $climate.contractId --network testnet --out-file target/climate-upgrade-evidence/v1.wasm
if ((Get-FileHash target/climate-upgrade-evidence/v1.wasm).Hash.ToLowerInvariant() -cne $climate.wasmHash) { throw 'Unexpected v1 hash.' }

& $ctg build
$wasm = (Resolve-Path 'contracts/target/wasm32v1-none/release/sertao_climate.wasm').Path
stellar contract info env-meta --wasm $wasm
stellar contract info interface --wasm $wasm
$expected = (Get-FileHash -LiteralPath $wasm).Hash.ToLowerInvariant()
if ($expected -ceq $climate.wasmHash) { throw 'The upgrade requires a different WASM.' }
$env:CLIMATE_V1_WASM = (Resolve-Path 'target/climate-upgrade-evidence/v1.wasm').Path
$env:CLIMATE_V2_WASM = $wasm
cargo fmt --manifest-path contracts/Cargo.toml --all -- --check
cargo clippy --manifest-path contracts/Cargo.toml --locked --workspace --all-targets --all-features -- -D warnings
cargo test --manifest-path contracts/Cargo.toml --locked --workspace --all-features -- --include-ignored
./.venv/Scripts/python.exe -m pytest -q -c backend/pyproject.toml backend/tests
./.venv/Scripts/python.exe -m pip check
```

The compatibility test deploys the original v1 WASM in the local Soroban host, records an indicator and benefit, rejects an upgrade signed by an operator, replaces the executable with v2 and reuses the address. It checks the legacy reads and roles, new aggregate read, duplicate rejection for both records, and operator authorization after the upgrade.

For a post-upgrade checkout, fetch the original code by hash while its Testnet entry is live. Use the artifact history to select the hash and check the bytes before using them as a fixture.

```powershell
$registry = Get-Content -Raw caatinga.artifacts.json | ConvertFrom-Json
$previous = $registry.networks.testnet.contracts.climate.history[-1].wasmHash
stellar --no-cache contract fetch --wasm-hash $previous --network testnet --out-file target/climate-upgrade-evidence/v1.wasm
if ((Get-FileHash target/climate-upgrade-evidence/v1.wasm).Hash.ToLowerInvariant() -cne $previous) { throw 'Unexpected historical WASM.' }
```

## Perform the in-place upgrade

The launcher runs `ctg upgrade climate --network testnet --source sertao-testnet-admin --no-build --if-changed --expected-hash <sha256>`. Caatinga 3.14.1 normally forwards the same source to upload the WASM and invoke the contract. The launcher routes only the upload to `sertao-testnet-wasm-uploader`, an account with no contract role. It permits one administrative invocation for the exact contract and hash. The expected hash is checked before the upload. Caatinga writes the official artifact and its in-place history after success.

```powershell
# Create this unprivileged alias only if absent. Fund it if it has no Testnet account.
stellar keys generate sertao-testnet-wasm-uploader --secure-store --network testnet
stellar keys fund sertao-testnet-wasm-uploader --network testnet
./scripts/Invoke-ClimateUpgrade.ps1 -ExpectedHash $expected
./scripts/Test-ClimateDeployment.ps1 -ExpectedVersion 2
& $ctg smoke --network testnet --source sertao-testnet-admin
```

On an uncertain result, inspect the administrator's public transactions, the live executable and version, and the artifact history. The ignored guard directory keeps attempt markers. The administrative marker prevents an automatic resubmission, including one requested by Caatinga.

## Before, during and after

Run the API on loopback using a consistent copy of the original SQLite database. Set `CAATINGA_ARTIFACTS_PATH` to a separate copy of the v1 artifact. Keep the API process running across all three checks. Read the original beneficiary and job IDs from the retained SQLite file. [Phase 05 reference transactions](blockchain-automation.md#confirmed-testnet-run)

```powershell
$env:SQLITE_PATH = 'target/climate-upgrade-evidence/validation.sqlite3'
$env:CAATINGA_ARTIFACTS_PATH = 'target/climate-upgrade-evidence/v1.artifacts.json'
./.venv/Scripts/python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

| Check | Before | During, with the intentionally retained v1 artifact | After refreshing the API copy |
| --- | --- | --- | --- |
| `GET /api/v1/blockchain/status` | 200, version 1 | 503, `artifact_stale` | 200, version 2 |
| `GET /api/v1/blockchain/indicators/2611101?week_start=2026-11-23` | Original record | 503, `artifact_stale` | Identical record |
| `GET /api/v1/blockchain/benefits/{beneficiary_id}?week_start=2026-11-23` | 200 fictional units | 503, `artifact_stale` | Identical record |
| `GET /api/v1/decisions/{decision_id}` and `GET /api/v1/blockchain/automation/{job_id}/history` | Original local data | 200 | Original decision and history |

An old live executable with an artifact already listing it as the predecessor returns `artifact_ahead_of_contract`. A file changed mid-read returns `artifact_changed_during_read`. An inaccessible ledger entry, expired TTL, mandatory restoration, unsupported version, changed roles or conflicting record has a distinct error path. No failed lookup becomes an absent result.

After Caatinga returns, the separate v1 artifact lets the demo observe a real chain and artifact mismatch without racing the atomic publishing step. Stage the official artifact in the API copy's directory and atomically replace the API copy. Repeat the HTTP requests. The API reloads the file on its next read.

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
# Set these variables from the original SQLite enrollment and job.
Invoke-RestMethod "$base/blockchain/status"
Invoke-RestMethod "$base/blockchain/indicators/2611101?week_start=2026-11-23"
Invoke-RestMethod "$base/blockchain/benefits/${beneficiaryId}?week_start=2026-11-23"
Invoke-RestMethod "$base/blockchain/automation/$jobId/history?limit=100"

# Run the replacement only after observing the stale-window responses.
$mirror = (Resolve-Path 'target/climate-upgrade-evidence/v1.artifacts.json').Path
$stage = "$mirror.next"
Copy-Item -LiteralPath caatinga.artifacts.json -Destination $stage
./.venv/Scripts/python.exe -c 'from pathlib import Path; import sys; Path(sys.argv[1]).replace(sys.argv[2])' $stage $mirror
```

The worker pauses before signing while it cannot verify a matching deployment or the instance or code TTL is too near the transaction window. It pins the inspected WASM in the simulated footprint and revalidates the revision before submission. A pending v1 job can resume against a verified v2 history entry for the same instance. An `Unknown` operation retains its existing hash and reconciles the receipt and record. A matching benefit suppresses another submission.

## Confirmed Testnet run

The upgrade closed on 7 December 2026 in Fortaleza, 8 December at 00:51:19 UTC. Contract `CA4ASAOXZGNNWLXZ2BKMBFT6JIJLZ5F74AJ3ZBKUB7BHJTZO4Q4UWWAA` remained active on protocol 30. Both WASMs target protocol 26.

| Step | Ledger | Fee in test XLM | Public receipt |
| --- | ---: | ---: | --- |
| Upload by the unprivileged account | 6133484 | 1.6922793 | [WASM upload](https://horizon-testnet.stellar.org/transactions/5d77f07e697379e308e79a1f244d3d09ba5163d263fe0c1083f183d42e094596) |
| In-place upgrade by the administrator | 6133486 | 0.0004307 | [Upgrade invocation](https://horizon-testnet.stellar.org/transactions/1ca22ca82ad7dc467202281f2c6d3ee00053b3e9beaf4ca048b25af131b5d814) |

- v1 SHA-256 `cf89fc0b60d0e35fcc808100797ebadf2361fa154c2dd57fe3603e37219e00b1`
- v2 SHA-256 `ee74c2803a55b9840b7db865a84d15e983cff7ca6ce294c67707997e6c9fb2b0`

The original decision, evidence bytes, synthetic enrollment, job and 13 events matched before and after. Both contract records matched exactly, including the Petrolina evidence digest and the benefit of 200 fictional units. The guarded demonstration kept the original API process active across the stale and refreshed artifact. A shadow queue with the original enrollment paused while stale. After refresh it reconciled both records without building or sending a transaction. RPC simulation rejected a duplicate with `BenefitExists` (contract error 11). [Sanitized timeline, roles and receipt evidence](../deployments/testnet-climate-v2.json)

A separate unsigned indicator simulation for the persisted Salgueiro assessment verified the v2 write footprint and source authorization. The target indicator remained absent after simulation.
