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
| Decision and audit | Deterministic weekly rules and SQLite for evidence, decisions, transaction jobs and reconciliation |
| Explanations | Bilingual grounded explanations through a constrained Gemini plan, with a deterministic fallback |
| On-chain automation | Python transaction worker and Soroban indicator and simulated benefit records on Stellar Testnet |
| Deployment | Caatinga for deployment, versioned artifacts and an in-place contract upgrade |
| Dashboard | Bilingual operational interface served by FastAPI at `/dashboard` |

The backend resolves its contract through Caatinga's versioned artifact and verifies that the live executable matches before using it. [Architecture](docs/architecture.md) · [Security](docs/security.md)

## Status and limitations

Phase 03 delivers a [local FastAPI backend](docs/backend.md) with historical ERA5 data, versioned drought eligibility and SQLite audit records. Phase 04 adds a [bilingual explanation agent](docs/ai-agent.md) with verified Gemini generation and a local fallback. Phase 05 adds a [Testnet worker](docs/blockchain-automation.md) for climate indicators and synthetic benefit records. Phase 06 completed the [in-place v1 to v2 upgrade](docs/contract-upgrade.md), preserving the contract address, operator roles and prior records. [Original deployment](docs/caatinga-deployment.md) · [Public upgrade evidence](deployments/testnet-climate-v2.json)

The Testnet contract records simulated benefits as accounting entries with no monetary value. The prototype offers no insurance coverage or agricultural advice. Gridded weather products can miss farm-level conditions, and AI explanations can contain errors. The API exposes the evidence and policy version behind each decision.

Run the local API and open `http://127.0.0.1:8000/dashboard` for climate, explanations, blockchain operations, audit, upgrade evidence and system checks. [Dashboard setup and validation](docs/dashboard.md)

The Phase 08 review covers API admission, worker recovery, dependencies, credentials, and the automated Python, JavaScript and Soroban checks. [Security validation and CI evidence](docs/security-validation.md)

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
