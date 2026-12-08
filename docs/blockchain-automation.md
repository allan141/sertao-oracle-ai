# Blockchain automation on Stellar Testnet

FastAPI queues work in SQLite. A separate Python worker records regional climate indicators and fictional benefit units through the deployed Soroban `climate` contract. The [Caatinga artifact](../caatinga.artifacts.json) supplies the active contract ID, WASM hash and role addresses. Test XLM covers infrastructure fees. A benefit writes a Soroban accounting record and transfers no assets.

## Eligibility and accounting

The authenticated API selects or enrolls one synthetic beneficiary per supported region in `sertao-demo`. SQLite retains a random 32-byte identifier and its region and program. Enrollment takes only the region.

The worker requires a saved `Eligible` decision for the same region, a closed UTC Monday-to-Monday week with seven extra days of maturity, and all seven observations. It checks the original weather bytes and canonical SHA-256, compares the stored observations with the normalized payload, then recomputes metrics, status and reasons with the saved policy. The indicator uses Unix-day bounds `[start, end)`, rainfall in centi-mm, the longest dry spell, risk, policy version and the 32-byte canonical evidence digest. Gemini and forecasts have no role in this path.

Accounting rule 1 assigns 100 units for `High` and 200 for `Severe`. The API accepts no amount parameter. The benefit key uses the opaque beneficiary ID and canonical period. The contract derives the benefit policy version from its indicator. The worker verifies that indicator before preparing the benefit.

## Queue and reconciliation

The SQLite schema migrates transactionally. The job key hashes the program, beneficiary ID and Unix-day bounds. SQLite also enforces uniqueness on beneficiary and week. Repeated requests and later versions of evidence or policy retain the original job. Each job freezes the decision, accounting rule, amount and Caatinga revision. Schema 4 keeps the actual execution revision and WASM hash separately. A pending job can resume against the verified in-place successor at the same address. Preserve the original SQLite file with a SQLite-consistent backup to retain enrollment and idempotency across installations. [Verified v1 to v2 recovery](contract-upgrade.md)

| Operation state | Meaning |
| --- | --- |
| `Pending` | Queued or scheduled after a safely retryable outcome. |
| `Processing` | A worker claimed the job and is checking the intent and chain. |
| `Unknown` | A saved hash needs a receipt or conclusive contract read. |
| `Confirmed` | The RPC confirmed the transaction and the contract returned the exact record. |
| `Reconciled` | The contract returned the exact record and the worker suppressed another write. |
| `Blocked` | A preflight safety check failed or the existing record conflicted. |
| `Failed` | The transaction failed, was definitively rejected, or the attempt budget was exhausted. |

One worker leases a job per SQLite database for 120 seconds. An expired lease allows recovery. The transaction hash and intent are committed before each send. The ordered event history records correlation, times, attempts, public operator addresses, hashes, available ledgers, fees and sanitized codes. Before confirmation the saved fee is the envelope ceiling. A confirmed receipt supplies the actual fee.

An existing exact record reconciles the operation. A divergent record blocks it. A failed lookup or `NOT_FOUND` alone leaves an armed transaction `Unknown`. After a definitive sequence, fee or expiration rejection, the worker checks the receipt and on-chain storage before scheduling another write. Retries use capped exponential backoff with jitter and a five-attempt budget. Five scheduled reconciliation checks can end in an `Unknown` job that awaits a read-only `--reconcile JOB_ID` review.

## Operator isolation

The worker accepts the official Stellar Testnet RPC and passphrase. It verifies the protocol, logical version, WASM, roles, artifact revision and deployment TTL. It pauses writes too near instance or code expiration, refuses restoration, checks the Testnet balance and caps envelope fees at 0.2 test XLM. The simulation must authorize the exact invocation from the source account, include the validated executable and instance in its read footprint and expose one writable key with the expected identity. Envelope time and ledger bounds limit validity.

`sertao-testnet-climate` signs indicators and `sertao-testnet-benefits` signs benefits through the dedicated Stellar CLI configuration and the Windows secure store. The CLI receives the unsigned envelope via stdin. The worker verifies the signature and confirms the envelope hash against the original. The worker has no upgrade signer. SQLite stores public audit metadata and no private key or signed envelope. [Stellar RPC submission](https://developers.stellar.org/docs/data/apis/rpc/api-reference/methods/sendTransaction) · [Stellar RPC transaction lookup](https://developers.stellar.org/docs/data/apis/rpc/api-reference/methods/getTransaction)

## Windows demo

Use the identities matching the active [Caatinga deployment](caatinga-deployment.md#toolchain-and-identities). If either account is absent, use `stellar keys fund <alias> --network testnet` for that operator. Keep the CLI configuration outside the repository. Use the same database and artifact in the backend and worker.

```powershell
# Run from the repository root. The client below uses the same PowerShell session.
$env:SQLITE_PATH = 'target/phase05-demo/demo.sqlite3'
$env:BACKEND_LOCAL_TOKEN = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24))
$python = (Resolve-Path './.venv/Scripts/python.exe').Path
$backend = Start-Process -FilePath $python -ArgumentList '-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port','8000' -WindowStyle Hidden -PassThru
```

```powershell
# Configure the worker before creating the job.
$env:SERTAO_STELLAR_CLI = (Get-Command stellar -CommandType Application).Source
$env:SERTAO_STELLAR_CONFIG_DIR = Join-Path $env:LOCALAPPDATA 'MangueBytes/sertao-oracle-ai/stellar'
```

Wait until `Invoke-RestMethod 'http://127.0.0.1:8000/ready'` reports readiness. Use the same beneficiary and decision on the repeat request.

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
$headers = @{ 'X-Local-Token' = $env:BACKEND_LOCAL_TOKEN }
$week = '2026-11-23'
$analysis = @{week_start = $week} | ConvertTo-Json
$decision = Invoke-RestMethod -Method Post -Uri "$base/climate/regions/2611101/analyze" -Headers $headers -ContentType 'application/json' -Body $analysis
$beneficiary = Invoke-RestMethod -Method Post -Uri "$base/blockchain/beneficiaries/2611101" -Headers $headers
$endpoint = "$base/decisions/$($decision.id)/automation"
$body = @{beneficiary_id = $beneficiary.id} | ConvertTo-Json
$job = Invoke-RestMethod -Method Post -Uri $endpoint -Headers $headers -ContentType 'application/json' -Body $body
# Use --watch for continuous processing or --reconcile JOB_ID for a read-only recheck.
& $python -m backend.app.worker --once --limit 1
Invoke-RestMethod "$base/blockchain/automation/$($job.id)"
Invoke-RestMethod "$base/blockchain/automation/$($job.id)/history?limit=100"
Invoke-RestMethod "$base/blockchain/indicators/2611101?week_start=$week"
Invoke-RestMethod "$base/blockchain/benefits/$($beneficiary.id)?week_start=$week"
# Repeat using the retained SQLite file and check that the job and history are identical.
Invoke-RestMethod -Method Post -Uri $endpoint -Headers $headers -ContentType 'application/json' -Body $body
& $python -m backend.app.worker --once --limit 1
Stop-Process -Id $backend.Id
```

## Verification

Run `python -m pytest -q -c backend/pyproject.toml backend/tests` from the repository root. Offline fixtures cover conflict detection, lease expiry, revision pinning, process interruption, ambiguous RPC responses and replay. The [progress log](progress.md) tracks acceptance.

## Confirmed Testnet run

On 7 December 2026, a separate SQLite database retained the original ERA5 evidence for Petrolina (IBGE `2611101`), 23–29 November 2026 UTC, with Unix-day bounds `[20780, 20787)`. All seven observations were present. The decision was `Eligible` and `Severe` under policy 1, with 0 centi-mm of rainfall, seven consecutive dry days and canonical SHA-256 `56382f3818edd4c33efef1d5bbfaade63b333be8a4e6cdbd3afc4ed63dec7a3a`.

The worker resolved contract `CA4ASAOXZGNNWLXZ2BKMBFT6JIJLZ5F74AJ3ZBKUB7BHJTZO4Q4UWWAA`, contract version 1 and protocol 30. The live WASM SHA-256 `cf89fc0b60d0e35fcc808100797ebadf2361fa154c2dd57fe3603e37219e00b1` matched Caatinga artifact revision `ed95798a97522322d8ecafe137e117c81d8d86de2b6858d1289e6d6fc9859550`. The two operator addresses matched the live roles. Both operator accounts received test XLM from Friendbot before execution.

| Contract call | Receipt | Ledger | Fee charged (stroops) | Public transaction |
| --- | --- | ---: | ---: | --- |
| `record_indicator` | `SUCCESS` | 6132882 | 94699 | [0c6c7d6b33e6520680667ed2c7900755f6dea067d5d1fd5ee6670a5049c4db73](https://horizon-testnet.stellar.org/transactions/0c6c7d6b33e6520680667ed2c7900755f6dea067d5d1fd5ee6670a5049c4db73) |
| `record_benefit` | `SUCCESS` | 6132885 | 81740 | [c7ae32225e3b09ac20ac2322f0675f7a5ba3e0c021aef101398bd6edd9624647](https://horizon-testnet.stellar.org/transactions/c7ae32225e3b09ac20ac2322f0675f7a5ba3e0c021aef101398bd6edd9624647) |

`get_indicator` returned the full expected record. `get_benefit` returned Petrolina, policy 1 and 200 fictional units. The worker had already reconciled the matching benefit when the RPC receipt became available. An independent RPC lookup then confirmed both hashes, source accounts, method names and success receipts. The linked Horizon records independently verified success, source account and ledger.

Repeating the same POST returned the same job. Running the worker again left the history at 13 events with one benefit submission hash. A fresh queue in a separate SQLite copy retained the same enrollment, decision and weather bytes. Both operations returned `Reconciled` through on-chain reads while preparation and submission were disabled in the verification harness.
