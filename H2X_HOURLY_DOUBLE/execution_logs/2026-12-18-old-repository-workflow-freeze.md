# Old Repository Workflow Freeze — 18 December 2026

- User direction: stop old work in the previous GitHub repository and keep H2X completely separate.
- Repository: manish91082-coder/aists-btcusdt-research-runner.
- Workflow files discovered and paused: 14/14.
- Pause method: each workflow trigger block now permits only a push to the unreachable branch `__paused_old_repository_2026_12_18__`.
- Normal main pushes, pull requests, schedule events and manual workflow dispatch no longer trigger the old workflows.
- H2X hourly market watch is included in the pause.
- Verification after the pause: all 14/14 files contain the pause marker, none contains schedule, workflow_dispatch or pull_request trigger blocks.
- GitHub Actions run list: 0 queued/in-progress runs at verification.
- No active run needed cancellation.
- Source files, data, workflow definitions and Git history preserved; no destructive delete.
- Intended new destination: manish91082-coder/h2x-hourly-double-binance (not yet created).
- Current GitHub connector did not expose repository creation or workflow-disable/cancel Actions endpoints; destination requires one-time owner action via GitHub UI.
- The existing H2X folder is archive-only until migration. No new development/snapshot collection should run here.
- No private Binance account access and no exchange orders.
