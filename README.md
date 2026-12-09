# Sertão Oracle AI

![Sertão Oracle AI banner. Climate Intelligence. Transparent Decisions. Auditable Automation. Mangue Bytes, LATAM Caatinga Bounties 2026.](docs/assets/readme/banner.svg)

[![Repository CI](https://github.com/allan141/sertao-oracle-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/allan141/sertao-oracle-ai/actions/workflows/ci.yml) [![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](backend/pyproject.toml) [![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)](docs/backend.md) [![Caatinga 3.14.1](https://img.shields.io/badge/Caatinga-3.14.1-25846b)](caatinga.config.ts) [![Stellar Testnet](https://img.shields.io/badge/Stellar-Testnet-26273e?logo=stellar&logoColor=white)](docs/evidence-index.md) [![MIT License](https://img.shields.io/badge/License-MIT-206b55)](LICENSE)

Seasonal rainfall shapes smallholders’ livelihoods in Brazil’s semi-arid Northeast. When drought strikes, a benefit decision is only as transparent as the weather evidence and rules behind it. Sertão Oracle AI turns historical rainfall and temperature into reproducible decisions, bilingual explanations, and verifiable Stellar Testnet receipts. The prototype records fictional accounting units for demonstration purposes.

**Mangue Bytes · LATAM Caatinga Bounties 2026 · Backend, Automation & Agents**

## Demo video

[![Watch the official 2:50 Sertão Oracle AI demo. Thumbnail shows the English Overview dashboard and a play button.](docs/assets/readme/demo-thumbnail.jpg)](https://drive.google.com/file/d/1HrWunVgrtA6wkH-XOf-iC0Lrp4zf8Mom/view?usp=sharing)

[Watch the official demo on Google Drive](https://drive.google.com/file/d/1HrWunVgrtA6wkH-XOf-iC0Lrp4zf8Mom/view?usp=sharing)

Follow a historical Petrolina assessment through deterministic eligibility, a saved AI Insights explanation, and confirmed Testnet receipts. The video shows the historical Caatinga upgrade, preserved state, and a live recovery from a deliberately stale artifact. English captions are part of the video image. [Narration](docs/demo-video-script.md) · [Captions](docs/demo-captions.en.srt)

## Project highlights

| Verified result | Evidence |
| --- | --- |
| **164 automated tests** | 141 Python, 6 JavaScript, and 17 Rust across the backend, dashboard, and Soroban jobs. [Passing run](https://github.com/allan141/sertao-oracle-ai/actions/runs/47980539585) |
| **Three municipalities** | Petrolina, Salgueiro, and Juazeiro assessed with historical Open-Meteo ERA5 data. [Weather policy](docs/backend.md) |
| **Caatinga v1 → v2 upgrade** | Same contract address, new WASM hash, original state and operators preserved. [Upgrade evidence](docs/evidence-index.md) |
| **Bilingual explanations** | Authenticated Gemini validation in Portuguese and English, with a deterministic fallback. [Agent validation](docs/ai-agent.md#authenticated-gemini-validation) |
| **Auditable Testnet automation** | A recorded indicator, one benefit of 200 fictional units, transaction reconciliation, and duplicate prevention. [Public receipts and replay evidence](docs/evidence-index.md) |

## Dashboard preview

![English Overview showing the three monitored municipalities, weather risk, eligibility, and verified Stellar Testnet status](docs/assets/dashboard/overview.jpg)

**Overview** groups the three municipalities, their latest assessments, and the verified Testnet deployment.

| AI Insights | Blockchain Operations | Contract Upgrade |
| --- | --- | --- |
| [![AI Insights with an English explanation labeled deterministic fallback](docs/assets/dashboard/ai-insights.jpg)](docs/assets/dashboard/ai-insights.jpg) | [![Blockchain Operations showing confirmed or reconciled transactions and the 200 fictional-unit benefit](docs/assets/dashboard/blockchain-operations.jpg)](docs/assets/dashboard/blockchain-operations.jpg) | [![Contract Upgrade showing the same instance, the v1 and v2 WASM hashes, and the historical timeline](docs/assets/dashboard/contract-upgrade.jpg)](docs/assets/dashboard/contract-upgrade.jpg) |
| The saved explanation shows policy and weather evidence. | The original indicator, benefit, and receipts remain visible. | The historical upgrade shows both hashes and retained state. |

<details>
<summary>More dashboard screens</summary>

| View | What it shows |
| --- | --- |
| [Climate Monitoring](docs/assets/dashboard/climate-monitoring.jpg) | Rainfall, consecutive dry days, temperature, risk, eligibility, and policy version. |
| [Audit Trail](docs/assets/dashboard/audit-trail.jpg) | Timeline linking climate evidence, policy, explanation attempts, and public receipts. |
| [System Status](docs/assets/dashboard/system-status.jpg) | Weather source, active policy, local runtime configuration, and Testnet verification. |
| [Mobile Dashboard](docs/assets/dashboard/mobile.jpg) | A responsive Overview at a narrow viewport. |

</details>

## How it works

The prototype gives climate program designers and technical reviewers a way to inspect how an eligibility decision was reached. Each UTC week is anchored to its historical evidence and a versioned rule. That chain of evidence could support future protection programs that need explainability and duplicate prevention.

```mermaid
flowchart TD
    W[Open-Meteo ERA5] --> A[FastAPI weather validation]
    A --> P[Versioned drought policy]
    P --> D[(SQLite evidence and decisions)]
    D --> G[Validated Gemini presentation plan]
    D --> F[Deterministic fallback]
    G --> B[Dashboard and audit trail]
    F --> B
    D --> B
    D --> Q[Authorized Stellar worker]
    C[Caatinga deployment and in-place upgrade] --> V[Versioned deployment artifacts]
    C --> S[Soroban on Stellar Testnet]
    V --> L[Live contract and artifact verification]
    L --> Q
    S --> L
    Q --> R[Durable intent and reconciliation]
    R --> S
    R --> B
```

FastAPI verifies and normalizes the provider response. SQLite preserves the original response, canonical and raw hashes, and the decision. The AI branch explains that decision. The signing branch independently verifies authorization, evidence, and live contract state. [Architecture](docs/architecture.md) · [Backend and climate evidence](docs/backend.md)

### AI integration

Gemini proposes a structured presentation plan that the backend validates against stored facts and renders in Portuguese or English. The agent uses a deterministic fallback when the provider or plan is unavailable. The video and gallery accurately label the saved fallback. Eligibility, benefit amounts, and transaction authorization follow deterministic rules and operator permissions. [Authenticated Gemini validation](docs/ai-agent.md#authenticated-gemini-validation)

### Caatinga and Stellar

**Contract v1 → Caatinga in-place upgrade → Contract v2**

Caatinga deployed the original Soroban contract and upgraded the same instance to v2. The upgrade changed the WASM hash while preserving the contract address, administrator and operator roles, and the original Petrolina indicator and benefit.

| Public identifier | Verified value |
| --- | --- |
| Stellar Testnet contract | `CA4ASAOXZGNNWLXZ2BKMBFT6JIJLZ5F74AJ3ZBKUB7BHJTZO4Q4UWWAA` |
| WASM v1 SHA-256 | `cf89fc0b60d0e35fcc808100797ebadf2361fa154c2dd57fe3603e37219e00b1` |
| WASM v2 SHA-256 | `ee74c2803a55b9840b7db865a84d15e983cff7ca6ce294c67707997e6c9fb2b0` |

[Caatinga configuration](caatinga.config.ts) · [Generated registry](caatinga.artifacts.json) · [Deployment v1](deployments/testnet-climate-v1.json) · [Upgrade v2 and preserved records](deployments/testnet-climate-v2.json) · [Upgrade receipt](https://horizon-testnet.stellar.org/transactions/1ca22ca82ad7dc467202281f2c6d3ee00053b3e9beaf4ca048b25af131b5d814) · [Upgrade guide](docs/contract-upgrade.md) · [Caatinga friction log](docs/caatinga-friction-log.md)

### Automation and recovery

The authorized worker records durable transaction intent and reconciles an uncertain result by hash and on-chain state. Bounded retries, separate signing roles, and the contract’s beneficiary-period key protect the original operation from duplicate submission. During `artifact_stale`, local climate evidence remained available while chain-dependent work paused. Restoring the current artifact recovered the same backend process. [Automation runbook](docs/blockchain-automation.md) · [Observed recovery](docs/contract-upgrade.md) · [Security controls](docs/security.md)

## Technology stack

| Layer | Tools |
| --- | --- |
| Backend and data | Python 3.14, FastAPI 0.165.2, SQLite, Open-Meteo ERA5 |
| Dashboard and AI | Native JavaScript, HTML and CSS, Google Gen AI SDK 3.7.0, validated Gemini plans |
| Blockchain and deployment | Stellar Testnet, Soroban SDK 26.1.0, Rust 1.100.1 in CI, Caatinga CLI 3.14.1 |
| Verification | Pytest, Ruff, mypy, Node.js tests, Rustfmt, Clippy, WASM build and compatibility tests, GitHub Actions |

## Quick start

Run in PowerShell with Git and Python 3.14.

```powershell
git clone https://github.com/allan141/sertao-oracle-ai.git
Set-Location sertao-oracle-ai
py -3.14 -m venv .venv
./.venv/Scripts/python.exe -m pip install --only-binary=:all: -r backend/requirements.lock
./.venv/Scripts/python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/dashboard`. You can browse the dashboard and read Stellar Testnet without credentials. A local token enables importing a historical week and requesting a fallback explanation. Gemini requires an optional key. Signed automation uses separate Testnet operator identities and a separate worker. [Quick Start and commands](docs/quick-start.md) · [Automation setup](docs/blockchain-automation.md)

## Testing and security

CI builds both locked WASMs, checks upgrade compatibility, and runs the backend and dashboard suites without provider credentials. Local validation also covers Chromium, SQLite WAL restoration, dependency advisories, and recognized credential patterns. The security review records the remaining advisory scope and trust boundaries. [Current workflow](.github/workflows/ci.yml) · [Current main runs](https://github.com/allan141/sertao-oracle-ai/actions/workflows/ci.yml?query=branch%3Amain) · [Verified run](https://github.com/allan141/sertao-oracle-ai/actions/runs/47980539585) · [Security validation](docs/security-validation.md) · [Evidence index](docs/evidence-index.md)

## Documentation and limitations

[Submission package](docs/submission-package.md) · [Readiness checklist](docs/submission.md) · [Dashboard guide](docs/dashboard.md) · [Roadmap](docs/roadmap.md) · [Progress](docs/progress.md)

This is a local demonstration prototype. Testnet receipts identify fictional accounting records. The project offers no monetary payout or insurance coverage. Regional ERA5 grids can miss farm-level conditions, and AI explanations are informational. [Scope and limitations](docs/security.md)

## Team and license

Built by **Mangue Bytes** for **LATAM Caatinga Bounties 2026**, Backend, Automation & Agents. [MIT License](LICENSE)
