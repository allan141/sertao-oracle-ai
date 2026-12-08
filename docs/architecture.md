# Architecture

The weather ingestion path, bounded explanation agent and signer-backed worker share an auditable decision record. Only the worker connects deterministic authorization to a signed Testnet write. [System diagram](../README.md#how-it-works)

## Weather and eligibility

1. Authenticated local analysis requests fetch Open-Meteo ERA5 precipitation and daily temperatures for three configured municipalities. The service uses canonical UTC Monday-to-Monday windows. The API retains the provider, requested model, reported model when available, requested and returned coordinates, units, source dates and retrieval time. [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
2. The importer validates the response and exact date coverage. It reads precipitation in millimeters and temperature in Celsius, then computes total rainfall, consecutive dry days and maximum temperature. A future week is invalid, a recent week waits for provider maturity, and invalid or incomplete data blocks the assessment.
3. Versioned deterministic policy 1 applies the published thresholds and persists the evidence reference, metrics, status and reason codes. Assessment is a regional demonstration heuristic. See [policy and period details](backend.md#policy-1).
4. The [explanation agent](ai-agent.md) reads a stored decision, its policy and verified evidence metadata. It renders bilingual explanations from reviewed phrases. Gemini can choose an output plan from an allowlist; the server validates the plan and its references before rendering the explanation. Incomplete decisions and provider or validation failures use the deterministic fallback. Eligibility continues to come from the saved decision.

## Persistence and automation

The backend stores regions, versioned policies, immutable weather snapshots and their original payloads, daily observations, decisions and correlated audit events in SQLite. The decision and evidence are written in one transaction, with a unique input key for idempotent reprocessing. Schema version 2 adds explanation results and separate attempts. A reservation with an expiry prevents concurrent provider calls for the same context. Schema version 3 adds synthetic beneficiaries, a durable transaction queue and ordered operation events. The job key uses the demo program, beneficiary and week to preserve the original intent across policy revisions. [Queue and state model](blockchain-automation.md#queue-and-reconciliation)

The transaction worker uses separate operator aliases for indicators and benefits. A SQLite lease protects each claim, and the worker verifies the original weather evidence and active Caatinga deployment. It reconciles the saved hash and intended on-chain record when a submission is uncertain.

## Soroban climate contract

`__constructor` stores one administrator and distinct climate and benefits operators in instance storage. `record_indicator` writes a persistent record keyed by region and closed UTC period. `record_benefit` requires a corresponding indicator and records the grant in whole demo units at the persistent key `(opaque beneficiary ID, canonical period)`, scoped to the program's contract instance. Both are write-once. The same entry is the grant record and the duplicate guard. Public queries return the records, and typed events carry public regional IDs and opaque evidence identifiers. See [the contract interface and storage reference](climate-contract.md).

## Contract resolution and updates

The versioned [Caatinga-generated artifact](../caatinga.artifacts.json) registers the deployed `climate` instance under `networks.testnet.contracts.climate`. The backend resolves the active ID from this entry, validates schema v1 or v2 and Stellar StrKey, and checks `wasmHash` against the live instance. Invalid file revisions stop reads and leave the last valid revision available for audit. The reader checks RPC protocol, TTL and simulation results without signing or sending transactions. See [Stellar reads and failure modes](backend.md#stellar-reads-and-failure-modes). [Caatinga artifact specification](https://github.com/Dione-b/caatinga/blob/74b257840e065a4f51f5278fa395c119cc670e41/docs/artifacts-spec.md)

Caatinga upgraded the original instance in place through the admin-authorized `upgrade(new_wasm_hash)`. The backend supports logical versions 1 and 2 and reads the new aggregate in v2. During a live chain and artifact mismatch, local decisions and history remain available while chain-dependent operations pause. After the file is replaced, the running backend revalidates the executable and roles. SQLite schema 4 retains the original job intent and can record the verified execution revision separately. A worker can reconcile a pending or uncertain v1 job against the verified same-instance successor. [Upgrade procedure and evidence](contract-upgrade.md)

## Operational dashboard

FastAPI serves the bilingual dashboard and its local assets from the same origin. The browser queries the API for summary counts, paginated history, live Testnet verification and published upgrade evidence. Climate and blockchain reads have independent cached results and failure states. A confirmed explanation request is routed to the existing authenticated API. [Dashboard architecture and limits](dashboard.md)

Protected mutations authenticate before parsing bounded JSON. Separate process-local admission pools isolate external chain reads and mutation requests from local dashboard reads. The worker checks the independently published program ID before it accepts a live Caatinga revision for sending. These controls and the failure-state evidence are described in the [Phase 08 audit](security-validation.md).
