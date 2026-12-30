## Lokasi run model

Sejak 2026-12-25 setiap run riset baru berada di
`model_development/models/<model>/runs/`. Aturan ini berlaku untuk semua
fase, CLI dan GUI, termasuk pekerjaan yang gagal atau dilanjutkan. Gunakan
`runs/<run_id>/` untuk keluaran dan `runs/cache/` untuk cache yang dipakai
ulang oleh model itu. GUI menyimpan grid, log, status, lock dan snapshot
khusus job di `runs/.jobs/`. Snapshot bulanan yang dipakai ulang berada
di `runs/cache/monthly_snapshots/`.

Sebelum menjalankan, pastikan semua tujuan tulis, termasuk file sementara,
berada di bawah `runs/` model yang sama. Gunakan direktori unik untuk
evaluasi dan analisis baru. Baca data pasar dari katalog sumber. Simpan
hasil di luar Git dan pertahankan receipt historis beserta path aslinya.
Contoh lama di bawah mendokumentasikan lokasi pada saat run tersebut dibuat.

## Shared execution lifecycle v2 — 2026-11-02

The user requested fixing the lifecycle difference, beyond the previous structural
migration. create_execution in utils/engine/execution/session.py now constructs
the SAME FuturesExecutor for paper and live. Binance/FuturesOrders handles live
IO; PaperFutures implements that same submit/query/cancel/read contract locally
and reuses its order-template validator. Paper/live mode and account DB identity
are checked before processing. The scope is the existing TF-PRENY-ETH-001 contract;
BNB/HYPE/BTC/LTC and old research/paper protocols are not silently reinterpreted.
No model-specific timing, risk, TP/stop or accounting rule was changed.

Paper venue state is durable, single-writer and separate from its account journal.
It consumes complete quote/trade/funding events, requires a stable source epoch,
rejects invalid print identity/time/symbol and unverified gaps, and records event
receipts transactionally. Matching cannot use pre-submission quotes or historical
print times; market orders wait for a new native quote and consume at most its L1
size, expiring the remainder. Limits require directional trade-through, and stop
children wait for a later quote. Fee rates, production instrument metadata, leverage
and max notional are explicit inputs. Queue/deeper-book/liquidation equivalence is
not claimed. Funding accuracy requires supplied funding events; missing funding
events remain an explicit simulation coverage limitation.

Release: utils/engine/releases/shared_engine_20261102_v2.json
SHA-256: 009fde5a7ace2b5eb982228eae66ef46d58b2bbbd2bba80abd8c63126f3dc7fc
It pins 49 sources. The original v1 manifest bytes stay unchanged; its
guard must reject the changed implementation, with no silent hash substitution.
Six original frozen candidates and fourteen frozen sources remain byte-identical.
The source cache/builder and research next-print simulator are unchanged.

Verification: 113 selected tests plus 19 subtests pass, including both mode paths,
restart without resubmission, partial market/TP fills, funding, protective stop,
cancel/close reconciliation, short direction, time exit, writer lock, delayed
decision causality, account isolation, malformed/gapped input rollback, and
venue commit-failure/lost-ACK recovery without phantom orders or resubmission.
No broker/exchange, account migration, live service, market backtest, cache rebuild,
dependency installation or deployment occurred. Existing missing-NATS test limits
are not declared resolved. A model must select this supported contract, verify
its pinned v2 manifest and provide its public events; this pass starts no feed and
does not automatically wire/promote six model packages. Live accounts start fresh.

## Shared Futures lifecycle extension — 2026-11-02

The user explicitly requested fixing paper/live lifecycle divergence after the
structural migration. This supersedes migration-only restrictions for this bounded
execution extension, not model/risk rules, deployment or existing ledger upgrades.
utils.engine.execution.session.create_execution constructs the SAME FuturesExecutor
for paper/live, changing only mode, fresh account identity and venue adapter.
The existing supported Pre-NY ETH Futures contract keeps its validation, order
planning, protection, TP, reconciliation and accounting rules. This does not
silently convert ETH/BNB/HYPE paper protocols, BTC/LTC or legacy research replay.
Unsupported contracts still fail explicitly; six frozen candidates remain unchanged.

PaperFutures reuses the Binance order-template validation and query/cancel interface.
Its local venue state is durable and separate from the engine account journal;
no HTTP, credentials or real-money acknowledgement is used in paper mode. Both
modes retain independent ledger identities; paper DBs cannot be opened as live.
Public quote/trade/funding events use the shared wire contract/source epoch.
Market orders wait for a post-submission quote and fill at measured L1 price up
to displayed depth (IOC); limits need a directional print through their level.
Stops trigger from CONTRACT_PRICE prints and match their child on a later quote.
Fees and instrument metadata are explicit configuration, not inferred from P&L.
Fill/queue/depth equivalence with the exchange is NOT claimed; same lifecycle
implementation is distinct from identical simulated and actual market fills.

The earlier shared_engine_20261102_v1 manifest is immutable evidence. Its source
guard must fail after changing its pinned implementation; no old-pin exemption
or silent rebase is allowed. A new release records this implementation separately.
No model is promoted, service started, live order sent, account DB converted,
market research/backtest run, optional dependency installed or server redeployed.

## Shared paper/live engine — 2026-11-02

The user approved sharing collector/data adapters, monitoring, persistence and
operational execution sources under utils/engine. Root live_engine and infra are
retired after explicit caller migration. The next-print paper simulator is now
utils/engine/adapters/paper_execution.py; exchange IO remains a separate adapter.
Existing paper account/order orchestration and the ETH-specific Futures lifecycle
are preserved as declared legacy contracts, not falsely certified as one universal
execution behavior. Their fill, risk, order, timing and DB rules are not changed.

Public collector events have no account-mode field: one source stream/epoch can
feed independent paper/live consumers. The same production adapters are reused.
The collector now also accepts explicit shared-market ownership for a NEW feed DB;
old server-paper/local-dev identities remain valid and cannot be silently relabeled.
Existing Pre-NY session/profile enrichment is legacy behavior, not a mandatory rule
for every model. No collector, broker, subscription or service is started here.

paper_trading/models/<submodel>/ is the new paper package destination. Its strategy
and model contract travel unchanged on promotion; runtime account configuration is
external. New live accounts start fresh: never copy paper positions, balances,
pending orders, execution cursors or account DBs. Collector source identity can be
shared, but account consumer checkpoints/state remain independent. Existing DB
schema/owner/release guards remain intact. Shared storage code does not mean shared
account state. Model-specific decisions remain in one strategy script.

New model contracts explicitly pin the engine release manifest hash; the manifest
pins engine sources, its non-engine calculation dependencies and the environment.
verify_release checks them before use. This pass does not invent six new model
packages or promote/activate existing candidates. All six original frozen live
candidates and their fourteen release sources/manifest retain exact bytes; those
historical pinned copies are intentional version isolation, not active engines to
deduplicate silently. No original release identity or saved run metadata is rewritten.

Local callers, tests, build COPY sources, Compose base/overlay paths and current
documentation follow the new homes. Old module/CLI paths are retired without shims,
hash exemptions, backdating or silent source substitution. Original source bytes
and before/after/move hashes are in the workspace shared_engine_migration.json bundle.
No model rule, market study/backtest, cache rebuild, account/state upgrade, service
activation, order, dependency installation or deployment is authorized by this move.


Shared-engine verification closure — 2026-11-02:
68 source/build/doc files moved; root live_engine and infra and the superseded
live_trading/collectors/market_data and paper_trading/execution.py paths are absent.
All fourteen frozen candidate sources/release and the shared observation-cache
source digest remain unchanged. 34 complete moved Python ASTs match after explicit
import normalization; only collector run/store intentionally add shared-market
ownership and pass the configured identity to storage. No old DB is relabeled.

Operational suite: 246 passed, 2 skipped, 30 failed and 19 subtests passed. Every
remaining failure is ModuleNotFoundError for nats; no assertions were weakened or
dependencies installed. The six new shared feed/state/promotion/release tests pass.
No broker, exchange, real account, maintenance upgrade or deployment was contacted.
The old pure-runtime boundary issue is not declared resolved by moving directories.

Engine manifest: utils/engine/releases/shared_engine_20261102_v1.json
SHA-256: 9bf87cc949d634c658b2d5a0d950815beeab65633518b767551f809d830b56cb
It pins 47 source files and the current local calculation environment.
Optional NATS/cryptography service requirements remain declared separately; this
is not certification that all production-service dependencies exist locally.
Models must explicitly pin this manifest digest and call verify_release before
constructing services. Existing historical workers are compatibility consumers;
they are not silently promoted or newly certified as parity-complete packages.
The manifest explicitly records lifecycle_parity_across_modes=false. Both old
execution contracts now use maintained shared-engine source paths, but their
different lifecycle/venue restrictions are retained until a separately measured
behavior migration; merely selecting a different adapter does not convert an
unsupported existing model contract. New paper package home is created without
copying six strategies or activating anything. Live state always starts fresh.

Shared-engine final research/import checks — 2026-11-02:
31 targeted observer/Phase 2/CLI/clock tests plus 5 subtests pass after correcting
one stale observer fixture path to the maintained VWAP strategy. The fixture's
old parents[2]/model_development path accidentally doubled the folder name; no
production model logic, assertion, source/hash resume guard or cache identity was
changed. Together with the operational suite this is 277 distinct passing tests
and 24 passing subtests, 2 skips and 30 missing-NATS failures; not a clean full
repository or market validation claim. Batch/resume tests beyond these selected
cases are not newly certified. No NATS/crypto dependency was installed.

Final static checks: 358 Python sources parse, no executable imports of retired
operational packages, 107 Docker COPY sources exist, and all declared standalone/
base-overlay Compose contexts resolve to the same project root. Manifest digest
9bf87cc949d634c658b2d5a0d950815beeab65633518b767551f809d830b56cb verifies
all 47 pinned sources/environment; all fourteen historical frozen source hashes,
release manifest and measured observation-cache builder identity remain intact.
The six frozen local candidates are preserved, not promoted or duplicated into
paper packages. Existing runtime source imports follow the shared engine without
automatic order/state migration. Paper/live lifecycle parity remains explicitly
false for the legacy contracts. No service/broker/real account was contacted and
no deployment, market backtest or cache rebuild occurred.

## Remaining legacy-root relocation — 2026-11-01

Root market_data, models, analytics and apps are retired by explicit user request.
Public collector/store/broker code now lives in live_trading/collectors/market_data;
its existing server-paper constraints, DB schema/owner identifiers and calculations
remain unchanged. This is a local source/build-reference migration, not deployment.

All old models contents are moved under model_development/models. Existing maintained
Pre-NY and VWAP strategies are not overwritten: each old family is retained under
its family's legacy/ directory, including old operational support and evidence.
These are historical compatibility implementations, not new maintained strategies
or new phase runners. Other families retain their structure below the new root.
Local callers use explicit new namespaces. Historical run/release/inventory metadata,
data, credentials and state bytes are not rewritten. Old exact-path/hash resume can
fail; no shim, alias, exemption or automatic source substitution is introduced.

Cash-flow-aware daily portfolio reporting from analytics/backtest_report.py is
retained as phase_3/portfolio_report.py; it differs from Phase 2 trade metrics.
Uncalled analytics trade_log/performance_metrics are retired with exact source bytes
in the workspace migration bundle. Legacy ORB feature preparation, configuration
and triggers now live in phase_1/legacy_orb; the two old Pre-NY callers follow it.
Uncalled ORB execution/AI-state support modules are retired, not deployed. Existing
ORB data/profiles/rules/environment are moved verbatim, without loading credentials.
This does not add ORB support, migrate its pipeline to CandleContext or run a cache
build. Known absent ORB/btc_pny dependencies remain absent. The previously declared
statistical_jump_model solver source is also absent in this checkout at audit time;
no substitute solver is created. Its declared path follows the new models root.

All six frozen live candidates, their fourteen pinned source hashes and release.json
remain unchanged. Operational image entrypoints/build sources follow moved local
files; service names, volumes, DB ownership, schema and account rules stay unchanged.
No image build, service activation, order, backtest, market study, cache rebuild,
sizing application or deployment is performed. Earlier source/path retention notes
are superseded only for the explicit files and moves recorded in the workspace
remaining_roots_retirement.json bundle.


Remaining-root verification closure — 2026-11-02:
7,096 files (1,862,212,965 original bytes) were moved with per-file SHA-256
verification. Root models/market_data/analytics/apps are absent. Original data,
state, credentials and historical artifact metadata retain their exact bytes.
351 active Python sources parse; no executable import uses the retired packages.
102 local Docker COPY sources resolve. Standalone Compose contexts follow their
new depth; the two infra Phase 2 overlays retain the first/base file's unchanged
relative context. No Docker build or Compose service was executed.

The initial focused suite had 149 passes, 2 skips, 6 failures and 24 subtests.
Two stale fixture/reference failures were corrected and the three affected tests
pass (151 unique passes across those checks, not a claim of a clean full suite).
Original AST expectation hashes and release manifest stay unchanged. Frozen-origin
tests explicitly locate moved bytes and require their original release hash before
AST comparison; this is test evidence, not a runtime/resume alias or exemption.
Four remaining failures: two require the unavailable nats package; two old paper
fixtures mock paper_worker.prepare_context although SessionObserver calls its own
runtime.observer binding. The worker/observer/preparation source bytes are unchanged
by this migration; no evaluation/trading logic or test assertions were relaxed.
The previously documented pure-runtime boundary failure remains outside this pass.
Existing XIRR warnings report undefined/bracketless cash-flow roots, not new math.

The missing statistical_jump_model solver, absent ORB/btc_pny implementations and
old exact-path/hash reproducibility remain explicit limits. No solver/dependency
was installed or recreated. All fourteen frozen code hashes plus release.json
remain identical. Exact before source bytes, moves and checks are in workspace
work/model_development_restructure_20261101/remaining_roots_retirement.json and
remaining_roots_verification.json. No market study/backtest, data cleanup/cache
rebuild, model-rule change, order, service/state activation or deployment occurred.

# Model Development output contracts

## Historical output contract: statistical jump — 2026-11-01

The statistical-jump diagnostic was retired from Phase 3 on 2026-12-02. Earlier formula, command, and output records describe archived behavior. Recover its source from Git history when inspecting a historical receipt.

evaluate.py --task statistical-jump --run <completed-run> writes a NEW folder
containing regimes.parquet, attributed_trades.parquet, equity_regimes.png and
run.json. It selects exactly one account and preserves all its closed source IDs
and original fields; unknown-at-entry outcomes stay included. Bounds that would
drop a selected outcome fail before fitting. Master/source gross/net/fees and
hashes reconcile; blocks, other accounts and open-position censoring are recorded
in source context without invented P&L. Completion means diagnosis finished only.

run.json retains selected account, source metadata/hash/accounting/context,
coverage, inspection and iteration/checkpoint IDs, explicit market/config/code
identity, label counts, regime summaries, chart basis and status/failure. Phase 1
uses cumulative R; Phase 2 uses source capital plus realized monetary gross/net
P&L at observed quantities, with fees added back only in the gross curve. This is
not fee-free re-sizing or MTM. Saved render retains that basis and never refits.
Source, cache and output remain separate; originals cannot be overwritten.
Native --trades compatibility retains its older subset/R behavior. Kelly/MC
--run output still contains run.json only; other task inputs remain native.

## Explicit Phase 3 outcome diagnostics — 2026-11-01

evaluate.py --run <completed-run> --task kelly [monte-carlo] writes only run.json
in a NEW output folder. It contains selected-account identity, source hashes and
gross/net/fee/R totals, exclusions/censoring, calendar bounds, code/parameter/seed
identity and results/status for each requested task. No source/master copy or
resampled-path files. Empty/undefined estimates are null with an explicit status.

Source and output folders must be separate. Invalid/incomplete/ambiguous source
selection fails; computation errors record failed status and no overwrite is
allowed. Complete means the requested diagnostic finished, not model validation,
recommendation or promotion. The user invokes this phase independently; it does
not trigger another phase. Native legacy task artifacts/jump outputs stay intact.
See newest PROTOCOL.md record for accounting/calendar and MC sizing limitations.

## Phase 2 batch writer — 2026-11-01

Batch keeps the same THREE files in one new run folder, with no per-job subfolders.
Master adds nullable batch_job_id; job_id/portfolio_id/trade_id are namespaced by
instrument/configuration/submodel in batch mode. Stable setup IDs remain within
the account identity, including position-block links. Non-batch behavior remains
compatible, with batch_job_id null. All-zero batches retain the same typed schema.

run.json jobs are asset/configuration executions with explicit batch job IDs and
pending/running/complete/failed status. Each completed job's metadata.accounts
contains per-submodel portfolio/job IDs, independent metrics/capital and closed/
block/open counts. This explicitly maps master identities to account metrics;
there is no root pooled return or pooled equity. Source/grid/code/effective configs
and prior-inspection/iteration/checkpoint remain recorded. Parent completion waits
for saved-master reconciliation and the chart; complete numerical jobs do not
make a failed parent a complete result. No automatic resume or selection.

The single image labels every account and uses separate equity/DD panels for
different P&L units; endpoints preserve individual coverage. It does not sum
accounts or convert currencies. Detailed supported scope is the newest Phase 2
batch record in canonical PROTOCOL.md. Older single-portfolio status notes below
are historical, not a claim that all planned grid/cost/model modes now work.

## Shared lifecycle Phase 2 status — 2026-11-01

The shared Session's compact writer now records job_id/portfolio_id/instrument
for independent submodels, per-account metrics in run.json, partial remainder and
trigger timing fields. Master remains closed_trade plus position_block only;
unknown P&L for blocks is null and unresolved positions remain counted/censored.
Multiple submodel accounts share the three default artifacts with labelled equity
curves, without pooling. This is single-source support, not general grids/assets
or proof that all older schemas/callers have migrated. See PROTOCOL.md's newest
lifecycle record; task-specific Phase 3 input adapters still require migration.

## Proposed EWMA + ER diagnosis extension — review only, 2026-10-31

See canonical PROTOCOL.md section "Phase 3: EWMA + ER daily diagnosis" for
candidate formulas, temporal rules and evidence limits. Not implemented yet.
Use the existing Phase 3 pattern: regimes.parquet plus run.json; with strategy
trades add attributed_trades.parquet and the requested equity_regimes.png only.
Original source runs remain immutable. No automatic derivative report files.
Retain all six labels including mixed_transition and unknown, raw dimensions,
direction, flat flag, unknown reason and feature/availability/config identities.
Preserve all selected closed source outcomes, reconcile identities/counts and
gross/net/fees, and explicitly account for any declared source-subset exclusions.
Store summaries, complete configuration, seed origin, provenance/code hashes,
coverage/time assumptions, inspection/selection/OOS and completion/failure status
inside run.json. All-unknown output declares insufficient_history. This extension
is a proposed contract, not a claim of an implemented or validated classifier.

Controlling architecture: PROTOCOL.md v6, 2026-10-31. The phase artifacts below
do not themselves implement missing runners or establish model validation.

## Phase 2 geometric backtest extension — 2026-10-31

The original two-artifact restriction below controls observation only. For the
requested compact Phase 2 adapter, one new run folder contains exactly:

```text
trades.parquet
run.json
equity_curve.png
```

The master retains typed closed_trade / position_block records and complete
logical-trade gross/net P&L, risk, fee, entry/exit identity and timing. Partial
exit fields retain TP1 price/time/fraction, partial gross/fee and final exit fee
to reconcile quantity-weighted results. Blocks have null execution/outcome fields
and link to the blocking setup/entry. Open positions do not become master result
rows. Run metadata records their count and censoring, effective capital/risk/cap,
cost/fill assumptions, source/config/code identities, calibration/evidence scope,
gross/net metrics, completion or failure and the closed-equity interpretation.
No automatic Excel, CSV copies, individual-trade files or copied source snapshots.

Requested Phase 2 PNG plots geometric net closed-position equity and drawdown
against UTC exit time. It is not mark-to-market and does not show unresolved
position P&L. Gross metrics use the same executed quantities, not a second gross
compounding path. Empty samples retain typed output and undefined rate/expectancy
metrics rather than presenting zero performance. Existing outputs are not
overwritten or silently migrated to this schema.

### Global Phase 2 additions and field contract

The global Phase 2 runner owns these artifacts for ALL selected compatible models,
not a model-side backtest writer. Multiple independent assets/configs/submodels
share the same master/run metadata, with explicit job/portfolio identities and
separate capital. Never sum their equity as a tested shared account by default.
The current compact adapter is a single-portfolio implementation only; the unified
dynamic model/grid interface and full schema adoption still require implementation.

Required master information (explicit compatible mappings are allowed):

| Group | Information |
|---|---|
| Identity | record_type, run/job/portfolio ID, model/submodel/version, full configuration and iteration/checkpoint/calibration identity, stable setup/trade IDs |
| Market | instrument, venue/product and quantity/P&L units, or an unambiguous per-job metadata reference |
| Timing | feature close/availability, decision, entry eligibility/expiry, actual entry/exit and raw print identity/order; relevant trigger and partial-fill evidence |
| Position | direction, actual filled quantity/prices/notionals, initial stop/target or explicit supported absence, intended budget, actual initial monetary risk where defined, applied sizing policy/multiplier/caps |
| Accounting | actual capital before entry/after close, aggregate gross P&L, entry/exit fees and other modeled costs by type, net P&L, gross_R/net_R where initial R is defined, complete-position exit reason |
| Partials | quantities, prices/times, gross and fees needed to reconcile all actual legs as ONE closed trade; nested fill evidence only when required, no default separate fill-file proliferation |
| Position blocks | setup/decision identity and blocking position/setup/entry link; null trade quantities/fills/P&L; never counted in performance |

Minimum run metadata includes requested/effective source/evaluation/warmup/outcome
bounds and timezone; source/code/cache identities and provenance limits; complete
model/execution/sizing/grid config; initial equity/currency and account isolation;
calibration/selection and inspection history; per-job completion/error, exclusions,
closed/block/open counts, insolvency if applicable and terminal censoring; metric
definitions/units, gross comparison basis, cost/fill/capital assumptions, chart
selections/paths and actual unsupported/unmodeled capabilities.

Required per-job metric summary: trade count; gross/net WR; gross/net expectancy
in initial R when defined; gross/net MONEY PF; final net equity; geometric net
return; closed-equity max DD; gross P&L/fee/other-cost/net reconciliation. The same
filled quantities underpin gross/net accounting, not a silently different gross
capital path. Costs embedded in fill prices are not subtracted twice. Undefined
R (no initial risk), empty-sample rates and zero-loss PF denominators are null.

For a single portfolio the image is equity_curve.png. For a grid the same run's
image has explicit portfolio labels/panels or an explicitly requested chart
selection. Selecting curves for display never removes rows/metrics. Larger-grid
pagination is an explicit render request using the SAME global runner and saved
master/run data; no new model-specific plotting/backtest script or automatic
winner selection. Curves use elapsed UTC calendar time, actual exit-time steps
and declared currency/equity basis; independent accounts are not falsely pooled.
No automatic MTM, no guessed return conversion from fixed-risk cumulative R.

Run.json is written with running/failed/complete status; success is recorded only
after master, metrics and requested image reconcile. A failed image must not
leave a run falsely complete. New output folders preserve prior attempts. Any
supported resume carries only verified completed matching jobs into a NEW run.

Phase 3 consumes this metadata/master through explicit versioned adapters.
Legacy risk_research JSONL/CSV readers are not already compatible with the new
Parquet schema. Exporting a sizing policy/config is not a backtest; replay it in
Phase 2. Phase 3 task-specific artifacts remain governed by their implemented
contracts until the unified evaluator adapter is implemented and tested.

## Phase 1 observation — v2 and extensions

Agreed 2026-10-29. Applies to new global observe runs; legacy outputs are not
silently migrated. One uniquely named folder per run, preserving prior runs.

```text
runs/<run_id>/
    trades.parquet
    run.json
```

These are the canonical simulation artifacts. Shared derived analysis also
publishes analysis.json and an immutable analysis/<identity>/ generation under
the same run, as specified below. Additional requested Phase 2 chart outputs
follow that phase contract. Avoid duplicate Excel/CSV exports, per-trade files,
copied source scripts and model-specific analysis implementations.

## trades.parquet: trade and position-block master

Use `record_type`: `closed_trade` for each fully closed logical position, or
`position_block` for a qualifying opportunity blocked by an existing position.
All models/submodels/versions remain in the same file. Every performance metric
MUST filter to `closed_trade`; block records are not trades, losses or breakevens. Stable typed schema even for zero trades. Nullable values must have
declared meaning. Do not replace missing results with zeros.

Required field groups (names may be mapped explicitly by the shared runner):

| Group | Required information |
|---|---|
| Identity | record_type, run_id, trade_id, stable setup_id where meaningful, model_id, submodel_id, model_version, configuration_id, iteration_id, checkpoint_id (nullable) |
| Market | venue, product, instrument, quantity/P&L units (or an unambiguous reference to run metadata) |
| Timing | feature close/as-of and availability, decision, entry eligibility, actual entry and exit UTC milliseconds; source tick identifiers/order for deterministic ties |
| Geometry | direction, actual entry/exit average prices, initial stop and target where the strategy defines them, quantity, initial monetary risk |
| Outcome | exit reason, gross P&L, entry fees, exit fees, total fees, net-after-fee P&L, gross_R, net_R |
| Validation | experiment/configuration identity sufficient to map the trade to declared fold views; test fold attribution if applicable |

gross_R = gross P&L / initial monetary risk.
net_R = (gross P&L - total fees) / initial monetary risk.
For partial fills/exits, retain executed notionals/quantities and fee totals needed
to reconcile the position outcome in the same row (nested fill records are allowed
only when required). Never recalculate gross from average prices using the wrong
quantity after scaling out. Fees are paid on executed notional under the declared
instrument convention, not on initial risk. Aggregate statistics are not required
in this file; per-trade accounting is required.

Never duplicate trades solely because overlapping training windows include them.
Distinct configuration/fold portfolios may produce distinct trade realizations;
retain their experiment identity. Use metadata fold boundaries and entry/exit
times for train membership and purge checks. Non-overlapping test aggregate must
count each attributed test trade once. Historical context is not a training trade.

Attribution default: test membership follows actual entry time in its start-inclusive,
end-exclusive test interval. A trade may complete after that interval if observed
source coverage permits; retain its original attribution. Its outcome is unavailable
to later training until actual exit. Do not flatten/reset positions at fold boundaries
unless the declared strategy/refit policy explicitly requires it. Declare position
carry and configuration-transition policy before running selected/refitted models.

No general rejected-setup ledger and no rows representing unresolved positions
as results. The specific `position_block` exception records an otherwise qualifying
setup's model/config/iteration, stable setup ID, direction, feature/decision time,
blocking position/trade/setup ID and blocking entry time. Trading prices, fills,
fees and outcomes are null for these rows. Qualification uses only contemporaneous
closed data; do not replay a hypothetical profitable outcome for the blocked setup.
The model exposes this evidence; shared observe writes it into the same master,
without a third output file. A position-block row is not a discretionary rejection
rationale log. Compare stable setup identities where definitions actually match.

## run.json: small metadata, not a consolidated report

Keep only the information needed to reproduce and interpret this run:

- Protocol/schema version, run ID, creation time, start/end and completion status;
  a failure must never look like a complete zero-trade run.
- Exact command/configuration; model version and code fingerprint including dirty
  source changes; iteration ID, parent iteration ID and checkpoint ID (nullable). Store configuration
  contents, not just hashes or local paths that the AI cannot access later.
- Source manifest/fingerprints, venue/product/instrument and units, requested and
  actual coverage, schema, gaps/invalid-input status and warmup origin/requirement.
- Fixed initial risk and unit, explicit entry/exit fee rates/convention, no-compounding
  and fee-only assumptions, fill/order convention and deterministic tie order.
- Declared research stage (observe/selection/final_oos), development bounds and
  final-OOS reserved bounds or explicit absence, prior inspection and selection
  history. For selection: exact internal fold timestamps/timezone (UTC default),
  rolling 8-month train / 2-month validation / 2-month step or declared exception,
  frozen train-only calibration/selection, purge/embargo and position carry policy.
  Observe-only fold labels are diagnostics; they do not establish a fitted selection.
- Minimal integrity counts by model/configuration and fold where needed: closed
  trades, omitted open positions, purged/unavailable outcomes, missing-coverage
  exclusions and incomplete folds. These counts are metadata, not WR/expectancy.
- State explicitly: end-of-data open trades omitted, no forced terminal close.

No separate calibration/config/source-manifest files by default: embed the small
values here. A genuinely large required artifact needs a deliberate exception,
not automatic file proliferation. Zero-trade runs still produce both files.

The shared analysis tooling calculates standardized gross/net metrics from
the committed master and metadata. AI reads the saved analysis first and uses
bounded/filterable output for the question asked.
This does not promise that unrecorded features, intratrade paths, mark-to-market
drawdown or changed strategy outcomes can be recovered from closed trades alone.


## Batch extension — schema v3, 2026-10-31

Multi-asset grids keep the SAME two artifacts and one folder per run. Additional
master dimensions are instrument, venue, timeframe and anchor_period, together
with full configuration identity, iteration/checkpoint and submodel IDs. Trade IDs
are namespaced by instrument/configuration/setup. No pooling across independent
experiments is implied. Position-block links resolve within the same instrument
and configuration. run.json jobs contain each variant's effective data window,
folds/purge counts, status, closed/block/open counts and full configuration; sources
contain reusable cache identities/checksums and reuse status. An incomplete/failed
job cannot be treated as a complete zero-trade job. Cache folders are shared data
infrastructure outside run output; they are not per-run reports or copied experiments.


## Reporting scope precedence — protocol v4, 2026-10-31

OBSERVE uses all unique closed trades in its declared development window as the
headline, including trades crossing diagnostic train/test boundaries. Do not build
its total by adding overlapping training folds. SELECTION keeps development
train/validation results separate; FINAL OOS is assessed separately from development.
The same raw master supports these scoped views; do not duplicate trades or create
extra per-scope output files. Historical schemas lacking explicit stage/reservation
fields are labelled from the documented run intent; do not infer unseen OOS or
training from a test_fold column. Existing immutable metadata is not rewritten.
Formal new metadata/CLI stage fields are a contract for future implementation,
not a claim that current runner stage enforcement exists.


### Resume and source-quality metadata

A resumed batch creates a new run folder with the same two artifacts. run.json
records parent folder/run/status/master+metadata SHA-256, carried row/job counts,
per-job carried_from_run and current dependencies. Completed matching jobs alone
are carried; incomplete attempts cannot become results or duplicate trades.
Source/cache/job metadata includes effective ID policy, source_continuity and
explicit discontinuity evidence. A record-policy source is conditional exploratory
evidence, not verified complete coverage. AI must retain this limitation when
consolidating affected assets. Strict mode is still the default.

Source discontinuity evidence may include kind=forward_id_gap or backward_id_transition and source_segment_before/after. Segments describe uncertain raw-ID continuity; they do not certify distinct exchanges or fixed data. Original raw IDs are retained. Resetting IDs alone does not invalidate timestamp-ordered exploratory use when explicitly accepted; same-timestamp decreasing IDs remain blocked.

VWAP home migration, 2026-11-01: artifact schemas/counts remain unchanged. Source
hashes and source-derived batch IDs change; historical output is not rewritten
or automatically resumed under another model path. See newest PROTOCOL record.


## Analisis otomatis lintas model

Berlaku untuk semua model baru dan adapter Observe/Backtest yang dipelihara,
melalui CLI maupun GUI. Finalisasi memakai write_json_atomic dari
model_development/research_storage.py. Setelah run.json status complete dan
trades.parquet tersedia, hook existing memanggil research_results.publish_analysis.
Jangan membuat runner atau kalkulator tambahan per model. Adapter baru wajib
menghasilkan schema yang didukung analysis dan menguji jalur finalisasinya.

Identitas batch dan akun ledger berbeda: job_id pada jobs[] menunjuk batch,
sedangkan metadata.accounts[].job_id menunjuk akun eksekusi jika tersedia.
Analyzer mempertahankan job batch untuk histori dan menyimpan ledger_job untuk
pencocokan baris. Raw Observe dapat memakai configuration_id, termasuk saat
berbeda dari portfolio_id. Gunakan identitas eksplisit bersama instrument dan
submodel; jangan menebak identitas dengan memotong/menambah suffix ::prepared.
Pemilihan akun dari Parquet maupun master di memori memakai pemetaan yang sama.

Sebelum menerbitkan analisis, rekonsiliasi metrik tersedia terhadap closed_trade
akun terpilih: jumlah trade, total net R, gross/net P&L dan fee. Pemeriksaan ini
tetap berlaku pada satu konfigurasi, periode pendek dan ledger kosong; jangan
bergantung pada tersedianya pasangan untuk analisis sensitivitas. Ketidakcocokan
menghentikan analisis dengan identitas dan metrik terkait, tanpa mengubah hasil
simulasi. Akun tanpa trade tetap dapat menghasilkan analisis nol yang sah.

Output existing berada dalam run yang sama:
- analysis.json memegang status, identitas sumber/setting dan checksum.
- analysis/<identity>/summary.parquet berisi metrik per konfigurasi, termasuk
  gross/net, expectancy, profit factor, drawdown dan loss streak yang tersedia.
- parameter_effects.parquet berisi efek aktivasi Off/On, nilai, matched comparisons
  dan interaksi sesuai grid/populasi yang tersedia.
- period_metrics.parquet berisi hasil per periode dan kestabilan; receipt.json
  mengikat generasi tersebut. Kondisi tanpa pasangan, sampel cukup atau periode
  pembanding tetap dilaporkan sebagai keterbatasan, tanpa signifikansi buatan.

Analisis berjalan otomatis setelah hasil committed. Status complete simulasi
berbeda dari status complete analisis. Kegagalan analisis dicatat pada
analysis.json dan dapat diulang melalui research_results --analyze-run RUN_DIRECTORY
menggunakan ledger tersimpan. Jangan mengulang studi pasar atau mengubah hasil
simulasi untuk memperbaiki analisis. Cache/generasi tetap mengikuti identitas
sumber dan setting yang diverifikasi, termasuk saat resume/finalisasi baru.

AI memeriksa pointer/status dan membaca summary/efek/periode relevan lebih dulu.
Gunakan CLI existing --read-analysis dengan --summary/--parameter/--comparison,
--metric dan --limit bila sesuai. Baca trade individual saat pengguna meminta
atau ketika verifikasi/pertanyaan spesifik memerlukannya. Fitur baru yang belum
terwakili metrik existing tetap membutuhkan evaluasi spesifik yang dinyatakan.


## Identitas ringkasan dan ledger

Job tampilan/batch dan job akun ledger adalah domain berbeda. Ringkasan turunan
menyimpan job parent untuk histori, ledger_job dan ledger_configuration untuk
memilih akun, serta portfolio/submodel/instrument bila tersedia. Pembaca file
Parquet dan master memori memakai filter yang sama sesuai kolom schema.
Configuration ID raw Observe tetap dikenali ketika portfolio tidak tersedia;
ringkasan/cache lama tetap dapat dipakai lewat identitas yang dideklarasikan.
Semua identitas eksplisit yang tersedia harus cocok. Jangan menebak suffix job
atau memperluas ke semua akun untuk mengatasi identitas hilang/tidak cocok.
Permintaan semua akun memerlukan opsi eksplisit. Detail GUI hanya membaca
receipt/ledger existing dan mempertahankan bytes hasil serta bukti sumber.

## Pembacaan ringkas lintas sesi

research_results --read-analysis RUN --summary --compact --limit 20 membaca
hasil tersimpan. --columns memilih kolom eksplisit dengan identitas account
tersedia tetap disertakan. Default lama tetap tersedia. --compact pada parameter
effects mempertahankan sample sizes, uncertainty dan caveat. Tidak mengulang run
atau mengubah ledger. Lihat docs/sessions/analysis.md untuk alur analisis.
