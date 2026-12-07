# Climate contract v1

`sertao-climate` is a Soroban contract for immutable regional climate indicators and simulated benefit records. One instance represents one demo benefit program. The contract verifies authorization and record constraints. The backend will evaluate eligibility and keep source evidence in its audit store. Contract writes perform no token or XLM transfers.

## Interface

| Method | Inputs and result | Authorization |
| --- | --- | --- |
| `__constructor` | `admin: Address`, `operators: Operators`. Sets the administrator and operators during deployment. The host reserves the constructor for deployment and the contract also guards against repeated initialization. | Supplied administrator |
| `version` | Returns logical version `1` as `u32`. | Public |
| `get_admin` | Returns the configured administrator `Address`. | Public |
| `get_operators` | Returns `Operators`. | Public |
| `set_operators` | `operators: Operators`. Replaces both operators atomically. Admin and operator addresses must all be distinct. | Administrator |
| `record_indicator` | `key: IndicatorKey`, `indicator: Indicator`. Stores one validated record for the region and period. | Climate operator |
| `get_indicator` | `key: IndicatorKey`. Returns `Option<Indicator>` with `None` for an absent entry. | Public |
| `record_benefit` | `key: BenefitKey`, `region_id: u32`, `amount: i128`. Requires a matching indicator and copies its policy version into the benefit record. | Benefits operator |
| `get_benefit` | `key: BenefitKey`. Returns `Option<Benefit>`. A present record indicates a simulated grant. | Public |
| `upgrade` | `new_wasm_hash: BytesN<32>`. Requests replacement with the code previously uploaded at that hash. | Administrator |

Mutations return `Result<(), Error>`. Role checks use Soroban `Address::require_auth()`. The deployment source must arrange authorization for the constructor arguments. v1 has no administrator rotation path.

## Types and validation

| Type | Fields and rules |
| --- | --- |
| `Operators` | `climate: Address`, `benefits: Address` |
| `Period` | `start_day: u32`, `end_day: u32`, expressed as Unix days at UTC boundaries. The start is inclusive and the end is exclusive. The period must span 1–366 days and end by the current ledger day. Map weather data to the agreed period before evaluation. |
| `IndicatorKey` | `region_id: u32`, `period: Period`. A region ID is a positive project registry ID for a public region. |
| `Indicator` | `rain_centi_mm: u32` from 0 to 1,000,000 hundredths of a millimeter. `dry_days: u32` is the longest consecutive dry spell in that period and cannot exceed its duration. `risk: DroughtRisk` is `Low`, `Moderate`, `High` or `Severe`. `policy_version: u32` is positive. `evidence_ref: BytesN<32>` is a nonzero opaque reference to the audited evidence. |
| `BenefitKey` | `beneficiary_id: BytesN<32>`, a nonzero opaque demo identifier, and `period: Period`, the exact canonical program window. |
| `Benefit` | `region_id: u32`, `amount: i128` from 1 to 1,000,000 whole demo accounting units, and `policy_version: u32` copied from the indicator. Units have no asset denomination or cash value. |

The caller must use one stable, high-entropy pseudonym per demo beneficiary and canonical program windows. The pair is the unique on-chain business key. Changing the amount, policy or region cannot produce a second grant under that key. The contract cannot infer that different pseudonyms or overlapping windows refer to the same benefit. Use synthetic beneficiaries and evidence references that reveal no personal data. The 32-byte format alone cannot enforce content privacy or verify external evidence.

Indicator keys are write-once. Both an exact retry and a correction return `IndicatorExists`. Reconcile retries by reading the original record. Keep corrections in the off-chain audit trail and hold conflicting decisions for review. Benefits are also write-once. On `BenefitExists`, compare the stored record with the intended grant and reconcile any mismatch before proceeding.

## Events and errors

| Event | Indexed topics after the event name | Data map |
| --- | --- | --- |
| `operators_set` | None | `operators` |
| `indicator_recorded` | `region_id` | `period`, `indicator` |
| `benefit_recorded` | `region_id` | `key`, `benefit` |
| `upgrade_authorized` | None | `new_wasm_hash` |

| Code | Error | Meaning |
| --- | --- | --- |
| 1 | `AlreadyInitialized` | Configuration is already present. |
| 2 | `MissingConfiguration` | Admin or operator configuration is absent. |
| 3 | `InvalidOperators` | Two configured roles share an address. |
| 4 | `InvalidRegion` | Region ID is zero. |
| 5 | `InvalidPeriod` | The window is empty, inverted, too long or still open. |
| 6 | `InvalidIndicator` | Rainfall, dry days, policy version or evidence reference is outside its allowed range. |
| 7 | `IndicatorExists` | The region and period already have a record. |
| 8 | `InvalidBeneficiary` | The beneficiary identifier consists of all zero bytes. |
| 9 | `InvalidAmount` | The claimed accounting units are outside the accepted range. |
| 10 | `IndicatorMissing` | The benefit lacks an indicator for the specified region and period. |
| 11 | `BenefitExists` | The program already recorded the beneficiary and period. |
| 12 | `InvalidWasmHash` | The replacement hash consists of all zero bytes. |

The host reports authorization errors, malformed ABI inputs and unknown WASM hashes separately from v1 business errors.

## Storage, TTL and upgrade

Soroban instance storage holds `Admin` and `Operators`. Persistent storage holds `Indicator(IndicatorKey)` and `Benefit(BenefitKey)`. Each benefit key points directly to its record and serves as its duplicate guard. Key variant names, enum tags, field names and types are part of the stored encoding. `version()` reports the version of the running code.

Preserve the existing keys, value encodings, event layouts and essential method signatures in v2. Introduce a compatible read method or new data under a new key variant. If a later change needs migration, preserve the effective benefit business key during the migration and test it against v1 state. Caatinga expects `upgrade(new_wasm_hash)`. The contract authenticates the stored admin and calls `update_current_contract_wasm` for the current instance. The next invocation uses the new WASM under the same address. Review the new code and verify its hash before signing. The contract can protect the upgrade entry point but cannot restrict what an authorized replacement program does. [Caatinga upgrade guide](https://github.com/Dione-b/caatinga/blob/74b257840e065a4f51f5278fa395c119cc670e41/docs/tutorials/contract-upgrade.md)

v1 uses the network's default TTLs. Monitor and extend TTL for the contract instance, WASM and persistent data, especially benefit keys that must outlive retry windows. An archived persistent entry is restorable. The production integration must include it in the simulated footprint and handle restoration requirements and failures before treating a lookup as empty or resubmitting a business operation. Instance or WASM archival can interrupt access until restoration. Testnet resets can remove the whole deployment, so preserve external audit evidence and treat a reset as an explicit demo lifecycle event. [Stellar persistent storage](https://developers.stellar.org/docs/build/guides/storage/use-persistent)

## Local tests and build

From the repository root with Rust, rustfmt, Clippy and Stellar CLI on the current session's `PATH`, run the following commands in PowerShell. Phase 01 uses Rust 1.100.1, Soroban SDK 26.1.0 and Stellar CLI 28.0.0. Use the workspace lockfile and one build job on a low-memory machine.

```powershell
$env:CARGO_BUILD_JOBS = '1'
rustup target add wasm32v1-none
cargo fmt --manifest-path contracts/Cargo.toml --all --check
cargo test --manifest-path contracts/Cargo.toml --locked -- --test-threads=1
cargo clippy --manifest-path contracts/Cargo.toml --locked --all-targets -- -D warnings
cargo build --manifest-path contracts/Cargo.toml --locked --release --target wasm32v1-none
stellar contract info interface --wasm contracts/target/wasm32v1-none/release/sertao_climate.wasm
stellar contract info env-meta --wasm contracts/target/wasm32v1-none/release/sertao_climate.wasm
```

The additional host test takes two separately compiled binaries of v1. Building the replacement with a different optimization setting exercises a real executable-hash change inside the local SDK host. The Testnet deployment and the live upgrade to a behaviorally different release are reserved for later phases.

```powershell
$env:CLIMATE_WASM = (Resolve-Path contracts/target/wasm32v1-none/release/sertao_climate.wasm).Path
cargo build --manifest-path contracts/Cargo.toml --locked --release --target wasm32v1-none --target-dir contracts/target/upgrade-fixture --config 'profile.release.opt-level="s"'
$env:CLIMATE_REPLACEMENT_WASM = (Resolve-Path contracts/target/upgrade-fixture/wasm32v1-none/release/sertao_climate.wasm).Path
cargo test --manifest-path contracts/Cargo.toml --locked --lib upgrades_compiled_wasm_locally_and_preserves_records -- --ignored --test-threads=1
```
