> **Status 2026-12-02:** Phase 3 has retired the statistical-jump task. References to its implementation or CLI below describe prior revisions.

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

## Research/evaluation root retirement — 2026-11-01

The user authorized eliminating root research/ and post_modelling_evaluation/.
The maintained observer/batch remain in model_development/phase_1/; duplicate
root observer implementations are retired, not replaced by forwarding shims.
Shared raw validation, measured OHLCV caching/aggregation and exact-print lookup
now live in model_development/observation_cache.py and are reused across phases.
Its source bytes/cache-builder digest are unchanged, preserving current measured
cache identity; raw/cache data are not moved or rebuilt by this relocation.

The statistical-jump calculator and its tests/docs now live in Phase 3 alongside
the other evaluators. evaluate.py remains the public dispatcher and retains native
flags, selected-run requirements and render mode. Its declared existing numerical
solver remains models/statistical_jump_model/model.py; no solver/formula/default
change or duplicate numerical implementation is added. phase identifiers such as
post_modelling_evaluation are schema values and remain stable, not folder paths.

Existing runs/ and chart_exports/ from the retired evaluation folder are moved
under model_development/phase_3/ byte-for-byte, including every run.json, Parquet
and PNG. Historical path/hash/inspection evidence is not rewritten. Select the
new run folder explicitly for later diagnostics/rendering; immutable provenance
can still name its original location. Source/read/render contracts are unchanged.

Local imports, code provenance, compatibility model launchers, tests and current
documentation follow the new homes. Old root CLI/module paths are retired. No old
hash/path resume exemption or auto-substitution is added; an old exact-path resume
may fail rather than pretend the source path is unchanged. Exact removed source
bytes, before/after hashes and artifact moves are in the workspace migration bundle.
Earlier source-path retention promises are superseded only for these approved roots.

No market study/backtest, source-data cleanup, cache rebuild, model-rule change,
checkpoint, automatic phase transition, service/state change or deployment.

## Approved trading-core retirement — 2026-11-01

The user approved utils/closed_candle_context.py for the shared closed-candle
availability/evaluation boundary and utils/market_session.py for the NY/DST clock.
Paper-execution calculations now belong to paper_trading/execution.py, reused by
research/replay and legacy paper callers. Model development still has independent
observe/backtest/evaluate phases; paper and live remain separate major stages.

The root trading_core folder is retired after caller migration. Legacy Pre-NY
research calculations are preserved as indicator/legacy_preny.py because HYPE C1
still uses its historical ATR initialization; standard MA/ATR/ADX APIs remain
separate and unchanged. The pure profile primitive is indicator/value_area.py;
it does not replace the differently specified indicator/volume_profile.py API.
Wire validation reuses the existing byte-identical pinned live contracts module.

All six local frozen live candidates already embed their model-specific indicator/
profile/session calculations. Three Pre-NY candidates each contain the same three
indicator functions (9 AST matches). They do not import mutable indicator/utils/
paper/research implementations. No second set of live submodel scripts is created.
The user accepts redeploying models from scratch; this does not authorize replacing
or redeploying the live infrastructure. Frozen source/release hashes, operational
state/configuration, service activation and server infrastructure remain unchanged.
Local import and Docker build-source references follow the new file homes only.

CandleContext currently gates Phase 1 VWAP, Phase 2 VWAP/HYPE, and Phase 3 jump;
Kelly/MC outcome diagnostics do not need it. Existing operational paper/live paths
do not automatically acquire this boundary by moving it into utils. It controls
available input, aggregation/warmup and evaluation timing, not entry/exit rules.
Main-project defaults use the new utility. Explicit external legacy cores retain
their original clock and its imports through source-checked binding; no fallback
to another checkout, timing backdating, source/hash exemption or silent resume.

Historic manifests retain original identities. Exact old-path/hash resumes can
fail after retirement; exact before bytes and the relocation map are in the
workspace migration bundle. No old results, source caches or SQLite state are
rewritten. Earlier original-path preservation promises are superseded only for
the approved files/callers in this retirement. No new trading rule, study, market
backtest, sizing application or deployment is introduced.

## Phase 3 risk-tool relocation — 2026-11-01

The user authorized eliminating the root risk_research folder. Maintained Kelly,
Monte Carlo/stress and sizing calculators now live in model_development/phase_3/.
kelly.py and monte_carlo.py replace forwarding wrappers with the existing math.
Stress/scenario/block helpers and its sizing-study validation are consolidated
in monte_carlo.py. Independent volatility_sizing.py and indicator_sizing.py remain
separate; ledger_io.py owns validated common ledger input/output and receipts.
evaluate.py remains the sole documented public runner; it dispatches these local
calculators, preserves native task flags and explicit selected-run behavior.

Configs, the context data file, tool docs and tests move into Phase 3. Config
path_root is rebased to the SAME project root; internal config/data references
follow the new home. Dataset paths, cache directories, output locations, seeds,
formulas, sizing choices and calibration defaults are unchanged. Old reports,
run/evidence manifests and existing caches stay in place and are not rewritten.
New receipts capture the actual Phase 3 code identity. Old risk_research.* module
commands are retired; exact-path/hash historical reproducibility needs its
original source environment, not a silent namespace/hash exemption. Exact before
bytes/hashes and the relocation map are in the workspace migration bundle.

No study, real-data evaluation, backtest, automatic phase transition, sizing
application, deployment or live state change is authorized by this relocation.
The jump calculator/solver remain at their current declared paths; this move does
not incorporate or migrate them. Earlier no-relocation/original-caller-hash notes
are superseded only for the explicit Phase 3 import/path changes recorded here.

## Backtest consolidation — 2026-11-01

The user explicitly authorized eliminating the root backtest_engine folder.
Replay, metrics, exit-policy and legacy path-audit functions are now maintained
in model_development/phase_2/backtest.py. Phase 2 orchestration helpers remain
internal; backtest.py is the only public phase runner. Model decisions stay in
their strategy scripts. Actual fill/accounting math still reuses the unchanged
trading_core.paper_execution. Worker Config imports now go directly to that core.

All local executable callers/tests and local paper Docker build references are
adjusted. This does not activate, rebuild or deploy services. Existing remote
images/checkouts are not checked or switched. Existing support remains VWAP and
Pre-NY HYPE C1 on their declared interfaces; prepared-signal compatibility also
serves old Pre-NY workflows and the ORB app's shared metrics writer. No ETH/BNB
adapter, trading rule, sizing or new backtest is introduced.

The unused merge_candle_caches.py front door is retired. Its source and every
removed/modified file's exact original bytes/hashes are in the workspace migration
bundle, not another active engine. The uncalled research_exit_variants.py imports
absent legacy models; its exact source is archived under _archive/
backtest_retirement_20261101 because historical selected-exit evidence names it.
The moved path-audit cache helper retains its existing external legacy dependency
and does not imply those absent legacy models are now supported.

Historical run/evidence/release manifests are immutable and retain original paths
and hashes. They are historical identities, not promises that retired paths still
resolve. Exact-path resume depending on retired files or modified caller hashes
must fail explicitly; no exemption, shim or automatic source substitution is added.
Current frozen live release files/manifest and operational state stay unchanged.
Earlier instructions promising original caller hashes are superseded only for the
explicit import/path changes recorded in this migration bundle. No result artifact
or historical metadata is deleted or rewritten.

## Phase 1 implementation home — 2026-11-01

The maintained observer and batch helper now live in model_development/phase_1/.
observe.py is the public runner; observe_batch.py is its internal helper. Phase 2
imports the maintained schema/instrument helpers. The shared validated cache stays
in research/observation_cache.py because Phase 1/2/3 use the same implementation.

research/observe.py and research/observe_batch.py remain byte-for-byte frozen
compatibility sources for historical callers and exact-hash resume. They are not
parallel maintenance targets. Existing model compatibility helpers and historical
evaluation callers remain unchanged; new Phase 1 commands use the maintained runner.
No model/core path substitution or hash exemption is added to resume. Continue an
old run with its original paths; moving a model is not permission to resume it.

Relocation changes only bootstrap, explicit imports, project-root depth and cache
provenance path. Execution, validation, schema, fees, configuration and resume
checks are unchanged. Verification is static AST/source/hash comparison and
import/CLI-help checks only. No research, replay/backtest, data/state movement,
artifact deletion, deployment or automatic phase transition.

# Model Development Protocol — primary reference

Current path/status map, 2026-11-01. Active work is migration only; see the scope
clarification at the top of PROTOCOL.md. Do not implement new model/engine features
or run research/backtests in response to incomplete migration status notes.

| Phase | Current public runner under main project | Existing status |
|---|---|---|
| Observation | model_development/phase_1/observe.py | Observer and batch implementation now maintained in phase_1/. |
| Backtest | model_development/phase_2/backtest.py | Dynamic model/data loading and supported batch/grid; no automatic universal model support. |
| Evaluation | model_development/phase_3/evaluate.py | Existing calculators; selected-run Kelly/MC/jump and native compatibility tasks. |

Each phase is independently user-invoked. Model rules/calibration stay in one
maintained strategy script; indicators/calculators/execution remain reusable.

Maintained research models now live in main-project model_development/models/:
mean_reversion_by_vwap and trend_following_preny_profile_15m, each with one
full-history strategy MD. Shared standard indicators use indicator.research;
research CandleContext lives in main-project trading_core/candles.py. Frozen
legacy code and explicit executor-core compatibility remain for historical
callers/resume. Do not overwrite legacy formulas or weaken source/hash checks.

Six live candidates are LOCAL and separate from research. Existing service/state
paths are unchanged. This is not a deployment protocol or activation approval.

This folder remains the single canonical protocol. Main-project
model_development/protocol/README.md points here. Read PROTOCOL.md and
OUTPUT_CONTRACT.md for accounting/evidence rules and supported limitations;
RESEARCH_CONVENTIONS.md, OBSERVER.md and TECHNICAL_INDICATOR_STANDARD.md specify
their respective contracts. Migration does not create research evidence.

## Historical index and implementation notes

The sections below describe earlier stages and original links. Their former
runner targets and "not implemented" statements are historical, not current
instructions; the current map above takes precedence for paths/status.

# Model Development Protocol — primary reference

Pre-NY research now has a single maintained strategy under model_development/models/.
MA/ATR/ADX and second-layer order-flow are available through indicator.research.
Legacy formulas/paths stay frozen; see newest PROTOCOL.md migration record.

VWAP research now uses model_development/models/mean_reversion_by_vwap plus
main-project indicator.research VWAP/CVD and trading_core.candles. Historical
exact-hash resume paths are preserved; see newest PROTOCOL.md migration record.

Local live consolidation (2026-11-01): six isolated candidate scripts now exist
with a single pinned shared infrastructure version and offline parity evidence.
Operational callers, calibration/config binding and state/service migration stay
separate and pending. See the newest PROTOCOL.md record for exact scope.

Phase independence clarified: observe.py, backtest.py and evaluate.py are separate
user-invoked phase orchestrators. Phase 3 now optionally reads an explicitly
selected completed Phase 1/2 run for Kelly/Monte Carlo or statistical-jump; no
automatic progression or sizing application. Jump additionally needs explicitly
declared market inputs and diagnosis bounds; other tasks retain native inputs.
See the newest PROTOCOL.md and OUTPUT_CONTRACT.md records.

Latest Phase 2 status: backtest.py also owns --batch with a versioned model/
execution grid, multiple independent instruments, one compact master/metadata/
equity image and per-account metrics. One file per asset, strict data and supported
model interfaces only; see the newest PROTOCOL.md batch record and output contract.

Latest lifecycle status (2026-11-01): one shared Session now drives both HYPE
prepared intentions and VWAP prepared-candle models in Phase 2, using the existing
fill/accounting engine. There is no model-specific VWAP lifecycle engine. Phase 1
and live callers remain unchanged; see the top record in PROTOCOL.md for limits.

Latest Phase 2 status (2026-11-01): phase_2/backtest.py now supports --model for
the explicit single-source prepared-intention contract, with HYPE C1 migrated.
VWAP stateful callbacks and general grids remain pending. See the newest Phase 2
implementation record in PROTOCOL.md; older "no --model" statements are historical.

Path precedence update (2026-11-01): the user approved model_development/phase_1/
observe.py, phase_2/backtest.py and phase_3/evaluate.py plus separate live_trading/.
The additive foundation uses compatibility delegation; dynamic model backtesting,
unified Parquet evaluation and live consolidation are still pending. See the new
approved-destination record at the top of PROTOCOL.md. This folder stays canonical.

Updated 2026-10-31. This folder is the maintained home of the Model Development Protocol.
The canonical files stay at their existing paths; do not create a competing protocol.

1. **Phase 1 — Observation:** observe → selection (seleksi) → final OOS.
2. **Phase 2 — Backtest:** geometric simulation with evolving equity.
3. **Phase 3 — Post-modelling evaluation:** Monte Carlo/stress, Kelly,
   dynamic position-sizing research, and statistical jump regime classification.

## One global public runner per phase

| Phase | Runner under the main project | Status |
|---|---|---|
| Observation | `research/observe.py` | Dynamic `--model`, data and batch/grid entrypoint exists; supported adapters only. |
| Backtest | `backtest_engine/replay_aggtrades.py` | Agreed global target. Shared geometric replay exists; dynamic `--model` orchestration is not implemented yet. |
| Post-modelling | `post_modelling_evaluation/evaluate.py` | Agreed dispatcher target, not implemented; reuse current calculators. |

Model decisions remain in one model script; parameters belong in configuration.
Global runners orchestrate data/jobs/output and call reusable components. One
public script does not mean copying all indicators/calculators into a god file.
The current Pre-NY `strategy.py --backtest` is transitional compatibility, NOT
the required global Phase 2 front door. Do not make a new runner per experiment.

PROTOCOL.md v6 contains the controlling global Phase 2 input, responsibilities,
metrics, output, Phase 3 handoff, source inventory and remaining implementation
checklist. This update records design; it does not implement missing CLI flags.

Read these together. Default observe reports its full development sample.
Selection uses internal rolling chronological validation; final OOS is a separate
frozen/prospective evidence stage within Phase 1. See PROTOCOL.md v6 for scope,
phase relationships, evidence rules and implementation limits.
Its Phase 3 statistical-jump design record contains the primary paper, formulas,
existing-code audit, proposed single-script contract and equity/regime attribution.
The initial confirmed scope is diagnosis only, with 1D UTC regimes per asset.
The Phase 3 baseline implementation record identifies the single entrypoint,
reused dependencies, fixed defaults, output contract and synthetic-check limits;
market performance, switching forecasts and automatic selection remain unvalidated.
The shared OHLCV adapter record documents raw/cache/direct-input modes for jump
evaluation. It reuses `research/observation_cache.py` plus CandleContext; the legacy
`indicator/ohlcv.py` consumers remain unchanged.
Template B is the selected jump-chart standard: price, realized gross/net equity,
daily regimes and entry-regime events on shared UTC calendar axes. The same script
can render saved runs into separate exports without refitting or changing originals.

1. [PROTOCOL.md](PROTOCOL.md): three-phase model development structure, objective, fixed-risk observe versus geometric
   backtest, costs, observe/selection/final-OOS stages, internal 8/2 validation, iterations and
   minimal gross/net interpretation.
2. [OUTPUT_CONTRACT.md](OUTPUT_CONTRACT.md): phase-specific artifact contracts;
   one folder per run, observation master/metadata and geometric backtest equity image.
3. [RESEARCH_CONVENTIONS.md](RESEARCH_CONVENTIONS.md): one script per model,
   shared components, CandleContext, VWAP, CVD and order-flow agreements.
4. [TECHNICAL_INDICATOR_STANDARD.md](TECHNICAL_INDICATOR_STANDARD.md): independently
   reusable MA/ATR/ADX APIs and their initialization/warmup conventions.

Original convention paths redirect here for compatibility. The older reusable
[v2 protocol](../../work/protocol_20260927/docs/trading_research/PROTOCOL.md)
is a historical source (link resolved from the workspace root as
`work/protocol_20260927/docs/trading_research/PROTOCOL.md`); its model-specific
libraries do not become defaults for other strategies. Research reset/checkpoint
documents remain historical evidence, not competing current protocols.

The first shared observer is documented in [OBSERVER.md](OBSERVER.md), including the existing-code audit, model interface, exact supported scope and command template. Other legacy models require explicit interface/parity work; they are not automatically migrated.

New models belong under `C:/Users/adjop/OneDrive/Documents/golden-goose-project/models/`, one folder and one maintained strategy MD per model. See PROTOCOL.md for iteration IDs and user-selected numbered checkpoints.
