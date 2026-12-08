# Submission readiness

Sertão Oracle AI · Mangue Bytes · Backend, Automation & Agents

**In Progress**

## Official information

The public Caatinga Bounties event URL is on GrantFox. On 2026-12-08 it returned the event title and the platform shell. The publicly readable response did not expose the track briefing or the project submission form. The deadline and timezone, required fields, video language and hosting, public-app URL requirement, license and dependency restrictions, and judging rubric therefore remain unverified. The English narration and three-minute cap come from this project's delivery brief. [GrantFox event](https://bounties.grantfox.xyz/events/caatinga-bounties?tab=bounties)

## Materials ready for review

| Item | Material |
| --- | --- |
| Project summary | Regional drought decisions backed by ERA5 evidence, bilingual explanations and auditable Testnet automation. |
| Public source and English documentation | [Repository](https://github.com/allan141/sertao-oracle-ai) · [README](../README.md) · [Quick start](quick-start.md) · [MIT license](../LICENSE) |
| Caatinga, upgrade and artifacts | [Artifact history and public receipts](evidence-index.md) · [Friction log](caatinga-friction-log.md) |
| Reliability and key management | [Automation](blockchain-automation.md) · [Security](security.md) · [Audit and dependency review](security-validation.md) |
| Demo materials | [Narration and Portuguese translation](demo-video-script.md) · [Shot list](demo-shot-list.md) · [English captions](demo-captions.en.srt) |

The local video master uses real Chromium captures, Windows English text-to-speech and captions. It runs 2:50 and was verified as H.264 video with AAC audio and an English subtitle track. Its SHA-256 is `3a4a391f755afb52d581c511314699477f132ffee547713efad536bf986b8db2`. The public video URL is pending.

## Reproduction record

The Windows clean clone started at `77691c93fa3f410cb24b7f9974dc3f5d476401a2`. `git fsck --full` and the public artifact and credential checks passed. The new virtual environment installed the pinned requirements. `pip check`, Ruff, mypy, 141 Python tests and six JavaScript tests passed. The npm lockfile install resolved Caatinga CLI 3.14.1 and `npm audit` reported zero findings. Rustfmt, Clippy, the release WASM build and 17 Rust tests passed. The local Rust run reused the existing toolchain, build cache and prior v1 WASM. Hosted CI independently builds both versions from locked source. [Workflow results](https://github.com/allan141/sertao-oracle-ai/actions/workflows/ci.yml?query=branch%3Amain)

FastAPI and Chromium used a consistent, ignored copy of the demonstration SQLite. The dashboard showed all seven views, bilingual fallback, historical receipts and artifact recovery. Live Testnet reads matched the documented contract, WASM, original records and six receipts. The demonstration made zero blockchain submissions. A separate fresh SQLite database reproduced Petrolina's historical ERA5 assessment as `Eligible` under policy 1 and stored deterministic fallback explanations in both languages. That run encountered a transient status timeout. The separate database-copy run completed the Testnet reads. The original operation timeline requires the original database or a consistent backup. [Historical data and recovery](quick-start.md#open-the-original-demo-records) · [Chain evidence](evidence-index.md)

GitHub reports the repository as public under MIT. Installed package metadata identifies Caatinga CLI and core as MIT, FastAPI and Pydantic as MIT, Uvicorn and HTTPX as BSD-3-Clause, and Google Gen AI and Stellar SDK as Apache-2.0. The license review covers the main dependencies and the repository license. [Security and dependency review](security-validation.md)

## Final checklist

- [x] Public repository, English documentation, clone reproduction and offline checks.
- [x] Original Testnet contract, Caatinga deployment and upgrade, versioned artifacts and public receipts.
- [x] Dashboard screenshots, reproducible historical assessment, automation and security documentation, and Caatinga friction log.
- [x] Hosted CI on the validated baseline, with the current `main` runs linked from the evidence index.
- [x] Local 2:50 MP4, English narration, Portuguese translation, shot list and English captions.
- [ ] Verify the official track rules and mandatory fields in GrantFox.
- [ ] Publish an accessible video URL using a host accepted by the organizers.
- [ ] Provide a public app URL if the official form requires one.
- [ ] Obtain approval to submit, then record confirmation from GrantFox.
