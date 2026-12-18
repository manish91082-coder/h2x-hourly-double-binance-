# H2X Candle Integrity Hardening — 18 December 2026

- Checkpoint: H2X-CP-0004.
- Scope: public market-data collector only; no trading or account access.
- Added UTC 1-minute open-time alignment validation.
- Added exact one-minute close-time validation.
- Added duplicate timestamp rejection.
- Added gap and out-of-order candle rejection.
- Added tests for each rejection case.
- Added H2X scheduled workflow file to push/pull_request smoke CI path filters.
- Added smoke assertions for the hourly workflow file, UTC cron expression, contents write permission and collector script reference.
- Previous successful baseline: H2X 11/11 tests and parent suite 48/48 in run 50206722229; docs sync run 50206916353 also succeeded.
- Current hardening commit: CI pending at time of log creation.
- No live market snapshot claimed, no private account access, no orders placed.
