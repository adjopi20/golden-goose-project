# Deployment sources

Shared build templates and the public-feed Compose template are in
`utils/engine/deploy/`; the collector Dockerfile is beside its shared sources.
Historical model-specific templates remain with their declared legacy model.
Account configuration, persistent volumes and credentials remain operationally
separate. No image build, service activation, server migration or deployment occurred.

## Burst broker audit and central performance alerts

The Binance audit service uses GET-only account access. It writes its own
`binance-broker-audit.sqlite` and records native fills, orders, conditional
orders, income and observed account position/order snapshots. The watcher
queries overlapping history windows and stores exchange payloads by native
ID. This provides the states observed at each poll within Binance`s history
retention. SQLite retains those observations after Binance expires them.

Run the module `utils.engine.monitoring.binance_audit` with `--report`,
`--database <archive>`, and a `--journal <path>` per execution journal to
compare native fills with journal records. The report links exchange/client
order IDs and identifies fills outside the journal or differences in native
values. It leaves the trading journals intact. Keep the archive and account
credentials on the server.

The central notifier matches the live monitor's twelve model contracts to the Monte Carlo baselines
in `burst-performance.json`. Starting at 20 reconciled closed trades, all twelve
models alert only above P99. Live metrics are current closed-equity drawdown
from its peak and the active losing streak. Returns use
each trade`s net P&L including fills, fees and
funding divided by the strategy's own equity at entry. The simulated and live horizons
match by closed trade count. Above the source horizon, the monitor uses the
most recent source-length history. P99 limits retain the shuffled maximum
drawdown and longest losing streak as the accepted envelopes;
live drawdown and streak do not retain a recovered historical maximum.
Equality with a limit is quiet. A win resets the active streak; drawdown clears
its breach once current drawdown is at or below its limit. Partial improvement
above a limit still qualifies for reminders. Cumulative net loss does not trigger
alerts or delay recovery; its historical baseline fields are unused by the notifier.

All breached metrics are combined in one performance message per model/asset.
While any breach persists, remind at most once per 24 hours from the last warning
delivery, including across restarts and separate episodes. Reminders use the
latest breached metrics. Send one RECOVERY once all metrics return within P99;
recovery is not subject to the warning cooldown. Failed reads never imply recovery.
The durable outbox retains one pending warning with refreshed metrics during
delivery outages. Old per-metric mean-based conditions are retired without
manufacturing recovery messages, and their delivered warnings count toward the
same daily limit. Technical alerts and BTC MVRV signals keep their own rules.
A threshold crossing sends an alert only.

### Live deployment notification contract

Every execution-model live deployment must join the existing central notifier
and follow the shared P99 policy above. BTC MVRV's signal-only notifications
remain exempt. Bind each model/asset's independent journal through a read-only
mount, verify its identity and `performance_contract`, and supply a pinned
Monte Carlo profile for that selected model and live risk configuration.
Starting at 20 closed trades, compare current closed-equity drawdown and the
active losing streak against P99 maximum drawdown and longest-streak limits.
Cumulative net loss is not an alert metric. Group breaches per model/asset,
remind no more than once per 24 hours while any breach persists, and send one
RECOVERY once both metrics are within their limits. Preserve technical alerts,
the Telegram destination, monitor identity and durable outbox.

For a notifier-only policy update, replace only `ops-alerts` using the verified
published source commit and existing external environment/mounts. Verify all
current model subscriptions and baseline profiles, read access as the actual
runtime UID, warning/reminder/recovery behavior with synthetic journals, and
preservation of every worker/collector container. Add the same notification
checks when promoting another execution model; do not create a second notifier.

All profiles retain their pinned source hashes, 500 shuffles and seed 20260927.
Burst/Quiet/ZEC returns are closed-trade net P&L divided by equity before entry,
ordered by exit time; Daily MR uses pinned net R times its declared live risk.
P99 is the 0.99 quantile of the same per-prefix Monte Carlo metrics used for
the existing mean/P95 bands. Adding P99 to the eight older profiles reproduced
their existing bands first; research ledgers and pins are unchanged.


ORDER_UNRESOLVED means a send, query or cancel needs reconciliation.
STOP_REPLACEMENT_REJECTED identifies a rejected trailing update and points
to the current protector and venue reason in the journal. Inspect the
worker's STOP rows and Binance algo orders by client ID before making any
manual change. An open session with an active guard stop can be recovered
by the same worker and journal. During rollout or rollback, keep that worker
on a version that understands guarded replacement until the session is
reconciled. A native stop can remain active while the worker is restarted.


### Rolling VP INJUSDT

Use [the INJ overlay](rolling-vp-inj.compose.yaml) with the existing
`hype-burst.compose.yaml`. The opt-in `rolling-vp-inj` profile starts the new
workers disarmed. Use the same portfolio state and REST budget as the Quiet
workers. Each existing Quiet secrets directory needs an external
`rolling-vp.json` with `account_group`, `expected_account_uid` and `rolling_vp_id`.
For INJ alone, bind `quiet-core` to `mr_rolling_vp_inj_2_injusdt` and `quiet-tail`
to `mr_rolling_vp_inj_3_injusdt`. Keep Quiet Tail in manage-only mode.

Use [the notifier overlay](rolling-vp.alerts.compose.yaml) after the Daily MR
overlay with `ROLLING_VP_STATE` pointing to the same directory as
`HYPE_BURST_STATE`. Check both journal identities and the current P99 profiles
before activation. Each incumbent must publish a fresh matching peer roster.
The Rolling VP entry guard checks these heartbeats at admission. Existing positions
retain their reconciliation and exit path during peer outages. Require 24
complete hourly candles and fresh prints for entry. Verify UID, isolated 5×,
auto-add off, equity, collateral and ownership again at preflight.

### Rolling VP BTCUSDC

For all four variants, add [the BTC overlay](rolling-vp-btc.compose.yaml) to
the INJ stack and use [the ZEC overlay](rolling-vp-zec.compose.yaml) with the
existing ZEC live project. Keep the main-account ZEC authorization and existing
live journal. Keep Burst INJ in manage-only mode. Confirm the signing method
and the shared journal path for the main account before replacing workers.
The BTC profile starts disarmed. The collector must publish fresh BTCUSDC
aggregate trades before warm-up. Preserve its journal and existing subjects.

Each group uses its own external `rolling-vp.json` with the verified
`expected_account_uid`, `account_group` and a `rolling_vp_ids` array.
Use both IDs on `quiet-core` so that every worker there sees the same roster.

- `quiet-core` uses `mr_rolling_vp_btc_1_btcusdc` and `mr_rolling_vp_inj_2_injusdt`.
- `quiet-tail` uses `mr_rolling_vp_inj_3_injusdt`.
- `burst` uses `mr_rolling_vp_btc_2_btcusdc`.

Check the four journal identities and all incumbent roster heartbeats before
arming. The central notifier candidate includes 20 targets and 16 profiles.
Use the verified BTC replay and retain the historical pins in the contract.

## Release order and secrets

Use the reviewed GitHub `main` exact published commit as the Biznet build input.
The root AGENTS.md defines what belongs in the staged tree. Verify the package
pins, tests and resolved Compose structure before push. Tag container images
with the published commit. Keep the notifier
project separate from the market and trading projects so stopping the
trading stack leaves the notifier up.

### Efficient release (default)

This is the default for agents and operators; the safety gate below still
applies. Existing authorization and account choices persist across turns.

1. Set scope once: prepare, build/test, deploy, or arm. Collect only missing
   account/allocation facts early. Complete the requested worker, CLI,
   collector/notifier wiring, settings schema and Docker source **before**
   publishing/building. Do not add optional features during rollout.
2. Reuse the current package, verified image and receipts. Check machine
   evidence before repeating a stage; an old narrative status alone does not
   prove that a build/test is unfinished. PASS may be reused only when the
   effective runtime, engine pin, dependencies/base image, configuration,
   relevant test inputs/command and platform match. Unknown evidence requires
   the affected checks, never an invented PASS.
3. During development run only affected tests. Run the final image's required
   conformance gate once, then the relevant container smoke once. A failure or
   functional change reopens the affected checks. Do not run the full shared
   suite again on the host, in a copied context and inside the same image
   without a specific unresolved concern.
4. Publish one reviewed source-only candidate, export it once, and build one
   final image with normal Docker layer caching. Keep dependency installation
   independent of CODE_VERSION; attach revision metadata to the final stage.
   Do not use --no-cache without a reason. Keep an already verified image's
   original source commit/digest; never relabel it as a newer commit.
5. For rollout, perform fresh target preflight/reconciliation, replace only
   named services, and confirm their runtime/health and preserved services.
   Actual UID/ownership, positions/orders, native protection and journal state
   cannot be inferred from historical or synthetic test results.
6. Reuse the existing machine receipts/logs for preflight/post attempts and
   keep one short SESSION_LOG unit updated. Change BRIEF/HANDOFF only when
   their status changes; no new Markdown report per command/test. Report the
   outcome and actual blocker briefly. Do approved work without asking again;
   request approval only for an operation not already authorized.

| Change | Checks to select |
| --- | --- |
| Same verified image/pins | Identity/config check, fresh broker/state preflight and short post-rollout smoke; no historical suite/build rerun. |
| Model/config change | Relevant model/parity/risk checks, one final conformance gate and targeted smoke. |
| Execution/transport/order semantics change | Relevant shared lifecycle regression plus final conformance and corresponding failure/recovery smoke. |
| Documentation/status only | Link/diff checks; no image rebuild, market replay or service restart. |

Do not skip the required conformance gate for a genuinely new executable
input. Matching Docker-cached layers/evidence are useful; weakening tests,
changing engine pins silently or bypassing FAIL/UNVERIFIED is not permitted.

### Deployment receipt and scope gate

Use `utils/engine/operations/deployment_receipt.py` for one JSON receipt per
attempt, saved outside the source/build tree (for example in the existing
operator reports directory). It records an allowlist of evidence and returns
`PASS`, `FAIL`, or `UNVERIFIED`. Its nonzero exit on `FAIL` or `UNVERIFIED`
blocks a new replacement; a read-only audit only reports the finding. Keep
failed attempt receipts and use a new filename for each retry. The receipt is
an operational audit trail, not independent cryptographic attestation.
Invoke `python -m utils.engine.operations.deployment_receipt PLAN.json
EVIDENCE.json /home/OPERATOR/reports/deploy/ATTEMPT.json`; the sanitized
`PLAN.json` and `EVIDENCE.json` live outside the release tree too. The complete
offline example of their fields is `tests/test_deployment_receipt.py::fixture`.
The helper checks the model ID against `live_model/release.json` and the
corresponding pinned contract; ETH and legacy ADD requirements come from that
contract, not an extra policy registry. It does not call Docker or Binance.
Collect the allowlisted inputs before invoking it, and retain the test logs.

Use one target per attempt. For the Rolling VP rollout, set `kind` on the target
as follows.

- For `binance-collector` or `ops-alerts`, use `service` with the actual
  baseline image and configuration. Use `service_configuration_id(service)`
  for the new configuration ID. Verify the mounted files against the archive
  and set `configuration_verified` on the candidate. Omit `model_id`.
- For a first disarmed Rolling VP start, use `new_worker` with the registered
  model ID. Preserve the whole existing roster. Verify the service and journal
  are absent before starting. Record the candidate's `journal_absent`, `journal`,
  `account_group` and pinned variant identity. Use `rollback_action` and
  `rollback.action` set to `stop_disarmed`. Keep the journal on rollback.
  Post checks must include the actual runtime hashes and flags.
- For an existing service with an approved command or mount change, record the
  original hash in `baseline_command_sha256` or `baseline_mounts_sha256`
  alongside the expected candidate hash. Keep the original image and state
  compatibility checks.

Before a build, record the full SHA returned by `git ls-remote origin
refs/heads/main` and require it to equal the approved commit. Fetch that
commit, verify its Git tree (`git rev-parse COMMIT^{tree}`), then make an archive
with `git archive COMMIT`; record the archive SHA-256. Extract it into an empty
release directory and build **from that extracted archive**, with no source
edits after verification. A directory merely named after a commit, its `.git`
presence or absence, and an image revision label alone do not prove build
input. Run `verify_model`/`verify_release` and the existing offline conformance
gate against that input. Record each test command, result and sanitized log
reference. Record the built image's local ID from `docker image inspect` and
its tag; record `RepoDigest` only if available. A local image ID is not a
registry manifest digest. An image with no `RepoDigest` is valid if its
container image ID matches the built image ID. Never insert the final image
digest or receipt hash back into the image.

The per-attempt plan names **only** the intended services and why they change,
their expected image/configuration IDs, and every service to preserve with its
baseline image/configuration ID. Record the Compose project and ordered `-f`
files with hashes of non-secret source inputs. Run `docker compose ... config
--quiet`; do not save raw `docker compose config` output, interpolated env, or
raw `docker inspect`. Extract only allowlisted image ID, container ID, selected
command/mount/port identity, armed/manage-only flags, and configuration ID.
For the Docker part, pipe `docker inspect CONTAINER` directly to
`python -m utils.engine.operations.deployment_receipt --select-container`;
it emits only selected fields and hashes, without writing raw inspect or env.
Join configuration ID and model policy evidence from the verified model and
account journal separately. Do not pipe raw `docker compose config` into a
report.
Capture the configuration ID from the model contract/journal binding and
verify it against the candidate image. The JSON helper checks these identities
and the preserved service set. Its supplied checks must be backed by the
existing package verification and behavior tests; operator-supplied JSON alone
does not prove the model policy.

For ETH Quiet, verify actual equity-based stop risk `Decimal("0.01")` with
initiative multiplier `1.0`; the venue symbol may differ from the package
directory name. For the Burst/Quiet variants that previously supported ADD,
verify the existing no-new-ADD test and retained recovery of historical ADD.
Keep the other model multipliers. Check effective `--armed` / `--manage-only`,
command, mounts and published ports against the approved plan, and verify
there is one execution writer per account/symbol. The shared portfolio
registration rejects duplicate owners; also inspect the actual Compose
service/account mapping. Recreate only named targets with `up -d --no-deps
SERVICE`; confirm preserved services keep the same container and image IDs.
Mixed-image fleets are valid. Do not rebuild unrelated services merely to
make their tags equal.
Supply `writer_groups` from the actual account/symbol ownership inventory,
using opaque group keys and counts; do not store account UID. A count other
than one fails preflight.
List every active service in the affected Compose project in the baseline
roster, and assign each to `targets` or `preserve`; an omitted service fails
the scope check. The candidate's `command_sha256`, `mounts_sha256`, and
`ports_sha256` are hashes of canonical allowlisted effective fields, compared
to both the approved plan and actual baseline values. Include the exact image configuration ID,
`verify_model` result inside the candidate, and relevant behavior-test result.
For a post-rollout receipt, add allowlisted runtime IDs so an unintended
recreate is visible. Keep separate preflight and post attempt files.

Before any rollback, confirm the old image understands the current journal,
schema, configuration ID and committed fills. An old DB backup must not replace
a journal that has since accepted fills. Do not return silently to new ADD or
ETH 1.5% risk. If compatibility is unproved, mark rollback `UNVERIFIED` and
stop the rollback plan for explicit recovery. Health alone does not prove the
next order lifecycle; if none occurred, record `belum terobservasi`. For the
two HYPE Quiet external closes, retain broker position/order/fill evidence,
idempotent external fill records, `external/unclassified` provenance, terminal
`CLOSED / external_close_observed` lifecycle, resolved accounting, and natural
alert recovery. Never reset the journal or manually clear errors for a pass.

The existing Burst secret directory supplies HYPE_BURST_SECRETS. Create
two directories on Biznet for the new account groups.

- QUIET_CORE_SECRETS points to
  /home/adjopi20/.config/golden-goose/quiet-core/futures
- QUIET_TAIL_SECRETS points to
  /home/adjopi20/.config/golden-goose/quiet-tail/futures

Quiet directories hold api-key and hmac-secret as separate plain-text files.
Enter their values directly on Biznet. The Burst profile uses api-key,
ed25519.pem and passphrase. Docker mounts credentials read-only under
/run/account-secrets. Use UID 1000 ownership, directory mode 0700 and file
mode 0600. Give each Binance key Futures permission and restrict it to the
Biznet egress IP. Keep one-way and single-asset mode, and isolated margin with
auto-add disabled on each assigned symbol. Fund each group only with the
collateral needed for its assets. The workers check distinct native
account UIDs and use their own virtual 100-unit starting balances. The
first UID bind for the existing Burst group uses a previously bound Burst
journal and its matching API key.

Enable the burst, quiet-core and quiet-tail Compose profiles independently
as their accounts pass preflight. Run the matching worker with --preflight
instead of --armed to check the broker settings without sending orders.
A fresh worker needs native market warmup before a signal can become eligible.
Start BTC MVRV via its own signal-monitor Compose template and signal volume.

## BTC MVRV signal recovery — 2026-11-19

This candidate changes the operational BTC strategy and shared MVRV notifier.
Its BTC contract selects shared_engine_20261119_v11. Use the candidate image
only for the BTC signal service. The seven Futures workers keep their current
images and contracts. Existing historical manifest hashes remain immutable.

For a separately approved rollout:

1. Publish the verified source commit, build the exact revision with
   utils/engine/deploy/Dockerfile.burst-live and CODE_VERSION, and verify
   utils.model_registry.verify_model for
   live_trading/live_model/btc_mvrv/strategy.py inside the isolated image.
   The local regression command is
   `python -m pytest tests/test_btc_mvrv_signal_monitor.py tests/test_ops_alerts.py`.
2. Inspect the running BTC container's Compose project, files and external
   environment source. Confirm btc-mvrv-signals and the existing named volume
   btc-mvrv-signals_signal_data at /data. Keep the original image and environment
   reference. Take a consistent SQLite online backup of signals.sqlite to an
   external backup location, including all history, vintages, decisions, meta
   and queued outbox entries. A plain copy of a live WAL database is insufficient.
3. Before cutover, run the candidate's `once` against a disposable copy of that
   backup with TELEGRAM_ENABLED=false. This explicitly checks the actual latest
   Coin Metrics input and may update the disposable copy. Confirm a fresh data
   date, retained historical values and archived incoming data. A remaining
   material revision requires review before proceeding.
4. Select the new image through HYPE_BURST_IMAGE in the existing external
   configuration. Reuse
   model_development/models/bitcoin_onchain_cycles/live_mvrv/compose.signal-monitor.yaml
   with the verified existing project name. Recreate only btc-mvrv-signals with
   `up -d --no-deps btc-mvrv-signals`. Retain its signal_data volume and existing
   Telegram token/chat settings. Keep a single monitor writer on that volume.
5. Observe report/health and read notification_error after the hourly data
   attempt and minute delivery retries. Check last_data_date, error clearance,
   expected supersession of old error/status entries and confirmed delivery of
   the newest queued message. Retained delivered rows are normal. Outbox history
   is not deleted during recovery. If Telegram remains at HTTP_502 or a transport
   category, inspect server connectivity before claiming recovery. Token changes
   and test messages require their own explicit instruction.

Rollback selects the previous BTC image on the same project and volume after
stopping the candidate writer. The schema and strategy configuration remain
compatible. Preserve the candidate's database and archive evidence. Rolling back
also restores the old narrow tolerance, which can reintroduce the data error.


## ADD fill reconciliation — 2026-11-15

The shared engine now derives ENTRY and ADD execution prices from the journal's
Binance trade fills, matched by order and session. A complete quantity must match
executedQty before the weighted price is used for addition-risk checks or shared
margin reservation. A missing avgPrice in a FILLED submission response is not an
execution failure. Reuse existing fills on restart; never resubmit a terminal ADD.
Incomplete ADD fills defer new shared-account admission. Native stop reconciliation,
trailing updates for a terminal ADD, and time/flat exits remain available while
fill history catches up. No quote price or zero-price fallback is permitted.

Offline regression includes all three ADD variants in both directions, persisted
response recovery without avgPrice, weighted partial fills, incomplete peer margin,
late fill history, and native protection through time exit. Existing order-race,
rejection, lost-acknowledgement and stop-replacement regression remains required.
The legacy paper package pin failures in test_frozen_models also reproduce on the
unmodified e30af19 baseline; they are outside this seven-model live release.


## Shared Binance REST budget: rollout and rollback

The portfolio Compose template and the Binance collector template require
`GG_BINANCE_REST_BUDGET_DIR` to point to the **same local, persistent** Linux
host directory. Set `GG_BINANCE_REST_GID` (default 19901) consistently. With all
services off this path initially, provision a setgid directory (mode 2770,
group = shared numeric GID) and an empty `binance.sqlite` file (0660, same
group). Verify both container users (worker UID 1000; collector UID 10001)
can create SQLite sidecars and update the file. Do not truncate an existing DB.
Do not use NFS or independent volumes. Do not run out-of-band Binance REST
tools on this host during cutover unless they use this file. A second egress
host would need a different coordinator design.

Reservations use SQLite rollback journaling. A write may wait up to 125 ms
for a lock per attempt. No lock spans HTTP. A restart or crash retains
committed reservations and venue cooldowns. Unanswered attempts keep a 30s
timeout allowance on top of their rolling window. A missing database,
contention timeout, or conflicting configuration defers admission before HTTP.
A response write retries once for SQLite contention. If it still fails, the
client retains the update and must persist it before sending another request.
This includes the original expiry from any venue cooldown. A cooldown that
never reached shared storage cannot inform peers. Check the SQLite error code
and timing in the logs and verify venue state during a storage outage.
Native accepted stops are held at Binance throughout.

Set the same `GG_BINANCE_REST_FUTURES_1M` in both Compose projects; a new
database defaults to 1920, with 1344 available to background work. If changing
caps later, coordinate all clients and update `rest_config` in place with
clients stopped and positions safely protected; retain cooldown and reservations.
The metrics table keeps roughly 24h by UTC minute/service/method/endpoint:
`reserved` count and weight, header maxima, `http_429`/`http_418`, transport
unknown, cooldown and deferral count/wait. `reserved` can include a crashed
attempt before it reached the wire. `http_*` is an observed response. Metrics
are buffered and written separately every five seconds while the client is
active. A process restart can lose an unflushed batch. Only the route and
configured worker labels are recorded.

1. Review and publish the exact commit; build from it and verify all package
   pins, rendered Compose mounts, UID/GID access, and coordinator behavior
   without trading. Save original image digests and configuration. Inventory
   existing positions, native stop (including guard/child state), pending orders
   and account identity read-only. Do not cut over a lane with an unresolved
   mutation, a stop replacement in flight, or an imminent time exit without
   resolving it under the current version first.
2. Pause/replace the old audits first to relieve background load; keep
   monitor and native stops running. Roll the collector without dropping
   its volume or NATS checkpoints; check that coverage is fresh. Canary one
   worker at a time with `--armed --manage-only`, the same journal and account,
   never two writers for a symbol. Confirm the exact native position, protector,
   fill attribution and exit timer before moving to peers. Mixed old/new
   versions cannot share the local counter, so keep audit load off and watch
   venue headers and 429 during this short period.
3. Once seven lanes and the collector reconcile, restore audits with the
   new heartbeat/freshness config and deploy the matching monitor config.
   Check operation for several venue minutes, including DB deferrals,
   `CAPTURE_STALE`, `RECONCILIATION_STALE`, unconfirmed stops and header
   headroom. Remove `--manage-only` only after current coverage, no unknown
   mutations and operator review. The original setup deadlines remain in force.
4. Roll back a failing lane one at a time to its saved **b901f9c** image
   (contains the ADD fix) and exact original command/mounts. Quiesce the
   replacement writer, keep and reconcile the latest journal/position/STOPs,
   and verify the old worker actually takes over. Keep the low-priority audits
   paused if the old image would overload the IP. Restore the old monitor
   config when restoring old audits. Never reset/relabel account data, replay
   pending POSTs, or cancel existing protective stops just to roll back.
   If still banned or protection is unclear, native protection alone is not
   evidence that a timed or manual exit is available; follow operator recovery.

## Private stream market-order read pilot

The coordinated portfolio workers can use the v12 shadow database to confirm
`FILLED` for a known market ENTRY, ADD or CLOSE after a verified venue response.
The stream must provide the complete executed quantity and matching trade IDs.
The worker binds the reader to the account UID verified during startup and
falls back to signed REST for missing, stale, incomplete or unattributed data.
Orders with unknown submission outcomes or a cancellation in progress use REST.

The candidate defaults to REST. A separately approved canary can set
`BINANCE_PRIVATE_SHADOW_DB=/private-shadow/shadow.sqlite` and mount that
account's existing shadow consumer volume read-only at `/private-shadow`.
Mount the volume directory so SQLite can read its WAL, and keep its UID access
consistent with the worker. The audit source `private_stream` identifies a
stream confirmation. Removing the variable restores REST for all order reads.

Position, conditional orders, TP limit status, fees, realized P&L and funding
still reconcile through REST. Use this candidate image for the portfolio
workers. The running private shadow and MVRV services retain separate images.
## Daily mean reversion USDC

The opt-in `daily-mr-expanded` profile adds ETHUSDC CP006 and SOLUSDC CP007
to the existing Daily MR account. Keep the account exclusive to this family.
Each uses a fresh 100 USDC journal, 1% current-equity risk, no ADD, a full
POC LIMIT and native stop. BNB003 and LTC005 retain their own 1.2% risk.
Use one-way, single-asset, ISOLATED 5x and auto-add off. The total physical
collateral is shared, with no transfer or change to existing journal balances.

For expansion, derive each of the four external settings from the pinned
`Strategy.execution_config(armed=True)` of the other three, with the same
verified account UID and group as BNB and LTC. Keep separate canonical
databases. Do not arm either new worker before all four workers have the full
peer roster and pass the admission check with the same UID and journal pins.
The ETH account must be distinct from Quiet core.

Use the existing market collector with the eight-symbol config, preserving
its data volume and source epoch. Apply `volume-profile.disarmed.compose.yaml`
and the external empty acknowledgement for **only** `eth-vp-live sol-vp-live`
with the expanded profile. Verify both ledgers and fresh native feeds. Each
needs a full previous NY session and at least 15 consecutive complete hourly
bars. Wait for readiness, verify ATR origin and boundary parity, then perform
the broker checks and peer preflight in the [Daily MR runbook](DAILY_MEAN_REVERSION.md).
Keep the old two-peer settings and verified image for rollback while both new
workers remain disarmed and flat. Never reuse a journal from another account.

### Original BNBUSDC and LTCUSDC rollout

Use `volume-profile.compose.yaml` as a separate Compose project. It runs only
BNB CHECKPOINT-003 and LTC CHECKPOINT-005 with the v19 coordinated account.
Build the exact approved Git revision using `utils/engine/deploy/Dockerfile.burst-live`.
The existing conformance stage now includes both model suites and shared
account tests. Verify the image revision label and package registry before use.

Set `VP_IMAGE` to that verified image; `VP_STATE` to the existing common
portfolio state directory (same host directory used by the established workers
for the UID registry); `VP_SECRETS` to the external account directory with
`api-key`, `hmac-secret`, `bnbusdc.json` and `ltcusdc.json`; `VP_ARMING_ENV` to an
external acknowledgement env file. Use the existing `GG_BINANCE_REST_BUDGET_DIR`,
REST group GID and global rate coordination. Both services use the named REST
account `daily-mean-reversion`. The external broker network is
`golden-goose-live-market_broker`. Keep secret files private and readable by the
container UID1000. No account credentials or expected UID are source settings.

Produce the two external account JSON files from the exact image's frozen
execution configs, using the verified native UID. For example, with `VP_UID`,
`VP_SECRETS` and `VP_IMAGE` set externally:

```bash
umask 077
for symbol in BNBUSDC LTCUSDC; do
  docker run --rm --network none --entrypoint python "$VP_IMAGE" -c '
import json, sys
from live_trading.live_model.mean_reversion_by_volume_profile.bnbusdc import strategy as bnb
from live_trading.live_model.mean_reversion_by_volume_profile.ltcusdc import strategy as ltc
uid, symbol = sys.argv[1:]
assert uid.isdigit() and int(uid) > 0
peer = ltc if symbol == bnb.SYMBOL else bnb
config = peer.Strategy.execution_config(armed=True)
config["expected_account_uid"] = uid
print(json.dumps({"expected_account_uid": uid, "account_group": "daily-mean-reversion",
    "peer_journals": {peer.SYMBOL: {"database": "/data/" + peer.DATABASE, "config": config}}}, indent=2))
' "$VP_UID" "$symbol" > "$VP_SECRETS/${symbol,,}.json.new" || exit 1
  mv -n "$VP_SECRETS/${symbol,,}.json.new" "$VP_SECRETS/${symbol,,}.json"
done
```

Review any existing account JSON before reuse. Confirm both symbols have one
execution writer, one-way single-asset mode, isolated margin with auto-add off,
configured leverage at most 5, and actual funding. The owner accepts the
observed physical wallet of 102 USDC. Each independent journal starts at 100
USDC and risks 1.2% of its own equity, with 4 bps per side as the fee assumption.
Venue quantity filters and actual available collateral constrain orders.

Use `docker compose -f live_trading/deploy/volume-profile.compose.yaml config`
after supplying the external env. Run **each** service's exact worker arguments
with `--preflight` substituted for `--armed` via `docker compose run --rm --no-deps`.
Verify both peer journals, shared account UID, native protection, absence of
existing conflicting positions/orders, and venue readiness before arming.

The shared collector config `utils/engine/deploy/market_feed/burst-binance.json`
now includes BNBUSDC and LTCUSDC. Inspect the actual deployed feed config before
changing it; changing the collector requires separate approved rollout while
preserving its journal, broker and existing subjects. Verify fresh native
aggregate trades on both symbols. A fresh strategy journal needs a complete
previous NY session of chronological trades; BNB also requires ATR readiness.
The existing stream retention is shorter than that warm-up. Apply
`volume-profile.disarmed.compose.yaml` after the base file to run continuously
with neither `--armed` nor `--preflight`. The external acknowledgement must
remain empty. Follow the [Daily Mean Reversion runbook](DAILY_MEAN_REVERSION.md)
for the collector rollout, warm-up, read-only preflight and readiness report.
Arming is a separate operator authorization.
