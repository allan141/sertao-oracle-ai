# Initial security design

## Stellar keys and networks

- Use dedicated Testnet identities with test assets. Separate deploy and upgrade administration from the runtime signer, and authorize only the required methods for each identity.
- Use a local Stellar CLI identity alias for Caatinga operations. Store key material outside the checkout in protected local storage. Keep private keys out of command-line arguments, logs, environment templates, browser bundles and public artifacts.
- Require the expected Testnet network name, passphrase and approved RPC configuration before signing or submitting. Check RPC network metadata against that passphrase. Keep Mainnet identities and accounts outside the prototype and reject unsupported networks.
- Gate upgrades on contract admin authorization. Verify the proposed WASM hash and record public transaction evidence before treating the new deployment revision as active.
- The climate deployment used separate admin, climate and benefits identities in the Windows secure store. Stellar CLI reads aliases from a dedicated config location outside the checkout. Friendbot funded the administrator, which signed both the WASM upload and the Caatinga creation transaction on Testnet. Only the public role addresses, artifact metadata and confirmed transaction evidence are versioned. [Deployment procedure](caatinga-deployment.md#toolchain-and-identities)

## API credentials and data validation

- Inject the Gemini key into the server-side process using protected local configuration. Use a dedicated restricted key where available, apply quotas and rotate it if exposed. Track only empty placeholders in `.env.example`.
- Validate weather coordinates, windows, units, ranges, timestamps and completeness. Apply explicit request timeouts and bounded response sizes. Restrict outbound endpoints and validate transaction destinations and amounts against the configured demo program.
- Keep the public dashboard and on-chain records free of precise farm locations and personal details. Redact keys, auth headers and sensitive payloads from logs and test evidence. Check staged diffs and review generated deployment arguments and metadata before publication. If a secret leaks, revoke or rotate it and assess exposure immediately.

## Duplicate prevention and agent boundaries

- Reserve each simulated benefit with a stable business key and a database uniqueness constraint. Enforce the same uniqueness on-chain. After an ambiguous submission, reconcile the transaction hash and contract state before retrying. Retry transient faults with bounded backoff and record terminal failures for review.
- Give Gemini only sanitized data and deterministic decision reasons. Treat external data and model output as untrusted. Validate structured responses, render them as text and use a fixed fallback on failure.
- Restrict the agent to explanation. Eligibility, destination, amount, signing, submission and upgrades stay under deterministic code and authorized operators.

## Controls implemented in the climate contract

- The constructor requires admin authorization. Only the administrator can rotate the operator addresses or replace WASM. Each operator can write only its own record type. Choose the administrator carefully because v1 has no rotation path.
- An immutable benefit entry doubles as the duplicate guard for one opaque beneficiary and canonical period in the program. Region, policy and amount changes leave that key intact. The backend must preserve stable identifiers and exact program windows, and resolve TTL restoration and RPC failures before treating a record as absent.
- The public ABI accepts numeric regional IDs and opaque 32-byte references. Use synthetic beneficiaries and keep mappings, personal data and precise farm locations out of transactions, event payloads and test evidence.

## Controls implemented in the local backend

- Bind the API to loopback. Configure a local token of 24 to 512 visible ASCII characters to authorize POST requests. The server checks a single `X-Local-Token` header before reading the JSON body and compares it in constant time.
- The protected JSON routes accept up to 512 bytes and wait up to five seconds for body data. Local admission allows four concurrent POSTs and four RPC reads in separate pools. A saturated pool returns 429 with `Retry-After`.
- Weather requests use fixed provider and model settings and server-defined public municipality coordinates. Stellar uses a fixed Testnet RPC URL and verifies the returned passphrase. Request fields cannot choose upstream URLs. Both clients limit response size and use timeouts, and reject redirects.
- The Stellar adapter exposes only ledger reads and unsigned simulations. It rejects unexpected authorization, write footprints, restore requirements and malformed results. A stale or invalid artifact stops the current lookup.
- SQLite stores public weather evidence, policy and decision records, and correlated errors. Use a local ignored database path. A provider outage or incomplete snapshot records `Blocked` without positive eligibility.

## Controls implemented in the explanation agent

- Keep `GEMINI_API_KEY` in the server process. The SDK uses the official Gemini endpoint. The protected POST accepts only a supported language and a saved decision ID. Without a key, the server renders explanations locally.
- The outgoing context uses only persisted public facts, verified references and allowlisted metadata. The response schema accepts presentation choices and verified echoes. The application renders phrases in the requested language and uses fallback on invalid output, provider failure or incomplete data.
- SQLite records validated explanations and attempt metadata with a sanitized error code. Provider messages, raw replies and credentials stay out of the API and audit tables. Explanation writes affect only the two new tables. The service uses no model-controlled tools or blockchain access. [Agent privacy and verification](ai-agent.md)

## Controls implemented in the transaction worker

- Local token authentication protects enrollment and job creation. Enrollment creates a random synthetic ID bound to a region and program. The worker independently verifies the authorizing evidence and policy.
- Each Testnet operator signs through its dedicated Windows secure-store alias. The worker verifies the signature for the matching role. The upgrade administrator stays outside the worker.
- The worker verifies the live deployment and write scope, caps fees and persists the transaction hash before transmission. Divergent data blocks new writes. Ambiguous results require reconciliation. [Worker controls](blockchain-automation.md#operator-isolation)
- The CLI worker uses the published v1 deployment as a separate program ID anchor. Temporary read or parse failures pause the original job. An artifact pointing to a different program cannot authorize a submission.

## Controls during a contract upgrade

- An unprivileged Testnet account pays the WASM upload fee. The upgrade launcher permits one invocation of the exact contract and reviewed hash through the existing secure-store administrator alias.
- The worker pins the executable to its read footprint, reserves enough ledgers before TTL expiration and pauses while the artifact and live WASM disagree. The verified same-instance successor can reconcile an existing job with its original keys and transaction history. [Upgrade verification](contract-upgrade.md)

## Dashboard controls

- The loopback dashboard serves local assets under a same-origin Content Security Policy. It renders API values as text and derives receipt links from validated hashes on the fixed Testnet host.
- The confirmation dialog clears the local API token from the form before submission. The request uses the existing header authentication and carries only the explanation language. The frontend uses no browser storage for secrets, and no click on a dashboard read view starts a blockchain transaction. [Dashboard authorization](dashboard.md#local-authorization)

## Security validation

Repository checks, verified CI runs, dependency findings and recovery evidence are tracked in the [Phase 08 audit](security-validation.md).
