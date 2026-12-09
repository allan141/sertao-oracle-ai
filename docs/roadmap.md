# Roadmap

| Phase | Objective | Deliverables | Acceptance criteria | Dependencies |
| --- | --- | --- | --- | --- |
| 00 · Foundation | Establish the project scope and public repository | MIT license, English README and technical docs, environment inventory, configuration template | Public `main` contains reviewed incremental commits and the documentation. The environment report and Caatinga research identify prerequisites and open risks. | Windows workspace, Git and authenticated GitHub CLI |
| 01 · Smart contracts | Define and test the on-chain behavior | [Climate contract v1](climate-contract.md), immutable region-period indicators, accounting benefit records with a beneficiary-period key, and local SDK tests | Authorized writes record indicators and simulated benefits. Unauthorized writes and duplicate benefits are rejected. WASM builds locally and the SDK tests cover the admin-gated upgrade path and preserved state. | Phase 00, Rust toolchain, WASM target, Soroban SDK and Stellar CLI |
| 02 · Caatinga integration | Produce a reproducible Testnet deployment | [Climate v1 Testnet deployment](caatinga-deployment.md), pinned Caatinga configuration, generated public artifact, smoke checks, confirmed transaction evidence and friction log | Caatinga deploys at least one Soroban contract to Testnet. Git tracks the safe configuration and generated artifact. Verify the creation transaction, version, roles and fetched WASM hash. | Phase 01, Node.js, Caatinga CLI, Stellar CLI and funded Testnet deployer |
| 03 · Backend and weather data | Fetch and evaluate regional weather | [Local FastAPI backend](backend.md), ERA5 data, SQLite audit storage, canonical UTC weeks, policy 1 and read-only Testnet queries | Start the backend with the documented command, process real ERA5 data, handle incomplete inputs, reproduce and persist decisions, and verify the live contract resolved from the Caatinga artifact. | Phase 02 artifact, Python 3.14, Open-Meteo and Stellar Testnet RPC |
| 04 · AI agent | Explain risks and decisions from validated data | [Bilingual explanation agent](ai-agent.md), constrained Gemini plan, deterministic fallback, explanation history and tests | Validate a live Gemini request with a project credential, verify bilingual outputs, and prove that failures fall back while the stored eligibility and evidence stay intact. | Phase 03, Gemini API credentials and permitted quota for live validation |
| 05 · Blockchain automation | Connect rule outcomes to Testnet operations | [Authorized worker, transaction reconciliation, retries, idempotency and audit evidence](blockchain-automation.md) | A valid trigger records an indicator and issues one simulated benefit. Retry or restart following an ambiguous response produces no duplicate benefit. | Phases 01–03, Testnet operators and RPC |
| 06 · Resilience and upgrade | Demonstrate operation through a real contract update | [Compatible v2 WASM, in-place Caatinga upgrade and before/during/after evidence](contract-upgrade.md) | A confirmed Testnet transaction updates WASM on the same contract ID. Evidence includes both WASM hashes, preserved state, versioned artifact history and backend requests during and after the upgrade. | Phases 02, 03 and 05, Testnet upgrade admin |
| 07 · Dashboard | Present climate and operation status | [Bilingual FastAPI dashboard for climate, explanations, transactions and audit](dashboard.md) | The dashboard reads the executable backend and renders loading, empty, stale and error states. Testnet simulation is visible throughout the demo. | Phases 03–06 API and status data |
| 08 · Security and validation | Exercise the main failure and abuse cases | [Risk matrix, admission controls, dependency review, recovery evidence and CI](security-validation.md) | Evidence covers invalid input, unavailable providers, bad artifacts, RPC failure, duplicate submissions, restart, and network and signer protections. Verify the published CI run and review public files for secrets. | Phases 01–07 |
| 09 · Documentation and delivery | Make the submission reproducible and reviewable | Evaluator README and gallery, setup guide, evidence index, friction log, official v2 video, and [submission package](submission-package.md) | The evaluated flow is reproducible from a fresh clone. The official form, accepted video host and platform receipt are confirmed before closure. | Phases 00–08 and authorized GrantFox review |

## Hackathon submission checklist

- [x] Deploy at least one Soroban contract using Caatinga. See [confirmed deployment](caatinga-deployment.md#confirmed-deployment-and-fees).
- [x] Resolve contract IDs at runtime from versioned deployment artifacts. The worker checks the original program ID against the published v1 record.
- [x] Demonstrate the backend during and after a real Testnet upgrade. [Confirmed upgrade](../deployments/testnet-climate-v2.json)
- [x] Implement error handling, bounded retries and idempotency. [Recovery evidence](evidence-index.md)
- [x] Document safe Stellar key management and Testnet isolation. See [security](security.md).
- [x] Provide an executable backend with reproducible setup, run and demo instructions. [Quick start](quick-start.md)
- [x] Publish the complete prototype code in the public GitHub repository.
- [x] Version permitted Caatinga configuration and generated deployment artifacts. See [configuration](../caatinga.config.ts) and [artifact](../caatinga.artifacts.json).
- [x] Produce and share the 2:50 v2 demonstration video. [Official video](https://drive.google.com/file/d/1HrWunVgrtA6wkH-XOf-iC0Lrp4zf8Mom/view?usp=sharing) · [Demo materials](demo-shot-list.md)
- [x] Maintain the Caatinga friction log with observed outcomes. [Friction log](caatinga-friction-log.md)
- [ ] Verify the official form and its rules, including accepted video hosts, and record the submission confirmation. [Submission checklist](submission.md)

Review this checklist against the final submission artifacts in Phase 09.
