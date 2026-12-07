# Initial security design

## Stellar keys and networks

- Use dedicated Testnet identities with test assets. Separate deploy and upgrade administration from the runtime signer, and authorize only the required methods for each identity.
- Use a local Stellar CLI identity alias for Caatinga operations. Store key material outside the checkout in protected local storage. Keep private keys out of command-line arguments, logs, environment templates, browser bundles and public artifacts.
- Require the expected Testnet network name, passphrase and approved RPC configuration before signing or submitting. Check RPC network metadata against that passphrase. Keep Mainnet identities and accounts outside the prototype and reject unsupported networks.
- Gate upgrades on contract admin authorization. Verify the proposed WASM hash and record public transaction evidence before treating the new deployment revision as active.

## API credentials and data validation

- Inject the Gemini key into the server-side process using protected local configuration. Use a dedicated restricted key where available, apply quotas and rotate it if exposed. Track only empty placeholders in `.env.example`.
- Validate weather coordinates, windows, units, ranges, timestamps and completeness. Apply explicit request timeouts and bounded response sizes. Restrict outbound endpoints and validate transaction destinations and amounts against the configured demo program.
- Keep the public dashboard and on-chain records free of precise farm locations and personal details. Redact keys, auth headers and sensitive payloads from logs and test evidence. Check staged diffs and review generated deployment arguments and metadata before publication. If a secret leaks, revoke or rotate it and assess exposure immediately.

## Duplicate prevention and agent boundaries

- Reserve each simulated benefit with a stable business key and a database uniqueness constraint. Enforce the same uniqueness on-chain. After an ambiguous submission, reconcile the transaction hash and contract state before retrying. Retry transient faults with bounded backoff and record terminal failures for review.
- Give Gemini only sanitized data and deterministic decision reasons. Treat external data and model output as untrusted. Validate structured responses, render them as text and use a fixed fallback on failure.
- Restrict the agent to explanation. Eligibility, destination, amount, signing, submission and upgrades stay under deterministic code and authorized operators.
