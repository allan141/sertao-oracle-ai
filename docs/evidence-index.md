# Evidence index

The Testnet review on 2026-12-08 matched the live contract ID, logical version 2, executable hash, and the original Petrolina indicator and fictional benefit to the versioned records. Horizon returned successful results at the recorded ledgers for both WASM uploads, contract creation, the indicator, the benefit and the in-place upgrade. [Deployment snapshot](../deployments/testnet-climate-v1.json) · [Upgrade and preservation snapshot](../deployments/testnet-climate-v2.json)

| Evidence | Verified detail | Public record |
| --- | --- | --- |
| Original contract | Stellar Testnet `CA4ASAOXZGNNWLXZ2BKMBFT6JIJLZ5F74AJ3ZBKUB7BHJTZO4Q4UWWAA` | [Contract creation](https://horizon-testnet.stellar.org/transactions/274f9cac8da9f3c60851b10c0bc410b118564646a8b722418aec361be643acd8) |
| Petrolina indicator | Week of 2026-11-23 UTC, severe, zero rain, seven dry days, policy 1 | [Indicator receipt](https://horizon-testnet.stellar.org/transactions/0c6c7d6b33e6520680667ed2c7900755f6dea067d5d1fd5ee6670a5049c4db73) |
| Original benefit | 200 fictional accounting units for the recorded synthetic beneficiary and week | [Benefit receipt](https://horizon-testnet.stellar.org/transactions/c7ae32225e3b09ac20ac2322f0675f7a5ba3e0c021aef101398bd6edd9624647) |
| WASM v1 | `cf89fc0b60d0e35fcc808100797ebadf2361fa154c2dd57fe3603e37219e00b1` | [Original upload](https://horizon-testnet.stellar.org/transactions/579935d4cc42819583f6a02f1067421e343761916618b6e7616123aec2f7dace) |
| WASM v2 | `ee74c2803a55b9840b7db865a84d15e983cff7ca6ce294c67707997e6c9fb2b0` | [v2 upload receipt](https://horizon-testnet.stellar.org/transactions/5d77f07e697379e308e79a1f244d3d09ba5163d263fe0c1083f183d42e094596) |
| In-place upgrade | Same contract ID and roles, logical version 2 and preserved records | [Upgrade receipt](https://horizon-testnet.stellar.org/transactions/1ca22ca82ad7dc467202281f2c6d3ee00053b3e9beaf4ca048b25af131b5d814) · [Upgrade guide](contract-upgrade.md) |
| Caatinga history | Versioned v2 registry and v1 predecessor entry | [Registry](../caatinga.artifacts.json) · [Friction log](caatinga-friction-log.md) |
| Reconciliation | Historical replay preserved the one job, original receipt hashes and 13 events. Phase 09 reopened a disposable copy and checked this history while reading the live records. | [Preservation record](../deployments/testnet-climate-v2.json) · [Recovery procedure](blockchain-automation.md#queue-and-reconciliation) |
| Local checks and credentials | Clean-clone checks, secret scan, test coverage and remaining dependency advisories | [Submission validation](submission.md) · [Phase 08 security validation](security-validation.md) |
| Dashboard | Eight English screenshots from an isolated SQLite copy with no write requests | [Gallery](../README.md#dashboard-preview) · [Mobile](assets/dashboard/mobile.jpg) · [Browser procedure](dashboard.md) |
| Official video v2 | 2:50, real dashboard navigation, both Horizon receipts, historical upgrade, same-process recovery, and burned-in English captions | [Video](https://drive.google.com/file/d/1HrWunVgrtA6wkH-XOf-iC0Lrp4zf8Mom/view?usp=sharing) · [Video verification](submission.md#official-video-v2) |
| Hosted CI | Backend, dashboard, and Soroban all passed on the Phase 09 reproduction commit | [Verified run](https://github.com/allan141/sertao-oracle-ai/actions/runs/47980539585) · [Current `main` runs](https://github.com/allan141/sertao-oracle-ai/actions/workflows/ci.yml?query=branch%3Amain) |

The Testnet receipts document historical transactions. Testnet retention and resets can change what a public endpoint returns over time. The checked-in snapshots preserve the verified hashes, roles, periods and observations. A locally compiled WASM measures reproducibility and compatibility. The on-chain hashes above identify the original deployed bytes. [Quick start](quick-start.md)
