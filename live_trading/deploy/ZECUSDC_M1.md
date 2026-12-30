# ZECUSDC M1 - prepared infrastructure

Status: default disarmed, not deployed to production. Local Docker build and
synthetic container tests are recorded below. No private Binance request,
real order or Telegram delivery has been performed by this preparation. CHECKPOINT-002 and the selected entry/exit/sizing remain unchanged.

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
env file. This public preparation mode rejects private options. A factory
arming request without explicit live_authorized=True still fails.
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

`zecusdc-m1-alerts.live.json` monitors the live journal and links M1 to
`burst-performance.json`. The 500 shuffled paths use the 189 closed trades
from CHECKPOINT-002, job ZECUSDC_aad915e3479316d7, seed 20260927. Starting
at 20 closed trades, the notifier compares current closed-equity drawdown and
the active losing streak with P99 limits from the shuffled maximum drawdown
and longest streak. Cumulative net loss does not trigger alerts or delay recovery.
Group all breached
metrics in one message per model/asset. While any breach persists, repeat no
more than once every 24 hours from the last warning delivery; send one RECOVERY
once all metrics are within their limits. A win resets the active streak.
After 189 trades it rolls over the most recent 189. The central outbox sends
performance alerts independently of technical alerts. The live journal supplies
actual fees and funding. See the [shared policy](README.md#burst-broker-audit-and-central-performance-alerts).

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

## Local image and container verification

Docker Desktop was started by owner request. Initial published source620afad
was exported and hash-verified before building; actual Docker conformance
passed367 tests/1 skip. A synthetic internal JetStream smoke passed native
collector transport, fresh feed, single-writer refusal, graceful SIGTERM,
restart with persisted consumer/cursor, real broker outage/recovery, read-only
notifier conditions/outbox and zero orders/fills/funding. The first smoke's
tmpfs archive export issue was fixed in the harness and the complete rerun
passed. Only scoped test resources were created and removed; images remain.

Repeat explicitly with `python tests/smoke_zec_m1_container.py --image IMAGE
--commit FULL_SHA --output model_development/models/burst_breakout/runs/UNIQUE`.
It refuses the wrong image revision, uses a private internal Docker network,
synthetic account12345, no real signing files, no published ports and no
Telegram delivery. It preserves its result/logs/SQLite proof under runs and
cleans only the uniquely prefixed resources it created. The live-capable
source release must be published and rebuilt/tested too; a read-only image
must never be used to manage an actual live position.

## Approved live policy and opt-in execution

Owner selected **main Futures account, initial virtual allocation100USDC,
ISOLATED, auto-add margin OFF, risk1% of own running equity**. Accounting stays
in the canonical ZEC journal. Fills, fees and symbol funding change its own
100-unit equity; another asset's P&L never changes that basis. Physical main
account collateral is shared through the existing CoordinatedAccount
admission/margin-reservation group and REST budget. Do not create a new group
for the same native main UID.

`zecusdc-m1.live.compose.yaml` provides opt-in profiles `zec-m1-preflight`
(GET-only, no order calls) and `zec-m1-live` (explicit --armed). Neither is a
default service. External main directory contains `zecusdc.json`, `api-key`,
and either `hmac-secret` or `ed25519.pem`/`passphrase`; never commit these.
ZEC_M1_SIGNING_METHOD selects hmac or ed25519. Runtime never changes account
mode, leverage, margin mode, transfers or wallets to make a check pass.

External zecusdc.json fields:

- account_profile: main; allocation_usdc:100.
- expected_account_uid: actual independently verified main UID.
- account_group: existing main REST/reservation group; it must equal
  BINANCE_REST_ACCOUNT and use the shared BINANCE_REST_BUDGET_DB.
- peer_journals: all other main-account symbol owners, mapped to database
  paths and frozen execution configs. Journal files share the main directory;
  their accounting remains separate. Same-symbol ownership is rejected.
- allow_live_execution: false for preparation/read-only preflight. Real
  execution requires literal true **and** --armed **and** the native production
  acknowledgement. Missing authorization/ACK/UID/group/ISOLATED blocks startup.

Preflight syncs time, compares UID before opening the journal, validates native
one-way/single-asset account mode, isolated/auto-add OFF, collateral and venue
filters, binds the existing group and runs the native entry guard under its
admission lock. It sends no orders. Preparation-marked/cursor journals cannot
be promoted. Use a fresh live journal100USDC. Active funded recovery uses its
existing journal/UID and is never forced flat just because a process stopped.
`--armed --manage-only` manages old exposure while blocking new entries.

## Remaining production gate

No production access, deployment or activation has occurred. Actual main UID,
wallet capacity, existing peer inventory and API permissions remain to be
verified on the authorized next step. Incumbent main workers must recognize
the ZEC peer too; stop rollout if their legacy registry cannot do so. Run the
existing exact-commit deployment receipt gate, preserving all other services.
Switch the central notifier to zecusdc-m1-alerts.live.json when activating.
Fresh profile/flow warmup still applies; symbol min quantities and margin can
skip a trade rather than exceed the approved risk/cap.

Do not roll an open funded ZEC position back to the old public-only image.
For a new first rollout without exposure, stopping the candidate is safe; if
exposure exists, use the same verified live image in manage-only mode and
preserve native protection/journal until an authorized recovery decision.
