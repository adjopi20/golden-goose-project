# Shared AI context — Golden Goose

BNBUSDC Volume Profile CHECKPOINT-003 (2026-12-20) is the owner's current
selection, superseding002. RR1.2/retry On/1x per NY session, distance>=2% AND
ATR14_1H distance>=2. Research jobBNBUSDC_0003 in071414 run has94trades,
net15.246557R, return16.095855%, closedDD4.752989% at1000USDC/1%/4bps.
Local live package mr_volume_profile_bnbusdc_checkpoint_003 uses approved
100USDC/1.2%/4bps/max5 leverage and native full POC TP/SL/next-NY exit.
Contract and checkpoint pins are verified. Account/peer group, live bootstrap,
venue conformance, publication and activation remain pending. CHECKPOINT-002
is historical. See the current model BRIEF and live README.

Volume Profile ITER-002 (2026-12-19): canonical decisions now live in model
`strategy.py`. Shared research GUI/runner support hourly cooldown after rejected
candidates, inside-VA rearm,1x/2x/4x NY-session quota and4x two-net-loss halt.
No exit cooldown. TP/ATR>=2 supported. Checkpoint index preserves INJ/BNB/LTC
references; archive index maps96 moved files and18 pinned source bindings.
Historical result/source directories retain their evidence. New market study pending.

Volume Profile BNBUSDC CHECKPOINT-002 (2026-12-19): owner froze distance>=2%
AND TP/ATR14_1H>=2, RR1, both/first/first_touch/on_setup, fee5bps/sisi.
72trade, net11.121373R, PF1.631648, closedDD3.654310R, loss streak3.
Contract and verified evidence pins stay in the separate distance_atr_study
folder. Live intent recorded; sizing/package/activation pending. ITER-002 now supports
the >=2 ATR band. See model BRIEF and study README.

Volume Profile INJUSDT CHECKPOINT-001 (2026-12-19): owner selected D-2929,
503trade, net47.4952R, PF1.20354, closedDD11.9463R, loss streak7 at5bps/sisi.
Complete contract and single-case grid are in the maintained model folder.
Source snapshot, selected checkpoint/master rows and dependency hashes verified.
The pinned strategy/runner changes remain local on base a46a318; exact source
publication precedes future operational packaging. Market Backtest and live
preparation are pending. See the model README and BRIEF.

Volume Profile snapshot history (2026-12-15): monthly jobs now start at the
history needed by active cases: profile warm-up, the preceding UTC daily state
when required, and ATR30 plus eight-month NY calibration only for Backtest ATR
boosts. The original dataset start stays in the receipt for calibration
readiness; cache identity and resume include the selected history. Gaps outside
the required range no longer block the snapshot; gaps inside still fail.
Synthetic Observe/Backtest parity and targeted gap tests pass; no repair,
catalog change or market rerun was performed.

Rolling Volume Profile Phase 2 (2026-12-15): Observe and Backtest now share
the catalogue strategy sweep, monthly snapshots and raw candidate preparation.
The stateful Phase2 lifecycle resolves exact model entry print identities,
sizes from closed equity with leverage caps, and returns net outcomes to model
quota/diagnostic hooks. Synthetic GUI/CLI and execution checks accompany
ITER-018. Market Backtest remains not-run. BTC CHECKPOINT-002 and INJ
CHECKPOINT-003 retain their historical evidence pins.

ETHUSDC dataset audit (2026-12-15): 34 active monthly parts / 431,108,956
rows from Jan-04-2024 through Oct-31-2026 UTC pass catalog hashes,
schema/value and duplicate checks. Oct-28-2026 is entirely absent: 425,428
verified official aggregates. Checksum-verified native/1m samples confirm
13,804 uncovered prints on Oct-27-2026, 998 on Jun-02-2026 and 26 on
Aug-29-2025; other native ID skips are not certified. Nov-2026 is not in the
catalog. No repair was run. See
docs/incidents/2026-12-15-ethusdc-dataset-quality.md.

INJUSDT dataset audit (2026-12-14): 52 active monthly parts / 290,916,615 rows
from Aug-17-2022 to Nov-30-2026 UTC pass catalog hashes, schema and duplicate
checks. Eight missing full days in 2022 have 380,116 verified official
aggTrades. A further 1,565 aggregate IDs missing on Sep-06-2022 are also absent
from the official aggregate archives. Native checks confirm 3,480 uncovered
prints on that date and 10,854 on Oct-27-2026. Samples also confirm 2,435 on
Jun-04-2026 and one on Apr-12-2024. No repair was run. See
docs/incidents/2026-12-14-injusdt-dataset-quality.md for dates and evidence.

LTCUSDC dataset audit (2026-12-14): all 32 active monthly parts / 26,394,102
rows pass hashes, schema/value/metadata checks and consecutive aggregate IDs,
including all month seams. Coverage is Apr-11-2024 through Nov-30-2026 UTC.
This does not establish native completeness: checksum-verified official native
and 1m sources confirm 787 uncovered prints / 1,795.620 LTC on Oct-27-2026
00:02:51.420–00:29:35.872 UTC, plus two prints / 2.484 LTC on Aug-29-2025.
Local aggregates match the official aggregate archives on all three checked
days. Of 16,838 skipped underlying ID values, other causes remain unverified.
No repair or dataset change occurred. See
docs/incidents/2026-12-14-ltcusdc-dataset-quality.md before using the interval.

Native repair capability (2026-12-11): dataset_store now offers repair-preview
and token-bound repair-publish for supplied Binance USD-M native CSVs.
Use --auto-bounds instead of explicit --from/--to for source-backed gap discovery
and aggregate-safe replacement bounds; inspect detection and publishable first.
Automatic discovery preserves the same continuity/conflict guards and does not
authorize user publication. Typed immutable monthly parts preserve source IDs;
existing snapshots/readers carry
an explicit event-ordinal compatibility contract and provenance/coverage notes.
Read README's native repair section before interpreting legacy-named ledger IDs.
Dataset status observed 2026-12-12: BTC repair is COMMITTED (import 295), repair
d57a7bd1b126779aef6399f6c941e459bef06a725dd5f98c2758a57c085230ad.
October active part a90053614be5470998adbd1fa75cfc62 has 11,185,089 rows.
This read-only Observe audit did not perform that publication.
Read-only automatic Oct-27 preview found 9,140 uncovered native rows / 440.227 BTC
at [00:02:53.764,00:30:00.544) UTC. Seams join and source conflicts are zero after
recognizing exact legacy binary64 expansions. With --native-archive, the latest
evidence-bound preview is publishable=true, issues=[], and the BTC catalog pointer
identity is unchanged. Without evidence, the 84 native-ID gap pairs remain blocked.
The earlier 15-minute audit is a subset of the repaired interval.
Source review (2026-12-11): 84 pairs skip 95 IDs; all 599,316 native rows exactly
reconcile with every one of 1,440 checksum-verified official 1m candles (OHLC,
count, volumes and taker-buy volumes). All 29 mixed-candidate seam minutes match
native price/volume fields. No evidence of missing eligible prints relative to
those published candles; individual skipped-ID causes remain unproved. Public
Futures trades exclude insurance/ADL, so dense IDs must not be assumed universally.
Proof-bound exception and shared reader validation are implemented: verify local
daily native ZIP/CSV identity against official checksums and complete official 1m
count/OHLC/volume/side evidence, then the mixed candidate's enclosing minutes.
Receipt/part metadata scopes exact allowed native pairs by source/UTC and integrity
hash; readers use it offline. Publish recomputes under writer lock. Legacy/default
inputs and unlisted gaps/seams stay strict. No further data changes were performed.
Extra REST verification was TLS-blocked; official archive verification succeeds.

Observe optimization (2026-12-12): vectorized exact typed-ID validation replaces
per-row Python checks; open RawPrints readers retain validated group boundaries
after LRU eviction. New disk reads check pinned file identity before/after reading;
proof/ID/seam checks and existing source/cache hashes remain enforced. GUI shows
snapshot, candle-cache, setup-cache and replay stages plus preparation elapsed time,
without advancing committed counts. Source edits apply to new workers only.
Read-only benchmark against committed e1625d1 reader: nine 50k-row samples across
three existing BTC groups, median 0.59776s -> 0.01254s (47.7x component speedup);
validated-group reload median 0.00721s. Arrays and sampled tick IDs match exactly.
This is not an end-to-end speedup claim. Changed builder hash can cause a one-time
candle/setup cache rebuild; no cache identity exemption was added.
Original gui_20261212_044042_428923_806b5e2e completed 18/18 on its original worker;
no strategy, dataset, snapshot or user run was changed by this optimization.

Snapshot optimization (2026-12-13): the existing monthly builder streams Arrow
batches through columnar projection and validation. The completed Jan-Nov study
built a 150,504,551-row snapshot in about 70 minutes before this change. Bounded
BTCUSDC benchmarks including writes and checksum: mixed repair 11.72s to 0.97s
(12.1x); plain cross-month 4.84s to 1.01s (4.8x), with identical Parquet bytes.
New cache keys pin the builder and validator. Historical receipts stay intact.

Volume Profile monthly assets (2026-12-14): Mean Reversion by Volume Profile
now shares the existing monthly asset selector in Observe and Backtest.
New jobs pin monthly parts and reuse the validated snapshot builder, retain
available calibration history, and interpret selected dates as NY sessions.
Source contracts/provenance are recorded in the final VP receipt. UI verified
against the local catalog; no market study was launched for this change.

Indeks konteks proyek dan snapshot untuk sesi AI. Aturan mengikat ada di
[AGENTS.md](AGENTS.md). Metodologi riset ada di
[docs/research_protocol/](docs/research_protocol/README.md). Aturan strategi dan
iterasi ada di dokumentasi model yang dirujuk oleh `BRIEF.md` masing-masing.

Production boundary update (2026-12-01): the host rule was installed from
published `a335733d330e74b307d70be0dac1a69d83328598` in the active
`adjopi20` Codex profile at `/home/adjopi20/.codex/AGENTS.md`. Fresh read-only
Codex sessions from home and a release directory both read the prohibition on
production source edits. The published deployment receipt helper remains ready
for a future model replacement. No production image, container, journal or
service was changed by this host-rule rollout; the mixed-image fleet was
verified unchanged. See the latest `SESSION_LOG.md` entry and the existing
`docs/operations/PRODUCTION_HOST_BOUNDARY.md` and `live_trading/deploy/README.md`.


## Primary laptop checkout — 2026-12-02

Use the main checkout at `C:/Users/adjop/Projects/golden-goose-project` on this
laptop. Relative source paths resolve from that root. Its .venv is Python 3.13.7,
installed from requirements.txt. Use `.venv/Scripts/python.exe` directly.
A new machine clones main, creates its own venv, and supplies local market data.

Active locations are physical directories below this checkout; no junction or
symlink remains after the 2026-12-04 cutover (51,821 files inspected). This is
the maintained location inventory; historical receipts retain original paths.

| Active content | Physical location relative to checkout | Cutover evidence |
| --- | --- | --- |
| Source / Git / Python environment | `.`, `.git`, `.venv` | Local Python 3.13.7; no fallback interpreter |
| Market archives | `storage` | Earlier storage move retained 444 files, 121,374,992,265 bytes |
| Burst history | `model_development/models/burst_breakout/runs` | 7,132 files; 4,208,168,355 bytes |
| Quiet history | `model_development/models/quiet_breakout/runs` | 6,945 files; 5,333,538,513 bytes |
| Volume Profile history | `model_development/models/mean_reversion_by_volume_profile/runs` | 516 files; 2,676,613,508 bytes |
| VWAP history | `model_development/models/mean_reversion_by_vwap/runs` | 16 files; 750,774 bytes |
| Pre-NY history | `model_development/models/trend_following_preny_profile_15m/runs` | 11 files; 455,107 bytes |
| Cache / GUI requests | `tmp/cache/observe`, `tmp/research_gui` | Local; cache may be absent until needed |
| Local Streamlit skills | `.agents/skills`, `.claude/skills` | Materialized locally; untracked user files retained |

All five history copies matched per-file size and SHA-256 before and after
cutover. Their old OneDrive sources remain untouched for recovery; temporary
cutover copies were verified and removed. Nothing requires those old sources
for new research. Cache, jobs, datasets, results and environments stay out of Git.

Monthly research catalog (2026-12-05): BTCUSDC October remains a partial pilot;
November CSV is fully imported at 16,521,104 trades with zero gap candidates.
COPPERUSDT has all 2,522,700 rows from its available long Parquet in six months;
BTCDOMUSDT has 237,190 rows from the September 2023 CSV. The other source
archives are not yet imported. All current archives are owner-declared Binance
USD-M Futures. AINUSDT and EVAAUSDT are the correct symbols for the two
misnamed folders. Continue in monthly batches after checking disk capacity;
the BTCUSDC long archive resets ID at 2025-07-01T00:00:00Z and needs two
declared segments when imported.
BTCUSDC audit correction (2026-12-06): the earlier July-2025 ID-reset explanation
was incorrect. Full scan of 35 active parts / 335,723,990 rows found a forward
ID jump at Jan-2025 and 328,831 missing IDs on 2026-10-28. Official checksummed
USD-M daily files disagree with local first ID/time for every Jan-Jun 2025 month;
the local Jan-1 first print matches official Spot. Jul-1 matches USD-M. Replace
Jan-Jun 2025 with verified USD-M sources before using that period as Futures.
The official Oct-28 CSV/ZIP is verified in storage/BTCUSDC, but NOT imported yet.
It has exactly IDs 313989773..314318603; import into oct-nov-2026-sequence after
other imports release the writer lock. November has no internal ID discontinuity.
Other months passed internal sequence/hash/value checks, not a full upstream
row-by-row certification. Preserve existing snapshots and failed run evidence.
Post-repair BTCUSDC audit (2026-12-06) supersedes the pending status above:
all 35 active monthly parts / 332,351,885 rows passed hashes, row/time metadata,
finite-positive price/quantity, null checks and chronological consecutive IDs,
including across the two catalog segments. Jan-Jun 2025 first IDs/timestamps
match the previously verified official USD-M daily files. October now has
11,175,949 rows and no gap; the Oct-28 backfill is active. No faulty month was
detected. This is internal full-data validation plus selected upstream boundary
checks, not full row-by-row upstream certification or a rerun of the strategy.
The nine active monthly partitions are now linked under
storage/datasets/assets/<symbol>/binance-usd-m/<segment>/<YYYY-MM>--<id>.parquet.
The catalog points to these names; former UUID paths remain present for pinned
research references. local-list reports last_month and all available_months,
and the Burst monthly asset dropdown shows the latest month.
BTCUSDC catalog consolidation (2026-12-13): the laptop catalog has one active
Binance USD-M segment, oct-nov-2026-sequence, for all 35 months (332,361,025
rows) from 2024-01-04 through 2026-11-30 UTC. The name is retained for existing
native-repair provenance and future imports. The former pre-2025-07-01 folder
still holds original files; do not delete it or use that segment for new imports.
Only 18 partition market keys changed. All paths, hashes, import receipts and
old run pins remain intact. The June/July 2025 boundary is consecutive.
The monthly UI shows one range. Rolling Profile Observe accepted July 2, 2025
with 200h warm-up in AppTest, and the ATR preflight selects June and July parts.
AAVEUSDC has 18,573,544 rows in 17 active monthly parts (2025-06 through
2026-10). The original long Parquet was removed at the owner's request after
source and catalog row counts and every active part hash matched. The original
source itself had three ID gaps: 2025-07-16 (1 and 129 missing IDs) and
2026-10-27 to 2026-10-29 (65,745 IDs; 2026-10-28 absent in that span). No
backfill was performed. A post-removal catalog snapshot returned 1,355 rows.

Research batches now use the shared checkpoint store: immutable plan, small
atomic progress, bounded durable ledger chunks, then one final reconciled
receipt/master. See model_development/README.md for recovery and setup. The old
499,968-case VP batch is preserved as failed evidence, with no final trade ledger;
it was not resumed or rerun. New checkpoint recovery does not upgrade legacy
partial receipts or waive their source/hash requirements.
Checkpoint fix (2026-12-06): verified receipt publication now precedes queue
removal and counter advancement, then best-effort staging cleanup/progress.
Lost checkpoint ACKs are verified at the same sequence; final master content
and unique jobs are checked against committed shards. Original failure
tracebacks survive secondary status errors. The historical 18-configuration
BTCUSDC run gui_20261206_103737_737982_66cc1e19 remains unmodified and unrecovered.

The old OneDrive checkout retains its dirty research/context changes and old
branches. The research-gui-main worktree retains the original audit notes.
The Codex project's registered path points to this root. An existing chat can
retain its original workspace;
verify its actual cwd before writing. Clone verification passed 60 tests and
90 subtests, including synthetic v31 raw/replay, plus three AppTest views.
Pytest needs a fresh explicit --basetemp if the old pytest-of-adjop directory
is inaccessible. See model_development/README.md for the launch procedure.

## Research data migration — 2026-12-05

The approved default research backend is SQLite catalog plus monthly Parquet in
storage/datasets. BTCUSDC has 1.1M sampled rows covering partial October and
November, with 14.9 MiB active files and a 20 KiB catalog. Burst Breakout 1H GUI
lists the asset and UTC coverage. Its worker pins immutable monthly files and
creates a window snapshot for the existing Observe/Backtest runners.
Tests cover cross-month warm-up, incremental CSV import, explicit replacement,
retired-month recovery and stable queued jobs. PostgreSQL is a historical pilot.
See the [GUI guide](model_development/README.md) and
[storage design](docs/design/multi-session-workflow.md#katalog-sqlite-dan-parquet-bulanan--disetujui-2026-12-05).
Full asset migration, peak temporary disk cost and retention cleanup remain pending.

## 0. Mulai atau lanjutkan sesi

1. Baca bagian atas [AGENTS.md](AGENTS.md), lalu pilih kontrak sesi
   [Audit](docs/sessions/audit.md), [Model Development](docs/sessions/model-dev.md),
   [UI](docs/sessions/ui.md), atau [Project System](docs/sessions/system.md).
   GitHub `main` adalah branch kanonik. Bandingkan commit `main` lokal dan
   GitHub sebelum mengedit; lanjutkan dari revisi terbaru tanpa menimpa
   perubahan lokal pengguna.
2. Untuk melanjutkan tugas, baca entri terbaru yang cocok di
   [SESSION_LOG.md](docs/log/SESSION_LOG.md). Buka checkout dan branch yang tercatat.
   Periksa `git status --short --branch`, `git diff`, dan perubahan staged dengan
   `git diff --cached` bila ada. Cocokkan catatan dengan file, commit, dan status
   job yang bisa diperiksa sebelum mengambil langkah berikutnya.
3. Bila sesi berhenti sebelum sempat mencatat progres, gunakan commit terakhir,
   diff dan file lokal, serta log atau receipt job yang sudah ada. Periksa apakah
   job masih berjalan atau sudah menghasilkan output sebelum mengulangnya.
   Jika bukti hanya ada di checkout lama, minta lokasi atau aksesnya.
4. Catat progres di [SESSION_LOG.md](docs/log/SESSION_LOG.md) hanya pada
   pemicu aturan Ekonomi log di AGENTS.md; jangan tulis entri untuk setiap
   prompt. Perbarui §3 hanya saat status global berubah. Simpan kredensial,
   identitas akun, dan data mentah di lokasi yang sudah ditetapkan untuk
   masing-masing.

Untuk pindah AI pada mesin yang sama, buka checkout yang sama agar perubahan
lokal ikut terbaca. Pada mesin lain, gunakan revisi yang sudah dibagikan lewat
Git sesuai persetujuan pengguna dan akses bukti yang diperlukan secara terpisah.
Commit lokal dan file yang belum dibagikan hanya tersedia di checkout asal.

## 1. The two workspaces

| Role | Path |
| --- | --- |
| Code checkout (git, tests, runs) | `C:\Users\adjop\Projects\golden-goose-project` |
| Documentation + evidence workspace (reports, protocol archive, staging snapshots) | `C:\Users\adjop\OneDrive\Documents\ChatGPT\GOLDEN GOOSE PROJECT` |

Kode, paket, prosedur deploy, dan protokol riset yang dipelihara ada di checkout.
Workspace ChatGPT menyimpan laporan bertanggal, bukti, dan arsip. Folder
`work/`, `*_stage/`, dan `.pytest_*` di sana berisi salinan historis.

## 2. Where the truth lives

| Question | File |
| --- | --- |
| Current scope, precedence, live rules, do-not list | `AGENTS.md` (checkout root) — read top-down, newest first |
| Binding research methodology (v4/v6, output contract, indicator standards) | `docs/research_protocol/` in this repo (relocated here 2026-11-26, SHA-256 verified; `PROTOCOL.md` ~170 KB, `OUTPUT_CONTRACT.md`, `RESEARCH_CONVENTIONS.md`, `TECHNICAL_INDICATOR_STANDARD.md`) |
| Strategy/model variation catalogue (Burst A/B, RM presets, sizing, filters, GUI rules) | `model_development/models/README.md` §"Strategy and model variation standard — v1, 2026-11-18" (+ 2026-11-19/21 records) |
| Repo layout, phase entrypoints, migration map | `model_development/README.md`, `README.md` |
| Live portfolio, per-submodel policies, journals | `live_trading/README.md` + machine truth `live_trading/live_model/release.json` |
| Live deployment, Compose, secrets, rollout/rollback | `live_trading/deploy/README.md`, `live_trading/deploy/*.compose.yaml` |
| Paper packages | `paper_trading/models/README.md` |
| Shared engine, adapters, ops runbooks | `utils/engine/README.md`, `utils/engine/operations/PHASE0..4*.md`, `docs/architecture/TRADING_PLATFORM_V1.md` |
| Per-model rules/iterations/checkpoints | one MD per family under `model_development/models/<family>/` (`RULES.md`, `README.md`, or `<STRATEGY>.md`) |
| Session contracts (which session reads/writes what) | `docs/sessions/{audit,model-dev,ui,system}.md` + `docs/design/multi-session-workflow.md` |
| Variation catalogue (model-dev ↔ UI bridge) | `docs/catalogue/<strategy>.json` (v1: `burst_breakout.json`) |
| Per-model onboarding snapshot | `model_development/models/<model>/BRIEF.md` (burst_breakout, quiet_breakout, mean_reversion_by_volume_profile) |
| Cross-session log (progress, blockers, completion) | `docs/log/SESSION_LOG.md` |
| Technical decisions (mini-ADR) | `docs/decisions/` |
| Production incidents | `docs/incidents/` |
| Live execution incident lessons | [LIVE_EXECUTION_LESSONS.md](docs/operations/LIVE_EXECUTION_LESSONS.md) |

## 3. Snapshot — 2026-11-26

### 3.1 Research (active frontier)

Twelve families under `model_development/models/` (plus `legacy_frozen_candidates`):

| Family | Status | Evidence headline / note |
| --- | --- | --- |
| `burst_breakout` | research + 3 live + 1 disarmed (XAU) + paper | CP001-A HYPE 154 trades, +0.2223 R/trade, PF 1.42, 4/5 positive quarters; 155 runs on disk |
| `quiet_breakout` | research + 4 live variants | A–F catalogue (279 combos/asset); README carries **no aggregate results**; 109 runs |
| `mean_reversion_by_volume_profile` | research v31/v32 + paper v33 + prepared live LTC | v31 LTCUSDC intersection 116 trades, +12.44% compounded, PF(R) 1.61; LTCUSDT −10.81%; 36 runs |
| `mean_reversion_by_vwap` | research only, ITER-001..011, no checkpoint | most cells negative on test; 8 runs |
| `mean_reversion_by_vwap_atr` | research, 10 of 18 iterations **not run** | best historical ~+0.03–0.06 R/trade, Sept–Oct 2026 negative; 22 runs |
| `trend_following_preny_profile_15m` | research + `pre_ny_hype` paper (calibration expired) | HYPE C1 backtest **never executed** with real data; ETH retired from live; 5 runs |
| `mean_reversion_by_daily_return` | research only (BCH hypothesis, LTCUSDT runs) | 3 bps: +12.6 bps/trade but DD −78%; 3 runs |
| `new_listing_model` | research only, 4 iterations | headline "short profitable" is stale vs ITER-002/003 |
| `bitcoin_onchain_cycles` | frozen accumulation (ACC-002) + live MVRV signal | ACC-002 in-sample $2.775M, DD 83.56%, OOS premise never triggered |
| `burst_breakout_longer_trend` | research, **no maintained doc** | 19 runs |
| `long_trend_by_onchain_funding` | research, **no maintained doc** | 0 runs |
| `legacy_frozen_candidates` | frozen history, never promote | six original candidates + `release.json` |

**Research GUI - 2026-12-01:** Observe/Backtest GUI ported from the old research
checkout to main through the research-gui-main worktree. Sweep, progress, history,
detail and sensitivity live in model_development/research_{gui,plan,run,results}.py.
Sweep supports Burst Breakout, Volume Profile and VWAP. Volume Profile entry
filters separate distance, open location and AND/OR per job. Related research
strategy and batch/lifecycle capabilities are aligned. Installation and launch
commands are in model_development/README.md. Data and saved runs remain external.
See docs/log/SESSION_LOG.md for QA results and Windows verification limits.

### 3.2 Paper

`paper_trading/models/`: `pre_ny_hype` (HYPEUSDT C1), `pre_ny_bnb` (BNBUSDC C2),
`volume_profile_reversion` (LTCUSDC paper_v33, 2.5% risk — note: README of
`paper_trading/models` omits this third package). LTC v33 runs on the old host
`157.230.244.232`, compose project `mr-ltcusdc-paper`, service `ltc-paper`.

### 3.3 Live

**Current production — 2026-12-17 13:58 WIB.** All seven Futures workers and
the central notifier have been upgraded from the exact published source commit
`d051a7ab1476fcfdf2f112a83deccb6ecfd1464a` (shared engine v18). All workers
are healthy and armed in normal mode, with the original journals and matching
configuration hashes. Signed reads confirm each assigned symbol flat and no
open regular/algo orders. Burst HYPE adopted exactly one external fill, closed
its old lifecycle, and verified net PnL 0.48121219 USDT. Historical fill records
match the consistent rehearsal copies. The notifier has no active execution
reconciliation alerts; Burst UNI drawdown/loss-streak performance alerts remain.
No new post-rollout order lifecycle has been observed. BTC MVRV, private-stream
services, broker audits and market infrastructure retained their existing images.

Portfolio image ID:
`sha256:d833ef7ea05f24d9144d5315cebd4323bfba9e7da32f7cf7a5eb3b0e4a76a5a4`.
Notifier image ID:
`sha256:65febe8ee69f407c0675d94dbfef9f7aa64892a413ff66cd1672bd583efb990a`.
Review the [incident lessons](docs/operations/LIVE_EXECUTION_LESSONS.md) and
[session log](docs/log/SESSION_LOG.md) for the rollout receipts and rollback
compatibility. The laptop remains the sole upstream for application source.

Seven Binance USD-M Futures workers, one worker + one journal per submodel, one
symbol per account so each native close-position stop has a single owner:

| Account group | Workers | Collateral |
| --- | --- | --- |
| Burst | HYPEUSDT (B 16H 3m/12m RM-E48 P1, 1.00%), INJUSDT (B 24H 5m/10m RM-E48 P15, 0.90%), UNIUSDC (B 12H 1m/5m RM-A48 P10, 1.00%) | USDT + USDC |
| Quiet core | HYPE Stable, ETHUSDC Stable, UNIUSDC Stable (16H P75 1m/5m path P5 stop P85 RM-E48 + add) | USDT + USDC |
| Quiet tail | HYPE Tail Dependent (16H P75 stop P85 path P5 RM-A48) | USDT |

Each journal starts at **100** of its quote asset, compounds its own fills/fees/
funding, 5× notional cap. **BTC MVRV** (`fixed_0_7` + `percentile_4y_p5_p95`) is
**signal-only, no orders**: deployed as compose project `btc-mvrv-signals`,
image `golden-goose/portfolio:404725d` at the 2026-11-30 check, daily at/after 10:00
WIB (03:00 UTC), own `signals.sqlite`, no Binance key. **Pre-NY ETH is retired
from live.** **LTCUSDC** live package prepared (1% risk, dedicated account, UID
checked) — exchange/deployment verification outstanding. **XAUUSDT** Burst
package prepared and disarmed: absent from `portfolio_models()`, Compose, feeds
and notifier; its factory rejects arming.

Package inventory: `live_trading/live_model/release.json` (schema
`live_model_packages_v1`, `status: portfolio_packaged`).
Arming is external
(`HYPE_BURST_ARMING_ENV` + `--armed`), so **disk state never proves a worker is
running** — check the host.

### 3.4 Servers / deployment

- Gunakan akses operator yang dikelola di luar repo dan identifikasi host
  melalui Compose project dan revisi image yang sedang berjalan.
- Model: publish verified source-only GitHub commit → build image tagged with
  that commit → `--preflight` (read-only, `live_ready=false`) → reconcile account
  → arm. One Compose project per role; notifier is a separate project with
  read-only journal mounts and no exchange keys.
- Recent live incidents (from `LIVE_EXECUTION_LESSONS.md`): ADD fill with no
  `avgPrice` → `KeyError` (fixed in `b901f9c`, 118 tests); shared-IP 429/-1003
  request exhaustion → host SQLite REST budget (Futures 1920/min, 70% admission
  ceiling, 30% reserved for protection) — v8; SQLite limiter write contention
  after v8; private-stream market-order read is a v12 **shadow** candidate, REST
  stays default.

### 3.5 Engine pins

`utils/engine/releases/`: v1 `9bf87cc9…b56cb` (47 sources), v2 `009fde5a…7fc`
(49), v3 `3ada9a4b…66fe` (52), then `20261113_v4/v5/v6` (v6 =
`d752863525fd2b8c841113301bd35810c8eed53d376c4b49c528add740a1b4f0`, the pin used
by the historical contracts discussed here). Old manifests are immutable; their guards must fail
if the pinned sources changed. Every operational package calls
`verify_release`/`verify_model` before use.
The canonical checkout uses `shared_engine_20261217_v18.json` for the shared
source. On 2026-12-17 all seven Futures workers and the notifier were rolled out
from d051a7a. MVRV and private-shadow production images remain on their prior
verified releases.

## 4. Revisi Git lintas AI

- Clone atau pull GitHub `main` untuk aturan, kontrak sesi, protokol, katalog,
  dan log terbaru. Jangan memulai tugas baru dari branch rilis historis.
- Baca entri terbaru yang cocok di `docs/log/SESSION_LOG.md`; cocokkan dengan
  commit dan file nyata. Satu sesi menjadi penulis aktif per domain.
- Branch tugas hanya sementara untuk pekerjaan paralel atau review. Setelah
  terverifikasi, integrasikan ke `main`, lalu tutup branch. Jangan force-push.
- Status server berasal dari inspeksi host, bukan keberadaan file di Git.
  Catat commit source, image, mode, dan verifikasi pada HANDOFF/SESSION_LOG.
  Data mentah, storage, cache, dan rahasia tetap di luar Git.

Pada pemeriksaan 2026-11-30, tujuh Futures worker memakai image `a219bc1`
(lima) dan `3e72ed8` (dua HYPE Quiet); BTC MVRV memakai `404725d`; private
shadow memakai `49a6edc`. `main` menggabungkan sumber yang telah terpisah itu
untuk pekerjaan berikutnya. Kenaikan `main` sendiri tidak mengganti image,
akun, atau state produksi.

## 5. Non-negotiables (short form — AGENTS.md is authoritative)

1. One strategy decision flow per model, in one maintained script; variants are
   configuration. No new per-request backtest/observe/evaluate/sweep script.
2. One strategy MD per model; record every iteration as ITER-nnn; only
   user-selected milestones become CHECKPOINT-nnn.
3. Research copy stays in `model_development/models`; at most one operational
   copy (paper **or** live, never both); live accounts start fresh at 100 quote
   units — never copy paper DBs/positions/cursors.
4. Observe is fixed-risk fee-only (4 bps/side default); Backtest is geometric;
   never force-close at end of data; open outcomes are censored, not scored.
5. Outcome-based choices are selection. The default eight months of training
   plus two months of validation apply to internal rolling selection. Final OOS
   uses a frozen candidate and an untouched period with predeclared bounds and
   evidence criteria. See [the research protocol](docs/research_protocol/PROTOCOL.md).
6. Never pool accounts/assets; label gross/net, money-PF vs R-PF, closed-equity
   DD vs MTM.
7. One worker + one journal per submodel; one symbol per account; distinct
   account UIDs; persist intent + client ID before each order; reconcile by
   client ID after any timeout.
8. No secrets, env files, DBs, raw data or run outputs in Git; no server source
   edits as a release procedure.
9. Do not reinterpret a migration as new capability, and do not rewrite
   historical hashes/paths/artifacts to make an old resume pass.

## 6. Open items and known traps

1. **Nothing is pushed yet** (§4): the seven cleanup commits exist only locally.
   Decide the push/PR strategy before the next release; deploying from this tree
   still requires an explicit source-only push first.
2. **Three diverging `AGENTS.md` copies**: checkout root (newest, has LTC+XAU),
   ChatGPT root (stale: still says live = MVRV + Pre-NY ETH), and
   `work/binance-rest-budget/AGENTS.md` (has 7-model portfolio, lacks LTC/XAU).
   When in doubt, checkout root wins.
3. **Retired paths still named in docs**: `research/`, `backtest_engine/`,
   `risk_research/`, `post_modelling_evaluation/`, `trading_core/`, `models/`,
   `market_data/`, `analytics/`, `apps/`, `live_engine/`, `infra/` are gone but
   still referenced by `model_development/README.md` (lines ~294, ~343),
   Pre-NY `RULES.md`, VWAP MD, `research_designs/BACKTEST_ENGINE_README.md`.
4. **Volume-profile numbers collide**: +12.44% (v31, 0.5% risk, 116 trades),
   +75.43% (paper_v33 "historical"), −10.81% (LTCUSDT). Unreconciled.
5. **Burst UNIUSDC contract mismatch**: `contract.json` says `rm-c`; live README
   and alert config say RM-A 48H. Reconcile before arming.
6. **No aggregate results documented** for `quiet_breakout` (4 live variants) or
   `burst_breakout_longer_trend` / `long_trend_by_onchain_funding`.
7. **`trend_following_preny` HYPE C1 backtest never run** on real data; ETH
   retired; legacy ATR must stay as-is (`indicator/legacy_preny.py`).
8. **LTC paper_v33 does not inherit v31 profitability** (different fills/exits/
   risk). Prepared live package ≠ v33 ≠ v31.
9. **Paper/live parity is explicitly false** (`market_fill_equivalence_claimed:
   false`, `lifecycle_parity_across_modes: false` in v1 manifest).
10. **Protocol versions**: v4 and v6 are both called "current" in different
    places; v6 plus the newest dated record is binding for paths/execution. The
    protocol now lives in `docs/research_protocol/` (relocated 2026-11-26); the
    ChatGPT copy is an archive.
11. **Old host state unknown** (`157.230.244.232`), no note after 2026-11-15.
12. `docs/operations/LIVE_EXECUTION_LESSONS.md` is referenced by the
    production-audit skill but is **absent from this checkout** (it lives in the
    ChatGPT copy).
13. Test suites are never clean as a whole: documented 30 `nats` import
    failures, pure-runtime boundary failure, SQLite warnings. Quote scoped
    numbers, never "all tests pass".

## 7. Catatan historis 26 November

Entri baru dicatat di [SESSION_LOG.md](docs/log/SESSION_LOG.md).

### 2026-11-26 — lead (DeepSeek) — full context pass, no code change
- Inventoried 301 MD files in the checkout and 827 in the ChatGPT workspace;
  excluded `.venv`, `tmp`, `.pytest*`; deduplicated staging copies.
- Read canonical docs directly and produced digests of: research protocol,
  the 12 model families, the ChatGPT canon (`AGENTS.md`,
  `MODEL_DEVELOPMENT_HANDOFF.md`, `analysis/`, `research_designs/`), the
  `work/` + stage archive, and live/engine ops.
- Created this file. No source, config, state or test was modified; nothing was
  deployed, no market run, no cache build.
- Next: continue the research GUI work (§3.1) or the user's chosen thread.

### 2026-11-26 — lead (DeepSeek) — repo cleanup into seven local commits
- Moved this file to the repo root (`HANDOFF.md`).
- `.gitignore`: added `**/data/`, `**/browser_cache/`, `**/*.csv.gz`,
  `**/*.jsonl.gz`, `**/chart_exports/`; this removed 2.457 stray files (~120 MB)
  from the untracked set (browser cache, ORB backtest artefacts).
- Committed in seven batches with explicit allowlists, a secret-pattern scan of
  every staged diff, and no `git add -A`: hygiene+AGENTS/HANDOFF, retired root
  deletions (642 files), utils/engine+indicator (109), paper/live packages (60),
  model_development phases+GUI+legacy ORB (77), research model packages (431),
  shared tests (46).
- Verified: working tree clean; 28 selected offline tests + 6 subtests pass.
  One false positive in the secret scan (a test fixture containing the literal
  string `-----BEGIN PRIVATE KEY-----` to assert it is never logged) — not a key.
  Running that subset created a root `pytest-of-adjop/` temp tree, which was
  deleted and is now ignored by `/pytest-of-*/`.
- Not done: nothing pushed, no image built, no service/journal/server touched,
  no market replay or cache build. Excluded from Git on purpose: all `data/`,
  runs, caches, DBs, `.env`, secrets, and the two `checkpoint/sources.zip`
  bundles were kept (small, source-only snapshots).
- Next: decide push/PR strategy, then resume the GUI work or the user's thread.

### 2026-11-26 — lead (DeepSeek) — design doc + protocol relocation
- Wrote `docs/design/multi-session-workflow.md` (approved as a record only):
  4 session contracts, lazy-read bootstrap, per-model BRIEF, machine-readable
  variation catalogue as the model-dev↔UI bridge, disaster-recovery chain, MCP
  recommendation (not needed yet; lint/validation scripts first).
- Relocated the canonical protocol into `docs/research_protocol/` (7 files,
  SHA-256 verified byte-for-byte). Updated the `model_development/protocol`
  pointer, appended a precedence section to `AGENTS.md`, and marked the ChatGPT
  copy as archive (`_MOVED_TO_REPO.md`).
- No code, state, service, market run or cache was changed.
- Next (Fase 1): the four session contracts, per-model BRIEF for the active
  models, and the catalogue v1 for `burst_breakout`.

### 2026-11-26 — lead (DeepSeek) — system: Fase 1 multi-session workflow
- Created the four session contracts (`docs/sessions/`), the v1 catalogue
  (`docs/catalogue/burst_breakout.json`), BRIEFs for burst_breakout /
  quiet_breakout / mean_reversion_by_volume_profile, and `docs/log/SESSION_LOG.md`.
- Added the Fase 1 + prompt-caching convention to `AGENTS.md` (now binding),
  and updated this file and the design doc.
- No code, state, service, market run or cache changed. Nothing pushed.
- Next: use the contracts in the next session; add `quiet_breakout` catalogue
  when UI/model-dev work reaches it.

## Live policy update — 2026-11-30
At the 2026-11-30 rollout, five production Futures workers ran a219bc1, shared engine v15, from
codex/live-policy-review. HYPE Quiet Stable and Tail ran 3e72ed8, engine v16,
from codex/external-close-reconciliation.
New ADD is disabled; Quiet ETH is fixed at 1% current-equity price-to-stop risk.
See latest SESSION_LOG entry for explicit configuration transition and rollback bindings.
Seven workers were healthy after rollout; actual historical replay awaits feed/warmup inputs.
