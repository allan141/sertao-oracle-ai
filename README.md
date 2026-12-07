# Sertão Oracle AI

AI-powered climate risk monitoring and automated drought protection prototype for smallholder farmers, built with Stellar, Soroban and Caatinga.

**Team:** Mangue Bytes

**Event:** LATAM Caatinga Bounties, Backend, Automation & Agents track

## Problem and proposed solution

Smallholder farmers in Brazil's semi-arid Northeast depend on seasonal rainfall. Dry spells and heat can disrupt planting and harvests, while scattered weather information makes it hard to understand when a drought trigger was reached or verify a benefit decision.

The prototype will fetch precipitation and temperature data from Open-Meteo, calculate drought indicators, and use versioned rules to decide eligibility for a simulated benefit. Google Gemini will explain the indicators and the decision. An authorized backend worker will record indicators and automate simulated benefits on Stellar Testnet through Soroban contracts. A dashboard will show indicator freshness, decisions and transaction status.

## Planned architecture

| Layer | Technology and responsibility |
| --- | --- |
| Weather ingestion | Open-Meteo Historical Weather API and FastAPI for validation, normalization and aggregation |
| Decision and audit | Deterministic weekly rules and SQLite for evidence and decision records. Transaction jobs are planned. |
| Explanations | Bilingual grounded explanations through a constrained Gemini plan, with a deterministic fallback |
| On-chain automation | Rust and Soroban for indicator and simulated benefit records. Climate v1 is deployed on Stellar Testnet. |
| Deployment | Caatinga for deployment, versioned artifacts and an in-place contract upgrade |
| Dashboard | Lightweight web interface backed by the project's API |

The backend will resolve contract addresses from Caatinga's versioned artifacts and keep using a compatible contract interface through a real Testnet upgrade. See [architecture](docs/architecture.md) and [security](docs/security.md).

## Status and limitations

Phase 03 delivers a [local FastAPI backend](docs/backend.md) with historical ERA5 collection for three demo municipalities, versioned drought eligibility, and SQLite audit records. It resolves the deployed `climate` contract from the [Caatinga artifact](caatinga.artifacts.json) and checks its version, roles and WASM hash through read-only Testnet RPC calls. Phase 04 adds a [bilingual explanation agent](docs/ai-agent.md) backed by persisted decisions. Its local fallback and mocked SDK path are verified. Live Gemini validation is pending a project credential. Transaction automation, the dashboard and the live Testnet upgrade demonstration remain roadmap items. See the [Caatinga deployment guide](docs/caatinga-deployment.md) for the original deployment evidence.

The v1 contract records simulated benefits as accounting entries with no monetary value. Future transaction automation will use Stellar Testnet. The prototype offers no insurance coverage or agricultural advice. Gridded weather products can miss farm-level conditions, and AI explanations can contain errors. The demo will show the data and rule version behind each eligibility decision.

## Roadmap

The [roadmap](docs/roadmap.md) covers foundation, contracts, Caatinga integration, weather backend, AI, blockchain automation, upgrade resilience, dashboard, validation and delivery. See [progress](docs/progress.md) for recorded results and [Caatinga friction log](docs/caatinga-friction-log.md) for tool observations.

The planned layout introduces directories as their first files are needed.

| Directory | Planned contents |
| --- | --- |
| `contracts/` | Soroban contracts and their Rust tests |
| `backend/` | Ingestion, eligibility, explanations and transaction worker |
| `frontend/` | Operational dashboard |
| `deployments/` | Public deployment evidence and release notes. The Caatinga-generated artifact belongs at its configured path. |
| `tests/` | Integration and end-to-end tests |
| `scripts/` | Reproducible local and Testnet commands |
| `docs/` | Architecture, milestones, security and evidence |
| `.github/workflows/` | Automated checks when executable components land |

Original project code is licensed under the [MIT License](LICENSE).
