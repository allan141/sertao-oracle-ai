# Project progress

| Phase | Status | Date | Deliverables | Tests performed | Related commits | Blockers | Next steps |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 00 · Foundation | In Progress | 2026-12-07 | Repository foundation, architecture, roadmap, security plan, environment template and friction log | Workspace, GitHub account and tooling inventory verified. Publication validation pending. | See Git history on `main`. | None for local foundation. | Verify the public repository and published files. |
| 01 · Smart contracts | Pending | — | — | — | — | Rust toolchain and Stellar CLI setup required. | Define the contract interface and test plan. |
| 02 · Caatinga integration | Pending | — | — | — | — | Caatinga CLI setup required. | Pin the CLI and validate the Testnet deployment workflow. |
| 03 · Backend and weather data | Pending | — | — | — | — | — | Validate SDK compatibility with the installed Python version. |
| 04 · AI agent | Pending | — | — | — | — | — | Define the explanation input and output. |
| 05 · Blockchain automation | Pending | — | — | — | — | — | Implement the transaction worker and reconciliation. |
| 06 · Resilience and upgrade | Pending | — | — | — | — | — | Plan the v1 to v2 Testnet evidence capture. |
| 07 · Dashboard | Pending | — | — | — | — | — | Build the operational views. |
| 08 · Security and validation | Pending | — | — | — | — | — | Exercise failure paths and review public artifacts. |
| 09 · Documentation and delivery | Pending | — | — | — | — | — | Verify reproduction from a fresh clone and record the demo. |

## Phase 00 environment inventory

Measured on Windows in PowerShell on 2026-12-07. The C: drive had approximately 25.49 GB free (23.74 GiB). Total physical memory reported was 7.71 GiB, with about 0.83 GiB available at the time of the reading.

| Tool | Observed version or availability |
| --- | --- |
| PowerShell | 7.6.10 |
| Git | 2.51.0.windows.2 |
| GitHub CLI | 2.106.0. `gh api user` verified `allan141` with network access. |
| Python | 3.14.0 |
| pip | 25.2 for Python 3.14 |
| Node.js | 24.11.1 |
| npm | 11.6.2 via `npm.cmd` |
| Rust, Cargo and rustup | Unavailable on `PATH` and no binaries found in the default Cargo bin directory. |
| Stellar CLI | Unavailable on `PATH`. |
| Caatinga CLI | Neither `ctg` nor `caatinga` available on `PATH`. npm reports `@caatinga/cli` 3.14.1 with Node.js ≥22. |
| WinGet and MSVC compiler (`cl`) | Unavailable on the checked `PATH`. Verify MSVC Build Tools before compiling and install if needed. |

GitHub connectivity was blocked in the restricted shell. The same CLI worked with network access. No tool installation or runtime, deployment or on-chain test took place in Phase 00.

## Toolchain for later phases

- Install Rust from the official Windows Rustup installer. Verify the MSVC prerequisites, then add the Soroban target with `rustup target add wasm32v1-none`. [Rust installation](https://rust-lang.org/tools/install/) · [Stellar contract setup](https://developers.stellar.org/docs/build/smart-contracts/getting-started/setup)
- Prefer the official Stellar CLI prebuilt Windows installer to avoid compiling the CLI on this machine. Caatinga 3.14.1 documents Stellar CLI 23.0.0 as the minimum and 28.0.0 as the last tested version. The 28.0.0 release provides an x86-64 Windows MSVC installer. [Stellar 28.0.0 release](https://github.com/stellar/stellar-cli/releases/tag/v28.0.0) · [Caatinga Stellar CLI compatibility](https://github.com/Dione-b/caatinga/blob/74b257840e065a4f51f5278fa395c119cc670e41/docs/stellar-cli-version-contract.md)
- For Phase 02, the documented npm installation supports `npm.cmd install -g @caatinga/cli@3.14.1` on PowerShell. Verify `ctg --help` and run `ctg doctor --network testnet --source <local-testnet-alias>` with an actual Testnet identity after installation. The installed Node.js meets the package engine floor. Full Windows workflow compatibility awaits runtime verification. [Caatinga setup](https://github.com/Dione-b/caatinga/blob/74b257840e065a4f51f5278fa395c119cc670e41/docs/getting-started.md) · [npm package](https://www.npmjs.com/package/@caatinga/cli/v/3.14.1)
- Check Python 3.14 support and available Windows wheels when choosing backend dependencies. Keep builds serial if available memory is low, and recheck disk space before adding native build tools.
