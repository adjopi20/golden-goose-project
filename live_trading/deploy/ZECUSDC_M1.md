# ZECUSDC M1 - prepared infrastructure

Status: source prepared, disarmed. No collector/worker/notifier service has
been started, no broker request or Telegram message has been sent by this
preparation. CHECKPOINT-002 and the selected entry/exit/sizing remain unchanged.

## Pipeline and isolation

Existing single Binance public collector -> GG_EXEC_V1 JetStream subject
`exec.v1.binance.futures.ZECUSDC.trade` -> one isolated ZEC worker -> its own
SQLite journal. `utils/engine/deploy/market_feed/burst-binance.json` preserves
all previous symbols and adds ZECUSDC. Use that configuration through the
existing feed template's external `GG_BINANCE_FEED_CONFIG` binding. No second
Binance collector or exchange connection owner is introduced.

Worker: `zecusdc-m1.compose.yaml`, profile `zec-m1-prepared`, separate project
`golden-goose-zecusdc-m1`. Reuse the pinned v19 lifecycle and frozen NativeBurst
calculations. The preparation worker runs only on the internal market network,
without exchange credentials, signer, production acknowledgement or trading
env file. `--armed` is not supported and `execution_config(..., True)` fails.
The external account-settings JSON must contain exactly `allocation_usdc`
(positive approved amount) and `expected_account_uid` (numeric UID). No amount
or account has been approved by packaging; do not put settings in Git.

`ZEC_M1_PREPARED_STATE` is a dedicated preparation directory, not an existing
live journal directory. It must exist and be writable by UID1000. The settings
file is mounted read-only; missing bind paths are not created automatically.
The canonical journal basename is
`burst_zecusdc_24h_b_5m10m_rm_e24_baseline.sqlite`. One writer is enforced;
preexisting active sessions/orders/fills/funding cause preparation to refuse
startup. SIGTERM/interruption/failure closes handles, never sends CLOSE/cancel.
Do not reuse preparation state for the eventual funded activation.

Warmup requires24 complete reference1H candles plus the completed breakout
candle, causal flow history and fresh native aggTrades. The first source hour
is partial and excluded. The existing GG_EXEC_V1 retention is2H (also bounded
by256MiB); a restart outside retained coverage resets profile readiness and
requires rebuilding the missing history. It does not invent candles or enter
from historical/repaired confirmations. Durable broker cursor and journal
survive ordinary restart. Stopping the worker does not stop collector/notifier.

## Central notifier

Apply `zecusdc-m1.alerts.compose.yaml` only to the **existing central notifier
project**, together with `burst-alerts.compose.yaml`, using profile
`zec-m1-prepared-monitor`. Keep its existing Telegram env and durable alert
outbox; do not create another bot/chat or a duplicate notifier instance.
`ZEC_M1_ALERT_CONFIG` points at the absolute published
`zecusdc-m1-alerts.json`. It preserves every existing target and adds independent
process and fresh-feed heartbeat targets, read-only through `/observed-zec`.
Both begin only after their first actual heartbeat. A stopped worker/stale
feed then creates a technical alert after90s; the usual outbox reminders and
recovery apply. Backfill never fakes a fresh-feed heartbeat. Intentional
prepared mode does not produce repeated EXECUTOR_DISARMED warnings.

`zecusdc-m1-alerts.live.json` is the **future** lifecycle-monitor configuration,
not selected by the preparation template. It preserves other targets and adds
native order/protector/overlap/deadline/reconciliation checks for ZEC. At an
explicitly authorized activation, select it after the worker/account gates
have been implemented and verified. No Monte Carlo performance threshold is
invented: model-performance monitoring needs separately frozen calibration.

## Offline verification and Docker

From the canonical checkout:

```powershell
.\.venv\Scripts\python.exe -B -m live_trading.live_model.burst_breakout.zecusdc.strategy --describe
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_burst_zec_live.py tests/test_burst_zec_worker.py live_trading/tests/test_burst_zec_freeze.py live_trading/tests/test_zec_m1_infrastructure.py --basetemp=model_development/models/burst_breakout/runs/.tests-zec-m1-validation
```

Worker image uses existing `utils/engine/deploy/Dockerfile.burst-live`; its
conformance target includes ZEC lifecycle and worker transport/shutdown tests.
Collector and notifier retain their existing Dockerfiles. Runtime images run
as non-root, with read-only source filesystem, writable journals only, dropped
capabilities, bounded local logs and external network/state bindings. Compose
profiles prevent inclusion in an ordinary default startup.

Before any future build, use an exact published commit, not the dirty working
tree. Export with `git -c core.autocrlf=false archive COMMIT`, verify source
pins after extraction, record archive hash and build the conformance gate from
that exact source. Image tag/revision is that published commit. The existing
Dockerfile asserts CODE_VERSION and copies conformance-passed into the final
image. Do not bypass this gate or silently alter pinned shared engine files.
The collector/notifier images must likewise use the approved source revision.

This preparation validates Compose without starting containers. A Docker
Desktop daemon is not running locally, so image build/container health,
real JetStream, private account/venue and Telegram delivery remain unverified.
No service is enabled on this computer or server.

## Activation remains a separate stage

Require explicit deployment/arming permission, an approved real allocation,
verified account UID/symbol ownership and all peer reservations. Prepare a
fresh live journal/account config and native venue checks (tick/lot/notional,
10% partial at1R, initial POC/2R trailing, actual-fill+24H exit and restart).
Run the existing exact-commit deployment receipt gate and preserve all other
services. The current package deliberately cannot arm; no activation command
or live credential mount is included here.
