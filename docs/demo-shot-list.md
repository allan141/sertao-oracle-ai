# Official demo v2 shots

| Time | Screen | What appears |
| --- | --- | --- |
| 00:00–00:18 | Opening | Semi-arid illustration, team name, and project tagline. |
| 00:18–00:43 | Climate | English Overview and the Petrolina assessment for the week beginning 23 November 2026. |
| 00:43–01:08 | AI Insights | Saved English explanation with the deterministic fallback label. |
| 01:08–01:35 | Operations | Original indicator, 200 fictional units, audit trail, and Horizon receipt. |
| 01:35–02:10 | Upgrade | Caatinga config and artifacts, v1 and v2 WASM hashes, preserved records, and historical upgrade receipt. |
| 02:10–02:35 | Recovery and CI | Disposable v1 artifact mismatch, restoration to v2, same-process recovery, and passing jobs. |
| 02:35–02:50 | Closing | Team name, track, and public GitHub repository. |

## Capture on Windows

Use a 1920 × 1080 screen capture with OBS Studio or Windows Snipping Tool. Open only the dashboard and the public evidence pages in the captured window. Hide bookmarks, notifications and the terminal. Prepare the dashboard from an ignored SQLite copy. Finish and close any token prompt before recording. Use the Testnet read views to record operations and the upgrade timeline. [Quick start](quick-start.md) · [Evidence index](evidence-index.md)

For the artifact transition, start the API against a disposable artifact copy configured by `CAATINGA_ARTIFACTS_PATH`. Extract the historical v1 artifact with `git show 5f53c8f:caatinga.artifacts.json`. Substitute it into the disposable path, refresh to show the mismatch and keep the local climate data visible, then restore the current public artifact. [Chromium validation sequence](dashboard.md#verify)

The official master uses H.264 video and AAC audio in MP4, with the English captions rendered into the image. [Official video](https://drive.google.com/file/d/1HrWunVgrtA6wkH-XOf-iC0Lrp4zf8Mom/view?usp=sharing) · [English captions](demo-captions.en.srt) · [Verified metadata](submission.md#official-video-v2)
