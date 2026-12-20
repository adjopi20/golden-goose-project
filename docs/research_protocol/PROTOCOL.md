# Model Development Protocol

Aturan aktif mengikuti [AGENTS](../../AGENTS.md). Baca bagian yang sesuai fase.
Model baru membutuhkan persetujuan eksplisit. Lokasi model adalah
model_development/models/<model>. phase_1/observe.py, phase_2/backtest.py dan
phase_3/evaluate.py adalah entrypoint independen di bawah model_development
. Metode di bawah berlaku pada
capability yang sudah didukung runner; cek interface/source saat memilih model.

## Phase 3 dan batas implementasi

Gunakan phase_3/evaluate.py dengan task/input yang didukung, termasuk Kelly,
Monte Carlo dan sizing. Cek phase_3/README.md untuk kontrak aktual. Pengguna
memilih run/account/configuration. Fitting/regime atau perubahan sizing perlu
freeze dan replay Phase 2 sebelum klaim geometric. Statistical-jump retired;
proposal historis EWMA/ER tidak menjadi capability aktif melalui dokumentasi.

Migrasi folder, catatan implementasi lama dan proposal retired disimpan di
[arsip protokol](../archive/context-2026-12-20/docs/research_protocol/PROTOCOL.md).
Manifest, source pin dan run historis mempertahankan identitas aslinya.

## Global Phase 2 backtest contract — controlling design, 2026-10-31

### Inputs

1. **Model identity:** model script/module, version, iteration, optional actual
   user-selected checkpoint, selected submodels and full effective model config.
   Do not infer a checkpoint or asset-specific rule from a file name or PF.
2. **Data:** raw aggTrade Parquet by default, one or more chronological files,
   instrument grouping, caller-declared venue/product and quantity/P&L units.
   Reject mixed/conflicting instruments and ambiguous overlaps. An auxiliary
   point-in-time source may be required by a model; declare its role, availability
   and provenance rather than hardcoding that source into the runner. Reuse the
   shared validation/cache/aggregation path and CandleContext. Cache is optional
   infrastructure outside run output, not a mandatory prior manual command.
3. **Coverage:** start-inclusive/end-exclusive requested decision/report bounds,
   timezone, full-source mode if dates are omitted, earlier warmup/calibration
   context and permitted outcome-completion bounds. The model supplies valid
   anchor/session alignment; the global runner must not assume month-only or NY
   dates. Record requested/effective bounds, source bounds and every exclusion.
   Never silently consume reserved OOS for fitting/selection or call inspected
   full history new OOS. Older inclusive-date APIs require explicit adapters.
4. **Capital and sizing:** initial equity and currency for each independent
   portfolio/allocation, sizing policy, risk/exposure parameters, notional/leverage
   and concurrency constraints, quantity/minimum rules if modeled. Price-stop
   risk fraction is NOT notional fraction or margin. For linear stop-risk sizing,
   `q = min(E*f/abs(fill-stop), E*notional_cap/fill)` before declared rounding.
   Record intended budget and actual initial risk after caps/rounding. A model
   without a defined initial stop/risk requires an explicitly supported exposure
   sizing mode; do not invent a stop or R. Unsupported inverse/options/margin
   conventions fail rather than silently using the linear formula.
5. **Execution/cost config:** supported order/trigger/fill conventions, entry
   eligibility/expiry and late-fill budget, fee rates, optional slippage/spread,
   funding series/assumptions and collateral/liquidation modeling where supported.
   Default fee convention remains 4 bps per filled side unless overridden; record
   separate effective entry/exit rates and maker/taker assumptions when used.
   GTC/limit alone does not establish maker fills. Raw prints cannot establish
   measured spread, queue priority or market impact. Unsupported requested cost
   models must fail, not be silently ignored. Absent funding/slippage is explicitly
   unmodeled, not evidence that the real cost is zero; avoid double-counting costs
   already embedded in actual fill prices.
6. **Configuration grid:** one optional versioned JSON grid/config, with separate
   namespaces for model rules, execution/costs and sizing/capital. Scalars are one
   job; declared lists/combination rules expand deterministic jobs. Record the
   complete effective grid and IDs, reject unknown/invalid/duplicate values and
   incompatible exits. Independent assets/configs/submodels have isolated capital
   by default. Shared-account portfolios require an explicitly supported allocation
   and conflict policy; never pool returns or double-use capital automatically.
7. **Evidence/run controls:** research intent, inspection/selection history,
   development/reserved-OOS bounds or explicit absence, baseline/source run
   references, dependency locations, output folder and accepted source-ID policy.
   A selected policy/artifact from Phase 3 includes content/hash, validity and
   train-only calibration schedule. Phase 2 consumes it causally, not fit to the
   future or choose a winner while replaying the report window.

The normal public input is **model + market data + config**, not just the winning
closed-trade ledger from Phase 1. Reevaluate the same model because geometric
capital limits, quantity rounding, fills or position state may change eligibility.
A prepared signal/intent path remains an explicit compatibility/optimization mode
only after it preserves the complete causal candidate/exit/update population and
equivalence is tested for the permitted changes. Resizing a selected finished
ledger alone is a conditional counterfactual, not automatically a fresh backtest.

### Runner responsibilities and non-responsibilities

The one global backtest runner must:

- Resolve/validate the model and data contract, expand the declared grid, prepare
  reusable data/features through model hooks, and run independent jobs without
  duplicating model source. Reuse existing execution and indicator implementations.
- Deliver only closed/available information at simulated decision time. Preserve
  feature close/availability, decision, eligibility, trigger and actual fill times.
  No entry at a historical close after the decision arrived, no invented intrabar
  OHLC path, no same print used retroactively for both a new entry and its exit.
- Replay supported model intentions against actual ordered raw prints, apply
  capital/size/cost rules, update positions/orders/partials and notify model state.
  Models choose trade premises/exit rules; shared execution simulates their fills.
  A trailing/partial/time capability is used only when actually implemented/tested,
  not merely because an ExitPolicy configuration object exists.
- Evolve each portfolio's equity using modeled net cashflows. The current shared
  baseline sizes from equity after complete logical trades; partial proceeds are
  consolidated at final close and no intratrade resize is implied. Alternative
  cash/margin/MTM conventions require explicit configuration and accounting tests.
  Insolvency must stop new risk and remain visible, not resurrect equity or become
  a valid negative quantity; derivatives liquidation is separate if not modeled.
- Keep position policy, qualifying position_block evidence and complete-position
  accounting. Do not count partial fills/exits as new trades. No forced terminal
  close unless a strategy's actual exit fires and fills in permitted source data.
  Open/censored positions stay out of closed-trade metrics; retain their counts.
- Calculate the declared gross/net performance, geometric net equity and requested
  equity/drawdown image, and write completion/failure plus exact reproducibility
  identities. Use deterministic tie order and do not overwrite earlier runs.
- Treat a failed/unsupported job as failed, not a complete zero-trade success.
  A zero-trade job still has typed artifacts and undefined rates, not invented
  zero expectancy/WR. Resume, if supported, verifies complete matching jobs into
  a new folder; never reuse an unfinished position/cache prefix as a valid result.

It must NOT discover alpha, insert indicators/filters, calibrate a specific model
itself, choose profitable grid rows, combine independent portfolios, run Monte
Carlo/Kelly/regime fitting automatically, submit live orders or claim validation
from a profitable backtest. Outcome-driven parameter choice remains selection.

### Required outputs and metric definitions

One folder per run. All requested assets/configurations/submodels belong in the
same typed master and run metadata, separated by full job/portfolio identity:

- `trades.parquet`: closed logical trades plus typed position_block rows; actual
  fills/quantity/risk, gross P&L, cost breakdown, net P&L, R where defined,
  capital before/after, timing, exit and calibration/configuration identity.
- `run.json`: full effective model/execution/sizing config/grid; data/code/cache
  identities; exact scope/calibration and inspection history; job completion,
  coverage, warmup/skips/block/open counts; gross/net metrics by independent job;
  execution/cost limitations; output/chart identity. This is not an auto-written
  narrative recommendation or full collection of duplicated report files.
- `equity_curve.png`: the requested geometric net closed-equity curve and
  drawdown over actual UTC calendar time. For grids, chart all requested labelled
  series/panels or explicitly specified display selections without omitting their
  ledger/metrics. Rendering a subset must not select an unstated winner. Larger
  grids may use explicitly requested pagination through the same runner; record
  image paths and portfolio selection, never silently pool independent accounts.

Minimum per-job summary: closed trade count; gross/net WR; gross/net expectancy
R/trade when initial R is defined; gross/net money PF; final net equity and
geometric net return; closed-equity maximum DD; gross P&L, fees, other modeled
costs and net P&L. Net WR counts strictly positive net complete-trade P&L over all
closed trades, including breakevens in the denominator. Expectancy R is the
arithmetic mean of per-trade net P&L / frozen actual initial price risk. Money PF
is sum positive money P&L / absolute sum negative money P&L, NOT PF of R; a zero
loss denominator is undefined/null. Return is final net equity / initial equity
minus one under the declared cashflow convention; external deposits/withdrawals
need explicit treatment rather than being called profit. DD starts from initial
equity in deterministic exit order and is not floating/MTM DD.

Gross accounting compares the SAME actual executed quantities in the net-funded
portfolio with its cost-free P&L; do not call that an independently gross-compounded
portfolio. Any separately simulated no-cost portfolio is a separate configuration
and may change path/eligibility. The plot uses actual equity, not cumulative R
converted into percent with a guessed denominator. Equity is flat when no closed
position changes it; end-of-data unrealized P&L is not invented. Mark-to-market
curves/DD can be added only with their own measured data/accounting convention.

See OUTPUT_CONTRACT.md for the detailed schema. Derived summary/parameter-effects/period-stability outputs use the existing runner
contract and can be rebuilt through existing analysis CLI without replay.
No default Excel/CSV duplicates,
copied model source, per-trade files, extra consolidated narrative reports or
separate backtest scripts for reward/asset/indicator combinations.

## Purpose and shared structure

Observe asks whether a premise shows an edge and whether continued, deterministic
iteration can extract a repeatable pattern. A profitable sample is evidence to
investigate, not proof of repeatability. Keep the simplest plausible hypothesis,
state how it can fail, preserve tried configurations, and avoid outcome-driven
claims of untouched test evidence.

A model means the full strategy decision flow, including setup rejection, entry
and exit, kept together in one model script. Related submodels may share it;
parameter variants are configuration, not copied experiment scripts. Reuse global
indicators, data handling, execution/replay, Monte Carlo, Kelly and evaluation.
See RESEARCH_CONVENTIONS.md and TECHNICAL_INDICATOR_STANDARD.md in this folder.

Use one shared observe entrypoint across models, separate from geometric backtest.
It orchestrates the model script and existing shared research components; it must
not invent another execution engine per strategy. Model-specific trading decisions
stay in the model. No required rejection-rationale ledger: deterministic model code
and versioned configuration define the rules.

## Model location, one document and iteration checkpoints — 2026-10-30

All new strategy models MUST live in their own folder under
`model_development/models/<model_name>/`.
The VWAP model is `mean_reversion_by_vwap`. Do not use an executor checkout's
models directory as the default model home. Shared research components remain
reusable dependencies; moving a model does not authorize overwriting a different
checkout's indicators or migrating its legacy pipelines. Declare the dependency
location and test imports after relocation.

Keep exactly ONE strategy Markdown document per model folder. That same document
holds the current rules, hypothesis, configuration/version references, validation
limits, chronological iteration ledger and checkpoint index. Tests may live in a
tests subfolder; do not create a new MD, model script, copied checkout or source
snapshot for each iteration. A second model MD is allowed only when a real system
limit prevents the single file from holding the content; record that limit and
continuation link, not an organizational preference.

Record every research iteration with a model-local sequential ID (ITER-001, etc.),
date, parent iteration, changed rules/parameters, hypothesis, code/config identity,
run/data/fold references, observed gross/net results or explicit not-run status,
and decision/next step. Preserve earlier entries when updating current rules.
Pure file relocation/documentation maintenance is a dated maintenance note, not
fabricated strategy research or performance evidence.

Only user-selected iterations become checkpoints. Keep their iteration IDs and add
model-local sequential CHECKPOINT-001, CHECKPOINT-002, etc., with selection date,
user-selected rules/configuration, supporting run/evidence and status. Do not
renumber, erase or recycle IDs. A checkpoint can reference several explicit rules
within an iteration; it is a research milestone, not validated edge or deployment
approval. No checkpoint is inferred automatically from an attractive statistic.
Model and run metadata must carry iteration_id and checkpoint_id (nullable) so
future chats can resolve the selection from the same model MD.

## Phase 1: Observation stages and controlling report scope — updated 2026-10-31

The default is OBSERVE / EXPLORATION. Full sample means all unique closed trades
inside the declared development window after data/warmup/anchor exclusions, not
all data irrespective of a reserved OOS boundary. Show the full-sample gross/net
summary first. An arbitrarily predeclared fixed rule/grid does not undergo training
merely because the runner attaches chronological fold labels. Period breakdowns
are stability diagnostics, not evidence that a fitted configuration was validated.

Within Phase 1, use these three explicit methodological stages:

1. OBSERVE: state the premise, fixed rules, candidate grid, source window and
   assumptions before the run. Return all predeclared variants on that development
   window; do not automatically choose a winning asset/SD/timeframe. AI consolidates
   full-sample gross/net results, plus compact temporal and directional diagnostics
   when useful. A profitable sample is a candidate, not proven generalization.
2. SELECTION: any result-driven choice of parameters, asset, timeframe, long/short,
   entry/exit/filter or sizing is selection, whether manual or automated. Declare
   the candidate set, selection rule/metric, refitting procedure, evidence needs
   and chronological schedule before validation. Use rolling eight-month train /
   two-month VALIDATION, step two months, inside development data as the default.
   Fit/select candidate configurations on train only; freeze before each validation
   window. Use internal validation to assess/choose the overall research procedure;
   repeated inspected validation is development evidence, not a fresh final OOS.
   Assess net expectancy, sample uncertainty, drawdown, period consistency, nearby
   parameter robustness and dependence on a few trades under declared criteria.
   There is no automatic universal trade-count gate, scalar stability score or
   promise of a uniquely optimal parameter.
3. FINAL OOS: assess a frozen selected configuration/procedure on a chronological
   period excluded from hypothesis refinement and selection. Prefer reserving it
   BEFORE exploration; declare exact bounds, planned duration/evidence criteria,
   report window and warmup/outcome policy. No universal OOS month count or overall
   80:20 split is imposed. The existing eight-plus-two-month rule is an INTERNAL
   rolling validation schedule, not the mandatory size of final OOS. An unchanged
   train-only refit schedule may run in OOS if specified beforehand; no discretionary
   changes based on OOS performance. If OOS motivates a revision, version it, mark
   that period development for the revised strategy and obtain new unseen evidence.

Two acceptable evidence plans: reserve an uninspected historical tail while
researching the remaining history, OR use all available history for development,
freeze the candidate/procedure, and observe subsequent new data as OOS. Full-history
search provides more development evidence but not independent verification of the
selection. Previously inspected LTC/ETH full-history results cannot be retroactively
converted into untouched OOS by renaming months. Unknown inspection stays unknown.

Temporal subperiods and cross-asset comparisons can diagnose stability without
being labelled train/test. A final OOS result remains informative, not a guarantee
against future regimes or rare events. Length and representativeness matter,
especially for low-frequency setups. Do not rank final-OOS results and call the
winner independently confirmed on the same OOS.

Rare real market events stay in the primary accounting. Do not add an entry filter
solely to explain a known extreme loss, and do not remove tail winners/losses after
seeing their effect. Inspect concentration and report a separately labelled
with/without-event sensitivity when useful; genuine source errors follow documented
data-quality handling. Tail stress/risk evaluation is separate from OOS selection
validation. No forced removal or automatic strategy rule follows from rarity.

The stage/evidence design, frozen configuration, reserved development/OOS bounds
(or explicitly no reserved holdout), prior inspection and selection history belong
in the same model MD and run metadata. Current fixed-rule observer outputs already
contain the full master but may attach legacy train/test fold labels. Those labels
alone do not implement selection/calibration or final-OOS isolation. Formal CLI
stage controls/automatic selection/OOS access enforcement are not claimed implemented
by this documentation change. Historical files are preserved; their readouts can
lead with full-sample results while retaining correctly labelled period diagnostics.

## Observe and geometric backtest

Observe risks the same initial money amount on every trade, without compounding.
For a linear instrument, quantity = fixed initial risk / abs(actual entry - initial
stop). This is fixed risk, not fixed position notional. State units, instrument
contract sizing and rounding explicitly; do not apply the linear formula silently
to inverse contracts. Invalid/zero risk blocks entry. A gap loss may exceed 1R.

Observe includes entry and exit fees only. Default fee is 0.04% per side (4 bps); command-line per-side overrides are allowed.
Always record the effective rates, including defaults and any explicit zero-fee assumption. Preserve gross P&L, paid fees and
net-after-fee P&L per trade, both in money and initial-risk R. Do not add funding,
spread/slippage models or stress scenarios to observe by default. Future geometric
backtest considers those execution costs and capital constraints separately.
The next eligible aggTrade is an execution-price proxy, not a guaranteed live fill.

Geometric backtest sizes against current realized available equity, which changes
with previous net results, under its declared risk fraction/allocation and capital
rules. It is distinct from fixed-risk premise observation. Existing legacy engines
must not be relabelled compliant or silently migrated.

Do not force-close a position at the last source price. Unless the strategy defines
a time exit, leave it open and omit it from the closed-trade master and all outcome
metrics. Record only its count and the censoring policy in run metadata, without
unrealized P&L. State this exclusion in interpretation; do not call it a loss, win,
or breakeven. A partial exit is not a separate completed trade: accumulate its fills
until the position closes. Open positions still block new entries according to the
model's position policy.

## Input, timing and cache

Default input is raw aggTrade Parquet. Record venue/product/instrument, source file
identities/fingerprints, schema/units, coverage and gaps, tick ordering and duplicates.
Use observed tick order for eligible fills and bracket exits, not invented OHLC
intrabar paths. Missing or invalid inputs must be visible and must not become
synthetic successful evaluations. New candle models use CandleContext; specify
base, calculation and evaluation timeframes independently. Only available completed
candles may influence decisions. No backdating a delayed decision or fill.

Caching is a later explicit optimization when raw processing becomes too slow.
Reuse existing cache components first; only then adapt observe to the selected
cache with source/configuration fingerprints, coverage and raw/cache parity checks.
Do not create a new cache or many cache artifacts merely to implement this protocol.

## Selection-stage chronological validation: rolling walk-forward default


Selection-stage development-data default: **8 calendar months of training, followed by 2 calendar months of validation; advance by 2 calendar months for each fold.** Keep the training window rolling at eight months rather than expanding it.

The **80:20 ratio describes elapsed calendar time within each fold**. It does not promise an 80:20 ratio of events/trades or unique dates across the entire study. Training windows overlap; validation windows must not overlap. Record the calendar-boundary timezone and exact start-inclusive/end-exclusive timestamps.

| Fold | Train — 8 months | Validation — 2 months |
|---|---|---|
| 1 | January–August 2022 | September–October 2022 |
| 2 | March–October 2022 | November–December 2022 |
| 3 | May–December 2022 | January–February 2023 |

### Selection, freezing and later retraining

- Within each fold, fit/calibrate/select its candidate on training data only: asset eligibility, bands, definitions, filters, entry/exit, reward/risk and sizing. Any inner selection split remains chronological within train. The overall research procedure may be revised using internal development validation, with a new version and inspection disclosure; final OOS remains excluded from those choices.
- Declare the candidate grid, selection criterion, calibration/refit procedure and fold schedule before inspecting validation outcomes. Freeze the selected configuration and training-derived artifacts before each validation fold. Indicators may update causally during validation according to that frozen definition; validation outcomes must not drive discretionary changes.
- If validation results motivate a change, register a new experiment version. That inspected validation period becomes development history for the revised experiment; it cannot be presented as a fresh held-out validation.
- A completed earlier validation period may enter a later training window once its outcomes are available, under the declared retraining procedure. This is ordinary chronological retraining; it does not authorize choosing the procedure using later validation results.

### Temporal boundaries and historical context

- Exclude training events/trades whose outcome or label is not available before the validation start, including positions or observation horizons extending into validation. Purge using the full outcome interval, not just the entry timestamp. Record exclusions and any additional gap/embargo with its rationale.
- Earlier price/volume data may be used for causal indicator warm-up at the start of train or validation, including the preceding 24 hours for rolling VWAP. Historical inputs are context; future validation/OOS prices and outcomes are not calibration data. Record the warm-up requirement and missing-history policy.
- Declare how validation events whose outcomes extend beyond the fold end are completed and attributed. Count each event once, and use its outcome in later training only after it is available.

### Reporting, evidence limits and exceptions

- Report each fold separately: dates, selected configuration, eligible observations/events, trades where applicable, exclusions, missing-data coverage, outcomes/performance and uncertainty where estimable. Observation-only studies report their defined event outcomes; they do not require an invented trading rule.
- Also report the variation across folds and an aggregate of the non-overlapping validation periods. Do not let a pooled average conceal weak periods or differences between assets/regimes; do not treat overlapping training folds as independent evidence.
- A two-month validation with few events is **limited or inconclusive evidence**, not an automatic success or failure. Keep such folds visible. Declare any minimum-evidence criterion before testing; do not invent a universal trade-count cutoff after seeing results.
- Eight plus two months is a default, not a mandatory duration for rare-event models or research into multiyear cycles. Document any alternative train/validation lengths, step, sample requirements and rationale **before testing**. Insufficient history or an incomplete final window must be disclosed rather than silently shortening the default windows.
- The ten-month design changes the calendar alignment relative to an annual cycle, but does not guarantee diverse or independent market regimes. Assess coverage and stability explicitly.
- Results already inspected during hypothesis development remain development evidence. A retrospective walk-forward replay on those dates must disclose that prior inspection; applying this protocol does not retroactively create an untouched validation set.

## Iteration and interpretation

Keep before/after comparisons on identical source coverage, fold boundaries, fee
assumptions and initial risk units. Change one component at a time where possible:
entry/exit, reward-risk geometry or sizing. Record baseline run/version and all
tried configurations. A changed position path can alter later eligibility; an absent
trade is not always a direct filter rejection. Compare matched setups only where
their identity and timing really match. Record qualifying opportunities blocked
by an existing position, with the setup identity, decision time and blocking
position identity, in the same run master (see OUTPUT_CONTRACT.md). No general
setup-rejection rationale log is required. Do not fabricate counterfactual fills,
outcomes or profit for blocked opportunities.

The shared runners produce the master, metadata and derived summary/parameter/period
analysis through existing research_results tooling. Read those computed summaries
before inspecting the ledger; use the existing analysis rebuild entrypoint when needed. All result
interpretations MUST compare gross and net-after-fee side by side.

The minimal consolidated table is grouped by model/submodel/version and the
declared research scope: number of closed trades; gross/net win rate; gross/net expectancy R/trade;
gross/net total R; gross/net profit factor; gross/net realized cumulative-R maximum
drawdown. State sample dates and fees once. OBSERVE leads with all unique closed
trades in its development window, including trades crossing diagnostic fold boundaries;
do not sum overlapping train folds. SELECTION reports train/validation and
non-overlapping validation aggregate. FINAL OOS is reported separately from development
data. Never present a development/OOS pooled total as independent confirmation.

Win rate = count(R > 0) / all closed trades, calculated independently gross/net;
breakevens remain in the denominator. Expectancy = arithmetic mean of trade R.
Profit factor = sum(positive R) / abs(sum(negative R)); undefined zero denominators
must be labelled, not silently replaced. Realized drawdown starts from zero and
uses chronological closed-trade cumulative R, with deterministic tie order. It is
not mark-to-market or compounded-equity drawdown. Zero-trade metrics are undefined,
not zero performance. Sparse samples and concentration/instability must be stated;
uncertainty/stress analyses use the existing requested evaluation methods.

For iterations show before, after and delta in closed trade count, gross/net WR
(percentage points), gross/net expectancy and total R; retain PF and DD in the same
compact comparison if useful. Explain fee drag and any unpaired population, open
trade censoring, gaps, low sample counts or inspected-test limitations. No automatic
claim of repeatable edge based only on a positive expectancy.
