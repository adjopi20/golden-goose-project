# CHECKPOINT-007 — SOLUSDC 0049 — 2026-12-29

Pemilik memilih SOLUSDC_0049 dari `gui_20261228_173516_756863_4d095669`.
[Checkpoint](checkpoints/checkpoint_007_solusdc.json) mengikat konfigurasi,
ledger, sumber dan hasil analisis. Observe 1 Februari 2024–29 November 2026
memakai risiko tetap 1 USDC dan fee 4 bps per sisi. Dari 90 trade, WR 67,78%,
PF 1,768, gross +32,49R, fee 8,55R, net +23,94R, expectancy +0,266R, max DD
4,12R dan loss streak 2. Seluruh 13 jendela rolling 8 bulan positif, terburuk
+1,54R. Periode ini dipakai untuk seleksi pengembangan.

Previous NY24H, 50 bin, VA70%, aggTrades. NY open di luar VA termasuk batas.
Tunggu first touch di sisi open (favored), lalu nilai transaksi berikutnya
berdasarkan urutan ID, termasuk jika waktunya sama. Jarak ke POC minimal
0,5% dan TP/ATR14 1H dari candle selesai dalam rentang 0,5–<1. Filter biaya,
lokasi tambahan, EMA dan Order Flow off. Jika gagal filter, tunggu 60 menit
dari next print dan minta harga kembali ke dalam VA sebelum sentuhan berikutnya.
Maksimum 1 trade per sesi, RR 1:1, target POC, exit paling lambat NY09:30 berikutnya.

[Paket live lokal](../../../live_trading/live_model/mean_reversion_by_volume_profile/solusdc/contract.json)
menyimpan touch dalam jurnal. Kedua print harus fresh, dengan batas eksekusi
10 detik setelah next print dan sebelum akhir sesi. Entry market, TP LIMIT
penuh, SL native berdasarkan harga fill. Periksa ulang jarak dan ATR pada
quote dan fill. Usulan 100 USDC, risiko 1% equity jurnal sendiri dan leverage
maksimal 5× menunggu persetujuan. Preflight, warm-up dan aktivasi masih terbuka.

# CHECKPOINT-006 — ETHUSDC 0008 — 2026-12-26

Pemilik memilih ETHUSDC_0008 dari `ethusdc_finalized_20261225_095434_a0f5077f`.
[Kontrak](checkpoints/checkpoint_006_ethusdc.json) mengikat konfigurasi, sumber
Observe, bukti finalisasi dari 37 checkpoint dan hasil analisis.
Previous NY24H, 50 bin, VA70%, aggTrades, outside-inclusive, wait, favored,
first touch/on_setup, minimum 0,5% dan TP/ATR14 1H 0,5–<3, RR1,2.
Retry 60 menit setelah gagal filter dan rearm dari dalam VA. Maksimum satu
entry per sesi. Target POC, SL sesuai RR, time exit sebelum NY09:30.

Observe 1 Februari 2024–29 November 2026, risiko tetap 1 USDC dan fee 4 bps/sisi.
201 trade, WR 56,22%, PF 1,278, gross +43,88R, fee 18,18R, net +25,69R,
expectancy +0,128R, DD 9,12R, loss streak 7. Rolling 8 bulan positif 8/13.
Hasil untuk seleksi pengembangan. Paket live lokal memakai risiko 1% dari
equity jurnal ETH, dengan modal awal usulan 100 USDC dan batas leverage 5×.

# CHECKPOINT-005 — LTCUSDC 0002 — 2026-12-21

The owner selected LTCUSDC_0002 from `gui_20261221_140652_191426_bee8e630`.
[CHECKPOINT-005](checkpoints/checkpoint_005_ltcusdc.json) supersedes the LTC v31
reference as the active selection. Previous NY24H, 50 bins/VA70%, aggTrades,
outside-inclusive/favored/first_touch/on_setup, minimum distance 1%, RR1.0,
retry after failed filter (60min + inside-VA rearm), one filled trade/session.
All fee caps, ATR, EMA and order-flow filters Off. POC target and NY deadline.
Fixed-risk Observe: 120 trades, WR62.50%, PF1.7300, net27.8024R, expectancy
0.2317R, maxDD2.4095R, loss streak3, fee4bps/side. All 12 rolling8m positive.
Approved live allocation100USDC/1.2% risk/4bps/max5 leverage. Local package at
`live_trading/live_model/mean_reversion_by_volume_profile/ltcusdc/`.
Historical v31 contract remains indexed. Account and deployment checks pending.

# CHECKPOINT-004 — INJUSDT 0025 — 2026-12-20

The owner selected INJUSDT_0025 from `gui_20261220_125059_788012_d0c234bf`.
[CHECKPOINT-004](checkpoints/checkpoint_004_injusdt.json) supersedes INJ CHECKPOINT-001.
Previous NY09:30 profile,50 bins/VA70%, inside/favored/first_touch/next_print,
RR1.2, 1x per NY session, retry Off, all optional entry filters/boost Off.
POC target and full next-NY time exit. Fee5bps/sisi.
Backtest Feb2024-Nov2026 uses1000USDT/1% risk:505 trades, net44.333656R,
PF(R)1.1878, WR53.0693%, expectancy0.087789R, closedDD11.4274%,
longest loss streak6, return51.24015%, all13 rolling8m windows positive.
Live allocation approved100USDT/1% risk/5bps, max5 leverage as research cap.
Live package `live_trading/live_model/mean_reversion_by_volume_profile/injusdt/`
uses market after next distinct aggregate print, native full POC LIMIT and
RR1.2 stop, fresh journal, v18 engine. Existing Burst INJ requires distinct
account UID. Research evidence and the previous checkpoint remain immutable.

# CHECKPOINT-003 — BNBUSDC RR1.2 / retry On / 1x — 2026-12-20

The owner selected job BNBUSDC_0003 from
`gui_20261220_071414_965506_aaa84233`. This is the current BNB selection and
supersedes CHECKPOINT-002. The previous contract remains indexed as historical.
The frozen [CHECKPOINT-003 contract](checkpoints/checkpoint_003_bnbusdc.json)
binds the full setup, source snapshot, committed ledger, results and code pins.

Previous NY24H/50 bins/VA70%, both/first/first_touch/on_setup, minimum2% AND
TP/ATR14_1H>=2, RR1.2, retry rejected candidates after60min and inside-VA rearm,
one filled position per NY session. Fee/EMA/order-flow filters Off. No reentry
after closing a filled trade in that session. Full POC target and next-NY09:30 exit.

Research evidence uses1000USDC/1% risk/4bps:94 trades, net15.246557R,
expectancy0.162197R, WR57.4468%, PF(R)1.598312, loss streak4, final1160.958550USDC,
return16.095855%, max closed drawdown4.752989%. Evidence is development selection.
The approved live allocation uses100USDC/1.2% risk and maximum5 leverage.
The live package is `live_trading/live_model/mean_reversion_by_volume_profile/bnbusdc/`.

# ITER-003 — TP/ATR dengan batas atas 3 — 2026-12-24

Observe dan Backtest mendukung `0.5-3`, `1-3` dan `2-3` pada kontrol Jarak TP / ATR 1H.
Rasio memakai jarak absolut dari calon entry ke POC dibagi Wilder ATR(14) dari
candle 1H terakhir yang sudah selesai. Batas bawah inklusif dan 3 eksklusif.
ATR yang belum tersedia menggugurkan kandidat saat filter aktif. Default Off.

Riset ETHUSDC `distance_atr_study/runs/ethusdc_reference_01` menunjukkan
+7,11R pada 43 kandidat di 2–<3 ATR dan −3,53R pada 20 kandidat di ≥3 ATR
dengan jarak minimum 0,5%, RR1,2, fee 4 bps per sisi dan retry Off.
Uji ulang dengan retry Off dan On untuk melihat apakah tambahan 2–<3 ATR
memperbaiki net dan drawdown dibanding batas atas 2 pada setup yang sama.

# Maintained strategy and NY session entry policy — ITER-002

Parent ITER-001. The owner approved repeated first-touch opportunities on
aggTrades and consolidated all maintained decisions in `strategy.py`.
The GUI, launcher, Observe and Backtest import this source. Shared indicators
and accounting stay in their existing modules.

- `retry_failed_candidate` defaults Off. On allows a fresh candidate at least
  60 minutes after the previous candidate failed an entry filter. Every further
  failure restarts the clock. The clock uses trade timestamps.
- Rearming requires a later print strictly inside the frozen VA. Subsequent
  candidates use a fresh inside-to-boundary touch after the cooldown deadline.
  Returning inside during cooldown is allowed. If price is outside when the
  deadline arrives, it must return inside and touch again.
- `session_entry_profile` selects 1x, 2x or 4x filled entries per NY09:30 session.
  Mode 4x stops entries after two consecutive net losses, including fees. A zero
  or positive net outcome resets the streak. Rejections do not consume fills.
  Session counters reset at the next NY09:30 boundary.
- At most one position is active. After exit, a later inside-VA print and fresh
  touch rearm entry immediately. Only failed filters trigger the hourly cooldown.
- These new modes support first_touch with outside_route=wait. The planner
  records incompatible setup combinations as unsupported. Other setup modes
  keep their established single-candidate behavior.
- TP/ATR now supports `2+`, inclusive >=2 using the last completed UTC hourly
  Wilder ATR14. Existing historical grids resolve absent new fields to Off/1x.

Market results for ITER-002 are pending. The existing selected checkpoint
results describe their original one-candidate rules.

## Source and checkpoint inventory

Root files are `strategy.py`, `README.md` and `BRIEF.md`. The `checkpoints/`
index selects INJ004, BNB003 and LTC005 and retains their superseded contracts. INJ's single-case grid is alongside
its contract. `distance_atr_study/` retains the separate approved experiment.

`archive/legacy/` contains the previous root scripts, tests and configurations.
`archive/index.json` records each old/current path and SHA-256, plus exact pinned
checkpoint source snapshots. Historical `frozen_sizing_v31/`, `kelly_mc_v32/`,
`paper_v33/` and `runs/` retain their original paths for pinned evidence and
existing frozen callers. Historical scripts use the archived layout or their
original recorded source layout when reproducing an old workflow.
The LTC reference retains its original/corrected v31 source hashes. Matching
source bytes for those two versions were not found in the inspected local/Git
file history. Its saved settings, results, audits and config snapshots are
retained; exact historical source reproduction remains unverified.

# CHECKPOINT-002 — BNBUSDC distance >=2% AND TP/ATR >=2 — 2026-12-19

Superseded as the BNB selection by CHECKPOINT-003 on2026-12-20.

Owner-selected research configuration and contract are frozen separately in
[checkpoints/checkpoint_002_bnbusdc.json](checkpoints/checkpoint_002_bnbusdc.json).
72 trades at5bps/sisi: net+11.121373R, PF1.631648, expectancy+0.154464R,
closedDD3.654310R, maximum net loss streak3. RR1, both/first/first_touch/on_setup;
all fee/EMA/order-flow filters Off. See the [study handoff](distance_atr_study/README.md)
for the exact ATR/entry/exit contract and evidence. ITER-002 now supports the >=2 ATR band.
Live intent is recorded; sizing, operational implementation and activation remain pending.

# CHECKPOINT-001 — INJUSDT D-2929 — 2026-12-19

Superseded as the INJ allocation selection by CHECKPOINT-004 on2026-12-20.

Owner selected D-2929 from `gui_20261218_172322_291553_f4eab831`.
Parent ITER-001; historical source iteration label `4inj` is retained.
This checkpoint freezes the research decision flow and its inspected Observe
evidence. Backtest market evidence and FINAL OOS are pending.

- [Complete machine-readable contract, results and source pins](checkpoints/checkpoint_001_injusdt.json).
- [Single-case replay grid](checkpoints/observe_injusdt_checkpoint_001.json), in the existing
  `research_run.make_grid` format with `settings` and `model_cases`.

| Setting | Frozen value |
|---|---|
| Market | Binance USD-M INJUSDT, long and short |
| Profile | Previous NY 09:30 to current NY 09:30, 50 bins, VA70% |
| Setup | AggTrades, opening strictly inside VA, wait, favored, first touch |
| Entry | Next print after setup; order flow Off; POC-before-entry Allow |
| Minimum entry-to-POC distance | 0.5% |
| Additional opening-location filter | Off; inactive operator AND |
| Max fee/R | 0.20R, using candidate entry and initial SL |
| Max fee/TP, TP/ATR, EMA endpoint | Off |
| Target / stop | Frozen POC; SL distance = target distance / 1.2 |
| Position exit | Observed TP/SL trigger print, otherwise last print before next NY09:30 |
| Session policy | At most one trade per NY session; rejected candidate ends that opportunity |
| Observe sizing | Fixed1USDT risk; boost None, multiplier1 |
| Fees | 5bps on each side |

The source receipt's legacy `stop_anchor="Symmetric"` label is preserved.
The effective RR1.2 formula above owns stop placement.

Evidence period: NY sessions January1,2024 through November29,2026 inclusive.
503 closed trades,267 winners,236 losers, WR53.0815%, PF1.20354489,
expectancy+0.09442386R. Gross winners+299.67580361R, gross losers-217.82176150R,
gross P&L+81.85404211R, fees34.35884097R, net+47.49520114R.
Closed DD11.94627540R, longest net loss streak7; net after removing five largest
winners+41.58722903R. Net2024/2025/2026 +13.59323665/+18.95246702/+14.94949747R.
All23 overlapping full rolling12month windows are positive; worst+13.57373146R.
Rolling groups entries by UTC month and excludes partial November2026.
Year2026 is partial. Results are fixed-risk development-selection evidence.

The selected job is in `checkpoints/00000205.parquet` (503 of3472 rows).
Its SHA-256 is `ec727a87c4aba7f4161f8ca903d200a7f28eefabf7de032d31f19955b531e10e`.
The master ledger hash is `91af726b088317f1422b95cc7bd411974e5e2ee521bdb487b7fb464c3850f765`.
The complete223,780,282-row source snapshot was rehashed at freeze:
`220ed353de9b3a7bae4b01e10df12e378edf73cf9b757822ab1b1d1115075134`.
The JSON contract preserves the receipt, plan,37 monthly-part pins, dependency
hashes and source provenance. Historical ledger ID aliases refer to replay ordinals.

Exact historical replay requires matching source and dependency pins. The source
base is Git commit `a46a318cefe550c045adc28d0a7e11faa019e1b5`; the pinned strategy
and `research_run.py` changes are currently local and have no published exact
commit. The contract records those files explicitly. Preserve their pinned
versions and publish a verified exact commit before operational packaging.

For a future Backtest, load the single-case grid through the existing research
launcher, retain its strategy parameters, and supply initial equity, risk_pct,
leverage and requested dates in settings with mode Backtest. Check the pinned
data identities before reuse. A changed source/period is recorded as a new study.
Backtest capital/leverage and live account sizing remain decisions for that phase.
A future INJ live package must bind this checkpoint, verify research/execution
timing and order-lifecycle parity, and satisfy the shared engine/account/deployment
gates listed in the JSON contract. The current LTC operational package has its own
research reference and contract.

# ITER-001 — Optional research entry filters — 2026-12-19

Parent: existing v31-derived GUI setup/RR sweep. Owner approved optional fee,
ATR distance and EMA endpoint gates in Observe and Backtest. Hypothesis: reject
expensive/tightly spaced candidates and align reversal direction with hourly trend.
Market evidence for these new gates is not-run. No checkpoint selected.

All new filters default Off and combine with AND after the existing distance/location
expression. They evaluate the existing candidate entry without waiting or searching
for a later replacement within that session. Candidate geometry uses entry E,
target T (POC), stop S, and per-side fee fractions f_entry/f_exit from the run.

- Max fee/R: Off, 0.10R, 0.20R, 0.50R. Estimate E*(f_entry+f_exit)/abs(E-S).
- Max fee/TP: Off, 10%, 20%, 50%. Estimate
  (E*f_entry+T*f_exit)/abs(T-E). Equality passes both cost gates.
- TP/ATR: Off, [0.5,1), [0.5,2), [1,2), >=0.5, >=1.
  Distance abs(T-E) divided by standard SMA-seeded Wilder ATR(14) on completed
  UTC 1H candles. Percent distance can be Off for an ATR-only distance condition.
- EMA endpoint: Off/On. SMA-seeded EMA200 of completed 1H closes. Compare the
  last and first of the latest 200 EMA points (199-hour lag), slope difference/199.
  Long accepts slope >=0; short accepts <=0. Equality at relative tolerance 1e-12
  is recorded as flat and accepts either direction. Initial readiness requires
  399 consecutive hourly price candles. The latest completed hour at candidate
  entry is used immediately. Missing history or gaps leave the gate unready.

Hourly bars are measured during the existing raw scan. CandleContext and canonical
research indicators enforce close availability and seed conventions. The fixed
feature origin is 399 hours before the first NY opening for EMA and 24 hours for
ATR, independent of longer mixed-sweep history. Empty hours reset indicator seeds.
Monthly snapshots include required history; insufficient source history leaves
affected entry features unavailable. Accepted ledgers retain features and hourly
availability; receipts retain per-gate counts and rejected candidate reasons.
New dependency hashes include the indicator implementations and candle context.

# Historical research reference — 2026-11-02 (superseded by CHECKPOINT-005)

At the user's request to choose the latest historically profitable supported
entry model, select LTCUSDC frozen_sizing_v31 baseline_intersection as the research
reference. The later v32 study retains v31 entries and evaluates sizing; it does
not define a newer entry strategy. Do not choose a new Kelly/leverage policy here.

Existing fee-net evidence: 2024-04-11 through 2026-09-30, 116 closed trades,
+12.4379579% compounded return, 1.2078593% closed-equity DD, net-R profit factor
1.6112775. These baseline figures use 0.5% current-equity risk, 4 bps per side and
a 5x notional cap. They are existing historical simulations, not current/live
profits. Spread, funding, latency, impact, liquidation and intratrade DD are not
covered. The same LTCUSDT intersection lost 10.807%; USDC selection is based on
inspected outcomes and must not be described as untouched OOS evidence.

Sources: runs/frozen_sizing_v31_full/{summary.csv,REPORT.md,audit.json} and
runs/kelly_mc_v32_5000/{historical_compounding.csv,REPORT.md,audit.json}. Saved
summary/report hashes were checked against those existing audits; no raw archive,
backtest, Kelly fit or Monte Carlo simulation was run or rebuilt.

Paper_v33 is a later forward adaptation, not verified as profitable by these
figures: it uses next-print fills, a later time exit and 2.5% risk. It is not
silently overwritten, resized or promoted by this selection. No equal-return or
research/paper parity claim is made. Operational version binding needs an explicit
implementation/parity step; no new Phase 2 adapter is supplied in this pass.
Historical definitions, result artifacts and commands below remain historical;
new protocol work must reuse the global phase runners rather than create scripts.

---
# Historical backtest: frozen LTC sizing — v31

Historical model: [rules and commands](frozen_sizing_v31/README.md).
Artifact map: [ARTIFACTS.md](ARTIFACTS.md).

Full-history LTCUSDC + LTCUSDT; fixed outside-VA location, fixed distance >=1%,
six conditional sizing cases at 1.5x / 2x, plus normal-sizing baselines.
Only ATR-high classification recalibrates from eight past months every two months.
No profit-based group selection. No old research run is needed to execute v31.

```powershell
python models/mean_reversion_by_volume_profile/frozen_sizing_v31/backtest.py --root . --output models/mean_reversion_by_volume_profile/runs/frozen_sizing_v31_full
```

## Historical research documentation

The content below documents earlier experiments. Their definitions and results
remain versioned historical evidence; the active model is described above.

---

# Mean reversion by volume profile

## Observasi tambahan: VWAP rolling 24 jam

observe_rolling_vwap_bands.py membandingkan tiga metode pada profile-session yang sama: VWAP harian 00:00 UTC beku (hasil v07), VWAP 24 jam beku sebelum 13:00, dan VWAP rolling 24 jam. VWAP/sigma rolling diperbarui tiap awal menit dari 1440 candle 1 menit yang sudah selesai, memakai HLC3 berbobot quantity volume. Tidak memakai candle yang sedang berjalan. POC tetap empat profile lama; tidak dibangun ulang.

```powershell
.\.venv\Scripts\python.exe models\mean_reversion_by_volume_profile\observe_rolling_vwap_bands.py --profiles-run models\mean_reversion_by_volume_profile\runs\four_profiles_1300_v02 --output models\mean_reversion_by_volume_profile\runs\rolling_24h_vwap_bands_v08
```

Observasi first-reach pada [13:00,17:00) NY tetap terpisah dari already_outside_1300, dengan urutan raw aggregate trades. VWAP rolling bisa mengubah waktu band tercapai karena harga atau band bergerak. POC inward/outward dipisahkan. Gerak lanjutan dalam sigma memakai sigma pada event, sedangkan end_z_signed memakai VWAP/sigma pada transaksi terakhir. Tidak ada entry, SL, TP atau PnL.

Output: REPORT.md, summary.csv, common_dates_summary.csv, yearly_summary.csv, event_hour_summary.csv, rolling_24h/events.csv, frozen_24h/events.csv, frozen_daily_matched_events.csv, anchors.csv, quality.csv, config_snapshot.json dan rolling_vs_frozen_common_dates.png. --frozen-run dapat mengganti baseline v07; --start/--end membatasi tanggal. Kesamaan kalender tidak menjamin kesamaan event antar metode. Pembanding frozen 24h memisahkan efek panjang anchor dari pergeseran jendela.

## Observasi aktif: band VWAP dan sigma beku sebelum 13:00

observe_frozen_vwap_bands.py mengamati first-reach band 0.5 sampai 5 sigma pada [13:00,17:00) NY, lalu sentuh/crossing setiap POC sesudah event. VWAP berjangkar 00:00 UTC dan sigma dihitung dari HLC3 candle 1 menit berbobot volume, keduanya dibekukan tepat sebelum 13:00. Harga event dan urutan crossing memakai aggregate trades. Tidak ada entry, SL, TP atau PnL.

Semua profile-session valid dipakai tanpa filter bias pagi atau pernah-menjauhi. Harga yang sudah berada di luar band sebelum 13:00 masuk kelompok terpisah. Persentase kembali utama mensyaratkan POC berada pada sisi inward dari harga event; POC outward dan event tepat di POC dicatat terpisah. Unit hitungan adalah sesi × arah × tingkat × profile, sehingga satu sesi bisa muncul pada beberapa tingkat dan kedua arah.

```powershell
.\.venv\Scripts\python.exe models\mean_reversion_by_volume_profile\observe_frozen_vwap_bands.py --profiles-run models\mean_reversion_by_volume_profile\runs\four_profiles_1300_v02 --output models\mean_reversion_by_volume_profile\runs\frozen_vwap_bands_v07
```

Output: REPORT.md, events.csv, summary.csv, common_dates_summary.csv, event_hour_summary.csv, yearly_summary.csv, anchors.csv, quality.csv, config_snapshot.json dan poc_return_by_sigma.png. Tidak membangun volume profile ulang. --levels mengatur tingkat untuk observasi, --start/--end membatasi tanggal, --max-sessions tersedia untuk pemeriksaan kecil per asset. Hitungan 30/60 menit hanya memakai event dengan sisa waktu cukup; tidak kembali sebelum 17:00 tidak otomatis diberi label continuation.

Uji filter trading VWAP v05 di bawah adalah eksperimen terdahulu, bukan definisi observasi aktif ini.

## Uji VWAP harian dan screening asset

Pilihan awal untuk crypto: VWAP reset 00:00 UTC, harga HLC3 candle 1 menit berbobot volume, dibekukan tepat sebelum 13:00 NY. Memakai ulang indicator.vwap.vwap dan outcome TP/SL/time-exit yang sudah ada. Target tetap POC. Reset ini pilihan eksplisit eksperimen, bukan default semua platform.

Empat kelompok: baseline, bias pagi selaras posisi terhadap VWAP, kondisi tersebut + jarak minimal 1 sigma, dan kondisi tersebut + slope VWAP 30 menit maksimum 0.05 sigma secara absolut. Sigma memakai RMS deviasi HLC3 dari VWAP final berbobot volume. Ambang tidak dituning. Efficiency ratio 5 menit hanya proxy arah pagi, bukan bukti regime multihari.

Hasil BTC/HYPE/XRP tersedia di runs/vwap_daily_utc_v05/REPORT.md. Baseline perbandingan dibatasi pada trade dengan fitur VWAP valid; kalender bersama tersedia terpisah. Periode 2026 pernah terlihat pada analisis sebelumnya sehingga tidak dianggap holdout yang belum tersentuh. Angka utama gross, fee 2 bps per sisi hanya skenario.

Untuk mengulang analisis ringan tanpa membangun volume profile:

```powershell
.\.venv\Scripts\python.exe models\mean_reversion_by_volume_profile\observe_vwap_filters.py --run models\mean_reversion_by_volume_profile\runs\poc_rr_aligned_v03 --output models\mean_reversion_by_volume_profile\runs\vwap_daily_utc_v05
```

Untuk screening delapan asset, jalankan dari root proyek:

```powershell
.\.venv\Scripts\python.exe models\mean_reversion_by_volume_profile\screen_crypto_vwap.py --existing-profiles-run models\mean_reversion_by_volume_profile\runs\four_profiles_1300_v02 --output models\mean_reversion_by_volume_profile\runs\crypto_vwap_screen_v06
```

Pipeline memakai ulang profile BTCUSDC/HYPEUSDT/XRPUSDT, lalu membangun hanya profile tambahan ETHUSDC/BNBUSDC/SOLUSDC/AVAXUSDC/AAVEUSDC dari arsip lokal. Pipeline tambahan belum dijalankan oleh agent. Universe dipilih berdasarkan ketersediaan data, belum berdasarkan kecocokan strategi. Untuk asset tanpa cache candle, candle 1 menit dibangun dari aggregate trades; menit tanpa transaksi memakai close sebelumnya dan volume nol, setelah lolos filter kualitas.

Output pipeline: additional_profiles, combined_profiles, aligned_rr dan vwap_filters. filter_metrics.csv mencakup seluruh periode, development sebelum 2026, validation sejak 2026, gross dan skenario fee; common_dates_filter_metrics.csv membatasi tanggal fitur bersama semua asset. Screening memerlukan data lain yang belum dipakai untuk membuktikan edge, serta pembandingan periode yang sama antar asset.

## Performa semua posisi ditutup: satuan R

performance_poc_rr.py mengolah trades.csv dari uji aligned-bias, termasuk posisi time exit. Tidak membangun profile atau membaca ulang arsip transaksi besar.

```powershell
.\.venv\Scripts\python.exe models\mean_reversion_by_volume_profile\performance_poc_rr.py --run models\mean_reversion_by_volume_profile\runs\poc_rr_aligned_v03 --output models\mean_reversion_by_volume_profile\runs\poc_rr_performance_v04
```

Output: REPORT.md, metrics.csv, exit_type_metrics.csv, monthly_metrics.csv, yearly_metrics.csv, direction_metrics.csv, common_dates_metrics.csv, hypothetical_fee_sensitivity.csv, daily_curves.csv, closed_trades.csv, performance_curves.png. Metrik utama masih gross; skenario fee 2/4 bps per sisi tidak dianggap fee aktual exchange.

Untuk equity akun, tambahkan --initial-equity NILAI dan salah satu --risk-percent PERSEN (compound) atau --risk-cash NOMINAL (tetap). Account metrics dihasilkan hanya ketika pengguna menyediakan sizing. Return %/CAGR/Calmar tidak disimpulkan dari total R tanpa aturan risiko.

## Uji reversal TP:SL 1:1, bias selaras

backtest_poc_rr.py memakai POC dari runs/four_profiles_1300_v02 tanpa membangun profile ulang.

Bias long mensyaratkan harga tepat sebelum 13:00 > harga awal 09:30 DAN > POC; bias short mensyaratkan harga sebelum 13:00 < keduanya. Entry pada transaksi pertama sejak 13:00 memakai arah sebaliknya. Ketidaksesuaian atau kesamaan harga berarti tidak entry.

TP = POC, SL = 2 × entry − POC. Jika gap pada entry menjadikan POC berada pada sisi yang salah, tidak entry. Uji utama mencakup semua sesi valid dengan kedua syarat tersebut; filter pernah-menjauhi tidak ditambahkan sebagai syarat ketiga.

```powershell
.\.venv\Scripts\python.exe models\mean_reversion_by_volume_profile\backtest_poc_rr.py --profiles-run models\mean_reversion_by_volume_profile\runs\four_profiles_1300_v02 --bias-mode aligned --all-valid --output models\mean_reversion_by_volume_profile\runs\poc_rr_aligned_v03
.\.venv\Scripts\python.exe models\mean_reversion_by_volume_profile\rr_report.py models\mean_reversion_by_volume_profile\runs\poc_rr_aligned_v03
```

Hasil utama: runs/poc_rr_aligned_v03/REPORT.md, summary.csv, trades.csv, common_dates_summary.csv. TP win rate terhadap seluruh entry dan terhadap TP+SL tersedia terpisah. Posisi yang belum mencapai TP/SL ditutup pada harga transaksi terakhir sebelum 17:00. Angka masih gross; fill, fee, spread, slippage, latency, funding belum dimodelkan. Lompatan harga dinilai pada barrier TP/SL, bukan fill aktual.

## Observasi aktif: empat POC, koreksi waktu 13:00 NY

Pengguna mengoreksi waktu acuan menjadi 13:00 NY. Script aktif: observe_four_profiles.py; konfigurasi: four_profiles_config.json. Hitungan historis penuh versi ini belum dijalankan oleh agent; command diberikan agar pengguna menjalankannya sendiri.

Empat profile untuk tanggal observasi D (semuanya memakai America/New_York dan interval akhir eksklusif):

| ID | Awal | Akhir |
|---|---|---|
| ny_0930_1300 | D 09:30 | D 13:00 |
| pre_ny_0130_0930 | D 01:30 | D 09:30 |
| previous_day_0930_0930 | D-1 09:30 | D 09:30 |
| previous_0930_today_1300 | D-1 09:30 | D 13:00 |

Menjauhi (dikonfirmasi pengguna): selama [09:30,13:00), harga pernah memiliki jarak absolut terhadap POC lebih besar daripada jarak harga transaksi pertama sejak 09:30. Tidak ada ambang minimum atau syarat tetap di sisi POC yang sama. Masing-masing profile memakai POC sendiri.

Kembali: sentuh atau crossing POC pada [13:00,17:00). Harga sebelumnya untuk crossing pertama adalah transaksi terakhir sebelum 13:00. Sesi yang sudah menyentuh POC sebelum 13:00 tetap membutuhkan event baru setelah 13:00 agar dihitung kembali. Denominator = sesi valid yang pernah menjauhi; numerator = yang kembali setelah 13:00.

POC dibangun menggunakan indicator.volume_profile.build_basic_volume_profile, dengan 50 bin berlebar sama dan volume quantity. POC adalah pusat bin bervolume terbesar. Profile yang berakhir 13:00 memakai POC final tersebut secara retrospektif untuk klasifikasi 09:30–13:00; POC tidak berkembang selama pengamatan.

13:00 NY tetap = 00:00 WIB saat DST, 01:00 WIB saat standard time. Ini bukan jam 00:00 WIB tetap sepanjang tahun.

Jalankan dari root proyek:

```powershell
.\.venv\Scripts\python.exe models\mean_reversion_by_volume_profile\observe_four_profiles.py --departure-mode ever --start 2022-01-01 --end 2026-10-05 --output models\mean_reversion_by_volume_profile\runs\four_profiles_1300_v02
```

summary.csv langsung menjawab jumlah sesi menjauhi, jumlah kembali dan persentasenya untuk 3 market × 4 POC. daily.csv, yearly_summary.csv, quality.csv, common_dates_summary.csv, source_manifest.json dan DEFINITIONS.md melengkapi hasil. Snapshot mencatat parameter. Data arsip yang belum tersedia sejak 2022 tetap dilaporkan kosong; exchange/produk belum terverifikasi.

## Versi sebelumnya: acuan 01:00 NY (sudah dikoreksi)

Hasil runs/observation_2022_v01 mengikuti salah pemahaman waktu terdahulu dan tidak menjawab observasi aktif di atas. Script dan hasil lama dipertahankan sebagai riwayat.

Observasi historis BTCUSDC, HYPEUSDT, XRPUSDT dari 2022-01-01 sampai akhir data lokal tersedia. Tanggal akhir permintaan awal: 2026-10-05, yaitu hari sebelum tanggal chat (2026-10-06).

## Waktu yang sudah dikonfirmasi

- ORB acuan: 09:30 America/New_York pada hari sebelumnya sampai 01:00 NY pada tanggal observasi.
- Observasi: 01:00–17:00 NY.
- Pengguna mengonfirmasi reversal setelah 01:00 NY, bukan titik tengah malam WIB.
- Timestamp UTC, NY dan WIB memakai timezone dengan DST. Pada pengulangan 01:00 musim gugur, dipilih kejadian pertama (fold=0).
- 00:00 WIB sebenarnya 12:00/13:00 NY, sedangkan 01:00 NY adalah 12:00/13:00 WIB. Rentang panjang yang disebut ORB di sini mengikuti definisi pengguna.

## Observasi awal

1. Arah ORB ditentukan oleh harga pertama dan terakhir pada range acuan.
2. Ukur harga pada 17:00 yang berlawanan arah dengan ORB, serta counter-move minimal 0.25 lebar range selama observasi.
3. Bangun volume profile dari transaksi ORB, dengan 50 bin dan value area 70%; ukur crossing POC dan midpoint.
4. Ukur breakout pertama setelah 01:00, reentry range, dan pencapaian sisi berlawanan setelah breakout.
5. Catat jumlah valid, hari yang dikecualikan, tahun, dan periode valid bersama antar market.

Parameter berada di config.json. Ambang counter-move dan kualitas adalah keputusan awal peneliti, belum dituning. Report menjelaskan denominator dan keterbatasan; hasil adalah statistik perilaku, bukan PnL atau strategi trading.

## Sumber data

Memakai arsip aggregate trades di storage proyek. Venue dan produk belum dikonfirmasi pengguna; metadata parquet tidak membuktikan exchange/spot/futures. Report harus mempertahankan label provenance belum terverifikasi.

Nama file tidak sama persis dengan waktu transaksi awal. Cakupan aktual diukur dari statistik timestamp parquet. Tahun yang tidak tersedia tidak diisi atau diganti market lain.

## Menjalankan

Dari root proyek, dengan Python environment proyek yang sudah menyediakan numpy, pandas, pyarrow, dan tzdata:

```powershell
.\.venv\Scripts\python.exe models\mean_reversion_by_volume_profile\observe.py --output models\mean_reversion_by_volume_profile\runs\observation_2022_v01
.\.venv\Scripts\python.exe models\mean_reversion_by_volume_profile\plot_results.py models\mean_reversion_by_volume_profile\runs\observation_2022_v01
.\.venv\Scripts\python.exe -m unittest discover -s models\mean_reversion_by_volume_profile -p test_observe.py
```

Override opsional: --start YYYY-MM-DD, --end YYYY-MM-DD, --root PATH, --config PATH.

File hasil: runs/observation_2022_v01/REPORT.md, daily_observations.csv, summary.json, yearly_summary.csv, common_period_summary.json, first_counter_move_hour.csv, source_manifest.json, config_snapshot.json.

plot_results.py menambahkan observation_summary.png dan value_area_groups.csv.

Jangan gunakan hari yang gagal filter kualitas dalam denominator. Periode di luar arsip dan sesi boundary yang tidak lengkap dilaporkan tersendiri.

## Context observation v09: effort/result, value and larger regimes

Cache-only observation completed for delta/volume versus price progress, POC migration, completed 4h/daily EMA50/EMA200/ADX and geometry controls. Uses the existing reversal entries/outcomes and retrospective rolling train 8 months / test 2 months / step 2 months. All features are separate hypotheses; no live rule is adopted.

Read [initial findings](runs/edge_context_v09/FINDINGS.md), [all results](runs/edge_context_v09/REPORT.md), and [registered definitions and commands](EDGE_CONTEXT_DESIGN.md). WR includes time exits; gross R is not net profitability. Test results were previously inspected; this is not an untouched holdout. `audit.json` verifies source/outcome identity, cutoff times and result arithmetic. Choose a new output directory for each run.

VAH/VAL acceptance/rejection remains pending an explicit raw-trade export; the commands are in the design document. The cache-only run does not rebuild volume profiles. Daily indicators can be unavailable after long data gaps and the 200-bar warm-up; unavailable/limited folds remain visible.

## Volatility observation v10

Cache-only observation of the sizing research's EWMA20 volatility, target POC distance relative to that volatility, and the separate macro daily-close 20/60 volatility ratio. Half-lives 10/40 are sensitivity checks. Original entry/TP/SL/time exit/R and position sizing remain unchanged. Uses retrospective train 8 months / test 2 / step 2, train-only terciles and category selection, with matched baseline comparisons and missing-history coverage.

Read [findings](runs/volatility_context_v10/FINDINGS.md), [report](runs/volatility_context_v10/REPORT.md), [all four profile results](runs/volatility_context_v10/aggregate.csv), and [definitions/command](VOLATILITY_CONTEXT_DESIGN.md). `audit.json` checks unchanged outcomes, causal snapshot clocks, warmup, keys and R/WR arithmetic. `category_summary.csv` is descriptive pooling of all available test categories; `leave_one_fold_out.csv` examines concentration without changing the strategy. Gross historical results do not establish fresh holdout performance. No filter or sizing rule is adopted.

