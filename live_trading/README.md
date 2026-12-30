# Live trading

## Policy update � 2026-11-30

New live ADD orders are disabled across the portfolio. Existing ADD orders and
positions retain their reconciliation and exit lifecycle. Quiet ETH new entries
use fixed 1% current-equity price-to-stop risk, including initiative setups.
Fees, funding and stop fill slippage affect realized net loss. Historical policies
and receipts below describe earlier releases.


Seven registered submodels trade Binance USD-M Futures. BTC MVRV fixed 0/7 and
four-year P5/P95 share one signal-only service and send their own indicator
updates. Pre-NY ETH is retired from live. Research copies remain in
model_development/models.

| Binance account group | Trading workers | Collateral |
| --- | --- | --- |
| Burst | HYPEUSDT, INJUSDT, UNIUSDC | USDT and USDC |
| Quiet core | HYPEUSDT Stable, ETHUSDC Stable, UNIUSDC Stable | USDT and USDC |
| Quiet tail | HYPEUSDT Tail | USDT |

Each trading worker starts at 100 of its quote asset in its own geometric
ledger. Position risk follows the package, including initiative sizing where
applicable. Actual broker collateral, locked margin, leverage and exchange
filters cap order quantity. A strategy's equity changes only through its
own realized P&L, fees and funding. Funding the account does not rewrite
the strategy ledger.

One public market collector publishes through JetStream. One execution
container per strategy consumes its symbol and manages its native orders.
Strategies sharing a symbol use separate Futures accounts, which gives
each stop one owner. The notifier is a separate Compose project with no
trading credentials and uses read-only journal mounts. It can report a
worker or collector outage while the host and notifier remain up. An outage
of the host itself requires a watchdog outside that host.

From the project root, package import and verification are offline.

```python
from live_trading.live_model import load_model, verify_release
verify_release()
btc = load_model('btc_mvrv_fixed')
```

## Burst Breakout

The selected packages use one strategy and one pinned contract per asset.

| Asset package | Profile and flow | Exit | Filter | Base risk | Sizing policy |
| --- | --- | --- | --- | ---: | --- |
| `burst_breakout/hypeusdt` | B, 16H, 3m/12m | RM-E 48H | F P1 | 1.00% | Initiative 1.5x and one protected add up to 80% at +2R |
| `burst_breakout/injusdt` | B, 24H, 5m/10m | RM-E 48H | F P15 | 0.90% | Initiative 1.5x, single entry |
| `burst_breakout/uniusdc` | B, 12H, 1m/5m | RM-A 48H | F P10 | 1.00% | Initiative 1.5x, single entry |

The contracts pin the backtest source, model settings, sizing tags, engine
release and distinct journal identities. They journal the closed-window
efficiency score, threshold and intended risk at each confirmation. The
threshold uses the last 100 observed confirmations and begins filtering after
30. Replay can populate that history. Orders require a fresh confirmation.

Each live worker owns one symbol. HYPE and INJ use one USDT admission lock
and track realized P&L and fees in separate journals. Pending HYPE adds defer
new INJ entries until reconciliation. RM-E takes 10% at +1R and keeps the
initial POC stop until +2R. HYPE then allows one add on a fresh print after
the +1R stop is confirmed and TP1 has filled. The add uses the position's
existing native close-position stop and 48-hour deadline.

The existing `python -m live_trading.burst_runtime` supports shadow mode and
coordinated single-symbol execution. Compose and the notifier point to the new
journal names in the asset contracts. The journals for the previous versions
remain historical. Before cutting over, reconcile existing open positions,
exchange-native stops and account identity. Export any compatible journal
read-only with `--database <path> --report`.


## Quiet Breakout HYPEUSDT

The live registry declares `quiet_breakout_stable` and
`quiet_breakout_tail_dependent`. Both use the HYPEUSDT asset strategy.
Each variant's folder contains its pinned policy, execution identity, and
source backtest receipt reference.

```text
live_model/quiet_breakout/hypeusdt/
├── strategy.py
├── contract.json
├── stable/model_config.json
└── tail_dependent/model_config.json
```

| Variant | Profile | Entry filters | Exit |
| --- | --- | --- | --- |
| `stable` | 24 hourly candles | Volume P75 and path P5 | RM-E, 48h |
| `tail_dependent` | 16 hourly candles | Volume P75, stop distance P85 and path P5 | RM-A, 48h |

Both use a closed 1H breakout of the full profile range, 3m/12m static
flow confirmation and at most one entry per UTC day. Risk is 1% of
current allocation equity, or 1.5% when initiative confirms without
exhaustion. The 5× notional cap applies at either risk level.

Use `python -m live_trading.live_model.quiet_breakout.hypeusdt.strategy --help` for
the worker options. With the existing Burst live image, select the Quiet
module as the container entrypoint. Configure one variant per worker
with its own fresh journal and external USDT allocation and credentials.
The journals are `quiet_breakout_stable.sqlite` and
`quiet_breakout_tail_dependent_position_addition.sqlite`. In the coordinated portfolio, HYPE Stable and HYPE Tail use different
USD-M Futures accounts in one-way, single-asset mode with isolated margin
and auto-add off. Each can share collateral with a different-symbol worker. Use a separate directory for a
disarmed smoke journal. Use the existing read-only exchange preflight
before arming. A fresh journal warms up from the public feed and uses the
first 30 baseline confirmations to initialize the rolling filter history.

For `tail_dependent`, the P85 score is the absolute distance from the
confirmation close to the initial POC stop divided by the confirmation
close. The score must be at most the 85th percentile of prior confirmed
setups. The P5 score is the path efficiency over the 12-minute confirmation
window. It must be at least the 5th percentile. Each threshold uses the
prior 100 baseline confirmations, with the first 30 used for warm-up.
The same P85 cap is checked against the executable quote and the actual
average fill. Native order fills, fees and funding can differ from the
historical print replay.



## Quiet Breakout ETHUSDC

The live registry declares `quiet_breakout_ethusdc_stable` under
`live_model/quiet_breakout/ethusdc/`. Its pinned policy comes from
`ethusdc_combined_v01_p85_after`. The setup uses a 24H profile,
hourly breakout volume P75, static 3m/12m flow, stop distance P85,
path efficiency P5, and one entry per UTC day. Risk is 1% of current
allocation equity, or 1.5% for initiative without exhaustion. The
notional cap is 5× equity. RM-E takes 10% at +1R, holds the POC stop
until +2R, and applies the shared trailing ladder. Full exit is due
24 hours after the first fill.

Use `python -m live_trading.live_model.quiet_breakout.ethusdc.strategy --help`
for the worker options. Select this module as the entrypoint in the
existing Burst live image. Configure `--allocation-usdc`, the external
Ed25519 credentials and a fresh `quiet_breakout_ethusdc_stable.sqlite`
journal. The dedicated Binance USD-M Futures account uses one-way,
single-asset mode and isolated margin with auto-add off. Run the
read-only exchange preflight before arming. In the coordinated portfolio ETHUSDC runs on the Quiet core account. Keep shadow journals in a
separate directory. The package is prepared offline.

## Quiet Breakout live portfolio selection

| Submodel | Tags | Journal |
| --- | --- | --- |
| ETHUSDC Stable | `stabil` | `quiet_breakout_ethusdc_stable.sqlite` |
| HYPEUSDT Stable | `stabil` | `quiet_breakout_stable.sqlite` |
| HYPEUSDT Tail Dependent | `tail_dependent`, `position_addition` | `quiet_breakout_tail_dependent_position_addition.sqlite` |
| UNIUSDC Stable | `stabil`, `position_addition` | `quiet_breakout_uniusdc_stable_position_addition.sqlite` |

The tags record the selected variant. UNI with addition had four positive
quarters out of five in the development replay. Both addition variants
pin the completed replay for that policy. UNI uses profile 16H, volume
P75, flow 1m/5m, path P5, stop distance P85, RM-E and full exit 48h.
Initial sizing is 1% of allocation equity or 1.5% for initiative without
exhaustion.

An add is eligible when the stop first locks at least +1R after a move of
at least +2R. The worker waits for a later fresh print, confirms the native
close-position stop and current position, and sizes one market add from
the executable quote. Quantity is capped at 80% of original quantity,
80% of original initial price risk and remaining notional and margin.
UNI requires its original TP1 to be filled. Both legs use one native
close-position stop and one exit clock. The live worker polls and
reconciles exchange orders, so its fill timing can differ from the
research next-print replay. If a fill breaches the planned cap, the
worker requests a reduce-only close of the position.

For HYPE use the existing worker with `--variant tail_dependent`. For UNI
use `python -m live_trading.live_model.quiet_breakout.uniusdc.strategy --help`.
The coordinated portfolio uses the account groups listed above and a fresh
external journal per worker. The legacy standalone command uses a dedicated
account. See the deployment README for the coordinated entry point.


## Prepared ETHUSDC Volume Profile CHECKPOINT-006 - 2026-12-26

The local package `mr_volume_profile_ethusdc_checkpoint_006` uses engine v19.
The external account settings must supply an expected Binance UID distinct from
Quiet ETH in quiet-core. Use the shared portfolio UID registry and a fresh
`mr_volume_profile_ethusdc_checkpoint_006.sqlite` journal. For shared collateral,
configure the same named account group, REST budget and reciprocal peer journals.
The proposed journal starts at 100 USDC with 1% price-to-stop risk, 4 bps per
side for planning and a 5x leverage cap. Use actual commissions and funding
for accounting. Run `python -m live_trading.live_model.mean_reversion_by_volume_profile.ethusdc.strategy --help`
for worker arguments. This package is prepared offline.

The previous NY profile uses 50 bins and 70% VA. An outside or boundary open
selects the favored edge. The first touch must have at least 0.5% distance to POC
and TP/ATR14 in [0.5, 3) using the last closed 1H bar. Retry after filter rejection
requires 60 minutes and a fresh touch from inside VA. One trade per session.
The worker uses a market entry, full reduce-only POC limit, native SL at RR1.2
from actual fill VWAP and a next NY09:30 deadline. Quote and fill checks reuse
the signal ATR. Verify the full previous profile, ATR seed and venue constraints
before activation. Existing runtime freshness limit is 10 seconds.

## Prepared BNBUSDC Volume Profile CHECKPOINT-003 - 2026-12-20

Current BNB selection is mr_volume_profile_bnbusdc_checkpoint_003 at
live_trading/live_model/mean_reversion_by_volume_profile/bnbusdc/.
The owner superseded research CHECKPOINT-002 with CHECKPOINT-003. The package
is registered for offline loading with its own worker, contract, fresh SQLite
journal and v18 engine pin. It is prepared locally.

Approved allocation starts at100USDC and compounds its own reconciled realized
fills, commissions and funding. Price-to-stop risk is1.2% of its journal equity.
Actual collateral, venue limits and configured leverage<=5 cap sizing. Shared
accounts use the existing CoordinatedBurstAccount admission lock and external
peer journals. Pool balance does not replace this model's own sizing equity.
External settings supply native account UID, group and peer configurations.
One account/symbol has one writer.

Policy is previous NY09:30 profile,50 bins/VA70%, both/first/first_touch/on_setup,
>=2% AND >=2 Wilder ATR14 completed UTC1H, RR1.2. Filter rejection retries after
60min and inside-VA rearm. One filled position consumes the NY session slot.
TP is a full reduce-only LIMIT at frozen POC. Entry is market, with native
CONTRACT_PRICE stop finalized from reconciled fill VWAP. Partial-fill stop
adjustments retain the confirmed quantity guard through close-position stop
replacement. A rejected fixed-stop replacement or TP exits under protection.
Deadline is next NY09:30 and survives restart. Tick rounding and native fills
can differ from historical crossing-print fills.

The worker adopts the existing runtime's10-second live-event freshness as a
transport preparation assumption. Stale/repaired valid candidates consume the
session opportunity without sending an order. Wilder state persists and resets
after gaps. Start-up requires a complete previous NY profile and sufficient
consecutive completed-hour history. The live seed origin follows observed
bootstrap history; research used a fixed earlier origin. Bootstrap and
near-threshold feature parity require checking before arming. Actual fills,
fees and funding own accounting;4bps/sisi is the declared planning assumption.

Run python -m live_trading.live_model.mean_reversion_by_volume_profile.bnbusdc.strategy --help
for worker options. --database must have the canonical filename
mr_volume_profile_bnbusdc_checkpoint_003.sqlite. --account-settings is external
JSON with expected_account_uid, optional account_group and peer_journals mapping
peer symbols to their external database and frozen config. Credentials stay
external. Existing NATS or public stream supplies market events. Read-only
--preflight and --armed are separately authorized stages. No broker request,
testnet run, service, account or deployment was activated by preparation.

Selected Backtest used1000USDC/1% risk:94trades, return16.095855%, closedDD4.752989%.
The live allocation has the approved100USDC/1.2% policy.


## Prepared INJUSDT Volume Profile CHECKPOINT-004 - 2026-12-20

Current selection mr_volume_profile_injusdt_checkpoint_004 supersedes research
001. Package at live_trading/live_model/mean_reversion_by_volume_profile/injusdt
pins its v18 engine and selected research receipt. Allocation starts100USDT and
compounds own journal fills, fees and funding. Price-to-stop risk1%, fee planning
5bps/sisi, max5 leverage from the selected research settings. Actual collateral,
venue minimum/maximum and notional cap constrain quantity. No new ADD.

Use previous NY profile (50 bins, VA70%), inside open, boundary on open side of
POC, first touch, next distinct aggTrade ID (same millisecond permitted).
Entry market, frozen full POC reduce-only LIMIT, native SL based on actual fill
VWAP at RR1.2, next NY09:30 deadline. All optional filters and retry Off. One
candidate/filled trade per NY session. Ten-second freshness follows the existing
runtime. Live prints/fills and tick rounding differ from the historical replay.
No hourly ATR/EMA warmup. Require a full valid previous NY profile, current
opening print and chronological continuous feed. Repaired/stale entries skipped.

Use worker module `python -m live_trading.live_model.mean_reversion_by_volume_profile.injusdt.strategy --help`.
Canonical journal is mr_volume_profile_injusdt_checkpoint_004.sqlite. External
account JSON provides expected_account_uid and optional account_group/peer_journals
using the same format as BNB above. **Existing Burst INJUSDT must have a distinct
account UID.** The package rejects the burst group and its UID when present in
the common portfolio registry. Deployment must verify the account ownership
and peer-journal configuration. Broker/venue checks and source publication are
pending; locally prepared, no activation.

## Prepared LTCUSDC Volume Profile CHECKPOINT-005 - 2026-12-21

Current selection mr_volume_profile_ltcusdc_checkpoint_005 (LTCUSDC_0002).
Package: `live_trading/live_model/mean_reversion_by_volume_profile/ltcusdc/`.
Fresh journal100USDC, 1.2% price-to-stop risk of own equity, fee4bps/side,
max5 leverage, no ADD. Native full POC reduce-only LIMIT, stop mirrored from
actual fill VWAP, next NY09:30 deadline. Prior NY24h profile, 50 bins/VA70%;
aggTrades outside-inclusive/favored/first_touch/on_setup, min1%, RR1, retry
60min after failed filter and inside-VA rearm, max one filled trade/session.
All optional filters Off. Ten-second freshness uses existing runtime; complete
previous profile and continuous chronological feed required.

Worker: `python -m live_trading.live_model.mean_reversion_by_volume_profile.ltcusdc.strategy --help`.
Journal: mr_volume_profile_ltcusdc_checkpoint_005.sqlite. External account JSON
provides expected_account_uid and optional account_group/peer_journals in the
BNB format above. Account/peer ownership, feed bootstrap, venue conformance and
exact-commit deployment pending. Local preparation only.

## Prepared ZECUSDC Burst M1 baseline - CHECKPOINT-002

Package `live_trading/live_model/burst_breakout/zecusdc`, registry ID
`burst_zecusdc_24h_b_5m10m_rm_e24_baseline`. B24H/Static5m10m/POC/RM-E24,
1% of own geometric journal equity, no filters/initiative boost/ADD. Owner
approved main Futures account, starting100USDC and ISOLATED/auto-add OFF.
Checkpoint/research evidence and shared v19 engine bytes remain unchanged.

`--describe` is offline; `--worker` is public/disarmed preparation with no
credentials. Explicit `--preflight` performs read-only private checks. Manual
`--armed` requires external allow_live_execution=true, Binance acknowledgement,
verified main UID/REST group/peer coordination and native ISOLATED guards.
Fresh funded journals never promote preparation state. SIGTERM/failure never
sends CLOSE; manage-only can retain exit/protection while pausing new entries.

[Runbook](deploy/ZECUSDC_M1.md) defines opt-in prepared/preflight/live profiles,
external HMAC/Ed25519 paths, shared main margin reservations, collector and
central notifier. No production deployment or activation has occurred.
Local Docker image620afad passed367 conformance tests/1 skip and the complete
synthetic JetStream/restart/outage/read-only-notifier smoke. The live-capable
source is separately pinned/published and must pass its final build/smoke too.
See SESSION_LOG and local model runs for the exact resulting image/evidence.
