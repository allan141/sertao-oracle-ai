# Submission readiness

Sertão Oracle AI · Mangue Bytes · Backend, Automation & Agents

**In Progress**

## Official information

On 2026-12-09, GrantFox displayed a sign-in requirement for the event and lane bounties in a fresh Chromium profile. The organizers’ public event announcement points to GrantFox. The English narration and three-minute target come from the project delivery brief. [GrantFox event](https://bounties.grantfox.xyz/events/caatinga-bounties?tab=bounties) · [NearX and Stellar Brazil announcement](https://luma.com/cjnnkmlm)

| Item to confirm in the lane | Status |
| --- | --- |
| Official deadline and time zone | Pending authenticated review |
| Mandatory fields and confirmation workflow | Pending authenticated review |
| Video duration, language, and Google Drive acceptance | Pending authenticated review |
| Publicly hosted application, license, and dependency rules | Pending authenticated review |
| Judging criteria, Backend, Automation & Agents terms, Caatinga integration requirements, and mandatory evidence | Pending authenticated review |

## Materials ready for review

| Item | Material |
| --- | --- |
| Copy-ready submission | [Submission package](submission-package.md), including three description lengths and reviewer-facing evidence. |
| Public source and English documentation | [Repository](https://github.com/allan141/sertao-oracle-ai) · [README](../README.md) · [Quick start](quick-start.md) · [MIT license](../LICENSE) |
| Caatinga, upgrade and artifacts | [Artifact history and public receipts](evidence-index.md) · [Friction log](caatinga-friction-log.md) |
| Reliability and key management | [Automation](blockchain-automation.md) · [Security](security.md) · [Audit and dependency review](security-validation.md) |
| Demo materials | [Official video v2](https://drive.google.com/file/d/1HrWunVgrtA6wkH-XOf-iC0Lrp4zf8Mom/view?usp=sharing) · [Narration](demo-video-script.md) · [Shot list](demo-shot-list.md) · [English captions](demo-captions.en.srt) |

## Official video v2

The manually published video uses real Chromium footage, Windows English text-to-speech, and captions permanently rendered into the image. FFmpeg decoded the entire local master without errors. An anonymous Drive download returned all 21,462,288 bytes and matched the local digest exactly. [Official video](https://drive.google.com/file/d/1HrWunVgrtA6wkH-XOf-iC0Lrp4zf8Mom/view?usp=sharing)

The Drive preview showed the filename and player controls in Chromium without signing in. Headless checks did not observe playback advancing. Verify playback in a regular private browser window before entering the link in GrantFox.

| Property | Verified value |
| --- | --- |
| Duration and dimensions | 170.00 s (2:50), 1920 × 1080, 16:9, 30 fps |
| File and streams | 21,462,288 bytes, MP4, H.264 High video, AAC-LC at 48 kHz |
| Language and captions | English narration, 36 burned-in English cues, zero separate subtitle streams |
| SHA-256 | `b432f194527674b2f6d277508ba1a49e76e2fb4c392715339815640d1356cb72` |

The first-cut materials remain in Git history. [First-cut record](https://github.com/allan141/sertao-oracle-ai/blob/403222faccf42e5d5e059df64477e6d555d92b13/docs/submission.md)

## Reproduction record

The Windows clean clone started at `77691c93fa3f410cb24b7f9974dc3f5d476401a2`. `git fsck --full` and the public artifact and credential checks passed. The new virtual environment installed the pinned requirements. `pip check`, Ruff, mypy, 141 Python tests and six JavaScript tests passed. The npm lockfile install resolved Caatinga CLI 3.14.1 and `npm audit` reported zero findings. Rustfmt, Clippy, the release WASM build and 17 Rust tests passed. The local Rust run reused the existing toolchain, build cache and prior v1 WASM. Hosted CI independently builds both versions from locked source. [Workflow results](https://github.com/allan141/sertao-oracle-ai/actions/workflows/ci.yml?query=branch%3Amain)

FastAPI and Chromium used a consistent, ignored copy of the demonstration SQLite. The dashboard showed all seven views, bilingual fallback, historical receipts and artifact recovery. Live Testnet reads matched the documented contract, WASM, original records and six receipts. The demonstration made zero blockchain submissions. A separate fresh SQLite database reproduced Petrolina's historical ERA5 assessment as `Eligible` under policy 1 and stored deterministic fallback explanations in both languages. That run encountered a transient status timeout. The separate database-copy run completed the Testnet reads. The original operation timeline requires the original database or a consistent backup. [Historical data and recovery](quick-start.md#open-the-original-demo-records) · [Chain evidence](evidence-index.md)

GitHub reports the repository as public under MIT. Installed package metadata identifies Caatinga CLI and core as MIT, FastAPI and Pydantic as MIT, Uvicorn and HTTPX as BSD-3-Clause, and Google Gen AI and Stellar SDK as Apache-2.0. The license review covers the main dependencies and the repository license. [Security and dependency review](security-validation.md)

On 2026-12-09 the gallery was recaptured in English using an isolated SQLite backup. The original SQLite SHA-256 matched before and after, the copy retained one job and 13 events, and the gallery issued only GET requests. The locally repeated suite passed 141 Python, six JavaScript, and 17 Rust tests. [Dashboard gallery](../README.md#dashboard-preview) · [Evidence index](evidence-index.md)

## Final checklist

- [x] Public repository, English documentation, clone reproduction and offline checks.
- [x] Original Testnet contract, Caatinga deployment and upgrade, versioned artifacts and public receipts.
- [x] Dashboard screenshots, reproducible historical assessment, automation and security documentation, and Caatinga friction log.
- [x] Hosted CI on the validated baseline, with the current `main` runs linked from the evidence index.
- [x] Official 2:50 video v2 link, matching anonymous MP4 download, English narration and burned-in captions.
- [x] Copy-ready submission descriptions and technical evidence.
- [ ] Play the shared Drive preview in a regular private browser window.
- [ ] Verify the official track rules and mandatory fields in GrantFox.
- [ ] Confirm that the organizers accept Google Drive links.
- [ ] Provide a public app URL if the official form requires one.
- [ ] Obtain approval to submit, then record confirmation from GrantFox.
