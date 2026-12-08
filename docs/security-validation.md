# Phase 08 security validation

The review covers the FastAPI API, Open-Meteo normalization, Gemini grounding and fallback, SQLite migrations and queues, the Stellar worker, the Soroban v2 guest, Caatinga deployment metadata, and the bilingual dashboard. The implementation preserves the published contract ID, historical receipts, and existing SQLite schema.

The evidence combines code inspection, defensive validation tests, dependency advisories, and a local browser run. Fault tests use mocks or disposable database copies. The published Testnet deployment is unchanged.

## Risk matrix

| Severity | Finding | Likelihood in the supported setup | Impact | Evidence and treatment |
| --- | --- | --- | --- | --- |
| High, upstream | Caatinga CLI resolved an affected archive library. | Conditional on extracting an untrusted archive through the CLI. | Archive handling in developer tooling falls within the advisory's affected range. | The npm scan flagged `tar` and its parent `@caatinga/cli`. A scoped override pins `tar` to 8.0.2. The CLI version stays at 3.14.1. A clean install, dashboard tests, CLI help and a fresh npm audit passed. [Advisory](https://github.com/advisories/GHSA-7c32-79xj-j3jp) |
| Medium | Analysis and explanation previously let FastAPI buffer their complete JSON before local token validation. | Low on the documented loopback bind, which still accepts local clients. | Dashboard reads can become unavailable under excessive requests. | Authentication now precedes body parsing. JSON is capped at 512 bytes with a five-second read deadline. POSTs and RPC reads have separate four-slot, process-local limits. Saturation returns 429 with `Retry-After`. |
| Medium | A new job previously acquired its program ID from the current Caatinga file. | Low. It requires write access to the local artifact boundary. | The writer could validate a newly queued job against a different program if that deployment also matched the selected signer configuration. | The CLI worker anchors its program ID to the published v1 deployment record before network validation or signing. A candidate v2 must preserve the same ID and pass the existing checks for live WASM, roles and in-place history. |
| Medium | Temporary failure to read or parse the artifact could leave a job permanently blocked. | Possible during updates or temporary filesystem faults. | A valid queue can stop even after the correct file returns. | Missing, unreadable, and syntactically invalid revisions now pause work. Restoring the valid revision lets the original job resume. Permanent identity, role, or contract mismatches block sending. |
| Medium | Invalid persisted decision data can fail while decoding a database row. | Low. It requires corruption or out-of-band database changes. | The affected read or explanation loses its source data. | The API returns 503 `stored_data_invalid` while unrelated reads stay available. A temporary database test verifies the fault. Recovery uses a consistent SQLite backup. |
| Medium | A timeout or crash leaves a transaction hash with an uncertain result. | Expected occasionally around network failure or restart. | Resubmitting without proof could duplicate an operation. | Durable intent, exclusive leases, receipt checks and on-chain reconciliation protect the original idempotency key. Tests cover interrupted sends, unavailable receipts and recovery across a verified upgrade. |
| Context-dependent | OSV reports advisories in five Cargo lockfile packages. | Depends on the build target and reachable APIs. | Maintenance exposure in the SDK dependency graph. | The target-specific review below identifies the guest dependency and the APIs reached in the reviewed version. |

These findings assume the documented loopback deployment. The repository and the Windows user account remain trusted inputs. A host or checkout compromise is outside the protection of the application limits and the deployment trust anchor.

## Credentials and dashboard

- Repository verification checks tracked paths and reachable Git file content for provider key, GitHub token, Stellar seed and private-key patterns. The local run also checked commit messages and compared configured credential values without printing them. The audit reported no matches. The database, `.env`, private logs and temporary browser assets stay ignored. Binary screenshots are covered by visual review and exact-value comparison, with the limits of those methods.
- The administrator, climate operator and benefits operator had secure-store references, and their public addresses matched Caatinga. The Python worker uses a narrow child environment and the Stellar aliases. It passes the unsigned envelope on stdin and verifies the returned signature and envelope. The audit performed no signing on Testnet.
- The GitHub CLI session was checked without displaying its token. The workflow uses read-only repository permissions, pins official actions to commit SHAs, and disables persisted checkout credentials. It triggers on pushes and pull requests. [GitHub Actions controls](https://docs.github.com/en/actions/how-tos/administer/control-workflow-execution)
- The dashboard serves local assets under a same-origin CSP and renders external values as text. It builds Testnet receipt and explorer links from validated hashes and fixed HTTPS hosts. The explanation action uses header authentication, holds the token for the request and coalesces repeated submissions. The API does not grant cross-origin access or use browser cookies for authorization.
- SQLite statements bind request values as parameters. The database path comes from process configuration, and the dashboard serves assets from a fixed directory and upgrade evidence from a fixed file. Code inspection and route tests cover those boundaries. The agent stores explanations separately from decisions and has no signer or transaction client.

## Dependencies

OSV-Scanner 2.7.1 extracted 45 Python packages and 208 Cargo packages. It returned no findings for the Python lockfile. The npm audit returned zero findings after the `tar` override. No Python or Rust application dependency was upgraded.

| Cargo package | Advisory classification and scope |
| --- | --- |
| `chrono 0.4.45` | `RUSTSEC-2026-0543` is a maintenance notice. This version was absent from the inspected guest and Windows build graphs. |
| `paste 1.0.15` | `RUSTSEC-2024-0436` is a maintenance notice affecting a native procedural macro. It is absent from the guest graph. |
| `crypto-bigint 0.5.5` | `RUSTSEC-2026-0387` is present through the Soroban host. It is absent from the WASM guest's normal dependencies. The test harness uses no production signer keys. |
| `curve25519-dalek 4.1.3` | `RUSTSEC-2026-0620` affects an AVX-512 backend. This dependency is native host-side and absent from the WASM guest. The separately installed Stellar CLI binary is outside the Cargo lockfile scan. |
| `heapless 0.8.0` | `RUSTSEC-2026-0574` through `RUSTSEC-2026-0582` match the guest lockfile through `stellar-strkey 0.0.16`. Its source uses `String` and `Vec`. The affected map, queue, deque, stack and linked-list APIs have no identified callers in that guest path. The upstream fix is a major-series change. |

Track the upstream Soroban SDK dependency updates before changing these pins. Validate future guest versions and their upgrade compatibility before proposing another deployment. [RustSec advisory database](https://rustsec.org/advisories/) · [OSV-Scanner lockfile support](https://google.github.io/osv-scanner/supported_languages_and_lockfiles/)

With OSV-Scanner 2.7.1 on `PATH`, copy the Python lockfile to a filename recognized by the scanner. The copy and reports belong under the ignored `target` directory.

```powershell
New-Item -ItemType Directory -Force target/phase08 | Out-Null
Copy-Item backend/requirements.lock target/phase08/requirements.txt
osv-scanner scan source -L target/phase08/requirements.txt -L contracts/Cargo.lock --format json --output-file target/phase08/osv.json
```

## Recovery and reproduction

Keep the original SQLite database intact. A consistent backup uses SQLite's backup API, which captures committed WAL changes. Restore to a separate path, check `PRAGMA integrity_check` and `PRAGMA foreign_key_check`, then confirm the original evidence, beneficiary, job and receipt history before restarting the worker. If an operation is `Unknown`, reconcile the original hash and on-chain record before scheduling further work. [Automation recovery](blockchain-automation.md)

```powershell
./.venv/Scripts/python.exe -m scripts.verify_repository --history --compare-local-environment
./.venv/Scripts/python.exe -m pytest -q -c backend/pyproject.toml backend/tests --basetemp target/phase08/pytest-check
ruff check --config backend/pyproject.toml backend/app backend/tests scripts/verify_repository.py
mypy --follow-imports=silent backend/app
./.venv/Scripts/python.exe -m pip check
npm.cmd ci --ignore-scripts --no-audit --no-fund
npm.cmd run test:dashboard
npm.cmd audit --ignore-scripts
```

The Rust job builds v1 and v2 from their locked source trees and runs the compatibility test with both locally built WASMs. The Phase 06 evidence records the actual Testnet bytecode. [Upgrade evidence](../deployments/testnet-climate-v2.json)

## Verification record

| Check | Result |
| --- | --- |
| Python | 141 offline cases passed, including 17 new cases. Coverage.py 7.18.0 measured 86% statement coverage for `backend/app`. Ruff passed across app, tests and the repository checker. mypy passed for 18 modules with Linux and Windows targets. `pip check` passed. |
| JavaScript | Six dashboard tests passed after a clean lockfile install. The hosted job also checked syntax for the dashboard modules and tests. |
| Soroban | 17 tests passed, including v1 to v2 state preservation with both compiled WASMs. Rustfmt, Clippy with warnings denied, and the WASM build passed. |
| Browser | Chromium rendered desktop, tablet and mobile views. Live Testnet reads, token rejection, bilingual deterministic fallback, stale and invalid artifact handling, and RPC recovery passed. The disposable database retained the demonstration job and its 13 audit events. Opening and refreshing the dashboard triggered zero blockchain submissions. [Browser validation guide](dashboard.md) |
| Weather and Gemini | Offline cases covered missing or contradictory data, malformed provider responses, timeouts and duplicate explanations. Invalid weather remained blocked. The agent kept the original eligibility, risk and evidence intact. The browser smoke used the bilingual fallback. |
| SQLite and worker | The WAL backup restored the decision, raw weather bytes, synthetic beneficiary, job, receipts and audit history. Tests preserved the idempotency key across policy, evidence and version changes. An uncertain hash survived restart and RPC failure. Recovery reconciled against the original hash before any new submission. |

The repository workflow has separate backend, dashboard and Soroban jobs. It verifies dependency installation, versioned Caatinga metadata and the reachable repository history. Test dependencies are installed before the offline checks. Testnet deployment, signing, Gemini and Open-Meteo are outside those checks. [Workflow](../.github/workflows/ci.yml)

The first hosted run passed dashboard and Soroban. The backend failed because mypy's Linux platform stubs exclude a Windows-only process flag. Commit `b357377` preserves the flag on Windows and supplies zero when it is unavailable. [First hosted run](https://github.com/allan141/sertao-oracle-ai/actions/runs/47974648679)

All three jobs passed on `main` on 2026-12-08 for commit `b35737784896fcc79d9fa25518dabce44675e1a8`. The backend completed in 42 seconds, the dashboard in 16 seconds, and Soroban in 3 minutes and 46 seconds. The Phase 08 changes are published as `e6931bf` for API and worker hardening, `66d18d1` for the Caatinga CLI dependency, `641ee9e` for CI and repository checks, and `b357377` for the platform fix. [Passing hosted run](https://github.com/allan141/sertao-oracle-ai/actions/runs/47975469433)

## Limitations

The four-slot limits apply per server process on loopback. Hosting the API remotely requires a separate review of transport security, authentication and admission. Dependency advisory findings apply to the scanned lockfiles and evaluated call paths. The scan cannot establish the security of the separately distributed Stellar CLI or the entire SDK. The credential scan covers recognized formats and locally available values. The offline tests and read-only browser verification do not exercise a new Testnet mutation, an actual Testnet reset or a fresh Gemini generation.
