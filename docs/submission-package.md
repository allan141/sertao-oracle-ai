# Submission package

These English fields are prepared for manual entry. The description lengths are editorial options. The official form and track limits are listed separately as verification items. [Submission readiness](submission.md)

| Field | Ready-to-copy value |
| --- | --- |
| Project name | Sertão Oracle AI |
| Team name | Mangue Bytes |
| Event | LATAM Caatinga Bounties 2026 |
| Track | Backend, Automation & Agents |
| Tagline | Climate Intelligence. Transparent Decisions. Auditable Automation. |
| Repository | [github.com/allan141/sertao-oracle-ai](https://github.com/allan141/sertao-oracle-ai) |
| Official demo video | [Sertão Oracle AI demo v2 on Google Drive](https://drive.google.com/file/d/1HrWunVgrtA6wkH-XOf-iC0Lrp4zf8Mom/view?usp=sharing) |
| Stellar Testnet contract | `CA4ASAOXZGNNWLXZ2BKMBFT6JIJLZ5F74AJ3ZBKUB7BHJTZO4Q4UWWAA` |
| License | [MIT](../LICENSE) |

## Description options

### Up to 200 characters

Sertão Oracle AI turns historical drought data into transparent eligibility decisions, bilingual explanations, and auditable simulated benefits on Stellar Testnet.

### Up to 500 characters

Sertão Oracle AI helps reviewers trace drought eligibility decisions in Brazil’s semi-arid Northeast. FastAPI validates historical ERA5 weather data, a versioned policy makes the decision, and Gemini or a deterministic fallback explains it in Portuguese and English. An authorized worker reconciles simulated benefits on Stellar Testnet. Caatinga upgraded the Soroban contract in place while preserving its address, records, and operator roles.

### Up to 1,000 characters

Smallholder farmers in Brazil’s semi-arid Northeast depend on seasonal rainfall, yet the evidence behind a drought eligibility decision can be hard to verify. Sertão Oracle AI is a demonstration prototype for climate program designers and technical reviewers. It validates historical Open-Meteo ERA5 observations, applies a deterministic weekly policy, and retains evidence and decisions in SQLite. A validated Gemini plan or a deterministic fallback explains each result in Portuguese or English. A separate authorized worker records indicators and simulated benefits on Stellar Testnet, using durable transaction intent, bounded retries, and reconciliation. Caatinga deployed and upgraded the Soroban contract from v1 to v2 at the same address while preserving its operators, climate indicator, and one demo benefit of 200 fictional units. The dashboard shows how local evidence stays available during an artifact mismatch and how Testnet reads recover when the current artifact is restored.

## Project description

- **Problem.** Smallholders depend on seasonal rain. Fragmented weather records and unclear decision rules make drought eligibility difficult to audit.
- **Solution.** The prototype combines ERA5 weather validation, versioned deterministic policy, bilingual explanations, and verifiable simulated accounting records. SQLite ties each decision to the original evidence and records transaction progress.
- **Target audience and potential impact.** Climate program designers, reviewers, and technical teams can inspect the evidence path and explore how transparent decisions and duplicate prevention could help future protection programs. The demonstration has no real-world adoption or impact evaluation.
- **Architecture and stack.** FastAPI normalizes Open-Meteo ERA5 observations. A versioned policy persists decisions in SQLite. Google Gemini proposes a structured explanation plan, and a native JavaScript dashboard displays evidence and audit events. A separate Python worker signs authorized Soroban operations on Stellar Testnet. Caatinga manages deployment artifacts and upgrade history. [Architecture](architecture.md) · [Technology stack](../README.md#technology-stack)
- **AI and decision authority.** Gemini’s structured plan is validated against stored evidence and policy. The service renders explanations in Portuguese or English and uses a deterministic fallback. The policy and authorized worker govern eligibility, accounting values, and transaction authority. The video labels its fallback source. [Authenticated Gemini validation](ai-agent.md#authenticated-gemini-validation)
- **Automation and security.** Scoped signing aliases, durable intent, bounded retries, receipt and ledger reconciliation, and a beneficiary-period uniqueness rule protect the original transaction and prevent duplicate records. The worker checks the live version and WASM hash against versioned metadata. [Automation](blockchain-automation.md) · [Security validation](security-validation.md)
- **Caatinga upgrade and recovery.** Caatinga deployed v1 and upgraded it in place to v2. The address, operator roles, and recorded indicator and benefit stayed intact. With an older artifact in an isolated copy, the backend reported `artifact_stale`, kept local evidence available, and recovered when the current artifact returned. [Upgrade guide](contract-upgrade.md) · [Friction log](caatinga-friction-log.md)
- **Testing and limitations.** Verified 164 automated tests across Python, JavaScript, and Rust, plus WASM compatibility and Chromium capture. The loopback prototype uses regional reanalysis, synthetic beneficiaries, and fictional accounting units. [Evidence index](evidence-index.md) · [Limitations](security.md)
- **Potential improvements.** Validate the deterministic policy against ground observations, evaluate usability with climate-program stakeholders, and review production key management and threat boundaries before any real deployment.

## Evidence and reproduction

| Evaluator material | Link |
| --- | --- |
| Original deployment | [Creation receipt](https://horizon-testnet.stellar.org/transactions/274f9cac8da9f3c60851b10c0bc410b118564646a8b722418aec361be643acd8) |
| Historical Petrolina indicator | [Indicator receipt](https://horizon-testnet.stellar.org/transactions/0c6c7d6b33e6520680667ed2c7900755f6dea067d5d1fd5ee6670a5049c4db73) |
| Original demonstration benefit | [200 fictional units receipt](https://horizon-testnet.stellar.org/transactions/c7ae32225e3b09ac20ac2322f0675f7a5ba3e0c021aef101398bd6edd9624647) |
| In-place upgrade | [Upgrade receipt](https://horizon-testnet.stellar.org/transactions/1ca22ca82ad7dc467202281f2c6d3ee00053b3e9beaf4ca048b25af131b5d814) |
| Caatinga deployments and evidence | [Config](../caatinga.config.ts) · [Registry](../caatinga.artifacts.json) · [v1](../deployments/testnet-climate-v1.json) · [v2](../deployments/testnet-climate-v2.json) · [Evidence index](evidence-index.md) |
| Run the project | [Windows Quick Start, sample week, and read-only Testnet queries](quick-start.md) · [Dashboard guide](dashboard.md) |
| Hosted verification | [Passing run](https://github.com/allan141/sertao-oracle-ai/actions/runs/47980539585) · [Current main runs](https://github.com/allan141/sertao-oracle-ai/actions/workflows/ci.yml?query=branch%3Amain) |
