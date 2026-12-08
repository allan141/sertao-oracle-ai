# Sertão Oracle AI

Sertão Oracle AI evaluates regional drought risk in Brazil's semi-arid Northeast and makes every simulated benefit decision traceable back to its weather evidence and policy.

**Mangue Bytes · LATAM Caatinga Bounties · Backend, Automation & Agents**

Smallholder farmers rely on seasonal rain. When a dry spell affects a municipality, scattered data makes it difficult to verify when a protection rule would have triggered. The prototype collects historical rainfall and temperature, applies a deterministic weekly rule, and shows the evidence, explanation, and Testnet records in one bilingual dashboard.

![Sertão Oracle AI operational dashboard showing verified Testnet status, monitored municipalities and climate decisions](docs/assets/dashboard/desktop.jpg)

[Quick start](docs/quick-start.md) · [Evidence index](docs/evidence-index.md) · [Mobile screenshot](docs/assets/dashboard/mobile.jpg) · [Demo script](docs/demo-video-script.md) · [Submission status](docs/submission.md)

## How it works

```mermaid
flowchart LR
    W[Open-Meteo ERA5] --> A[FastAPI weather validation] --> P[Versioned drought policy] --> D[(SQLite evidence and decisions)]
    D --> G[Gemini plan or local fallback]
    G --> B[Dashboard and audit]
    D --> Q[Authorized Stellar worker] --> S[Soroban on Stellar Testnet]
    C[Caatinga deploy and upgrade] --> S
    C --> V[Versioned deployment artifacts]
    V --> A
    V --> Q
    S --> B
    D --> B
```

FastAPI and SQLite retain the original ERA5 response, evidence hashes and decision under a versioned policy. Gemini selects a validated presentation plan for Brazilian Portuguese or English. The approved explanation reads the recorded decision. A separate authorized worker uses the deterministic decision and verifies its evidence and live contract before signing. [Architecture](docs/architecture.md) · [Backend](docs/backend.md) · [AI agent](docs/ai-agent.md)

## Caatinga on Stellar Testnet

Caatinga deployed the Soroban climate contract and upgraded it from v1 to v2 at the original address. A new WASM hash and logical version 2 were confirmed with the original operator roles, the Petrolina indicator and its simulated benefit of 200 accounting units preserved. The runtime compares the Caatinga artifact with the live instance. During `artifact_stale`, the dashboard keeps local climate history available and the worker pauses chain-dependent work. Durable transaction intent and receipt reconciliation prevent duplicate submission after an uncertain response. [Receipts, hashes and recovery evidence](docs/evidence-index.md) · [Upgrade](docs/contract-upgrade.md) · [Automation](docs/blockchain-automation.md)

## Run the dashboard

Use PowerShell with Git and Python 3.14. This starts a loopback dashboard with an ignored SQLite database and unsigned Testnet reads.

```powershell
git clone https://github.com/allan141/sertao-oracle-ai.git
Set-Location sertao-oracle-ai
py -3.14 -m venv .venv
./.venv/Scripts/python.exe -m pip install --only-binary=:all: -r backend/requirements.lock
./.venv/Scripts/python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/dashboard`. Follow the guide to import a historical week, generate a bilingual explanation with the built-in fallback, or open a consistent copy of the original demonstration database. The guide covers process-local secrets, offline checks and the boundary around signed automation. [Quick start](docs/quick-start.md)

## Verification and limitations

GitHub Actions checks Python, JavaScript, the Rust contracts, both WASM versions, public deployment metadata and recognized secret formats. See the verification record for local results and the hosted run. [Evidence index](docs/evidence-index.md) · [Security validation](docs/security-validation.md) · [Caatinga friction log](docs/caatinga-friction-log.md)

The contract stores fictional accounting entries on Testnet. The prototype provides no monetary payout, insurance coverage or farm-level assessment. Regional ERA5 grids can miss local conditions. AI explanations are informational. [Safety and limitations](docs/security.md) · [MIT License](LICENSE)
