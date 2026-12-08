# Demo shots and recording plan

| Time | Screen | What to show |
| --- | --- | --- |
| 00:00–00:20 | Overview | Project name and monitored municipalities. |
| 00:20–00:45 | Climate | Petrolina, week beginning 23 November 2026, rainfall and dry spell. |
| 00:45–01:10 | Explanations | English explanation with the deterministic fallback label visible. |
| 01:10–01:40 | Operations | Original indicator, benefit of 200 fictional units and receipt links. |
| 01:40–02:15 | Upgrade evidence | Historical v1 and v2 hashes, original contract ID and retained records. |
| 02:15–02:35 | Stale artifact, recovery and CI | Capture a disposable v1 artifact mismatch, restore the v2 copy, then show the passing jobs. |
| 02:35–02:50 | Overview and closing title | Display `github.com/allan141/sertao-oracle-ai` and the team name. |

## Capture on Windows

Use a 1920 × 1080 screen capture with OBS Studio or Windows Snipping Tool. Open only the dashboard and the public evidence pages in the captured window. Hide bookmarks, notifications and the terminal. Prepare the dashboard from an ignored SQLite copy. Finish and close any token prompt before recording. Use the Testnet read views to record operations and the upgrade timeline. [Quick start](quick-start.md) · [Evidence index](evidence-index.md)

For the artifact transition, start the API against a disposable artifact copy configured by `CAATINGA_ARTIFACTS_PATH`. Extract the historical v1 artifact with `git show 5f53c8f:caatinga.artifacts.json`. Substitute it into the disposable path, refresh to show the mismatch and keep the local climate data visible, then restore the current public artifact. [Chromium validation sequence](dashboard.md#verify)

Record English audio in a quiet room or use the local English Windows voice. Export H.264 video and AAC audio in MP4, with the [English captions](demo-captions.en.srt) alongside it. Check the first and last seconds, readable UI labels, intelligible audio, timing under three minutes and absence of credentials. The allocated times are recording targets. Update captions if the edit changes spoken timing.
