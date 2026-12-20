## Scope note — 2026-12-02

The statistical-jump diagnostic was retired from Phase 3 on 2026-12-02. Earlier formula, command, and output records describe archived behavior. Recover its source from Git history when inspecting a historical receipt.

## Research copy and exclusive operational stage — user clarification, 2026-11-02

The maintained research copy stays in model_development/models for every model,
including after promotion. At most one operational copy per submodel may exist:
paper_trading OR live_trading. Promotion moves the whole operational package;
research is not moved/deleted and operational copies do not follow research edits.
Research-only models may stay research-only until explicitly selected for paper.

User-declared live scope is two BTC on-chain submodels (fixed_0_7 and the four-year
P5/P95 variant), operating as Telegram signal notifiers with no exchange execution,
and ETHUSDC Pre-NY profile trend following on 15m. Paper scope is Binance HYPEUSDT
C1, Binance BNBUSDC C2 and volume-profile mean reversion. At the user's delegated
selection request, its research reference is LTCUSDC v31 baseline_intersection:
saved fee-net historical evidence is verified against the existing v31/v32 audit
hashes. V32 is sizing evaluation of v31 entries, not a new entry model. V33 paper
has different fill timing/risk and cannot inherit the v31 return claim. This is
selection from inspected history, not new OOS, and changes no operational sizing.
Current HYPE scope is research preparation only, with its existing causal C1
calibration. No fixed paper calibration renewal or market backtest is requested.
Stage declarations do not authorize account activation, messages, orders or deploy.
Current frozen-candidate location is not proof of deployment or integration.

Audit and bind each model's actual strategy version, contract, data source,
execution/notifier interface and independent operational state/configuration.
Keep unsupported interfaces explicit. The existing HYPE prepare_backtest interface
and global phase_2/backtest.py remain its research path. Preparing that path is not
permission to choose new risk/calibration rules or run a market backtest.

## Minimal scripts and reuse — user precedence, 2026-11-02

Recurring protocol tasks must reuse and extend their maintained shared runner or
calculator. No new backtest, observe, evaluate or sweep script per request, model,
asset, parameter set or iteration; represent variants in configuration.

Keep each model's decision flow in its existing strategy script. Substantial new
entry/exit/filter behavior is an update to that script, not a new experiment script.
For analysis, extend an appropriate existing script first. A new model-local helper
is allowed only for a distinct concrete responsibility that cannot reasonably fit;
keep the model in one or a few scripts. Reusable analysis stays in shared components.
Indicators remain separate where their responsibilities differ; execution/accounting
stays in the shared engine rather than being copied into strategies.

Temporary helpers, staging copies, migration evidence and unrequested reports do
not belong in the main project. Do not maintain a second implementation outside it.
Update existing protocol/rules documents instead of generating new ones. This rule
supersedes earlier helper/evidence practices going forward; it does not authorize
deleting existing artifacts/history or changing frozen live behavior.

## Operational package placement — 2026-11-03

Research copies remain permanently in model_development/models. Current operational
copies are exclusively live (ETHUSDC Pre-NY and dual BTC MVRV signal monitor) or
paper (Binance HYPEUSDT, BNBUSDC and existing LTCUSDC paper_v33). Each package has
one strategy.py and contract.json; related BTC branches share one script and pinned
model_config.json. Runtime accounts/configuration are external; promotion moves
the package and starts fresh live state. Imports do not activate services.

Common verification lives in utils/model_registry.py; shared MVRV state/outbox and
Telegram IO are in utils/engine. Packages pin shared_engine_20261103_v3.json:
SHA-256 3ada9a4b42ef211c23fb5ad01694b6e38310d8c027e892e5329b40b18fdd66fe,
52 sources. V2 execution sources and old release manifests are unchanged. BTC is
signal-only and rejects funded databases. ETH binds the supported Futures factory;
HYPE/BNB bind the existing legacy paper manager, without a lifecycle conversion.

Original offline candidates/release/tests are preserved byte-for-byte under
model_development/models/legacy_frozen_candidates; old operational paths retire
without aliases or historical metadata changes. This supersedes older candidate-
location descriptions. Research entry rules remain unchanged. No study/backtest,
cache rebuild, state migration, activation, message, order or deployment occurred.
LTC v31 remains the selected historical research reference, not validation of v33
paper fills/exit/risk. HYPE fixed paper calibration remains expired. Historical
deployment configs remain compatibility sources, not certified package activation.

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

Research/evaluation root retirement verification closure, 2026-11-01:
root research and post_modelling_evaluation are absent. All 45 historical result/
chart files (4,926,229 bytes), including JSON metadata, are byte-identical at the
new Phase 3 destinations. Shared cache source bytes/builder digest are identical;
jump calculation AST changes are paths/bootstrap only. Original observer/batch
function/class ASTs match the maintained Phase 1 implementation after known path
normalization, so duplicate root implementations are removed.

22 observer/clock tests plus 4 subtests pass; 37 evaluator/runner tests plus 7
subtests pass. Migrated observer fixtures now target the maintained model/main
clock, while explicit historical clock compatibility and shadow rejection stay
isolated in subprocess tests. No production guard is relaxed. One existing pytest
collection warning comes from a contextmanager helper named test_directory;
it is recorded, not claimed warning-free. Post-removal shared imports, native
jump/render CLI help, solver and frozen live release hashes pass. No saved result
was re-rendered, re-fit, reclassified or rewritten; no market study/backtest, cache
rebuild, service/state change or deployment. Exact before source bytes and all
artifact hashes/move paths are recorded in workspace
work/model_development_restructure_20261101/research_roots_retirement.json.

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

Trading-core retirement verification closure, 2026-11-01: root trading_core
is absent. Six complete calculation-source ASTs match after the declared contract
import relocation; 9 embedded Pre-NY indicator function ASTs match and all 14 frozen
release source hashes are unchanged. 39 tests plus 5 subtests pass; the existing
runtime boundary assertion still fails on unchanged runtime/observer.py importing
live_engine.state_store (original inventory hash verified). No claim of a clean
full suite. Default and explicitly selected legacy clock bindings, shadow rejection,
event receipt-time availability, isolated local paper imports, all 91 Docker COPY
source paths, Phase 1 provenance and Phase 3 explicit clock source were checked.
Post-removal imports pass. No Docker build, server action, service/state change,
market study or backtest was run. Source bytes/hashes, path map and verification
are recorded in workspace work/model_development_restructure_20261101/trading_core_retirement.json.

## Three major stages — user clarification, 2026-11-01

The approved top-level lifecycle is model_development -> paper_trading ->
live_trading. Within model_development, the existing independent Phase 1 observe,
Phase 2 backtest and Phase 3 evaluate remain intact. Major stages do not imply
an automatic transition, shared mutable live calculations, activation or deployment.

paper_trading/ is now an approved structural destination. This pass creates its
README only: no engine, state, service, model or execution rule is moved. Existing
trading_core remains unchanged while its destination map is discussed. Its legacy
indicators cannot be removed solely because three local frozen Pre-NY candidates
embed equivalent calculations: maintained Pre-NY research and existing old paper
workers still import them. Six local frozen candidates have no mutable indicator/
trading_core imports; nine embedded Pre-NY function AST comparisons match after
normalizing the finite-value helper name. All 14 frozen release hashes match.
This verifies local sources, not actual server deployment or operational migration.

CandleContext is currently a research/backtest boundary used by Phase 1 VWAP,
Phase 2 VWAP/HYPE and Phase 3 jump diagnosis. Kelly/MC outcome diagnostics do not
need it. Existing operational paper/live paths do not use this class; their own
bar/session logic is distinct. It gates data availability, aggregation, warmup
and model evaluation; it does not choose trading rules, but can prevent or delay
evaluation and therefore affects which information a model can use and when.
A reusable utils/closed_candle_context.py destination is proposed, not approved
or implemented by this note. NY session clock and this data boundary are different
components. No indicator formula is substituted or called institutionally certified.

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

Phase 3 risk-tool relocation verification closure, 2026-11-01: root
risk_research is absent. 49 tests plus 7 subtests pass using the pinned project
environment and synthetic fixtures. All 40 moved calculation function/class ASTs
match their originals after declared import edits; four config roots and all
non-relocation preset values remain identical. The relocated context JSONL bytes
are unchanged. Post-removal canonical imports and all four native task CLI-help
checks pass; pinned live release, jump solver/calculator and Phase 2 backtest.py
hashes remain unchanged. No real-data study/evaluation/backtest, cache rebuild,
sizing application or deployment was run. Exact before bytes, mapping and checks
are in workspace work/model_development_restructure_20261101/phase3_risk_migration.json.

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

Backtest consolidation verification closure, 2026-11-01: the root folder
backtest_engine is now absent. Post-removal imports, script/module CLI help,
shared Config/on_tick identity and the pinned live release checks pass. Moved
calculation function/class ASTs match their originals after declared import/path
substitutions. 11 unit checks pass; one existing boundary test fails because
unchanged Pre-NY runtime/observer.py imports live_engine.state_store. The failed
assertion's AST and offending observer's original inventory hash are unchanged;
this existing issue is recorded, not repaired or claimed clean. No replay/market
backtest or research was run. Detailed before bytes/hashes, changes and verification
are in workspace work/model_development_restructure_20261101/backtest_consolidation.json.

## Reviewed four-folder cleanup — 2026-11-01

User authorized deleting uncalled or redundant legacy scripts, while requiring
confirmation before relocating indispensable protocol dependencies. Audit checked
2,847 source/config/document files and 245 scripts under infra/live_engine/
market_data/models, including metadata source digests. Four unreferenced legacy
CLIs were removed: volume-profile validate_open_poc_touch.py and
validate_profile_end_stop.py; jump audit_macro_regime_v03.py and
build_macro_regime_v03.py, plus one associated bytecode. Sixteen initial
candidates are retained because historical result/validation metadata records
their exact digests. Three byte-identical live infrastructure pairs are retained
because callers/frozen source identities still depend on them. 353 retained
source hashes are unchanged. No folder relocation, model behavior change,
research/backtest or server/service action. Active Phase 3 still loads the jump
solver from models/statistical_jump_model/model.py; relocation requires user
confirmation. Scope/exclusions, deletion hashes and callers are recorded in the
workspace work/model_development_restructure_20261101/LEGACY_CLEANUP_AUDIT.md and
legacy_cleanup_audit.json. This record supersedes earlier no-cleanup wording only
for the five specifically audited deleted files, not remaining protected sources.

## Authorized unused-folder cleanup — 2026-11-01

The user authorized removal of scripts outside the main protocol. Local audit
found no external source/config/document callers of loader/trade_loader.py or
mc_integration's MultiCharts examples, and no references in the 40 inspected run.json
files (up to 4 MB each; excluded .git/.venv/browser/node caches). These two root
folders were deleted after exact file/hash and path/reparse checks: 5 files,
26,945 bytes including bytecode. No last-execution date is established; filesystem
or Git dates are modification evidence only, not proof of use/non-use. Loader's
latest Git change is 2026-06-08; MultiCharts has no recorded Git commit here.

infra, live_engine and market_data remain linked to existing deployment/workers;
models still supplies the Phase 3 solver and historical/live sources. They are not
classified as disposable folders by this pass. The explicit deletion authorization
supersedes earlier blanket no-cleanup wording for these two audited folders only.
All 157 checked research/shared/frozen-release/original-live source hashes remain
unchanged. No strategy, state, service, saved run or resume source was deleted;
no research/backtest was run. Detailed hashes and evidence are recorded in the
workspace's work/model_development_restructure_20261101/cleanup_unused_folders_20261101.json.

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

# Model Development Protocol — v6

## Active task scope — migration only, clarified 2026-11-01

The user explicitly clarified that this task is migration only. Continue checking
structure, paths, imports, compatibility references and documentation. Do not
interpret missing Phase 1/ETH/BNB adapters, dynamic sizing, partial-exit support,
or any engine limitation as authorization to implement a new capability. Do not
choose/reconfirm trading or sizing rules, run new research/backtests, or alter
model behavior as part of this migration. Static source/path/hash checks are
appropriate. Previous synthetic parity results are historical evidence, not new
runs requested by this clarification. Preserve original artifacts, exact-hash
legacy/resume sources and operational service/state paths.

Documentation-only reconciliation, 2026-11-01: current runner/model/shared paths
were checked statically; conflicting foundation status is now explicitly historical
in the front-page maps. Frozen release and original-source hashes remain intact.
No Python source, strategy rule, configuration, engine, data, test, run, live state
or service is changed by this pass. No backtest/test suite or research was run.

## Pre-NY research and shared indicator migration — 2026-11-01

Maintained research family home: model_development/models/
trend_following_preny_profile_15m/strategy.py and its sole full-history RULES.md.
The single strategy file now owns baseline confirmation, effort/result labels,
selectors, completed-bar evaluator, C1 thresholds/calibration and preparation.
Generic NY clock/profile and LEGACY hourly ATR still come from declared shared
trading_core primitives. They are not silently replaced by standard research
ATR/ADX/MA math. Source calculations, C1 180d/min25/1d embargo/60d blocks, 0.5%
risk, 10% TP1 at 1R and POC/time remainder rules remain unchanged.

The new maintained script exposes model APIs, including prepare_backtest(request),
not a per-model public runner. Use model_development/phase_2/backtest.py --model
model_development/models/trend_following_preny_profile_15m/strategy.py with declared
source/provenance/units/config/output. HYPE C1 is the same supported frozen prepared
configuration. ETH/BNB backtest adapters and the global Phase 1 model interface are
NOT added by consolidation; unsupported capabilities still fail explicitly.
No model decision is moved into a global indicator or runner.

Shared standard MA, ATR, ADX/DMI and their common math are now independently
available from indicator.research.moving_average, .atr, .adx and ._common.
indicator.research.trend is only the optional composition callback/reexports.
The shared second-layer order-flow API is indicator.research.order_flow, reusing
main-project CVD and CandleContext. Formulas/defaults remain unchanged, including
wilder_talib_seed_v1, open-to-close price interpretation and configurable temporal
defaults. No claim of institutional certification, causal motives or predictive
validation. Legacy short-name indicators and frozen Pre-NY/live formulas remain
untouched and are not interchangeable initialization conventions.

Old root Pre-NY model/runtime, helpers, tests and executor indicators remain frozen
compatibility sources, not parallel maintained research implementations. They
retain exact hashes for historical callers/results. The old RULES.md is a redirect;
all its previous text, ITER/checkpoint IDs and readouts are preserved verbatim in
the maintained document. Other old MDs/runs are historical and are not moved or
cleaned up. No new research iteration/checkpoint is created by relocation.

Verification: 3 migration tests, 5 model tests and 42 standard/CVD/order-flow tests
passed with warnings treated as errors. Actual global CLI comparison uses 205
synthetic days and confirms old/new master accounting and metrics equality after
excluding source/run provenance; validates nonzero closed outcomes, C1 calibration,
entry eligibility, partial TP and 0.5% geometric sizing. Shared indicator suite
reuses existing TA-Lib-reference fixtures, independent selection/warmup and
future-invariance/price-direction interpretation checks against the new modules.
Legacy short-name checks remain on their old APIs. Original source hashes and all
57 inventoried live Python hashes remain unchanged; frozen local live release
verification still passes. No new numerical engine or full checkout is copied.

No full-market replay, service/collector wiring, state migration, activation,
deployment, artifact removal or auto phase transition. The approved live candidates
stay separate from these mutable research modules. Next model migrations/capability
extensions require explicit contracts/parity; this does not imply all submodels
are compatible with every runner.

## VWAP research canonical-home migration — 2026-11-01

The maintained model is now model_development/models/mean_reversion_by_vwap/
monthly_sd_reversion.py; its sole maintained strategy/history MD and tests live
beside it. Shared VWAP/CVD are indicator/research/vwap.py and cvd.py; the research
clock is trading_core/candles.py in the main project. Pure calculation bodies
remain unchanged; CandleContext only redirects its measured-delta import.
Defaults and ITER-001..005/checkpoint history remain unchanged. No new iteration,
checkpoint, edge finding or deployment is inferred from relocation.

Global phase runners now default --shared-core to the main project, while explicit
legacy cores remain supported. Model-declared SHARED_INDICATOR_NAMESPACE binds
indicator.research separately from indicator.vwap; legacy formulas are untouched.
Provenance captures the actual imported canonical components, excluding stale
temporary fixture modules. Source cache format, identities and builder are unchanged.

IMPORTANT: old models/mean_reversion_by_vwap/monthly_sd_reversion.py, its grid/tests
and executor component sources stay FROZEN for existing exact-path/hash batch
resumes. They are historical compatibility copies, not maintained competing model
implementations. A forwarding shim was deliberately deferred because it would
invalidate saved model hashes. Do not edit those frozen files or rewrite old run
metadata. Existing orchestration hash compatibility explicitly allowlists the
pre-migration observe/observe_batch versions only; source/model/clock changes still
block resume. New-model paths cannot automatically inherit old-model jobs.

The current strategy MD includes every previous iteration/readout verbatim; its
former location is a redirect. Historical grid, cache and runs stay where they are.
Use the new model path for fresh research. Example independent commands:

    python model_development/phase_1/observe.py --model model_development/models/mean_reversion_by_vwap/monthly_sd_reversion.py <data/window/risk/provenance/output flags>
    python model_development/phase_2/backtest.py --model model_development/models/mean_reversion_by_vwap/monthly_sd_reversion.py <data/capital/units/provenance/output flags>

No --shared-core is needed for the new main-project default. These are command
shapes, not executable full-market runs. Phase 1/2/3 stay independently invoked.
Output contracts remain unchanged; model source hashes and Phase 2 batch job IDs
change with provenance, while parity maps those IDs before comparing accounting.

Evidence: 12 canonical model tests and 3 migration tests passed with -W error;
migration cases compare actual observe/backtest masters for month/week and batch,
explicit legacy-core compatibility, old-resume carry and rejection of changed
formula/path dependencies. 46 runner/evaluator tests passed before the final CVD
dependency/fingerprint refinement; final focused checks are recorded in the task
result. Component checks reuse the previous numerical/clock suite against the new
homes. One old prepared-signal-loader case is explicitly outside that contract:
the main legacy loader lacks the executor test's availability validation. It is
not claimed migrated or repaired; the new global Phase 2 guards timing separately.
No real-market replay, cache rebuild, artifact deletion or live switch is performed.
Other research indicators and Pre-NY research model relocation remain pending.

## Six local live-submodel candidates — 2026-11-01

The approved live_trading/live_model destination now contains six independent
decision/calculation scripts: pre_ny_eth.py, pre_ny_bnb.py, pre_ny_hype.py,
btc_mvrv_fixed.py, btc_mvrv_p5_p95.py and volume_profile_reversion.py. Each contains
its strategy-specific calculations rather than importing mutable research/model
formulas. This completes LOCAL consolidation and the stated offline parity checks;
it does not activate a service or establish a deployment protocol/frozen server
release. Current operational callers, processes, databases and modes stay intact.

Pre-NY embeds the existing NY clock, profile geometry, legacy MA/ATR/ADX snapshots,
effort/result, selectors, preparation, evaluator and SessionObserver. Each script
is bound to its asset/policy; unsupported assets are rejected. The clock-time and
indicator serialization helper names were disambiguated during consolidation.
Each file also owns frozen copies of its local Binance/Lighter paper account
presets through account_configuration(venue): ETH/HYPE TP1 is 10% at 1R, BNB
TP1 is 10% at 2R, with original costs/capital/allowed-risk settings. Entry,
partial-fill, remainder exit, fee and equity traces match the source engine for
all three. These are declared local presets, not a choice of active server mode,
real venue fees, credentials or proof of operational config binding.
Numerical conventions remain the legacy ones; no silent switch to the newer
research indicator standard. HYPE still requires an explicitly supplied valid
C1 calibration artifact; the release does not invent, select or bind a server's
current artifact. Collector-produced input schema/coverage remains a caller
contract, with existing readiness/availability guards preserved.

BTC scripts each own normalization/vintage validation, the original expanding
MVRV Z-score, causal prior-day 1460-observation P5/P95 when applicable, zones,
pending/readiness/balance-dependent BUY/SELL/WAIT rules and future-close timing.
Both reuse ONE versioned Decimal ledger; it calls the selected model's policy,
not copied decisions inside the shared engine. initialize receives explicitly
named source_total_capital and keeps the original weight 0.5: source total 1000
means initial branch cash 500. The other half is not another account in that DB.
This preserves source per-account balances/actions/IDs/fees/marks in the tested
traces; it is not a new 100%-allocation sizing choice. Candidate databases are
dedicated, and the legacy dual-account configuration fingerprint is rejected.
Nonhistorical callers must still validate fresh immutable-vintage data before
apply_day; paper/alerts and signal zones are separate from exchange execution.

LTC embeds the existing paper_v33 session/profile calculation, first-touch and
direction/location/distance selection, PocPaperManager bracket resolution and
Model cursor/state logic. It retains actual next-public-print fills and differs
from v31 research fills. Shared execution/state/public-feed classes are pinned.
Its existing mr_code_hash protection rejects cross-code reuse of an old DB; no
automatic state conversion/reset is supplied or implied.

Shared infrastructure is snapshotted ONCE per version under live_trading's
execution/frozen_v1, state/frozen_v1 and collectors/frozen_v1. It is reused across
the candidates; no full checkout or per-model numerical engine is copied.
paper_execution, transport contracts, state stores and public adapter retain
source ASTs. The order manager changes import destinations only. The BTC ledger
retains fill/accounting math, adds the declared allocation-weight check and calls
model-owned decision/next-close callbacks. Original implementations remain for
current callers, not as a second mutable import path inside candidate models.

live_model/release.json records code and legacy-source hashes, six interfaces,
Python 3.13.7 and installed numpy/pandas/requests/websockets/tzdata versions,
source-function provenance, allocation and state limitations. The package's
load_model(name) is a generic local loader, not a feed/order runner. It and direct
model imports validate release hashes and dependency versions. A different frozen
source/environment fails clearly; research-source changes do not enter candidate
calculations. Existing inventory remains local audit evidence, not server state.

Verification: 12 new top-level consolidation tests pass with -W error. One of
them also runs 14 existing LTC behavior cases against the new implementation.
Coverage includes Pre-NY entry/sizing/rejection/preparation/profile/deadline and
session-lock parity; BTC indicator/threshold causality, independent paper/alerts
ledger rows and missed-close expiry; LTC duplicate/gap/recovery/fee/compounding/
bracket/restart/time-exit/DST cases; release tamper/version checks and isolated
imports that open neither network connections nor databases and load no mutable
research/model/indicator packages. 84 relevant legacy tests pass with NORMAL
warning settings. The legacy -W error attempt has four failures caused by
unclosed SQLite connections in existing tests; do not report that strict legacy
suite as clean. An initial default pytest temp-root access error was avoided
using a fresh verified project tmp path, without altering old folders.

All 57 original inventoried Python source hashes remain unchanged. No real API,
credentials, operational DB, service, container, deployment, artifact cleanup,
commit or push was touched. Full-market/shadow comparison, actual operational
calibration/config binding, server/runtime verification, collector/service wiring
and state migration remain separate work; synthetic parity is not market edge
or authorization to switch callers. Research phases stay independent.

## Phase 3 statistical-jump selected-run adapter — 2026-11-01

evaluate.py --task statistical-jump --run <completed-phase-1-or-2-run> now
reuses the existing statistical_jump.py calculator and Phase 3 run_input.py
validation. This is a separately invoked diagnosis, not a transition from
observation/backtest, an entry filter or an automatic application of sizing.
Select one model/instrument/configuration/submodel/portfolio, including nested
batch accounts. Preserve all selected closed trade IDs and original master
columns; position blocks/open censoring/other accounts remain explicitly counted
in source context. Retain and reconcile gross/net/fee totals and source hashes.

The caller still explicitly declares measured market input (--market, --input
with optional --cache-dir, or --candle-cache), instrument/venue/product, UTC
start/end and inspection status. Reject conflicting source provenance and
diagnosis bounds that would discard any selected decision/closed outcome before
fitting. Unknown-at-entry trades remain included. No automatic fitting-window
choice, account pooling or inspected-history promotion to unseen evidence.

Existing solver, features, Config defaults, causal fitting and attribution math
remain unchanged. Defaults: lambda 50, 3000 training/inference days, 300 warmup
days, six-month refit, 10 restarts, max_iter 100, seed 42; shorter synthetic
fixtures are explicit adaptations, not calibrated market settings. Retrospective
mode remains labelled hindsight. All-unknown/insufficient-history classification
still fails explicitly rather than fabricating a usable diagnosis.

One NEW diagnosis folder contains regimes.parquet, attributed_trades.parquet,
equity_regimes.png and run.json. No temporary converted ledger, source copy or
new strategy script. Source and output/cache folders remain separate and original
source files immutable. Phase 1 chart remains cumulative gross/net R. Phase 2
chart uses original initial capital plus realized source gross/net monetary P&L
at exits. Gross adds back recorded fees at OBSERVED quantities; it is not a new
fee-free sizing replay. Equity remains closed-trade equity, not mark-to-market.
Saved chart metadata retains capital/unit/basis, and render reuses saved daily
snapshots/outcomes without fitting, cache rebuild or changed originals.

The regression audit also found a pre-existing manifest-description mismatch:
the current cache builder emits a newer v2 validation description than jump
recognized. Jump now recognizes both known v2 descriptions only with its existing
current/allowlisted producer checks. Positive/finite checks, raw-source identity,
checksum, complete daily coverage and observed contiguous IDs/no discontinuities
remain required. Record-policy caches with unverified gaps/resets remain blocked;
there is no data repair, sorting or weakening of continuity requirements.

Native --task statistical-jump -- <native flags> and render --run after that
separator remain compatible; legacy --trades keeps its historical subset/R
contract. The stronger whole-account population checks apply to the new --run
contract. Volatility/indicator-sizing task adapters remain native only. Kelly/MC
retain their separate compact run.json-only output contract.

Verification: 43 infrastructure/lifecycle/batch/Phase 3 tests, 33 legacy risk
research tests and 15 jump tests passed with warnings treated as errors (91
unique tests). Includes actual CLI, full-column/account retention, typed zero
outcomes, unknown-at-entry retention, source mutation, preflight bounds,
raw/cache/direct-OHLCV parity, legacy formula/causality and saved-render checks.
Synthetic chart was visually inspected; all 57 inventoried live source hashes
remain unchanged. No full-market study, predictive validation, frozen live
consolidation, service change, artifact cleanup, commit or deployment is implied.

## Independent phase runners and explicit Phase 3 run input — 2026-11-01

User clarification is controlling: Phase 1 observe.py, Phase 2 backtest.py and
Phase 3 evaluate.py are SEPARATE user-invoked orchestrators. "Global" means shared
across compatible models WITHIN a phase, not an automatic cross-phase pipeline.
No phase automatically starts another or applies an estimated risk policy.
Passing an explicitly selected completed run as DATA is not a phase transition.

Phase 3 evaluate.py now has an explicit --run mode for --task kelly and/or
monte-carlo. Source is a completed Phase 1/2 run.json + trades.parquet. It reads
only source metadata/master, not raw market data, and does not call observation,
backtest, model decisions or a live service. Native task flags after -- remain
compatible, including statistical-jump render --run after that separator.
Other tasks do not yet accept the new Parquet/account --run contract.

Select exactly one model/instrument/configuration/submodel/portfolio using
explicit selectors whenever ambiguous. Batch nested account metadata and zero
accounts are recognized; no winner/default account or pooling is inferred.
Preserve every selected closed outcome and count excluded other-account trades,
blocks and known open-position censoring. Require completion, matching counts,
unique identities, serial position chronology, availability/decision/fill timing,
finite accounting and risk/gross/fee/net/R reconciliation. No silent crossing-trade
or unavailable-outcome exclusion. Source coverage supplies the calendar horizon;
do not invent it from trade extrema. Source bounds/partial calendar boundary bins,
units, fee configuration, inspection and iteration/checkpoint are retained.
Source master/metadata receive SHA-256 before reading and are checked again.

kelly_summary and resample_paths were extracted as reusable helpers in the existing
risk_research calculators, and their legacy CLIs now call those SAME helpers.
empirical_kelly and path_stats numerical kernels remain unchanged. Legacy JSONL
readers, presets, outputs and original session-calendar behavior remain supported.
Invalid/nonfinite inputs fail explicitly. No cloned numerical engine, temporary
JSONL ledger/config export or new strategy script is created.

New --run diagnosis uses UTC ACTUAL EXIT calendar bins. Kelly reports gross/net
empirical multi-outcome log-growth references with the existing calendar-cluster
bootstrap; quarter Kelly remains a reference, not a sizing recommendation or
execution-constrained optimum. No observed loss means no finite estimate; empty
samples remain insufficient. Monte Carlo uses the existing circular-calendar
block sampler and absorbing-zero calculator. Multiple trades in a day compound
within the bin rather than overwriting each other. This exit-calendar convention
is explicit and is NOT claimed equivalent to legacy NY-entry-session studies.

For Phase 2, default MC resamples observed net P&L/equity-before-entry pairs. For
Phase 1, there is no geometric capital: an MC sizing study requires explicitly
declared risk-fraction, initial-equity and max-leverage. The latter mode uses the
existing capped stop-risk scaling formula and is labelled ledger counterfactual,
not execution replay. Source gross/net/fees remain reported side by side; MC
estimates are explicitly net-only. MC DD is daily closed-equity-boundary DD, not
intraday closed-trade or MTM DD. Absorbing zero is a simulation convention, not a
liquidation/debt model. Paths are conditional resamples, not new market evidence.

New task output contract: ONE new folder containing run.json only, with the
requested task results, full parameters/seed, code/source hashes, account and
source accounting/context, scope and completion/failure. No sampled path files,
copied master, CSV/Excel or automatic report. Legacy task CLI artifacts and the
jump-regime contracts remain unchanged. Failed attempts cannot be overwritten;
the source run remains immutable. Any later application of a chosen sizing policy
is a separate explicit user decision to rerun Phase 2, not an automatic action.

Verification: 37 infrastructure/lifecycle/batch/evaluator tests and 33 legacy risk
tests passed with warnings treated as errors. Eleven evaluator cases cover known
gross/net Kelly values, reused-kernel seeded MC parity, ambiguous/batch-nested
account selection, fixed-risk versus actual-account modes, multiple same-day and
same-timestamp print-ordered trades, zero/no-loss inputs, invalid accounting and
numeric helpers, immutable source hashes, failed status/no overwrite, legacy jump
render forwarding and actual CLI use from a neutral directory. Tests explicitly
prevent automatic Phase 2 invocation. Legacy sizing/stress CLI checks also pass.
All 57 inventoried live source hashes are unchanged. No real-market evaluation,
parameter optimization, deployment or predictive validation was performed.

## Phase 2 batch/grid orchestration — 2026-11-01

The sole public backtest.py front door now supports --batch --model <script>
--input <asset files...> --grid-file <json>. Internal phase_2/batch.py plans jobs
and calls the SAME dynamic loader, Session, execution engine and metric writer.
No model name, asset, indicator, session or selection rule is hardcoded into it.
Models still expose their supported contract; this does not migrate every legacy
submodel or turn unsupported features into capabilities automatically.

Grid schema_version=1 has separate optional model and execution namespaces of
nonempty unique-value lists, and an optional assets mapping for explicit venue,
product, quantity_unit and pnl_unit per instrument. Common CLI market declarations
may supply defaults; missing effective declarations fail preflight. Execution
grid keys currently cover initial_equity, risk_fraction, fee_bps and max_leverage.
Model parameters are validated by the selected model, not invented globally.
Scalar base configuration is inherited. Lists which are parameter values (e.g.
sd_levels) need an outer list of variants. The Phase 1 legacy flat grid is not
silently reinterpreted as this versioned namespaced Phase 2 grid.

Each asset/configuration/submodel has independent initial capital, positions and
equity. Deterministic batch_job_id and namespaced portfolio/job/trade IDs prevent
collisions even for identical setup IDs across assets/configurations. A batch is
all declared combinations, with no automatic ranking, winner or pooling. Repeated
realizations under different configurations are separate experiments, not new
independent market evidence. Outcome-driven choices still constitute selection.

Exactly one NEW output folder contains trades.parquet, run.json and
equity_curve.png. Shared caches remain outside the run, with the existing builder
and source identity/checksum rules unchanged. Jobs append to one typed Parquet
writer; there are no per-job run folders or copied model scripts. Per-account
closed/block counts and gross/fee/net totals are checked against the saved master
before completion. Charts reuse the existing equity/DD renderer, grouped into
separate currency-unit panels, with labelled independent accounts and their own
coverage endpoints. No summed portfolio equity or currency conversion is inferred.

run.json keeps the declared grid, effective model/execution/market configs, source
manifest, iteration/checkpoint/inspection, code fingerprints and each job's status
and account metrics. Root counts do not imply pooled performance. Each numerical
job can complete before the overall artifact pipeline completes. Job, source or
chart failure leaves the parent failed, completed rows retained and unstarted jobs
pending. A failed batch must not be consolidated as a complete study or reused as
a new output folder. Typed zero-trade masters and null rate metrics are retained.
Source changes between jobs/finalization and code changes prevent completion.

Supported scope remains ONE selected model script per invocation and ONE strict
raw Parquet per instrument. Multiple independent instruments and model/execution
variants are now supported. Same-instrument split files, Phase 2 resume, record-gap
policy, date/OOS isolation, dynamic trailing/limit protocols, funding/impact and
unmigrated model capabilities remain unsupported. Do not run Phase 1's exploratory
record-policy data through this strict path and claim verified continuity.
No live source/service, strategy formula, indicator or numerical engine changed.

Verification: 26 foundation/lifecycle/batch tests and six HYPE Phase 2 tests
passed with warnings treated as errors. Added checks cover deterministic grids,
single/batch numerical parity, multiple currencies/assets, duplicate identity
prevention, cache reuse, typed all-zero runs, source mutation, partial failure,
chart failure/no-overwrite and the actual public CLI with VWAP (two instruments,
four jobs, six independent submodel accounts). HYPE's enabled 205-day synthetic
CLI also passes. The synthetic multi-currency chart was visually checked; all 57
inventoried live source hashes remain unchanged. No full-market batch, throughput
benchmark, live change or new evidence of model edge is claimed.

## Shared research lifecycle — 2026-11-01

This implementation supersedes references below to a required "VWAP stateful
adapter" as a model-specific component. model_development/lifecycle.py provides
one Session contract, used by BOTH prepared intentions (including HYPE C1) and
prepared-candle models (including the existing VWAP create_observer). There is
no second fill engine or new script per strategy. The single Phase 2 front door
selects the declared supported interface; unsupported capabilities fail explicitly.

Ownership and supported callbacks:
- Model owns pending setup intentions, model-side accepted setup identity,
  qualification/block evidence, model features/calibration and entry geometry.
- Executor Portfolio owns actual fills, quantity, fees, partials and closed equity.
  Session asserts model/executor position identity at decision/print boundaries.
- Existing accept_fill(key, price, timestamp_ms) resolves actual-fill geometry and
  consumes the pending setup; record_exit updates model state at actual final fill.
  Optional on_execution(event) receives deep-copied entry_fill, partial_fill,
  exit_fill and entry_rejected (including cancellation/expiry reason) evidence.
- Notifications follow actual execution; a partial is not a new closed trade.
  Existing models without optional feedback still use accept_fill/record_exit.

Generic prepared-intention normalization is compatibility glue, not a strategy.
It preserves source feature availability, records delayed decisions at the actual
first eligible print and never resets the original entry-delay budget. Eligible
setups blocked by a position remain typed evidence without hypothetical outcomes.
Prepared candle models supply their own complete window/alignment, causal feature
preparation and evaluation callbacks; CandleContext still gates each snapshot.
Research clock and indicator package are bound to the declared checkout, without
replacing main-project execution modules or already-loaded legacy indicators.
Conflicting imports fail rather than silently changing formulas.

Session uses the existing paper_execution.on_tick for entry sizing, stop/target
triggers, partials, fees and exits. Absolute targets are retained exactly after
the entry fill; absent model time exits are represented internally as no finite
deadline, not a forced end-of-data close. Decisions see pre-print position state;
existing position execution precedes new fills, and no position is entered and
exited using the same consumed print. Equity after complete trades sizes later
entries; no intratrade MTM/cash resize is introduced. Nonpositive equity blocks
new risk visibly; liquidation mechanics are still unmodeled.

Phase 2 now drives both HYPE prepared intentions and VWAP's existing model through
this Session. VWAP's SD submodels retain separate accounts/capital; they do not
become a shared portfolio. No trading rule/model script, canonical indicator or
live execution source was changed in this lifecycle step. Phase 1 callers remain
unchanged pending their own lifecycle migration/parity; being reusable does not
automatically migrate them or any live service.

Default output stays one folder: trades.parquet, run.json, equity_curve.png.
Master adds explicit job/portfolio/instrument identity, complete closed-trade
accounting, partial remainder and trigger evidence, with null outcome fields on
blocks. Per-account metrics use the existing metric calculator and reconcile to
executed equity and gross-minus-fees. Multi-submodel charts show labelled separate
equity/DD lines on UTC time, without pooling. Completion is recorded only after
chart/master reconciliation; failed image output remains failed and cannot be
overwritten. Actual execution/research dependency paths and hashes are retained.

Supported scope: one strictly validated raw source/instrument, fresh state,
independent submodel accounts, fixed brackets/initial stop, configured TP1 and
optional time exits, pending cancellation/expiry and execution feedback. Generic
grids, multi-source/assets, live/persistent restart, dynamic stop/trailing/limit
queue protocols, size-dependent costs, funding and Phase 3 Parquet adapters remain
unimplemented. No new strategy rule or automatic promotion is implied.

Verification for this step: 18 foundation/lifecycle tests and six existing HYPE
Phase 2 tests passed with warnings treated as errors, including the enabled
205-day synthetic CLI. Cases cover original-engine fill/fee/quantity/equity
parity, actual VWAP multi-account artifacts, future raw-price mutation invariance,
delayed decision timing, partial/exit callbacks and deep-copy isolation, pending
cancellation/expiry across sparse prints, state mismatch, insolvency blocking,
zero/block/open censoring, failed-chart status and no-overwrite. All 57 inventoried
live source hashes remain unchanged; main/executor execution calculation ASTs
also match. No real-market run, live service test or full model-universe migration
was performed, and synthetic checks do not establish predictive validation.

## Phase 2 first dynamic model adapter — 2026-11-01

Implementation status update, superseding the earlier blanket "no --model" status:
`model_development/phase_2/backtest.py --model <script>` now loads a model with
`prepare_backtest(request)`. The first capability is ONE raw source and ONE
independent linear stop/time/optional-TP1 portfolio. The model returns the complete
causal signal population, execution Config, inclusive legacy session-date bounds,
metadata and timing validator. This is an explicit prepared-intention adapter,
not a universal stateful observer or ledger-resizing backtest.

The global adapter owns strict raw/cache validation, new output reservation,
failed-run metadata, complete timing evidence, source checks, identity/provenance,
and the call to existing run_phase2. It requires caller venue/product/quantity/P&L
units and iteration/inspection declarations. Existing global signal CLI remains
compatibility mode when --model is omitted. Unknown flags/capabilities fail.
There is no asset name, indicator, session or calibration gate in the global loader.

Pre-NY strategy.py now exposes prepare_backtest: its previous candidate/feature/
calibration block was extracted into this hook, retaining the original numerical
functions unchanged. Its --backtest CLI delegates to the global adapter. HYPE-only
rules, 180d/25-candidate/1d-embargo/60d calibration, frozen POC stop, 1R/10% TP1
and NY time exit remain model-owned. This is maintenance, not a strategy iteration
or new checkpoint. Legacy model CLI supplies its existing venue/unit assumptions;
the new CLI requires these explicitly. New provenance/configuration hashes differ
because code/ownership changed; prior run metadata is not rewritten.

VWAP's stateful create_observer alone is rejected: its absolute target at actual
fill and uncapped holding horizon are not coerced into mandatory-time signals.
General multi-file/asset/model/sizing grids, explicit report/warmup/outcome bounds,
shared callback/stateful model support, the full multi-job schema and unsupported
cost/exposure modes remain pending. Prepared signals are valid here only for the
declared fixed model/capital-compatible behavior; no blanket equivalence claim.
Artifact names remain trades.parquet/run.json/equity_curve.png; fields/metrics
reuse the transitional compact contract. No full market run or live code change.

Verification: eight new/foundation tests passed (including external dynamic model
loading, old-engine fill/fee/quantity/equity parity, partials, blocks/open/zero,
failure/no-overwrite, unsupported observer and CLI-help checks). Six existing HYPE
Phase 2 tests passed, with the 205-day synthetic CLI integration enabled. All
previous top-level model calculation ASTs other than the orchestration function
were preserved; 57 inventoried live source hashes remained unchanged. This is
synthetic correctness evidence, not full-market edge or exchange parity.

## Approved destination structure — 2026-11-01 (takes precedence for paths)

The user approved two top-level domains under the main project:
`model_development/` and `live_trading/`. Research models belong under
`model_development/models/<model_name>/`; existing root models/runs remain intact
until explicit migration/parity. Indicators, storage and general utils remain
outside both domains. Keep one research decision script per model/family and one
frozen decision/calculation script per live submodel. Model-specific indicators,
profile and order-flow behavior must be isolated from mutable research formulas.
Shared live transport/execution/state dependencies also need version pinning;
one model file alone does not freeze all behavior. No service switch is authorized
by local restructuring. Preserve signal-monitor, paper and real execution modes.

New public path destinations are:
- Phase 1: `model_development/phase_1/observe.py`.
- Phase 2: `model_development/phase_2/backtest.py`.
- Phase 3: `model_development/phase_3/evaluate.py`.

The initial additive foundation delegates Phase 1/2 to existing implementations
in isolated child processes, preserving relative input paths, argv, exit status
and historical artifact contracts. Phase 3 dispatches Kelly, Monte Carlo/stress,
volatility sizing, indicator sizing and statistical jump with their EXISTING
task flags/contracts. Reusable kelly.py/monte_carlo.py export existing numerical
functions, not new engines. Legacy commands remain compatibility paths.

This is NOT completion of dynamic Phase 2 --model/data/grid or the unified
Phase 3 --run/Parquet adapter. Existing signal replay still uses legacy outputs;
calculators still use their native contracts. Unsupported flags fail explicitly.
No model or indicator formula, cache builder, account, dataset or result is changed.

Live destination includes live_model/, collectors/, execution/, state/, config/,
monitoring/ and deploy/. live_model/inventory.json records six local source-tree
identities/hashes, not a transitive dependency lock, frozen release or observed
server state. Three Pre-NY policies share an evaluator; BTC fixed 0/7 and 4-year
P5/P95 share an engine; the sixth identified runtime is LTC paper_v33. Its
documented fill behavior differs from v31 research and must remain explicit.
Consolidation and parity of all six live scripts remain pending; no placeholder
scripts or mutable research imports are presented as frozen live models.

Canonical protocol remains THIS folder. model_development/protocol/README.md
points here until a complete document/link/redirect migration is performed.
No competing protocol or artifact cleanup. Earlier paths below are retained as
history/current implementation locations, not additional new public entrypoints.
Full data studies remain operator-run. Local checks cannot establish market edge
or unchanged exchange/server behavior.

Foundation verification: four new launcher/dispatch/reuse tests and nineteen
existing observer/cache/resume tests passed with warnings treated as errors.
Eleven new Python files parsed successfully; the inventory's 57 unique local live
Python source hashes remained unchanged. Help smoke tests covered both phase
front doors and all five evaluator tasks from a neutral directory. No full market
run, six-model consolidation parity, server inspection or deployment was performed.

Recorded: 2026-10-29; methodology updated 2026-10-31 (Asia/Jakarta). Owner: user.
Scope: strategy research, observation, backtest/replay and post-modelling evaluation.
This document is a protocol agreement. The initial shared observer implementation,
audit and its supported limits are documented in OBSERVER.md. No deployment architecture or authorization is implied.

## Model development phases — agreed 2026-10-31

Model development follows this structure:

| Phase | Work | Purpose |
|---|---|---|
| 1. Observation | OBSERVE → SELECTION (seleksi) → FINAL OOS | Explore the premise, select rules within development data, then assess a frozen candidate on unseen evidence. |
| 2. Backtest | Geometric backtest | Assess the strategy with evolving equity and declared sizing, costs and capital constraints. |
| 3. Post-modelling evaluation | Monte Carlo/stress; Kelly; dynamic position-sizing research; statistical jump regimes | Evaluate uncertainty, research sizing policies, and diagnose performance across market regimes. |

OBSERVE, SELECTION and FINAL OOS are stages within Phase 1, not three
top-level development phases. The detailed observation rules below remain in
force. Phase 2 and Phase 3 use identified model/configuration versions and source
evidence; reaching a phase does not itself establish success or validation.
No new numerical pass/fail gates are introduced by this structure.

Phase 2 uses the strategy identified in Phase 1 and declares its initial equity,
risk fraction/allocation, capital constraints and effective execution costs.
Keep fixed-risk observation results distinct from compounded-equity results.
Backtesting inspected history does not create another unseen OOS sample.

Phase 3 contains these shared evaluation components:

- **Monte Carlo:** evaluate uncertainty and sensitivity of strategy outcomes and
  risk. Specify the simulation/resampling method, assumptions and input evidence
  before running it; simulated paths are not new independent market evidence.
- **Kelly criterion:** choose position/risk size under the declared objective,
  estimated outcome distribution and constraints. Any claimed optimum is
  conditional on those inputs. The estimator, constraints and any fractional-Kelly
  choice remain to be specified; no universal optimal risk fraction is agreed.
- **Dynamic position sizing:** research causal risk/exposure policies, for example
  volatility targeting or separately defined indicator-based multipliers. Preserve
  the control, calibration history and risk-matched comparisons. Estimation or
  ledger-rescaling in Phase 3 is not automatically a full execution backtest;
  freeze the resulting policy and replay it through Phase 2 before claiming its
  geometric execution performance. Zero-size rejection, changed eligibility or
  position-path changes are strategy/procedure changes, not harmless rescaling.
- **Regime classification:** use a **statistical jump model** for this research
  work. It is a shared post-modelling evaluation component, separate from each
  strategy's decision flow. Features, fitting windows, regime count, jump penalty
  and evaluation method remain to be specified. This agreement does not implement
  or validate the component.

The Phase 3 list defines components, without imposing a new dependency order
between them. If Kelly sizing changes the tested risk policy, rerun Phase 2 for
that sizing configuration and preserve the earlier backtest. If regime findings
lead to a trading filter or other rule change, record a new strategy iteration
and apply the selection/validation rules to that change. A retrospective regime
description must not be represented as a regime known at historical decision time.

The existing selection and evidence rules apply across all phases: choices made
from outcomes remain selection, including Phase 3 sizing or regime-based choices.
Evidence used to make those choices cannot also independently confirm the revised
configuration. Preserve prior inspection history and obtain new unseen evidence
for revised claims. Phase 1 FINAL OOS supports the configuration/procedure frozen
for that assessment; it does not automatically validate later changes.

The v6 entrypoint and backtest contracts below are the controlling architecture.
Implementation status is separate: observe has a dynamic model/grid entrypoint;
the existing geometric replay has reusable execution but lacks the agreed dynamic
model CLI; a unified Phase 3 dispatcher is not implemented. The compact HYPE
adapter recorded later is transitional, not completion of the global interface.

## One public entrypoint per phase — confirmed 2026-10-31

There are exactly three model-development phases. Each has ONE maintained public
runner; it loads model/configuration/data or evaluation tasks dynamically. Internal
shared modules, pure indicators and calculators are allowed. This is not a demand
to combine unrelated mathematical components into a single enormous file.

| Phase | Canonical runner / intended command | Current status |
|---|---|---|
| 1 Observation | `<project>/research/observe.py --model <script> --input <sources...> --grid-file <json>` | Implemented single/batch entrypoint; model/exits supported only through the documented adapters, not every legacy model. |
| 2 Backtest | `<project>/backtest_engine/replay_aggtrades.py --model <script> --input <sources...> --grid-file <json>` | Canonical target reuses this existing global script. Its current CLI accepts prepared signals, not --model. Dynamic model/data/grid integration remains work to do. |
| 3 Post-modelling evaluation | `<project>/post_modelling_evaluation/evaluate.py --task <tasks> --run <completed-run>` | Target dispatcher, not implemented. Reuse existing Monte Carlo, Kelly, sizing and statistical-jump calculators; do not duplicate them. |

The main project root is
`C:/Users/adjop/OneDrive/Documents/golden-goose-project`.
These command shapes define the interface direction, not executable examples of
unimplemented flags. Exact flag/parser compatibility must be tested during
implementation. Do not create a fourth phase, per-asset backtest scripts, or a
new public sweep runner for each experiment. Sweeping is a mode/configuration of
the relevant phase runner. Configurations, not copied scripts, define variants.

Model scripts own setup acceptance/rejection, causal features/calibration,
direction, structural stop/target decisions, exit/update intentions, position
policy and asset-specific branches. The same versioned decision implementation
must be used in observe and backtest. Global runners own orchestration and shared
execution/accounting; they must not hardcode HYPE, VWAP, C1, POC, New York hours,
one-trade-per-day rules or a particular indicator. Model-defined quantities such
as calibration IDs are normalized at the interface, not special-cased globally.

The supported model contract must be shared/adapted explicitly from the existing
observer contract (`create_observer`, preparation/evaluation, fill/exit callbacks,
pending/positions/block evidence). The public factory name need not be renamed
merely for Phase 2. Inspect existing callbacks and establish parity rather than
writing a second model-specific trading flow. Unsupported capabilities fail with
a clear reason; one entrypoint does not make every old model compatible by magic.

`strategy.py --backtest` in the Pre-NY model is a temporary compatibility path.
It currently orchestrates model preparation and invokes shared `run_phase2`.
It is NOT the canonical global Phase 2 command. Move only orchestration/output
ownership to the global runner when implementing the standard; leave model
decisions/calibration in the model. Keep existing scripts/results callable until
explicit migration and parity checks, then deprecate redundant paths deliberately.
Do not change live/paper workers or deploy services as part of this research work.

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

See OUTPUT_CONTRACT.md for the detailed schema. No default Excel/CSV duplicates,
copied model source, per-trade files, extra consolidated narrative reports or
separate backtest scripts for reward/asset/indicator combinations.

### Phase 3 handoff and return to Phase 2

The intended single evaluator accepts completed Phase 1/2 run metadata+masters,
explicit model/submodel/config/account selectors, requested tasks and each task's
method/config/seed. Auxiliary market/features are supplied only when the chosen
task needs them (regimes/volatility/sizing); use shared measured-data/availability
boundaries. Never infer compounded equity from a fixed-risk observation ledger.

Tasks include Monte Carlo/stress, Kelly, dynamic-sizing research and statistical
jump regime diagnosis. Keep mathematical implementations separately reusable
under the one public dispatcher, preserving legacy callers until adapters/parity
exist. Current `risk_research` tools expect their old JSONL/CSV schema; the new
Parquet master is NOT already compatible merely by documenting this contract.
Regime charts currently plot cumulative R and must not be relabelled geometric
equity. Preserve each component's actual input/output/capability limits.

Sizing research may produce a versioned policy/configuration with its feature
dependencies, estimator/train windows, effective validity, multiplier/cap and
unknown-data behavior. A frozen policy returns to the same global Phase 2 runner
as configuration. Data fitting/selection stays in the model/policy component;
capital accounting stays in the backtest. A ledger-only scaling study cannot
establish execution parity if costs, fills, lot/minimum constraints, concurrency
or eligibility depend on size. No automatic deployment promotion is authorized.

### Audit inventory and remaining implementation — 2026-10-31

Controlling sources are this PROTOCOL.md, OUTPUT_CONTRACT.md,
RESEARCH_CONVENTIONS.md, TECHNICAL_INDICATOR_STANDARD.md and OBSERVER.md, indexed
by this folder's README and summarized in workspace AGENTS.md. Root-level
research_designs convention/technical-standard redirects point here. Do not
create a competing global protocol in an individual model.

Historical/supporting sources inspected:

- `work/protocol_20260927/docs/trading_research/PROTOCOL.md`: v2 history with
  useful 8/2 chronology, but includes Pre-NY-specific entry/sizing libraries and
  the old workflow; not the controlling global phase contract.
- `research_designs/RESEARCH_RESET_2026-09-24.md`: historical conclusions/cleanup,
  not current strategy or runner defaults.
- `research_designs/BACKTEST_ENGINE_README.md`: older shared-engine capability
  snapshot, not proof of the newly required global model interface.
- `<project>/models/trend_following_preny_profile_15m/docs/RESEARCH_PROTOCOL.md`,
  RULES.md and contracts: strategy-specific rules/history, not global defaults.
  Older copies under work/executor/pilot/staging folders are snapshots, not
  additional maintained protocols. No snapshots were deleted by this audit.
- `<project>/backtest_engine/README.md`, replay_aggtrades.py, results.py,
  research_exit_variants.py and paper_execution: reusable code exists, but the
  dynamic model CLI, general grids/position/exits and supported-cost contract
  remain incomplete. The compact HYPE path is not universal model support.
- `<project>/research/observe.py`, observe_batch.py, observation_cache.py:
  dynamic observation/model/grid/cache interface exists with explicit adapters.
- `<project>/post_modelling_evaluation/README.md`, statistical_jump.py and
  `<project>/risk_research` README/volatility/indicator-sizing notes: reusable
  calculators exist but no unified evaluator or fully migrated artifact adapter.
- `<project>/trading_core/README.md`: shared deterministic/runtime contracts;
  this does not establish a deployment standard for this research protocol.

Search covered accessible research_designs, named historical protocol copies and
main-project maintained source/docs. Some old temporary/test directories denied
access; this is not a claim to have audited every archived copy or whole-repo code.

Implementation sequence (not execution performed by this documentation update):
1. Confirm a shared model/intention/fill-callback contract by reusing observation
   interfaces and test features, exits, sizing and position state on small fixtures.
2. Extend the ONE existing global backtest runner with dynamic --model/data/grid
   orchestration and the Phase 2 artifact contract; do not add another model runner.
3. Migrate HYPE C1 and at least one unrelated model explicitly, preserving full
   before/after signal/fill/fee/equity parity on supported settings and recording
   deliberate behavior changes (for example unknown calibration NO_TRADE).
4. Verify raw/cache equivalence, availability/future invariance, multiple assets
   and variants, compounding/caps/partials/blocks, source/cost failures, zero/open
   censoring, no-overwrite/resume and image/ledger/metric reconciliation. Then let
   the user execute full data. Unsupported modes remain explicit failures.
5. Build the minimal Phase 3 dispatcher/adapters around existing calculators,
   including sizing-policy export/Phase 2 replay; retain old callers until tested.

No runtime code, model trading rules, result masters or server/service state are
changed by this v6 design/documentation update. No new performance validation is
claimed, and the earlier HYPE command is not retroactively made globally compliant.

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
`C:/Users/adjop/OneDrive/Documents/golden-goose-project/models/<model_name>/`.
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

The observer produces the master and metadata described in OUTPUT_CONTRACT.md,
not consolidated reports or research analyses. AI subsequently consolidates from
that master without rereading raw ticks for the standard metrics. All result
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
uncertainty/stress analyses are subsequent AI work, not mandatory output files.

For iterations show before, after and delta in closed trade count, gross/net WR
(percentage points), gross/net expectancy and total R; retain PF and DD in the same
compact comparison if useful. Explain fee drag and any unpaired population, open
trade censoring, gaps, low sample counts or inspected-test limitations. No automatic
claim of repeatable edge based only on a positive expectancy.

## Phase 2: transitional compact geometric replay adapter — 2026-10-31

Status clarification under v6: this records the implemented single-portfolio
adapter, not the canonical dynamic-model front door. The controlling global
contract above supersedes model-side orchestration as the target architecture.
Its historical API/command remains available pending explicit migration/parity.

The existing `backtest_engine/replay_aggtrades.py` now exposes `run_phase2` for
model-supplied causal signals. It reuses the existing `Config`, `Portfolio`,
`on_tick`, fill ordering, partial exit, fee and metric implementations; it does
not import a model, calibrate thresholds or create an alternative simulator.
Legacy `run`/CLI callers and their historical artifacts remain unchanged.
The first model caller is the existing Pre-NY 15m `strategy.py --backtest` entrypoint,
using the explicitly declared executor CandleContext dependency. No deployment
worker, global indicator formula or legacy observer is automatically migrated.

Size each linear-contract position from current closed equity times the risk
fraction divided by the actual entry-to-stop distance, capped by the configured
notional/equity limit. Fees affect closed equity before the following position.
Partial cashflows are consolidated when the complete logical position closes;
the curve is realized complete-position equity, not intratrade MTM. Reuse original
raw print order for entries/exits; no OHLC fill-order inference. Stop/TP1 fills
remain next-print-after-cross; time exit is first print at/after its deadline.

This path retains eligible final-source-day candidates. An unresolved final
position, including a partly realized position, is omitted from closed results;
only its open count/censoring policy is recorded. It is never force-closed at the
last source price. Qualifying setups blocked by an existing position retain typed
position_block rows without invented fills or P&L. A partial exit is not another
trade. Zero-trade WR/expectancy and undefined PF denominators remain null.

Output is one new folder with trades.parquet, run.json and the user-requested
equity_curve.png; see OUTPUT_CONTRACT.md. Metrics include gross/net WR and
expectancy R, net money PF, final equity, geometric net return and closed-equity
DD. Gross comparison uses the actual quantities of the net-funded portfolio,
not an independently compounded no-fee strategy. Fees, source/cost assumptions,
configuration, model/iteration identity, calibration records, code fingerprints,
prior inspection, data exclusions and completion/failure remain explicit.

The initial Pre-NY HYPE caller uses its frozen historical C1 180-day/60-day
feature-calibration schedule, not a newly selected 8/2 configuration. The user
explicitly selected NO_TRADE before adequate calibration/features. Model-specific
rules and this iteration stay in the model's existing RULES.md. Full-history
backtesting does not create unseen evidence. No funding, BBO/impact, additional
slippage, liquidation or exchange rounding model is claimed by this fee-only
next-print implementation. These missing Phase 2 realism dimensions must remain
visible rather than being described as zero measured live costs.

Verification uses synthetic data for calibration chronology/future invariance,
geometric sizing/partial fees, open-position censoring, typed position blocks,
no-overwrite output and the complete CLI. Legacy baseline/replay/paper checks
remain regression evidence only. Full HYPE market replay is left to the user;
synthetic success does not establish edge or current live parity.

## Phase 3: Statistical jump regime classification — design record, 2026-10-31

### Confirmed scope and implementation home

User-confirmed scope: **performance diagnosis first**, without an entry filter or
risk adjustment; **1D UTC per asset** as the initial market-regime timeframe,
independent of the strategy's entry/evaluation timeframe.

The requested shared home is
`C:/Users/adjop/OneDrive/Documents/golden-goose-project/post_modelling_evaluation/`.
Keep statistical jump feature preparation, fitting, inference, trade attribution
and its chart in **one maintained script**, proposed name `statistical_jump.py`.
Parameter variants belong in configuration, not versioned copies of that script.
Monte Carlo and Kelly are separate evaluation components in the same folder;
their mathematical implementations should be reused and relocated with explicit
compatibility work rather than duplicated. Tests may be separate.

This section is the canonical design record, not a claim of implementation.
Except for the user-confirmed scope and timeframe, numerical defaults and method
details below are proposals for the first implementation. No market validation,
new checkpoint, entry rule or automatic parameter optimization is established.

### Primary research and replication boundary

Primary reference: Shu, Yu and Mulvey, *Downside Risk Reduction Using
Regime-Switching Signals: A Statistical Jump Model Approach*, arXiv
[2402.05272v3](https://arxiv.org/html/2402.05272v3), especially sections 3.4.1-3.4.3.
The supplied 22-page PDF is the primary version, not an unspecified latest draft.

The paper uses two discrete states, three standardized risk/return features,
10 fitting initializations, a 3000-trading-day training/inference lookback,
six-month centroid refits and monthly jump-penalty selection using an eight-year
lookback of online 0/1-strategy validation results. Its trading experiment includes
10 bps one-way allocation costs and a one-day execution delay (a day-t signal
affects day-t+2 returns). These are paper settings, not global observe defaults.

Our diagnostic does not implement that long-or-cash trading strategy. Crypto UTC
calendar days, shorter available histories and any changed fitting/selection
schedule are declared adaptations. The global development 8/2-month schedule does
not become a replication of the paper's approximately 12-year/8-year design.
Insufficient history must be disclosed, not hidden by shortening windows.

The [author's library](https://github.com/Yizhan-Oliver-Shu/jump-models) provides a
reference solver. Its current
[Nasdaq example features](https://github.com/Yizhan-Oliver-Shu/jump-models/blob/master/examples/nasdaq/feature.py)
use nine features at half-lives 5/20/60, including log downside deviation. Do not
silently substitute that example for the paper's three-feature specification.
Exact paper numerical parity is not established: preprocessing/initialization
choices and the exact optimization candidate grid need explicit conventions.

### Proposed feature and optimization contract

Use one complete daily close series for one declared instrument/venue/product.
For the initial project convention, define arithmetic close-to-close return
`r_t = C_t / C_(t-1) - 1` and excess return `e_t = r_t - rf_t`, with `rf_t` a
same-period decimal return. A missing risk-free feed means an explicitly recorded
zero-cash-return assumption, not measured excess returns from a cash series.
These market-regime returns are distinct from the open-to-close measurements
specified for the order-flow indicator. Preserve that indicator convention.

For half-life h, let `q_h = 2^(-1/h)`. Proposed finite-history EWM convention:

```text
EWM_h(y)_t = sum(i=0..t, q_h^(t-i) * y_i) / sum(i=0..t, q_h^(t-i))
mu_h,t    = EWM_h(e)_t
DD_h,t    = sqrt(EWM_h(min(e, 0)^2)_t)
Sortino_h,t = mu_h,t / DD_h,t
x_t       = [DD_10,t, Sortino_20,t, Sortino_60,t]
```

This is downside second moment over all observations, not standard deviation of
only the negative-return subset. The paper's prose has a missing square root in
its DD expression; use the downside-deviation definition consistent with its
Sortino construction and the author's feature implementation.
EWM adjustment/seed, history origin, explicit warmup length and denominator policy
must be recorded. Proposed behavior: no fabricated first return or epsilon-sized
Sortino denominator; zero DD/nonfinite features remain unavailable. Declare warmup
before running. Reject unexplained missing daily coverage; do not forward-fill
prices or manufacture zero returns. Use CandleContext with explicit base,
calculation=1d and regime-evaluation=1d boundaries for candle-based preparation.

Standardize each feature using **fit-window-only** population mean and standard
deviation, then freeze that transform with its centroids until the next declared
refit. Constant/degenerate features or collapsed states must be flagged; do not
present two healthy regimes when the fitted sequence contains only one.

For standardized feature z_t, K centroids theta_k and discrete states s_t:

```text
min_(theta,s) sum(t=0..T-1, 0.5 * ||z_t - theta_(s_t)||^2)
              + lambda * sum(t=1..T-1, 1[s_t != s_(t-1)])
```

Proposed first baseline: K=2, ordinary discrete JM. Alternate state-wise centroid
means with exact dynamic-programming state assignment; use multiple seeded
k-means++ initializations and retain the lowest objective. DP solves the state
path exactly for fixed centroids; the joint alternating fit has local minima and
must not be described as a guaranteed global optimum. Record seed, restarts,
convergence tolerance/limit and final objective. No continuous/sparse JM or softmax
cost weights presented as calibrated regime probabilities in the baseline.

With losses `L_t(k) = 0.5 * ||z_t - theta_k||^2`, DP is:

```text
V_0(k) = L_0(k)
V_t(k) = L_t(k) + min_j(V_(t-1)(j) + lambda * 1[j != k])
```

Backtracking yields the retrospective path. The terminal state `argmin_k V_t(k)`
using only data available through t is the online inferred state for t, not a
forecast of t+1. Complexity is O(T*K^2) for fixed-centroid path decoding.

### Proposed inference, naming and parameter procedure

Deferred idea recorded 2026-10-31: estimate regime-transition frequencies and
later investigate current switching probabilities, with regime persistence as
the working assumption until evidence supports a change. The user explicitly
defers this extension in favor of the simplest paper-based baseline first.
An empirical transition matrix describes historical one-step frequencies under
its sampling/estimation assumptions; it is not automatically a calibrated,
time-varying probability of a switch now. For the daily baseline its step is one
daily observation, not one trade. Hindsight labels must not be used to claim
causal prediction quality. No switching-probability trigger, Monte Carlo regime
simulation, trading filter or live deployment is introduced by this note.

Keep two explicitly labelled inference modes:

- **Retrospective diagnostic:** full-period fitting/decoding may revise historical
  labels using later data. Label as hindsight; never imply entry-time knowledge.
- **Causal diagnostic (proposed main trade-attribution view):** fit/scale/name
  states only on preceding history; infer from completed available daily features,
  preserve the emitted state and its availability time. Do not rewrite earlier
  emitted labels after a refit or after observing future data.

Declare training length, refit schedule, inference lookback and DP initialization
before running. A finite rolling lookback (paper-style) and an indefinitely
accumulated forward DP are different methods. Do not claim parity between them.
After refitting/scaling, rebuild inference costs from permitted history in the new
coordinate system; do not carry old-centroid costs across refits unchanged.

Retain numeric state IDs plus fit-window feature/return profiles. Proposed display
names are relative risk/return descriptions supported by those profiles. If using
the paper's bull/bear mapping, rank training cumulative excess returns only and
record the mapping; neither state is guaranteed positive or negative. Do not name
states from strategy winners/losses. Low downside risk does not automatically mean
trending, and high downside risk does not automatically mean choppy. Neutral or
ambiguous profiles remain visible rather than forced into unsupported names.

Configurable parameters include lambda, K, feature half-lives/definitions, fit and
inference lengths, refit frequency, warmup, preprocessing, and label convention.
Proposed first sensitivity: K=2 and paper features fixed, lambda=50 as a declared
reference plus 0/5/15/35/70/150 from the paper's persistence table. That table is
not proof of the exact tuning grid used in the paper. Lambda=0 removes the temporal
penalty; a very large value can collapse occupancy. Larger penalties encourage
persistence but can delay detecting changes. No hard minimum duration follows.

Fit independently per asset. Lambda values depend on scaling, feature dimension,
sampling frequency and market behavior; a value is not a universal economic
constant or automatically transferable between assets/timeframes.
For initial diagnosis, show predeclared sensitivity results without automatically
selecting the parameter that maximizes strategy P&L separation. Compare state
occupancy, switching frequency, dwell durations, feature/return profiles and
robustness across adjacent parameters and chronological periods. These are
diagnostics, not accuracy against an observed ground-truth regime.

Any later optimization requires a declared objective and chronological selection
plan; do not minimize raw training SSE across lambda and call the resulting
unpenalized/noisy classifier optimal. The paper's net-Sharpe objective belongs to
its specified trading application and does not automatically suit diagnosis.
Outcome-driven choices remain selection even for an unsupervised classifier.
Preserve global development/OOS boundaries and use online labels when assessing
a procedure intended to be causal. Do not fit on reserved OOS for the main view.

### Proposed equity/regime chart and trade attribution

Current selected output is Template B (2026-10-31): four aligned panels with a
shared UTC calendar axis: daily price line, actual gross/net cumulative outcome,
daily market-regime strip, and discrete entry-regime marks. Date/month/year ticks
sit below the entry panel. This supersedes the initial two-panel trade-number
layout, which remains preserved in historical outputs.

For causal trade diagnosis, attach the latest regime actually available by the
entry decision (before actual fill), keyed by instrument, configuration and time.
A daily close label cannot annotate an earlier trade on that same day. Missing
warmup/labels remain unknown and counted. A position retains its entry regime for
whole-trade grouped metrics even if regimes change during the holding period.
Exclude position_block rows and end-of-data open positions from trade metrics.

Build the realized curve in deterministic exit order and color each trade's
increment using that trade's entry-regime attribution; title the strip accordingly.
An alternative contemporaneous calendar regime background must be separately
identified. Never color losses red and wins green and then call the colors regimes.
Do not split a closed trade's profit across intratrade regimes without actual
mark-to-market evidence. Observation shows cumulative gross/net R or money;
Phase 2 shows actual backtest equity/return under its sizing policy. Do not infer
percentage equity from fixed-risk R without a declared capital denominator.

Report closed-trade count/share, gross/net expectancy R and total R by entry
regime, with source dates, fees, unknown count and inference mode. Trade share is
not time occupancy. Preserve all trades and primary gross/net accounting; the
chart is diagnosis, not evidence that a regime filter would have made those fills.

### Existing-code audit and implementation checks

Read-only inspection found these reusable components in the main project:

- `models/statistical_jump_model/model.py`: two-state coordinate-descent/DP,
  rolling terminal-state inference, three features and a paper-style 0/1 study.
  Its current feature preparation seeds a missing first return with zero, uses
  `adjust=False` EWM and epsilon-clipped Sortino denominators. These differ from
  the proposal above; existing results are not silently migrated or certified.
- `models/statistical_jump_model/macro_regime*.py`: several separate historical
  versions with NY-session boundaries and extra semantics/ensembles. The frozen
  V05 document reports an observer-only audit that did not pass promotion. It is
  not the new UTC daily standard and must not be overwritten or relabelled.
- `risk_research/kelly.py`: empirical multi-outcome log-growth optimization and
  calendar-block uncertainty, with theoretical-versus-constrained-sizing limits.
- `risk_research/stress.py` and `common.py`: circular calendar-block Monte Carlo
  of ledger outcomes with sizing/stress scenarios. It is closed-trade accounting,
  not full intratrade equity replay. Existing callers/configs/tests must be traced
  before relocation; do not break them or copy an entire legacy package blindly.

The scan is not a whole-repository correctness audit; some historical workspace
folders are inaccessible. No existing component was moved or revalidated here.

Before accepting the new single-script implementation, require focused checks:
hand/brute-force DP parity on small sequences; objective non-increase during fit;
deterministic seeds/ties; fixed-centroid parity against a pinned author solver;
feature formula/warmup/zero-DD and gap validation; unchanged earlier online labels
after future-data mutation (including scaler/refit/selection); UTC availability
and entry-versus-exit attribution; no state renaming from future strategy P&L;
and correct gross/net chart reconciliation, unknown coverage and block exclusion.
State/window degeneracy and insufficient history must fail visibly or be explicitly
unavailable, not silently replaced with a successful classification.

Supporting primary references: the alternating-fit framework in
[Bemporad et al. (2018)](https://stanford.edu/~boyd/papers/fitting_jump_models.html);
the temporal-clustering financial estimator in
[Nystrup et al. (2020)](https://doi.org/10.1016/j.eswa.2020.113307);
and the sparse crypto extension in
[Cortese et al. (2023)](https://link.springer.com/article/10.1007/s42521-023-00085-x).
The latter motivates a possible extension, not a requirement to use three states
or its larger feature universe in this two-state baseline.

### Baseline implementation record — 2026-10-31

Initial implemented component version: `daily_utc_jump_diagnostic_v1`. Maintained entrypoint:
`C:/Users/adjop/OneDrive/Documents/golden-goose-project/post_modelling_evaluation/statistical_jump.py`.
Usage notes and separate focused tests are in the same evaluation folder.
This is shared evaluation infrastructure, not a new trading strategy iteration
or a user-selected checkpoint. The proposal/design history above is preserved;
this record identifies the subset now implemented.

The one new script owns preparation, fitting orchestration, inference, attribution
and plotting. It explicitly reuses the existing two-state numerical solver from
`models/statistical_jump_model/model.py`, with additional degeneracy/convergence
checks, rather than copying that solver or using the legacy feature pipeline.
Its selected research clock is the executor `trading_core/candles.py`; both
dependency files and the entrypoint receive SHA-256 fingerprints in run metadata.
Legacy scripts, imports, formulas, V01-V05 caches and historical outputs are intact.

Initial fixed configuration: K=2, lambda=50, DD(10)/Sortino(20)/Sortino(60),
adjusted finite-history EWM, 300 valid-return warmup days, 3000 valid fitting days,
3000-day rolling inference lookback, refit every six calendar months, 10 seeded
initializations, seed 42 and max_iter=100. These are recorded choices, not an
optimized per-asset recommendation. CLI overrides declare shorter-history
adaptations or sensitivity runs. No lambda search/selection is implemented.

The causal mode is default: fitting ends strictly before the row being inferred;
each label is checked through CandleContext at dependency availability. Earlier
online labels are preserved. The retrospective mode fits the last declared
training window within source bounds and decodes permitted feature history; all
such labels explicitly carry hindsight status and availability at run end.
Neither mode predicts the next regime or returns a switching probability.

Market input is measured OHLCV Parquet, with integer UTC opening `timestamp_ms`,
explicit base timeframe (default 1d) and optional availability/closed flags.
Calculation and evaluation are 1d. Strict CandleContext aggregation requires
complete base-bar coverage; sparse validated minute caches are not automatically
adapted. No new raw loader or cache is introduced. Optional cash returns require
daily input, otherwise the zero-cash-return assumption is recorded explicitly.
Warmup, degenerate fits, missing coverage and lack of usable labels cannot become
successful invented classifications. Historical close availability is an explicit
assumption when receipt evidence is absent.

Output labels use closing boundaries in `[start,end)`, with complete market
coverage through the close at end. Supplied earlier history is fitting/warmup
context. Later rows do not enter calculations. An optional reserved-OOS boundary
rejects report windows extending beyond that boundary; it is not an OS access
control. Prior-inspection status and the lack of independent OOS confirmation are
recorded. This diagnostic does not automatically select configurations.

Optional trade input is an existing observer master with complete source run
metadata. Require a single instrument/configuration/submodel/account view;
explicit selectors prevent accidental pooling. Closed trades are selected by
decision in `[start,end)` and actual exit before end. Entry attribution uses the
latest available regime at decision time. Unknowns remain included; blocks are
excluded. Hindsight attribution is separately marked. The chart plots gross and
net realized cumulative R in deterministic exit order, with each net increment
and strip cell colored by its whole-trade entry regime. It is not reconstructed
compounded or mark-to-market equity. No live execution or trade filtering occurs.

Phase 3 diagnostic output contract for this component:
`regimes.parquet` plus `run.json`; when a trade master is supplied, additionally
`attributed_trades.parquet` and the requested `equity_regimes.png`.
The original observation output contract remains unchanged. Metadata contains
exact configuration/source/code identities, fit windows/scalers/centroids,
relative bull/bear mappings, coverage/unknown counts, source fees and gross/net
per-entry-regime count/share/mean/total R. Output folders cannot be overwritten;
partial failures retain failed status. No automatic per-grid report collection.

Verification uses synthetic fixtures for DP brute-force/terminal-path checks,
feature formula/warmup/zero-downside behavior, equivalence to the reused solver,
coordinate-optimality checks, future-data invariance including refits, delayed
availability, coverage failure, entry attribution/experiment isolation, explicit
hindsight mode, output reconciliation, failed sources and no-overwrite behavior.
A separate synthetic preview exercises the default 3000/300/50 settings and
102 illustrative closed trades. It is demonstration evidence only.
Installed-location verification: all eight focused tests passed with warnings
treated as errors (`python -W error -m unittest discover -s
<project>/post_modelling_evaluation/tests -v`). The synthetic chart was visually
inspected for aligned trade/strip axes, gross/net distinction and regime colors.
No real-market classification, asset-specific parameter optimization, numerical
replication of published index performance, pinned external-package solver parity
or predictive validation has been performed for this component.

Kelly and Monte Carlo reuse locations remain `risk_research/kelly.py` and
`risk_research/stress.py`/`common.py`. Their relocation and any regime-conditioned
simulation are deferred compatibility work, outside this simplest jump baseline.

### Shared OHLCV adapter integration — 2026-10-31

Adapter version `daily_utc_jump_diagnostic_v1.1` implements the agreed data path
without changing statistical-jump features, fitting defaults, strategy rules or
existing execution/cache formulas. This supersedes the initial baseline's lack
of an automatic adapter for validated sparse minute caches.

For this new research/evaluation path, reuse the main project's
`research/observation_cache.py`: `candle_cache()` validates or reuses raw-derived
measured 1m OHLCV, and `aggregate_candles()` forms 1D UTC bars. CandleContext
then gates prepared daily bars and features at their declared availability.
`indicator/ohlcv.py` is not a dependency of this path; its ORB legacy consumers,
8-decimal outputs and historical formulas remain unchanged. This is not a blanket
migration of every legacy observer or a deletion of the legacy module.

The same maintained statistical-jump entrypoint accepts exactly one source mode:

- `--input <raw aggTrade Parquets...>`: existing global instrument checks and
  global cache builder, then daily aggregation. Use the shared default cache root
  `<project>/tmp/cache/observe/<instrument>` or explicit `--cache-dir`.
- `--candle-cache <folder>`: reuse a complete existing cache/manifest pair, with
  recognized current builder and validation identity, cached-file SHA-256,
  source path/size/mtime identity checks, one declared instrument and raw coverage.
  Original raw sources must still be accessible for the identity checks.
- `--market <measured OHLCV Parquet>`: retain direct candle input with explicit
  base timeframe/availability; bare sparse minute data do not bypass validation.

The cache and run folders must be separate. Shared builder source is unchanged,
so existing cache keys remain reusable. No copied daily files or new standalone
OHLCV script are created automatically. Cache/code/source/reuse identities,
source bounds, excluded first partial day and prepared timeframe are recorded in
run metadata. Source identities are metadata fingerprints, not full raw-content
hashes; cache and manifest receive full SHA-256 checks and source/cache stability
is checked again before successful completion. Venue/product provenance is still
caller-declared, not inferred from the symbol or a filename.

Sparse minutes are accepted only when continuous raw aggregate IDs establish
validated no-print intervals. Daily OHLC uses first/max/min/last measured prices
and sums measured volumes; shared aggregation retains measured delta/side volumes
when present. No intraminute or empty-day prices are invented. Exclude the initial
partial day from exact source bounds; require raw coverage at/after the requested
end and reject any wholly empty daily bucket. Raw-cache availability uses the
explicit historical-close assumption; the cache does not encode receipt delays.
Direct measured daily input still supports explicit availability and cash returns.

The adapter does not create earlier history or shorten model requirements.
Default 300-day warmup plus 3000 fitting days remains unchanged. A short-history
configuration must be explicit and remains exploratory; unclassified early
trades stay unknown rather than receiving hindsight labels.

Read-only LTC adapter smoke check: the existing validated minute cache produces
872 complete measured UTC daily bars from 2024-04-12 through 2026-08-31 for an
end bound of 2026-09-01, excluding its initial partial day. This checks data
preparation only: no statistical-jump feature fitting, strategy evaluation,
parameter selection, OOS assessment or historical output rewrite was performed.
Synthetic regression additions cover raw/daily classification parity, cache
reuse, raw/cached CLI equivalence, corruption and changed-source rejection,
empty-day/raw-ID-gap failure, boundary coverage, output/cache separation and
pre-cutoff feature invariance after changing later raw prices.
Verification: all 12 focused tests passed with warnings treated as errors. The
installed script, usage notes and test file were checked against the tested
staging SHA-256 values. No shared builder or legacy OHLCV formula was changed.

### Calendar Template B output update — 2026-10-31

The user selected Template B. Component version `daily_utc_jump_diagnostic_v1.2`
uses chart contract `calendar_template_b_v1` for new jump-evaluation charts:

1. Measured daily close as a simple price line, at closing timestamps.
2. Gross/net realized cumulative R, stepping only at actual trade exits and
   remaining flat between exits; exit dots use whole-trade entry-regime colors.
3. Continuous daily market regime, starting at saved availability in causal mode.
4. Discrete regime-at-entry marks at actual decision timestamps, with UTC
   day/month/year labels beneath the panel.

All four panels share identical calendar limits; interval widths represent elapsed
time. Entry markers are events, not a regime held until the next trade. Unknown
periods/trades remain visible. Retrospective strips instead use historical close
boundaries and explicitly display a hindsight notice. Cumulative R remains
fixed-risk realized accounting, not compounded/mark-to-market equity. Strategy
rules, features, fitting defaults, classifications and trade outcomes are unchanged.

New runs retain the same four output files when trades are supplied, with chart
contract metadata in run.json. Existing completed runs can be rendered through
the same maintained script's `render --run <saved-run> --output <new-folder>` mode.
This reads saved classifications, trades and their measured daily close snapshots;
it performs no feature calculation, dependency/cache reload or model fitting.
Saved `[start,end)` price snapshots are used without inventing a terminal close.
This also allows historical chart rendering after unrelated cache-code changes.

Render-only exports contain equity_regimes.png and a render run.json with source
artifact hashes/configuration, source version, renderer hash, outcome totals and
model_refit=false. They use a new folder separate from the source run, preserving
the original metadata, image and trade/regime masters. Failed/incomplete sources,
invalid prices/timing and output overwrites are rejected. This chart selection
is a presentation decision, not a strategy checkpoint or new performance evidence.

Focused checks passed with warnings treated as errors: shared calendar limits,
actual exit-time steps and reconciled totals, delayed regime availability,
decision-time entry marks, readable date ticks, explicit empty/hindsight views,
and CLI export with fitting/dependency loading disabled and original-run hashes
unchanged. The LTC SD2 render preserves 54 trades and gross/net totals
+1.857627R / +0.419580R; no model refit is performed.

### Cache producer compatibility repair — 2026-10-31

`daily_utc_jump_diagnostic_v1.2.1` repairs an adapter mismatch exposed by failed
run `ltc_sd2_causal_002`: the global cache reader can reuse allowlisted strict v1
caches, while the jump adapter required a v1 manifest with the current builder
hash. After the shared builder evolved to v2, that combination rejected valid
legacy caches returned by the shared reader. The failure occurred before fitting.

The jump adapter now accepts strict legacy v1 producers on the shared builder's
explicit LEGACY_BUILDERS allowlist, the current v2 builder, and the shared
LEGACY_V2_BUILDERS allowlist where provided. Checks for source
identity, cached checksum, coverage, ordering and instrument remain in force.
V2 must explicitly report contiguous_ids_observed and no discontinuity events;
unknown producers, absent v2 continuity evidence and observed source gaps still
block sparse-minute daily aggregation. This does not authorize a record-gap
policy for jump research. The shared builder and cache artifacts are unchanged.
Producer version and compatibility route are recorded in run metadata.

Tests cover both producer versions, legacy/current daily parity, unknown producer
rejection, record-policy continuity constraints, corruption/source changes and the
raw/cached CLI paths. The failed 002 run remains historical failure evidence;
verification reruns use a new folder and identical strategy/model parameters.
Verification completed: five cache regression tests passed with warnings treated
as errors. The exact supplied LTC SD2 command was rerun with the project's .venv
into ltc_sd2_causal_003 and completed using the existing legacy cache. All 54
trade identities, entry/exit times, gross/net outcomes and entry regimes match
run 001; all saved daily regime labels/availability also match. Total gross/net
remains +1.857627R / +0.419580R, including 14 unknown trades. Run 002 is preserved
with failed status. This repair introduces no parameter search or changed rules.

### LTC SD2 joint regime-sensitivity study — declared 2026-10-31

User-authorized development diagnostic: compare the Cartesian grid lambda
{5,15,35,50} x centroid-refit months {1,6}, eight configurations. Freeze all other
settings from ltc_sd2_causal_003: causal 1D UTC, DD(10)/Sortino(20)/Sortino(60),
180 fitting/inference days, 60 valid-return warmup days, ten initializations,
seed 42, max_iter 100, relative cumulative-training-return state naming, and
2024-05-01 inclusive / 2026-09-01 exclusive reporting bounds. Use the same raw
source/cache and the same fixed-risk SD2 closed-trade master. No strategy rerun,
entry filter, sizing adjustment, copied model script or new feature is introduced.

Intended study location:
`<project>/post_modelling_evaluation/runs/ltc_sd2_sensitivity_001/`.
Each configuration invokes the existing statistical_jump.py with scalar flags
into its own named run folder; a parent study.json records the predeclared grid,
exact commands, frozen source/code identities, inspection history and completion
of every job. Failed fits remain failures with their reason and decision date
where available, never complete zero-trade configurations. This orchestrates
existing runs rather than splitting model logic across experiment scripts.

Hypotheses: lower lambda can reduce inference persistence but increase switching;
monthly refitting can adapt centroid references sooner but increase estimation
instability with short history. Compare the full common development window and
keep unknown coverage visible. The previously inspected May-August 2025 segment
is an explanatory diagnostic only, not an optimization target or holdout.
All supplied LTC history/results have been inspected for development; no new
unseen OOS is claimed and no automatic winning configuration will be selected.

Review state occupancy, switching counts and observed episode durations, nearby
parameter consistency, chronological behavior, fitting failures and state-label
profiles per refit. In particular, report when the state called bull has worse
mean training return or weaker Sortino centroids than bear despite its higher
cumulative training return. These are semantic diagnostics, not accuracy against
ground-truth regimes. There is no newly invented universal numerical pass gate.

AI may consolidate the completed masters into one comparison figure and compact
study metadata, always keeping gross/net trade attribution side by side. All
completed configurations must retain the same 54 trade identities and original
outcomes. Their total unfiltered strategy curve is identical; differences in
per-regime subsets are conditional associations, not executable filtered returns.
No counterfactual P&L is assigned to blocked setups or omitted entries.

Any decision to select a configuration, asset-specific tuning procedure or entry
filter from these results is selection under the global protocol. A future filter
requires its own frozen decision rule and full execution replay, followed by
chronological validation/new unseen evidence. Scheduled train-only centroid/scaler
refitting under a frozen procedure is distinct from discretionary changes to
features/hyperparameters after inspecting evaluation outcomes.

Study result, 2026-10-31: all eight configurations completed. Independently
reconciled all 54 original closed-trade identities and source values, including
unchanged gross/net totals +1.857627R / +0.419580R. Attribution normalizes nullable
timestamp dtypes without changing values. Each configuration retains 222 unknown
days and 14 unknown trades. Lambda 50 / six-month refits exactly reproduces run
003's daily labels and attributed master. No configuration was selected.

Known-to-known daily switch counts, in lambda {5,15,35,50} order, are {8,6,6,6}
for monthly refits and {8,4,4,5} for six-month refits. Across pairs, known daily
label agreement ranges from 78.45% to 96.04%; known trade-entry label agreement
ranges from 75.0% to 97.5% (40 common known trades). Agreement measures stability,
not predictive accuracy. The first bull assignment within the inspected
May-August 2025 segment ranges from 15 July to 11 August; this is not an estimated
delay against ground truth. Lower penalties do not reclassify the entire earlier
price recovery as bull.

Conditional trade performance is configuration-sensitive: lambda 5 / monthly
refits gives bull n=14, gross/net mean +0.000578R / -0.015606R, and bear n=26,
+0.075015R / +0.049470R. Baseline lambda 50 / six-month refits gives bull n=9,
+0.333364R / +0.312659R, and bear n=31, -0.033607R / -0.056329R. All variants
retain unknown n=14, gross/net mean -0.007204R / -0.046297R. These small,
overlapping subsets do not establish a profitable filter.

The cumulative-return naming audit flags bull mean training return below bear
in {2,2,2,3} of 21 monthly refits and {0,0,0,1} of four six-month refits,
respectively. Preserve these diagnostics rather than silently changing names
or ranking rules. The parent study.json contains per-refit profiles, observed
episode censoring, exact commands, hashes and pairwise comparisons; one
comparison.png aligns original strategy equity, price and all eight regime
sequences. No new model/experiment script or filtered execution was created.

## Phase 3: EWMA + ER daily diagnosis — proposed specification, 2026-10-31

Status: for user review before implementation; no calibration, market validation
or checkpoint. This requested alternative extends the earlier jump-only scope
without replacing its calculator/results. Diagnosis only; filters/sizing are
separate research. Daily regularity does not describe intraday paths or wicks.

### Audit and reuse

Main project is `C:/Users/adjop/OneDrive/Documents/golden-goose-project`.
Reuse `research/observation_cache.py` raw validation/cache/aggregation and executor
`trading_core.candles.CandleContext`. Executor location remains
`C:/Users/adjop/OneDrive/Documents/ChatGPT/GOLDEN GOOSE PROJECT/work/binance_futures_executor`.
Raw/cache base is measured 1m; prepared base/calculation/evaluation are 1d UTC.
Direct measured daily input needs explicit coverage/availability evidence.
No competing OHLCV pipeline, fabricated empty days or silent gap filling.

`post_modelling_evaluation/statistical_jump.py` already implements daily adapters,
attribution and Template B. Extract reusable helpers with historical parity;
its bull/bear colors/summaries require generalization. Its decision/exit-window
filter must not silently drop trades from the requested source population.
`risk_research/volatility_sizing.py` smooths intraday realized variance on NY
sessions: a different estimator, not a substitute for daily close volatility.
No matching standalone ER/volatility API was found in inspected main/executor
indicator folders. Proposed pure modules: main-project `indicator/efficiency_ratio.py`
and `indicator/volatility.py`, with explicit dependency paths to avoid same-name
packages from different checkouts. Keep classification outside indicator modules.
Do not migrate historical callers/formulas or relocate Monte Carlo/Kelly here.

One calculator: `post_modelling_evaluation/market_regime.py`, variants in config.
Respect v6's single public runner: proposed task is `evaluate.py --task
market-regime --run <completed-run>`, plus market/config/output arguments.
This is an interface target, not executable syntax: dispatcher is not implemented.
Only this task adapter is required; no claim that other Phase 3 tasks migrated.

### Reproducible candidate rules

All defaults below are unvalidated proposals, not outcome-selected winners.
One procedure across assets; asset history changes, hyperparameters do not.

- Positive finite daily closes C_t; r_t=ln(C_t/C_(t-1)). First close has no return.
  Assume mean zero. Half-life h=20 daily returns, lambda=2^(-1/h).
  Seed v_1=r_1^2; v_t=lambda*v_(t-1)+(1-lambda)*r_t^2; sigma_t=sqrt(v_t).
  This is zero-mean EWMA second-moment volatility, not demeaned standard deviation.
  Equivalent smoothing is squared-return ewm(halflife=20, adjust=False).
  Publish after W=100 consecutive returns (five half-lives, about 3.2% seed
  influence remaining). Record exact seed origin; no annualization or forecast
  accuracy claim. Initialization is our convention, not exact RiskMetrics replication.
- ER period N=20 changes/21 closes. D_t=sum(abs(C_i-C_(i-1)), i=t-N+1..t).
  ER_t=abs(C_t-C_(t-N))/D_t and signed efficiency S_t=(C_t-C_(t-N))/D_t.
  When D_t=0 set both to zero and flat_window=true; flat is never a strong trend.
  Direction: up if S>0.10, down if S<-0.10, neutral otherwise, endpoints included.
  Direction is separate, does not change regime names. Its neutral band is also
  an unvalidated proposal, avoiding a price-unit-dependent tolerance.
- Reference L=252 preceding valid daily sigma values, excluding current sigma.
  Require all L consecutive calendar observations; never shorten or skip invalid
  history. Midrank p_t=(count(sigma_j<sigma_t)+0.5*count(sigma_j==sigma_t))/L,
  j=t-L..t-1. Exact numeric ties; no epsilon. All-equal sigma gives p=0.5.
  Low volatility if p<=1/3, high if p>=2/3, middle otherwise.
- Low regularity if ER<=0.30, high if ER>=0.60, middle otherwise.
  Low vol/high ER=calm_trending; high vol/high ER=volatile_trending;
  low vol/low ER=calm_choppy; high vol/low ER=volatile_choppy.
  Either dimension middle gives mixed_transition. Insufficient history or required
  unavailable candle gives unknown with reason. Mixed is valid intermediate
  measurement, not proof of a temporal transition. No hysteresis/persistence rule.
  Long fully flat history has ER=0, direction neutral, p=0.5: mixed_transition,
  with flat flag and dimension values retained rather than forcing a quadrant.

h/N target approximately monthly memory; L supplies a longer relative reference,
not a crypto trading-year assumption. Bands retain a visible middle region.
None is certified by literature or tuned for LTC. Earliest complete label requires
353 consecutive closes: first sigma after 100 returns, then 252 preceding sigmas
and current sigma. Short context retains unknown; never relax warmup. All-unknown
runs declare insufficient_history, not successful classification evidence.
Relative low/high volatility does not imply equal absolute risk across assets.

### Time, population and output contract

Keep candle_open_ms, candle_end_ms and label_available_at_ms. Availability is at
least close and includes every dependency. At decision d require the latest daily
boundary completed by d to be available by d. Otherwise unknown; no stale-label
fallback. Equality is allowed only if availability<=d. Delayed data never backdates
a label. Reject inconsistent/out-of-order availability. Gate snapshots through
CandleContext. Raw-cache close-boundary availability is an explicit historical
assumption: actual feed receipt latency is not measured. Malformed inputs/gaps
fail visibly rather than silently continuing as unknown or filling prices.

Select one completed run/asset/configuration/submodel/account. Preserve every
closed source trade and its identity, fills, quantity, fees and gross/net outcome.
Evaluation bounds must accommodate its decisions and actual exits; otherwise
fail or explicitly declare a subset with excluded identities/counts/P&L. No silent
crossing-trade exclusions. Attribution uses entry decision time, never exit label
or substituted fill time. Plot markers at actual entry with the decision-time
label. Missing decision timestamps fail. Unknown trades remain in every total;
blocks/open positions do not become closed trades and no terminal close is added.

Four shared UTC calendar panels: daily close line; original realized gross/net
equity at actual exits; regime strip starting at availability with unknown intervals;
actual entry markers colored by decision-time regime. Bottom axis shows date/month/year.
Same-time exits use execution order when supplied, then stable trade identity.
Fixed-risk sources show cumulative gross/net R with units, not invented capital.
Geometric sources use original capital and monetary outcomes, not recompounded R
or a separately simulated gross portfolio. Curves are not mark-to-market.

One new folder: regimes.parquet and run.json; with trades additionally
attributed_trades.parquet and equity_regimes.png, matching existing Phase 3 outputs.
Source runs remain immutable. No CSV/Excel/copies/separate summary file.
Regimes retain close, sigma, ER, signed efficiency, direction, flat flag, percentile,
dimension categories, label, unknown reason and all temporal/config identities.
Attributed master appends labels/feature availability while preserving source fields.
Metadata contains full config/seed origin, market/cache/source-run/code fingerprints
(including dirty files), requested/actual/context bounds, coverage and latency
assumptions, selection/inspection/OOS status, population/exclusions, completion/failure.
Summary includes all six labels, count/share, gross/net sum and mean R, monetary
totals when supplied, and clearly visible unknown. Empty means/rates are null.
Reconcile identities/counts and gross/net/fees to source and sum regime contributions
to total with declared numerical tolerance. Subset attribution is not a filtered replay.

### Validation and evidence separation

Calculation tests: hand-worked ER and flat/up/down/alternating paths, seed/recurrence,
warmup counts, tied/excluded-current percentiles, cutoff equality, scale invariance.
Causality tests: future mutations preserve past values; delayed/boundary candles,
partial days/gaps, insufficient context, stale-label prevention and raw/cache parity.
Accounting tests: every trade once, entry differs from exit attribution, unchanged
outcomes, count/P&L/fee reconciliation, zero trades, no overwrite, failure status.
After shared-helper extraction, preserve statistical-jump behavior with regression
checks and visually inspect chart calendars/unknowns/entry markers/actual exits.

Descriptive assessment inspects declared development episodes, occupancy/duration,
mixed/unknown and parameter sensitivity. Plausible labels are not prediction
accuracy or proof of incremental strategy value. Small dependent subsets and
multiple comparisons limit inference. Outcome-driven choices are selection: log
all variants and inspected history. Freeze later filter/sizing rules, replay them
and assess separately reserved/new OOS. No source population, market run or
development/OOS dates are selected here. Inspected LTC history stays inspected.

Primary-source review: RiskMetrics fourth edition (1996), section 5.2,
https://www.msci.com/documents/10199/5915b101-4206-4ba0-aee2-3449d5c7e95a
supports institutional exponentially weighted squared-return methodology. Indexed
primary text was retrieved; direct PDF fetch timed out. Our half-life/seed/bands
are project proposals. Practitioner source Perry Kaufman,
https://kaufmansignals.com/matching-the-markets-to-the-strategy/ verifies ER and
separation of noise from volatility, not our classifier/crypto thresholds.
Levine/Pedersen (2016),
https://www.aqr.com/Insights/Research/Journal-Article/Which-Trend-Is-Your-Friend
provides research context on trend frameworks; publisher summary checked, full
paper not reviewed. None validates this EWMA+ER combination or strategy benefit.

## Provenance and precedence

The 8-month/2-month rolling validation text above is retained from the reusable
v2 protocol, recorded 2026-09-27 and updated 2026-10-08:
../../work/protocol_20260927/docs/trading_research/PROTOCOL.md.
Its strategy-specific selector/sizing libraries remain historical model references,
not global defaults. Its deployment progression is outside this research agreement.
The v3 output agreements update legacy requirements for many reports, full rejected-candidate
ledgers and observe stress costs: minimal closed-trade output and fee-only observe
now apply. Preserve causal validation, purging, reproducibility and prior evidence.
No historical run is retroactively certified or rewritten.

The v4 methodology update supersedes mandatory train/test reporting for every fixed-rule observe run. Full-sample exploratory reporting, selection-only internal walk-forward and separately reserved/prospective final OOS now control interpretation. It changes no strategy entry/exit, cache, source or historical trade record.

The v5 update names this the Model Development Protocol and establishes three
phases: Observation (OBSERVE / SELECTION / FINAL OOS), Backtest, and Post-modelling
evaluation (Monte Carlo, Kelly criterion, statistical jump regime classification).
It preserves the v4 evidence rules and existing observation accounting/output
contracts. It changes no implementation or historical result and does not certify
Phase 2/3 components as implemented or validated.

The v6 update confirms ONE public global runner per phase, adds dynamic sizing
explicitly to Phase 3, and specifies the global Phase 2 inputs, responsibilities,
master/metadata/equity-image outputs and metrics. It distinguishes the current
HYPE adapter/signal replay from the missing dynamic model/grid front door, and
records compatibility work for Phase 3. It changes documentation/conventions
only; no runtime/model/server state, historical output or performance claim.
