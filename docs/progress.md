# Project progress

| Phase | Status | Date | Deliverables | Tests performed | Related commits | Blockers | Next steps |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 00 · Foundation | Completed | 2026-12-07 | Public MIT repository, English documentation, environment template and Caatinga friction log | Verified tooling, local links, phase tables, ignore rules and staged diffs. Confirmed anonymous public access and matching file hashes on `main`. | `5e29640`, `1544f17`, `c6c8ae6`, `4dfcb8f` and the completion record in Git history. | None for Phase 00. | Set up the Rust and Stellar toolchain in Phase 01. |
| 01 · Smart contracts | Completed | 2026-12-07 | Climate contract v1, locked Rust workspace, Soroban SDK test suite and contract reference. | Rustfmt, Clippy with warnings denied, WASM build and Stellar CLI ABI inspection passed. 16 default tests and one local executable replacement test passed. | `cb16a02`, `bc5193b` and this validation record in Git history. | None for Phase 01. | Validate Caatinga setup and constructor authorization for the first Testnet deployment in Phase 02. |
| 02 · Caatinga integration | Completed | 2026-12-07 | Pinned Caatinga setup, confirmed `climate` deployment, generated artifact, verification script, evidence and deployment guide. | 17 Rust tests passed. Workspace WASM built. RPC simulation verified constructor authorization. Doctor returned `ready`, three Caatinga smoke reads passed, and independent checks matched the chain, roles and WASM. | `7ac65c2`, `54ad187`, `43a5f84` and this completion record. | None for Phase 02. | In Phase 03, consume the versioned Testnet artifact in the backend and handle stale or unavailable deployment state. |
| 03 · Backend and weather data | Completed | 2026-12-07 | FastAPI, Open-Meteo ERA5, canonical UTC weeks, policy 1, SQLite and a read-only Stellar adapter driven by Caatinga artifacts. | 49 offline tests passed. Live Uvicorn verification collected three complete municipality snapshots, checked SQLite deduplication and confirmed Testnet contract version, roles and an absent indicator. | `a877203`, `fe799a4`, `84edce5` and this completion record. | None for Phase 03. | In Phase 04, explain the stored metrics and reason codes while preserving the deterministic decision. |
| 04 · AI agent | Completed | 2026-12-07 | Bilingual explanation agent, pinned Gemini adapter, deterministic fallback and SQLite audit records. | 81 offline tests passed. Ruff and mypy passed on the Phase 04 files. The local API returned two new validated Gemini explanations and preserved the weather evidence and decision rows. | `543157d`, `03f2bab`, `3f37184`, `338f5f7` and the live validation commit. | None for Phase 04. | Phase 05 remains pending. |
| 05 · Blockchain automation | Completed | 2026-12-07 | SQLite schema 3, synthetic enrollment, authenticated job creation, scoped Stellar signers, durable transaction reconciliation and [public Testnet evidence](blockchain-automation.md#confirmed-testnet-run). | 110 Python tests, 17 Rust tests, Ruff on changed files and baseline correctness checks across the backend, mypy across all 17 app modules, and pip check. The live job confirmed one indicator and one fictional benefit. Replay kept one benefit transaction hash, and an independent empty queue reconciled both records by reading Testnet. | `77bb61b`, `0416814`, `59accf1`, `f0a2561` and this completion record. | No Testnet or test blockers. The broad Ruff profile still reports ten existing findings in unchanged Phase 03 files. | Review the documented receipts and replay before scheduling upgrade validation. |
| 06 · Resilience and upgrade | Completed | 2026-12-07 | In-place v1 to v2 Caatinga upgrade, unchanged contract ID and roles, aggregate contract read, same-process artifact reload and [public Testnet evidence](../deployments/testnet-climate-v2.json). | 122 Python and 17 Rust tests passed, including both compiled WASMs. Rustfmt, Clippy, Ruff on changed files, mypy and pip check passed. Four Caatinga smoke reads passed. The same API preserved the 200-unit benefit and 13 history events, and the worker reconciled both records with zero submissions. | `1ab73c9`, `21791d0`, `12eb544`, `1018370`, `8b115d2` and this evidence commit. | No Phase 06 blockers. The broad Ruff profile retains the Phase 05 legacy findings. | Use the recorded API states and public receipts to design the Phase 07 dashboard. |
| 07 · Dashboard | Completed | 2026-12-07 | Seven bilingual screens, local static frontend, read APIs, authenticated explanations, charts and public v1 to v2 evidence. [Dashboard guide and screenshots](dashboard.md) | 124 Python tests and 6 JavaScript tests passed. Ruff on changed files, mypy and pip check passed. Real Chrome verified desktop, tablet and mobile, live Testnet reads, stale recovery, token rejection and bilingual fallback. The original demonstration benefit and 13 events were preserved. | `2c84d25`, `fae7a15`, `f588541` and this completion record. | No Phase 07 blockers. The demo used the deterministic fallback with Gemini unconfigured. Full-profile Ruff retains ten existing findings in untouched files. | Exercise the documented authorization and failure paths during the separate Phase 08 validation. |
| 08 · Security and validation | Completed | 2026-12-08 | Bounded API admission, artifact recovery and program anchoring, dependency and credential review, and repository CI. [Security validation evidence](security-validation.md) | 141 Python cases with 86% backend statement coverage, six JavaScript tests, 17 Rust tests, Chrome smoke, WAL restore, Ruff, mypy, `pip check`, Rustfmt and Clippy. All three hosted jobs passed. [Verified CI run](https://github.com/allan141/sertao-oracle-ai/actions/runs/47975469433) | `e6931bf`, `66d18d1`, `641ee9e`, `b357377` and this completion record. | No blocking findings in the reviewed scope. The audit records the remaining Soroban SDK dependency advisories. | Reproduce the read-only demo from a fresh clone when Phase 09 begins. |
| 09 · Documentation and delivery | In Progress | 2026-12-09 | Evaluator README and gallery, tested Quick Start, evidence index, official v2 video, captions, and ready-to-copy submission package. [Submission status](submission.md) | Clean clone, 141 Python, six JavaScript, 17 Rust, Chromium with an unchanged source database, historical ERA5 and read-only Testnet verification. The anonymous Drive download matches the local master. | `403222f` and the Phase 09 documentation updates in `main`. | Official track rules, acceptance of the video host, authorization and platform confirmation are pending. | Review the lane in GrantFox, submit after approval and retain the confirmation. |

Overall progress is **93%**, measured as 13 of 14 equally weighted delivery milestones. Nine implementation phases are complete. Phase 09 has four completed milestones for clean-clone reproduction, video production and hosting, the README and gallery, and the evidence and submission package. The final milestone is confirmed GrantFox submission under the verified lane rules.

## Phase 00 environment inventory

Measured on Windows in PowerShell on 2026-12-07. The C: drive had approximately 25.49 GB free (23.74 GiB). Total physical memory reported was 7.71 GiB, with about 0.83 GiB available at the time of the reading.

| Tool | Observed version or availability |
| --- | --- |
| PowerShell | 7.6.10 |
| Git | 2.51.0.windows.2 |
| GitHub CLI | 2.106.0. `gh api user` verified `allan141` with network access. |
| Python | 3.14.0 |
| pip | 25.2 for Python 3.14 |
| Node.js | 24.11.1 |
| npm | 11.6.2 via `npm.cmd` |
| Rust, Cargo and rustup | Unavailable on `PATH` and no binaries found in the default Cargo bin directory. |
| Stellar CLI | Unavailable on `PATH`. |
| Caatinga CLI | Neither `ctg` nor `caatinga` available on `PATH`. npm reports `@caatinga/cli` 3.14.1 with Node.js ≥22. |
| WinGet and MSVC compiler (`cl`) | Unavailable on the checked `PATH`. Verify MSVC Build Tools before compiling and install if needed. |

GitHub connectivity was blocked in the restricted shell. The same CLI worked with network access. The [public repository](https://github.com/allan141/sertao-oracle-ai) uses `main` and GitHub recognizes the MIT license. Nine ignored path cases and six trackable path cases passed, including `.env.example` and public Caatinga artifacts. Each staged diff passed Git's whitespace checks and a scan for common Stellar, Google and GitHub credential formats and private key markers. Phase 00 was limited to repository and documentation checks.

## Toolchain for later phases

- Install Rust from the official Windows Rustup installer. Verify the MSVC prerequisites, then add the Soroban target with `rustup target add wasm32v1-none`. [Rust installation](https://rust-lang.org/tools/install/) · [Stellar contract setup](https://developers.stellar.org/docs/build/smart-contracts/getting-started/setup)
- Prefer the official Stellar CLI prebuilt Windows installer to avoid compiling the CLI on this machine. Caatinga 3.14.1 documents Stellar CLI 23.0.0 as the minimum and 28.0.0 as the last tested version. The 28.0.0 release provides an x86-64 Windows MSVC installer. [Stellar 28.0.0 release](https://github.com/stellar/stellar-cli/releases/tag/v28.0.0) · [Caatinga Stellar CLI compatibility](https://github.com/Dione-b/caatinga/blob/74b257840e065a4f51f5278fa395c119cc670e41/docs/stellar-cli-version-contract.md)
- For Phase 02, the documented npm installation supports `npm.cmd install -g @caatinga/cli@3.14.1` on PowerShell. Verify `ctg --help` and run `ctg doctor --network testnet --source <local-testnet-alias>` with an actual Testnet identity after installation. The installed Node.js meets the package engine floor. Full Windows workflow compatibility awaits runtime verification. [Caatinga setup](https://github.com/Dione-b/caatinga/blob/74b257840e065a4f51f5278fa395c119cc670e41/docs/getting-started.md) · [npm package](https://www.npmjs.com/package/@caatinga/cli/v/3.14.1)
- Check Python 3.14 support and available Windows wheels when choosing backend dependencies. Keep builds serial if available memory is low, and recheck disk space before adding native build tools.

## Phase 01 Windows toolchain

The host reported about 25.53 GB of free disk space and 0.69 GiB of available RAM before toolchain setup. The MSVC compiler, `vswhere` and the standard Visual Studio and Windows SDK directories were unavailable in the checks. A native MSVC setup would require the x64/x86 compiler and linker plus a Windows SDK. Microsoft reports 2.3–60 GB for Visual Studio Build Tools 2022 depending on the component selection. The official Rust GNU Windows toolchain provided an alternative without adding that workload. [Rust Windows GNU platform](https://doc.rust-lang.org/rustc/platform-support/windows-gnu.html) · [Microsoft component list](https://learn.microsoft.com/en-us/visualstudio/install/workload-component-id-vs-build-tools?view=vs-2022) · [Microsoft disk requirements](https://learn.microsoft.com/en-us/visualstudio/releases/2022/system-requirements#microsoft-visual-studio-build-tools-2022-system-requirements)

| Tool | Version used |
| --- | --- |
| Rustup | 1.29.3 |
| Rust and Cargo | 1.100.1, host `x86_64-pc-windows-gnu` |
| Rustfmt and Clippy | 1.11.0-stable and 0.1.100 |
| Rust contract target | `wasm32v1-none` |
| Soroban SDK | 26.1.0 with a committed Cargo lockfile |
| Stellar CLI | 28.0.0, official prebuilt Windows archive |

Rustup and Cargo data and the extracted Stellar CLI are in the Git-ignored `target/phase01-toolchain` directory. Activation is scoped to the session. The archive allows the CLI to run from the repository without a Windows installer or Cargo compilation. Both downloads were verified against published SHA-256 digests. [Stellar CLI release](https://github.com/stellar/stellar-cli/releases/tag/v28.0.0)

The first native test build selected `ed25519-dalek` 3.0.0 through the host's broad dependency range. Soroban host 26.1.3 test utilities use the `rand_core` API from the 2.x Ed25519 series, and the build failed with `E0277` for `ChaCha20Rng`. The workspace lockfile now resolves Ed25519 to 2.2.0. Use `--locked` for reproduction. The GNU linker also exceeded the Windows DLL export limit while Cargo was preparing Rustdoc tests. The contract contains no doctests, so the library disables that step and uses the SDK unit-test executable.

To reuse this local installation from the repository root in PowerShell, set the session paths before following the [contract build and test instructions](climate-contract.md).

```powershell
$phase01Tools = (Resolve-Path target/phase01-toolchain).Path
$env:RUSTUP_HOME = Join-Path $phase01Tools 'rustup'
$env:CARGO_HOME = Join-Path $phase01Tools 'cargo'
$stellarCli = Get-ChildItem (Join-Path $phase01Tools 'stellar') -Recurse -File -Filter stellar.exe | Select-Object -First 1
$env:Path = "$(Join-Path $env:CARGO_HOME 'bin');$($stellarCli.DirectoryName);$env:Path"
```

### Local contract evidence

The default suite passed 16 tests. The separate compiled-WASM test passed with two optimization variants of v1 and verified that the executable hash changed at the same contract address. The contract preserved its roles, indicator, simulated benefit and duplicate guard. The Stellar CLI decoded the ABI and reported protocol v26.

| WASM | Bytes | SHA-256 |
| --- | ---: | --- |
| v1 release | 23,735 | `f3c449e6b66c15ddd52f6d24fb230d728ab38caa807900486efb8456bf202bdb` |
| Local replacement build | 22,658 | `9e901fe3272e47ea01255bcaa245705cd67d1a7a0113b118cfc658327d236755` |

These local builds reside under ignored `target` directories. Phase 02 owns the first Caatinga Testnet deployment and Phase 06 owns the live Testnet upgrade evidence.

## Phase 02 deployment evidence

Caatinga CLI and core 3.14.1 were installed locally with the npm lockfile on Node.js 24.11.1 and npm 11.6.2. The deployment reused Stellar CLI 28.0.0 and Rust and Cargo 1.100.1. Caatinga built the workspace's Soroban SDK 26.1.0 contract for `wasm32v1-none`. The 9,785-byte WASM declares protocol v26 and passed simulation, upload and creation on Testnet protocol v30.

The administrator's signed creation confirmed in ledger `6130678` on 2026-12-07 at 20:57:19 UTC. The Caatinga artifact matches the RPC creation result, the fetched WASM hash and the three public role addresses. See [the deployment guide](caatinga-deployment.md), [the evidence snapshot](../deployments/testnet-climate-v1.json) and [the friction log](caatinga-friction-log.md). The installation and runs were scoped to the climate v1 deployment and read-only verification. The live upgrade remains part of Phase 06.

## Phase 03 backend evidence

Windows reported only Python 3.14.0. A dedicated `.venv` installed pinned wheels for FastAPI 0.165.2, Pydantic 2.14.4, HTTPX 0.29.0, Uvicorn 0.56.0, Stellar SDK 17.0.1 and Pytest 9.2.0 with their locked dependencies. The package consistency check passed. The 49 offline tests ran separately from the live provider and RPC checks.

A loopback Uvicorn process collected Open-Meteo ERA5 for 23–29 November 2026 UTC. Petrolina, Salgueiro and Juazeiro each had 7 daily records and 0 mm accumulated rainfall. The temporary SQLite database stored 3 snapshots, 21 observations, 3 decisions and 6 audit events, including a reprocessing attempt that returned the original decision. At Testnet ledger `6131093`, the service resolved the official Caatinga artifact, verified the executable and read version `1` and the expected roles. The optional Petrolina indicator read returned explicit `absent`. See [configuration, policy and live verification](backend.md).

## Phase 04 agent evidence

Google GenAI SDK 3.7.0 installed with the previously pinned Python 3.14 dependencies. Tests exercised the official SDK against a mocked HTTP transport and covered schema validation, grounded field checks, auth, quota, timeouts and response limits. Phase 04.1 confirmed project access to `gemini-3.5-flash-lite` and obtained two fresh structured Gemini responses. The provider required a deadline of at least ten seconds, so the adapter now uses 12 seconds. See the [authenticated validation results](ai-agent.md#authenticated-gemini-validation) for latencies, token counts and evidence preservation.

The local Uvicorn smoke test performed both Portuguese and English fallback requests on a saved Petrolina decision. The status stayed `Eligible`, the original snapshot bytes and decision row matched, and the English repeat returned the cached explanation. The round trips measured 22.71 ms and 22.49 ms. The migration preserved a seeded Phase 03 SQLite database in the automated suite. [Agent guide and verification](ai-agent.md)
