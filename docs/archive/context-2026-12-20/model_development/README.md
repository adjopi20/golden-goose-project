## GUI histori riset lokal

The statistical-jump diagnostic was retired from Phase 3 on 2026-12-02. Earlier formula, command, and output records describe archived behavior. Recover its source from Git history when inspecting a historical receipt.

GUI Streamlit untuk histori riset dan sweep Burst Breakout, Mean Reversion by Volume Profile, dan Mean Reversion by VWAP.


Setup clone laptop (2026-12-02): open the selected main checkout and run the
commands below from its root. On this laptop the primary clone is
`C:/Users/adjop/Projects/golden-goose-project`. Each checkout creates its own
.venv. Activation is optional because the documented commands use its Python
executable directly. Data, runs, cache and job state use physical folders in this checkout;
do not bind them to another checkout with junctions or symlinks. HANDOFF.md
is the maintained inventory. Supply external inputs explicitly through runner
arguments when needed, using physical paths.

For pytest on a host with an inaccessible old temporary directory, choose
a fresh per-run location without changing its permissions:

~~~powershell
$ggTestTemp = Join-Path $env:TEMP ('gg-qa-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -B -m pytest --basetemp $ggTestTemp -p no:cacheprovider model_development/tests/test_research_run.py
~~~

Dari root checkout di Windows dengan Python 3.13, buat environment proyek lalu
instal dependensi riset dan GUI dalam satu perintah.

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

Untuk membuka GUI dari root checkout:

~~~powershell
.\.venv\Scripts\python.exe -B -E -m streamlit run model_development/research_gui.py --server.address 127.0.0.1 --server.headless true --server.fileWatcherType poll --server.runOnSave true --browser.gatherUsageStats false
~~~

Jika port 8501 sudah dipakai GUI proyek, buka tab yang sudah aktif. Launcher
skill Golden Goose Research juga dapat membuka GUI pada mesin yang memilikinya.
Polling memuat ulang modul Python ketika source berubah.

Untuk **Burst Breakout 1H**, pilih **Katalog bulanan** di tab **Dataset dan
periode**, lalu pilih BTCUSDC. Label **Data tersedia** menampilkan rentang UTC
dari katalog lokal. Worker merekam partisi yang dipilih saat Run ditekan,
mengambil window termasuk warm-up, lalu memakai runner Observe/Backtest existing.
Lihat bagian Katalog bulanan di bawah untuk perintah impor dan koreksi.

Backend **PostgreSQL (pilot)** masih dapat dipilih melalui Docker Desktop.
Panduan historisnya ada di
[runbook PostgreSQL](../docs/design/multi-session-workflow.md#menjalankan-pilot-postgresql-dari-checkout-lokal).
**Arsip Parquet** membuka pemilih file existing.

Histori dan data pasar disimpan di luar Git. Salin arsip aggTrades ke storage/
dan histori yang dibutuhkan ke folder runs/ strategi untuk meneruskan riset
yang sama di laptop lain.

Buka http://127.0.0.1:8501 dan pilih strategi serta mode **Observe** atau
**Backtest**. Pilih **Batch run** untuk tabel satu batch atau **Semua batch** untuk seluruh histori.
Matikan **Tampilkan tabel histori** untuk fokus ke analisis. Di **Filter histori**, grup **Setup**
mengikuti strategi yang dipilih.
Filter variasi menerima beberapa nilai, dan membiarkan pilihan kosong menampilkan
semua nilai. Direction tetap satu pilihan. Centang kolom atau metrik yang ingin
ditampilkan.
**Metrik dan urutan** menyediakan dua tingkat sortir untuk seluruh hasil yang
cocok. Pilih 50, 100, 250, atau **Semua** di **Baris per halaman**. Sortir dari
header tabel berlaku pada halaman yang sedang terlihat.

Klik baris untuk melihat pengaturan, path folder, bukti yang tersimpan, dan trade
akun tersebut. Nilai historis yang tidak tercatat tampil kosong atau sebagai
**Tidak tercatat** di filter.

Saat satu **Batch run** dipilih, **Kurva seluruh konfigurasi batch** langsung
menampilkan semua hasil lengkap yang memiliki ledger final dan data kurva valid.
Observe memakai akumulasi net R trade ditutup; Backtest memakai return ekuitas
posisi ditutup relatif terhadap modal awal masing-masing akun. Garis mulai nol,
bertangga pada exit UTC dan diteruskan sampai akhir periode; posisi terbuka tidak
direalisasikan. Pilih subset pada **Konfigurasi yang ditampilkan**, atau gunakan
**Pilih semua** / **Kosongkan pilihan**. Legend juga dapat menyembunyikan garis.
Pilihan ini tidak mengikuti pagination/filter tabel dan tidak menggabungkan P&L
antar-konfigurasi. **Semua batch** meminta satu batch khusus untuk chart.
Alasan hasil yang tidak dapat diplot ditampilkan tanpa membuat kurva pengganti.
Detail konfigurasi dan tabel trade tetap tersedia dengan klik baris histori.

Di **Analisis hasil → Sensitivitas**, pilih acuan dalam satu batch, dua sumbu
variasi, dan metrik. Heatmap mencocokkan dataset, periode, biaya, versi model,
dan konfigurasi di luar sumbu. Arahkan pointer ke sel untuk melihat job, jumlah
trade, dan selisih vs acuan. Sel tanpa hasil unik dan metrik valid tetap kosong.
Metrik tail memakai trade dengan hasil net minimal +5R yang tercatat di hasil run.

Tombol **Run** menjalankan runner Observe atau Backtest yang sudah ada. CLI juga
tersedia. Output memakai folder baru di
`model_development/models/<strategy>/runs/<run_id>/`.
GUI membaca metadata `run.json` dan ledger `trades.parquet` dari sana. Klik **Muat
ulang histori** untuk melihat run baru. Variabel model baru yang tercatat dalam
konfigurasi hasil otomatis tersedia sebagai pilihan kolom/sortir/filter. Folder asli
tetap menjadi rujukan untuk analisis lanjutan.

Untuk **Mean Reversion by Volume Profile**, tab **Dataset dan periode**
menyediakan **Katalog bulanan** untuk Observe dan Backtest. Pilih aset yang
sudah terdaftar di dataset_store; label menampilkan cakupan UTC dan bulan terakhir.
Tanggal observasi tetap tanggal sesi New York. Snapshot menyertakan histori
yang dibutuhkan konfigurasi: warm-up profil tiap case, state harian UTC
sebelumnya bila diperlukan, dan histori ATR30 serta kalibrasi delapan bulan bila
boost ATR aktif pada Backtest; print sampai akhir sesi NY berikutnya tetap
disertakan. Awal dataset asli dicatat terpisah untuk aturan kesiapan kalibrasi.
Gap di luar rentang yang dibutuhkan tidak menggagalkan snapshot; gap di dalamnya
tetap ditolak. Snapshot yang sama dapat dipakai ulang. Receipt mencatat partisi,
riwayat yang diminta, dan kontrak native repair bila tersedia.

Untuk **Mean Reversion with Rolling Volume Profile**, pilih **Observe** dan buka
**Konfigurasi Sweep**. Default: 200 bar 1H, 50 bin, VA 70%, buffer stop 0,10%.
Pada **Sumber data**, pilih **Katalog bulanan** lalu aset dan rentang ID yang
tersedia. GUI menampilkan cakupan UTC, mengambil partisi lintas bulan beserta
warm-up terpanjang, dan menyimpan daftar partisi yang dipakai pada receipt.
**Arsip Parquet** tetap tersedia untuk sumber lama. PostgreSQL pilot tidak
dipakai strategi ini.
Setiap field menerima beberapa nilai; pratinjau menampilkan perkalian kombinasi
sebelum Run. Dataset harus mencakup warm-up sebanyak jendela terpanjang yang
dipilih dan seluruh periode UTC (tanggal akhir inklusif di GUI). Observe dan
Backtest memakai kandidat raw-print dari strategi yang sama. ID harus kontinu. Metadata riset
dari katalog strategi, status development, dan venue Binance diisi otomatis.
Profil diperbarui pada interval terpilih. Level target dan stop mengikuti metode
strategi, kemudian tetap setelah entry. Backtest memakai saldo berjalan, risiko
per trade (%) dan batas notional dari leverage maksimum, dengan akun independen
untuk setiap kombinasi. Seluruh kontrol strategi Observe tersedia di Backtest.
Grid Backtest memakai format Phase 2 dengan model_cases, tanggal UTC inklusif
dan execution.risk_fraction. Grid unduhan dan command CLI memakai
kasus serta pengaturan yang sama dengan Run. Progress, histori dan detail membaca
hasil runner; receipt asli tidak ditulis ulang untuk tampilan. Status selesai
memerlukan receipt complete dan ledger final trades.parquet.

**Batas trade harian** menawarkan 1× (default), 2×, 4× atau Unlimited. Jendela
24 jam mulai dari setup valid pertama, dan hanya fill yang memakai kuota.
Pada 4×, dua exit rugi net berturut-turut dalam jendela yang sama menghentikan
entry baru. TP selalu POC beku. Di **Risk management**, **Stop loss** menawarkan
ekstrem profil (tanpa buffer atau 0,1%) dan Berdasarkan Reward:Risk (1:1, 1.5:1,
1:1.5). Rasio ditulis reward:risk; jarak SL = jarak entry ke POC dibagi rasio.
Kedua metode bisa dipilih bersama. Memilih semuanya menghasilkan lima varian stop.
**Maksimum jarak POC ke entry** menawarkan Off (default), Tolak
>3% dan Tolak >5%. Filter memakai jarak dari harga calon fill ke POC beku,
sebelum menentukan stop dari metode terpilih.

Profil pendek 24/48 jam mencatat fraksi volume di luar VA lama, overlap VA, dan
perbedaan POC. Pilih entry sentuhan atau reentry, batas konfirmasi 1/2 jam, dan
horizon diagnosis 24/48 jam. Horizon diagnosis terpisah dari kuota 24 jam dan
tidak memaksa exit. Detail hasil menampilkan diagnosis episode dan statistik
jendela trade. Histori menampilkan konfigurasi sesuai field yang tercatat.

Rolling Observe menyimpan snapshot bulanan terverifikasi di
`tmp/cache/observe/monthly_snapshots` berdasarkan partisi yang dipin dan jendela
UTC termasuk warm-up. Run dengan input yang sama memakai path yang sama untuk
cache candle. Simpan snapshot yang dirujuk receipt ketika memindahkan histori.
Cache persiapan sinyal berada di `tmp/cache/observe/<aset>/prepared`, dengan
identitas sumber, periode, kalkulasi dan pengaturan setup. Variasi filter fee/R,
batas Risk/Reward dan besaran kuota harian dapat memakai persiapan yang sama.
Setiap job tetap menjalankan replay dan menghasilkan receipt sendiri.
`worker.log` mencatat status built/reused untuk snapshot, candle, dan persiapan.
Hasil pengukuran jarak dan kelompok ATR ada di `jobs[].diagnostics.entry_geometry`
pada `run.json`.

Untuk Burst, buka **Konfigurasi Sweep** dan pilih **Candle → 1H** di tab Setup,
pilih variasi, lalu nyalakan **Pratinjau kombinasi**. Flow Off dipilih sebagai kontrol awal dan dapat dilepas. Next Gate
dan Flow interpretation hanya diekspansi pada varian Flow On. Min Path Efficiency
memakai window cadence pada Flow On, dan pilihan terpisah 5/10/12/15/30/60 menit pada Flow
Off. **Window fitur Direct Entry** ada di tab **Order flow** jika Path Efficiency
atau Dynamic sizing aktif pada Flow Off. Keduanya memakai pilihan window yang
sama dalam satu job. Di tab **Setup**, **Batas trade harian** dapat disweep
dengan 1× (kontrol), 2×, 4×, atau Unlimited. Profil 4× menghentikan entry
setelah dua trade berturut-turut ditutup dengan rugi net pada hari UTC yang sama.
Trailing dan
Partial TP mulai dari Off. Pemilihan manual menyilangkan kedua komponen, sedangkan
klik preset menambah atau melepas pasangan yang bersangkutan. Preset yang cocok
tercentang otomatis. Pasangan exit disilangkan dengan Stop Loss dan Max Hold.
Di **Filter entry**, **Slope Filter** menawarkan Off, EMA 200, Weekly Rolling
VWAP, dan Session Rolling VWAP. **Price Position Relative to Indicator**
menawarkan Off serta Rolling VWAP 7 hari atau 24 jam. Keduanya dapat disweep
secara independen, dan dalam satu job kedua filter aktif harus lolos. Dataset
perlu mencakup warm-up VWAP sesuai pilihan.
Stop Loss mendukung POC, Opposite VA, dan Favored VA dari profil setup. Pilih
P85, P90, P95, atau P99 di Filter entry untuk menguji jarak ke stop tersebut pada Flow On atau
Direct Entry. Ambang diuji lagi pada harga calon fill.
Partial TP M menutup 50% pada separuh Max Hold sejak fill. Position sizing
dimulai dari Off. Dynamic sizing, Capital addition, dan Keduanya membuka subopsi
yang relevan. Pada Backtest Flow On, Dynamic sizing dapat dipakai dengan Static
atau Static || Price Persistence. Boost 1,5× memerlukan initiative tanpa
exhaustion pada cadence terpilih saat entry diputuskan. Capital addition di Backtest memasang satu limit di +2R setelah
harga melewati level itu dan menunggu print retracement yang melewati limit.
SL, Max Hold, dan partial diproses sebelum add. Centang Off bersama varian aktif
untuk menyertakan baseline.
Di tab **Dataset dan periode**, pilih aset pada sumber **PostgreSQL (pilot)**
atau pilih satu Parquet aggTrades USDT/USDC dari `storage/` pada sumber
**Arsip Parquet**. Sumber PostgreSQL mengisi venue otomatis. Isi periode,
ID iterasi, biaya, dan risiko sesuai mode. Aplikasi memeriksa cakupan dan
warm-up sebelum **Run** aktif. Grid dapat diunduh untuk CLI.

Hanya satu batch GUI aktif sekaligus. Worker menggunakan environment riset
`.venv` bila tersedia dan terus berjalan saat browser ditutup. Status, grid, dan
log disimpan di `tmp/research_gui/<run_id>/`. Hasil muncul di tabel ruang kerja
setelah batch berakhir. Untuk sumber dengan diskontinuitas ID, opsi **Catat
untuk development** harus dipilih eksplisit. Lihat standar variasi di `models/README.md`.

**Mean Reversion by Volume Profile** menjalankan konfigurasi pada satu dataset
aggTrades per batch. **Lookback profile** menawarkan **Previous Day** (09:30
kemarin–09:30 hari ini) dan **Pre-NY** (01:30–09:30 hari ini), semua dalam waktu
NY. Kedua profil dibangun dari transaksi sebelum 09:30 dengan 50 bin dan value
area 70%. Setiap pilihan menjadi job terpisah. Kualitas data diperiksa pada
jendela masing-masing. **NY Open location** menyediakan **Di dalam VA**
(VAL < open < VAH), **Di luar VA** (open ≤ VAL atau open ≥ VAH), dan **Di
dalam OR di luar VA**. Pemilihan lokasi terpisah dari rute saat open di luar
VA dan pemilihan batas **Batas pertama**, **Favored** (sisi open terhadap POC),
atau **Adverse** (sisi seberang). Rute langsung membentuk kandidat pada print
NY open. Favored dan Adverse memerlukan open pada salah satu sisi POC.

**AggTrades** memakai sentuhan transaksi. **30m / 1H / 2H / 4H** mengikuti
grid UTC dan membuka aturan posisi open/close candle. First push menunggu
body final. Second push menunggu pullback terpisah dan retest batas yang
sama. Retest bisa memakai body final atau intrabar. Second touch memakai
dua kontak dan syarat pullback yang dipilih.

**Entry execution** memilih print saat setup siap, next print, atau next
candle. Untuk setup yang siap pada candle close, eksekusi langsung, next
print, dan next candle memakai print pertama setelah konfirmasi close.
Order flow menunggu konfirmasi CVD atau tiga interval delta 15m yang lengkap
setelah kesiapan setup dan memerlukan kolom is_buyer_maker. Sinyalnya memakai
definisi arah dari v23 dengan timing eksekusi lanjutan. **POC sebelum entry**
dapat membatalkan kandidat jika POC sudah tercapai setelah kontak terakhir
hingga calon fill. Pilihan **Lanjut** mempertahankan perilaku v31.

Di **Filter entry**, pilih **Jarak minimum entry ke POC** (Off atau ambang)
dan **Syarat lokasi open** (Off atau Open di luar VA). **Gabungkan syarat**
muncul jika keduanya aktif. AND mewajibkan keduanya, OR cukup salah satu.
Memilih AND dan OR menghasilkan job terpisah. Jika hanya satu syarat aktif,
operator tidak menambah kombinasi. Jika keduanya Off, setiap kandidat yang
lolos Setup diterima. Setup tetap disaring lebih dulu. Gunakan **Di dalam OR
di luar VA** di Setup saat membandingkan pengaruh kedua operator.
Definisi kontrol tercatat di docs/catalogue/mean_reversion_by_volume_profile.json.
Setiap job punya satu threshold jarak dan satu reward:risk. TP tetap di POC.
Observe memakai jumlah quote tetap. Backtest dapat menyilangkan kondisi boost
dan pengali, serta memakai compounding dan batas notional.

Default GUI mengikuti struktur irisan baseline v31. Pilih **Previous Day**,
**AggTrades**, **Di luar VA**, **Tunggu sentuhan batas**, **Favored**,
**First touch**, dan **Print saat setup siap**. Pakai **POC sebelum entry →
Lanjut**, **Jarak minimum 1%**, **Syarat lokasi open Off**, **reward:risk
1:1**, dan **boost Off**.

Filter tambahan tersedia di Observe dan Backtest, seluruhnya default Off dan
digabung AND setelah ekspresi jarak/lokasi. Maksimum fee/R menawarkan 0,10R,
0,20R, 0,50R. Maksimum fee/TP menawarkan 10%, 20%, 50%. TP/ATR memakai Wilder
ATR(14) candle 1H selesai dengan pilihan 0,5–<1, 0,5–<2, 1–<2, ≥0,5 dan ≥1.
EMA200 1H endpoint slope memakai 200 titik EMA terakhir (lag199 jam), dengan
minimal399 candle harga untuk seed. Long menerima slope≥0, short≤0, datar
menerima keduanya. Evaluasi memakai jam selesai terakhir pada calon entry.
Setup baru memasukkan open tepat di VAL atau VAH. v31 historis menerapkan
batas eksklusif. Gunakan risiko dasar 0,5%,
fee 4 bps per sisi dan batas notional 5×. **Seluruh dataset** memasukkan seluruh
tanggal sesi dari file yang dipilih. Sesi tanpa data lengkap dikecualikan.
ATR tinggi memakai ATR% SMA 30 hari dengan ambang P66⅔ dari 8 bulan sebelumnya,
diperbarui tiap 2 bulan. Catatan studi lama tersedia di **Variasi historis**.
Artefak v31 asli dapat dipilih dari histori Backtest.

**Mean Reversion by VWAP** menyediakan sweep candle, anchor, band σ, dan filter
order flow atau ER harian yang didukung model. Retest, micro breakout, dan Burst
flow memakai setup 8H. Micro breakout dan Burst flow tersedia di Observe.
Runner memakai minggu UTC lengkap untuk anchor mingguan serta bulan UTC lengkap
untuk anchor bulanan atau harian. Waktu efektif tercatat di detail hasil.

## Current operational copies — 2026-11-03

Research models remain here permanently. Operational copies are exclusively live
(ETH and the dual BTC notifier) or paper (Binance HYPE/BNB and existing LTC v33).
See live_trading/README.md and paper_trading/models/README.md for exact readiness.
The original six offline candidates moved to models/legacy_frozen_candidates;
older candidate-location descriptions below are historical.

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

# Model development — current migration map

Current status verified from local source on 2026-11-01. The active task is
MIGRATION ONLY: paths, imports, compatibility and documentation. Missing capabilities
are not migration work and do not authorize rule changes or backtest execution.

| Phase | Public entrypoint | Existing implementation/delegation |
|---|---|---|
| 1 | [observe.py](phase_1/observe.py) | Owns observer and batch implementation in phase_1/; current interfaces only. |
| 2 | [backtest.py](phase_2/backtest.py) | Dynamic model loading and batch/grid via phase_2 helpers; old prepared-signal CLI remains compatible. |
| 3 | [evaluate.py](phase_3/evaluate.py) | Reuses existing calculators; explicit selected-run input for Kelly/MC/jump, native inputs for other tasks. |

The user invokes each phase independently. No automatic transition or policy
application. These statuses describe existing code; no new capability is added.

| Maintained component | Current home | Preserved legacy location |
|---|---|---|
| VWAP research model | models/mean_reversion_by_vwap/monthly_sd_reversion.py | Root models/mean_reversion_by_vwap script/grid/tests: frozen for exact-hash resumes. |
| Pre-NY research family | models/trend_following_preny_profile_15m/strategy.py | Root Pre-NY model/runtime/helpers/tests: frozen for historical callers. |
| Standard research indicators | Main-project indicator/research/; separate MA, ATR, ADX, VWAP, CVD, order_flow modules | Executor copies and main legacy short-name indicator APIs remain intact. |
| Research candle clock | Main-project trading_core/candles.py | Explicit historical executor clock remains available. |
| Historical six offline candidates | model_development/models/legacy_frozen_candidates/ | Exact original sources/release; not operational stage packages. |

Each maintained research model has one full-history strategy MD. Old strategy
MD locations redirect to those documents; historical code/artifacts are not deleted.
Pre-NY still uses its declared legacy ATR formula; relocating standard indicators
does not change that decision. Existing support remains VWAP and HYPE C1 for the
respective documented interfaces; no new Pre-NY Phase 1 or ETH/BNB backtest adapter.

The single canonical protocol stays in the documentation workspace at
C:/Users/adjop/OneDrive/Documents/ChatGPT/GOLDEN GOOSE PROJECT/research_designs/research_protocol/.
[protocol/README.md](protocol/README.md) is a pointer, not a second protocol.

research/, backtest_engine/, risk_research/, post_modelling_evaluation/ and declared
trading_core helpers still supply compatibility/shared implementations. Their
continued presence is intentional, not evidence that another engine is needed.
Root storage/ and utils/ remain outside model_development and live_trading.

Deferred migration/cleanup includes other legacy research model families, actual
operational collector/service/state wiring, and artifact retirement. Those require
their own dependency/path audit. No service switch, deployment or cleanup occurs
in this documentation pass. Existing unsupported features remain unsupported.

## Historical migration records — retain as history

The following text records earlier implementation stages. Statements such as
"not implemented" or "next" apply to those stages, not the current map above.

# Model development — additive migration foundation, 2026-11-01

Phase 1: python model_development/phase_1/observe.py <existing observe flags>
Phase 2: python model_development/phase_2/backtest.py <existing signal-replay flags>
Phase 3: python model_development/phase_3/evaluate.py --task <task> -- <task flags>

The first two launch the unchanged legacy implementations in a separate process,
preserving caller-relative input/output paths and exit status. Phase 3 routes to
existing calculators. No numerical engine, trading rule or raw dataset is copied.
Run with the project's existing Python environment; no packages are installed.

This stage does NOT implement Phase 2 --model, general model/execution/capital
grids, the Phase 3 --run/Parquet adapter, or new artifact schemas. The backtest
wrapper retains legacy multi-artifact signal replay. Tasks retain their native
contracts: Kelly/stress expect compatible JSONL/config; jump accepts its existing
market/trade inputs. Unsupported flags fail through the existing parsers.

Existing commands, models, artifacts, cache identities and code hashes remain
unchanged. Helpers currently stay in research/, backtest_engine/, risk_research/
and post_modelling_evaluation/. These are compatibility implementation locations,
not new canonical public entrypoints. Do not delete them while wrappers use them.

Next: establish common model capability/callback contracts for Pre-NY and VWAP;
extend this Phase 2 front door using existing replay/accounting, test parity,
then migrate ownership and adapters. No live services are switched here.


## Phase 2 dynamic adapter — 2026-11-01

The initial --model limitation above is superseded for the explicit single-source
prepared-intention adapter. model_development/phase_2/backtest.py now dynamically
loads a script exposing prepare_backtest(request). HYPE C1 is migrated; its old
strategy.py --backtest command delegates to this global adapter. Candidate rules,
features/calibration and stop/exit remain in the model. Execution/fees/compounding
still use backtest_engine.replay_aggtrades.run_phase2 and existing paper_execution.

This is NOT universal model support: VWAP's stateful observer/absolute target and
uncapped holding horizon need their own shared adapter. General grids, multiple
raw files/assets and the full global multi-job contract remain pending. Unknown
flags and observer-only models fail explicitly. Phase 3 Parquet adaptation and
six-script live consolidation are still pending. Live/server paths stay intact.

Eight foundation/dynamic-adapter tests and six HYPE Phase 2 tests passed, including
the 205-day synthetic CLI. Native-engine parity covers fill/fees/quantity/equity;
no full-market replay or new performance evidence. Canonical details remain in
the single PROTOCOL.md implementation record; no protocol copy is created here.


## Shared research lifecycle — 2026-11-01

Supersedes the earlier requirement for a separate VWAP adapter: one Session in
model_development/lifecycle.py now drives both prepared intentions (HYPE C1) and
prepared-candle models (VWAP). The same global Phase 2 --model front door loads
the supported interface. Strategies/calibration stay in their existing script;
all sizing/fill/partial/fee/exit mechanics still use existing paper_execution.

Model owns pending/accepted setup state; Portfolio owns executed positions and
equity. State identities are checked. Existing accept_fill and record_exit plus
optional on_execution receive actual entry/partial/exit and rejected/cancelled
events. No same-print entry/exit or backdated delayed decision. Absolute model
targets and uncapped holding are preserved. Submodel equity stays independent.
New output retains three files with per-account identities/metrics and labelled
equity curves. Failed chart/master generation cannot become a complete run.

The raw data remain strictly validated and chronological. No live/paper service,
model formula, cache builder, historical result or artifact is changed. Phase 1
still uses its existing implementation until explicit migration/parity. General
grids/assets/multi-file, dynamic trailing/limit protocols, persistent state and
Phase 3 Parquet adapters remain unsupported. This is research infrastructure,
not proof of market edge, exchange fills or deployment readiness.


## Phase 2 batch/grid — 2026-11-01

backtest.py is the main orchestrator: --batch --model <script> --input <assets...>
--grid-file <json>. Internal batch.py reuses the same model loader, lifecycle,
execution engine and metrics, with independent equity per asset/config/submodel.
No model-specific backtest runner or global HYPE/VWAP rule is added.

One new run folder still contains only trades.parquet, run.json, equity_curve.png.
Per-account IDs/metrics and model/execution grid configs are recorded; the image
separates P&L currency units and preserves each account's coverage. No pooling,
automatic selection, extra job folders or artifact cleanup. Failed jobs/charts/
source checks leave the parent failed; prior completed rows remain explicit.

Current limits: one selected model and one strict raw file per instrument. Multiple
assets/configurations are supported; same-asset split files, resume/record-gap,
general execution costs, trailing/limit protocols and unadapted legacy models are
still unsupported. Phase 1/live and Phase 3 migration status otherwise unchanged.
Canonical methodology is still the single protocol folder referenced above.


### Batch grid usage (synthetic names, replace with declared sources)

This is the versioned Phase 2 format, not the older Phase 1 flat grid:

```json
{
  "schema_version": 1,
  "model": {"timeframe": ["1h", "4h"], "sd_levels": [[1, 2, 3]]},
  "execution": {"risk_fraction": [0.005, 0.01]},
  "assets": {
    "AAAUSDT": {"venue": "unverified", "product": "linear_quote_margined", "quantity_unit": "AAA", "pnl_unit": "USDT"},
    "BBBUSDC": {"venue": "unverified", "product": "linear_quote_margined", "quantity_unit": "BBB", "pnl_unit": "USDC"}
  }
}
```

The model namespace above illustrates knobs declared by the VWAP research model;
other models expose their own parameters and must reject unsupported ones. It is
not a global instruction to use those timeframes, SDs, assets or risk sizes.
No source venue is certified by a filename. Declare provenance accurately.

```powershell
python model_development/phase_2/backtest.py `
  --batch --model <strategy.py> `
  --input <AAAUSDT-aggTrades-source.parquet> <BBBUSDC-aggTrades-source.parquet> `
  --grid-file <grid.json> --shared-core <executor-checkout> `
  --cache-dir <shared-cache-folder> `
  --iteration <existing-iteration-id> --inspection-status development `
  --output <new-run-folder>
```

Replace angle-bracket placeholders; this is not an executable full-market run.
Declare the grid before inspecting outcomes. All combinations are retained;
changing or selecting from outcomes remains selection under canonical PROTOCOL.
Batch jobs are sequential and cache-backed, not a guarantee of large-data speed.


## Independent phases and explicit Phase 3 --run — 2026-11-01

Each phase has its own user-invoked orchestrator: Phase 1 observe.py, Phase 2
backtest.py, Phase 3 evaluate.py. There is no automatic transition between them.
The user decides whether/when to run any phase or apply a sizing estimate.

evaluate.py now accepts an explicitly selected completed run.json/trades.parquet
through --run for kelly/monte-carlo. Account/configuration/submodel selection must
be unambiguous, including batch accounts. Source outcomes and their gross/net/
fees remain intact and hash-checked. Computation never starts observation,
backtest or trading. Other task --run adapters remain unsupported; legacy flags
after -- (including jump render --run) still work.

Kelly and MC reuse factored helpers in the existing risk_research calculators;
their numerical kernels and legacy CLIs remain compatible. New exit-UTC calendar
bins retain multiple trades/day; this is not parity with old NY-entry-session
studies. Phase 2 MC defaults to observed net account-return pairs. Phase 1 MC
requires explicit capital/risk/leverage for a labelled conditional ledger study,
not a backtest. No automatic policy export/application or model promotion.

This new output is one NEW folder with run.json only: results/parameters/seed,
source/code identities, account, gross/net/fee totals, censoring, scope and status.
No raw dataset, source copy, paths, CSV or extra reports are generated. Live
sources/services and original runs are untouched. Canonical details remain in
the single maintained PROTOCOL.md/OUTPUT_CONTRACT.md, not a copied protocol here.


### Explicit Phase 3 usage

Run ONLY when you choose to evaluate a completed source. Replace placeholders;
choose --portfolio/--configuration/--submodel/--instrument if scope is ambiguous:

```powershell
python model_development/phase_3/evaluate.py `
  --task kelly monte-carlo --run <completed-run-folder> `
  --portfolio <source-portfolio-id> --output <new-evaluation-folder>
```

For fixed-risk Phase 1, Kelly needs no invented capital. Monte Carlo additionally
requires explicit --risk-fraction <f> --initial-equity <capital> --max-leverage <cap>
to declare a conditional ledger-sizing study. It does not execute the strategy.
Defaults are 2000 Kelly draws, 5000 MC draws, 7-day blocks, seed 20260927; override
with --resamples/--simulations/--block-days/--seed. They are legacy reference
settings, not calibrated per-model choices. Zero samples/no observed loss retain
explicit unavailable-estimate statuses. Inspection/selection rules still apply.


Local live consolidation now has six isolated candidate scripts; see the separate
live_trading/README.md and release.json. This changes no research runner or phase
transition and does not activate/migrate operational services or state.


## VWAP research migration precedence — 2026-11-01

Maintained VWAP home: model_development/models/mean_reversion_by_vwap/ (one script,
one full-history strategy MD). Main-project shared research APIs are
indicator.research.vwap, indicator.research.cvd and trading_core.candles. Global
Phase 1/2 default shared-core to the main project; explicit old cores still work.
Legacy indicator.vwap is unchanged. Old VWAP model/grid/tests and executor sources
stay frozen for exact-hash historical resume, not active parallel maintenance.
Do not replace them with a shim or silently permit cross-path/source resume.
See canonical PROTOCOL.md's newest migration record. Other indicators/models are
not automatically relocated. No deployment, artifact deletion or new checkpoint.


## Pre-NY/indicator migration precedence — 2026-11-01

Maintained Pre-NY research family: model_development/models/
trend_following_preny_profile_15m/strategy.py, one decision/calibration script and
one full-history RULES.md. The global Phase 2 runner calls prepare_backtest; HYPE
C1 remains the supported frozen configuration. No new Phase 1 or ETH/BNB adapter.
Shared standard APIs now use indicator.research.moving_average / atr / adx /
order_flow; trend is optional composition. Keep Pre-NY's legacy ATR unchanged.
Old models/runtime/indicators/tests remain frozen compatibility evidence; all live
sources and artifacts stay intact. See newest canonical PROTOCOL.md record.


### Research checkpoint storage and recovery — 2026-12-04

The maintained Observe/Backtest runners and Volume Profile sweep share
`research_storage.py`; this is storage support, not another strategy or runner.
`plan.json` owns the immutable requested grid/input identity. `checkpoints/`
contains closed Parquet payloads and their JSON commit records, at most 32 jobs
per chunk, flushed at a job boundary after two seconds or on orderly failure.
Only a JSON-committed payload with a matching hash counts as completed.
After receipt verification, BatchStore removes that chunk from its buffer and
advances its committed count/sequence before staging cleanup or progress writes.
If publication loses its acknowledgement, the same sequence is accepted only
after matching jobs, metadata, ledger name, rows and checksum; conflicting
evidence stops the batch. Final completion also compares master content with
verified checkpoint rows and requires exactly the planned unique jobs.
Locked committed `.pending-*` files are logged with their paths and retried
under the owning writer lock; cleanup failure never republishes a job. Only
staging paths tracked from acknowledged commits are eligible for cleanup.
Buffered jobs are not committed progress. Failure-status publication is best
effort and logs secondary errors while preserving the original traceback.
The GUI request `tmp/research_gui/<run_id>/job.json` owns process state
(queued/running/failed); it is not evidence that a ledger is complete.
`progress.json` is a small atomic display snapshot; the GUI polls it instead of
loading the full plan. Observe publishes candle-cache, setup-cache, replay and
finalization stages before the first completed configuration; monthly snapshot
preparation uses the existing worker status. Preparation elapsed time is shown,
not a percentage or committed result. Old progress without stages remains readable.
Typed readers validate source IDs in arrays, preserving exact nullable integers,
proof-bound native skips and batch/group seams. Within an open immutable reader,
LRU eviction does not discard successful validation; disk reload checks source
identity. Source/cache hashes remain strict, so the first run after a reader
change may rebuild candle/setup caches. Existing active workers are not restarted.
A process kill can require recomputing at most the last
uncommitted chunk. Orphan payloads and temporary job ledgers never count twice.

`run.json` stays small while running. On success/failure it is published once
as a full terminal receipt; a successful receipt requires a reconciled master
`trades.parquet`. Final schemas remain compatible with history and Phase 3.
Ledger chunks remain durable evidence; the master is their derived consolidated
view. A receipt with no final complete state must not be used as a completed run.
Writes use unique same-directory temporary files, closed handles and bounded
Windows 5/32/33 retries; readers also retry CRT EACCES on Windows. Permanent
errors propagate to the job/log. No security policy or ACL change is required.
The owning runner holds one writer lock; readers do not acquire it.

Recovery is explicit; do not rerun a possibly active worker:

- Phase 2 compact batches: repeat the original `backtest.py --batch` arguments
  with `--resume` and the same output. It checks the immutable plan, model/code,
  data identity and checkpoint hashes, then skips durable jobs. Folder-layout
  attempts require a new output; old child receipts are retained.
- Raw Observe: use the existing `observe.py --batch --resume-from <parent>`
  into a **new** output. It carries only verified completed jobs, preserves the
  parent and rejects a live writer. Prepared Observe currently requires a new
  run; no implicit phase transition or resume conversion is introduced.
- New GUI Volume Profile sweeps: from this checkout use
  `.\.venv\Scripts\python.exe -B -m model_development.research_run <run_id> --resume`.
  Model/grid/data and dependency identities must still match. The global GUI
  worker lock prevents a second writer. A raw session rescan may be required;
  it uses a separate attempt file and never overwrites the original scan.

Legacy `run.json` and v31 `audit.json` remain readable. The failed batch
`gui_20261203_153506_519818_42347ffd` retains its request, log, large receipt,
leftover temporary receipt and raw sessions. No final `trades.parquet` exists,
so its one/two reported job completions are not certified recoverable ledgers.
Do not auto-upgrade it to checkpoint storage or restart its 499,968 combinations.
A separately requested rerun must use a new run ID; no market rerun was done here.

For another laptop: clone main, create the local venv using the setup above,
copy selected market archives and run directories physically, verify the copy,
then launch the existing GUI/CLI. Old absolute source paths remain historical
provenance; exact-path resume must fail rather than silently substitute inputs.


Audit limit: after removing old-checkout paths from four Volume Profile test
fixtures, two legacy Second Push tests remain blocked in this clone. Its full
CLI needs the absent `SECOND_PUSH_DESIGN.md`; the saved real-v14 cache rejects
the current source hash. Those legacy files are not called by the maintained
GUI sweep. Their guards were not bypassed, their receipts were not rewritten,
and no missing strategy/design was recreated in this filesystem task.

## Katalog bulanan untuk Burst Breakout 1H

Pilih Katalog bulanan, lalu BTCUSDC di tab Dataset dan periode. Label Data
tersedia berasal dari partisi katalog. Isi periode, konfigurasi dan risiko,
lalu Run. GUI memakai reader/runner Observe dan Backtest existing.
BTCUSDC tampil satu kali pada pilihan aset. Karena ID aggTrade reset pada
1 Juli 2025 UTC, setelah memilih BTCUSDC pilih rentang data sebelum atau
sesudah reset. Satu run memakai satu rentang; periode yang melintasi reset
tidak digabung diam-diam.

Impor lokal dari CSV bulanan, jalankan dari root checkout.

~~~powershell
.\.venv\Scripts\python.exe -B -m utils.dataset_store local-import --venue binance --product usd-m --symbol BTCUSDC --segment oct-nov-2026-sequence --unit ms --input "storage/BTCUSDC/BTCUSDC-aggTrades-2026-11.csv"
.\.venv\Scripts\python.exe -B -m utils.dataset_store local-list
~~~

Perintah tersebut mengimpor seluruh CSV yang dipilih. November 2026 kini
terimpor penuh: 16.521.104 baris, termasuk 100 ribu overlap identik dari pilot.
Oktober 2026 pada segmen pilot masih parsial. Katalog memeriksa overlap dan
memperbarui hanya bulan yang terdampak.
COPPERUSDT sudah terimpor utuh dari Parquet yang tersedia (Maret–Agustus 2026),
dan BTCDOMUSDT September 2023 dari satu CSV. Aset lain belum otomatis masuk.

Untuk koreksi gunakan --replace --from 2026-11-12T00:00:00Z --to
2026-11-13T00:00:00Z bersama file pengganti yang telah diperiksa. Isi sumber dalam
rentang tersebut menggantikan data lama pada partisi aktif. Konflik tanpa flag
replacement ditolak. local-remove memakai --venue/--product/--symbol/--segment
dan --month YYYY-MM untuk melepas bulan dari katalog. Versi berkas lama tetap
tersedia bagi run yang sudah terikat padanya. Root dapat dikonfigurasi melalui
GG_DATASET_ROOT. Lihat desain section 14 untuk batas dan pemulihan.


## Ringkasan dan analisis parameter otomatis

Runner Observe dan Backtest yang menerbitkan run.json complete kini membuat
analysis.json sebagai pointer ke satu generasi hasil di analysis/<identity>/.
Folder itu berisi summary.parquet, parameter_effects.parquet dan receipt.json.
Satu baris summary mewakili satu akun/submodel/konfigurasi. Ledger, checkpoint
dan receipt simulasi asli tetap menjadi sumber. Analisis turunan dapat dibangun
setelah run lama selesai tanpa snapshot baru atau replay pasar.

    .\.venv\Scripts\python.exe -B -m model_development.research_results --analyze-run "PATH_KE_FOLDER_RUN"
    .\.venv\Scripts\python.exe -B -m model_development.research_results --read-analysis "PATH_KE_FOLDER_RUN" --parameter max_fee_r --metric total_r --limit 20

AI memulai dari summary dan parameter effects yang valid. Gunakan ledger hanya
untuk pertanyaan yang belum dijawab oleh hasil tersimpan. Pembacaan UI inventory
memakai compact summary yang valid. Fallback receipt lama tetap tersedia.

Analisis mendeteksi parameter model dan execution yang benar-benar divariasikan.
Konfigurasi dipasangkan dengan seluruh parameter lain tetap sama, dalam aset,
periode, phase, unit dan submodel yang sama. Off berasal dari alternatif Off pada
katalog existing; boolean false/true juga dikenali. Parameter kategorikal tanpa
Off mendapat perbandingan nilai dan importance. Angka nol tidak otomatis berarti
Off. Parameter konstan tidak memiliki kontras estimable.

Activation adalah mean(On values) minus Off, dengan bobot sama per nilai aktif
dan konteks yang mempunyai semua nilai pembanding. Value contrast memakai selisih
level minus reference. Coverage dan jumlah pasangan dilaporkan; kasus hilang,
gagal atau pasangan tidak lengkap tidak diimputasi. Importance adalah mean rentang
hasil antarlevel pada konteks lengkap, diranking per metrik dan stratum. Ranking
bergantung pada level/rentang yang diuji. Interaksi dua parameter memakai
difference-in-differences pada sel 2x2 yang lengkap. Positive_fraction adalah
fraksi efek positif, sedangkan improved_fraction mengikuti preferred_direction.

Bootstrap inferensial saat ini berlaku untuk total Net R dan total Net P&L
tertutup. Kalender harian berisi nol pada hari tanpa exit; seluruh pasangan
menggunakan urutan circular moving blocks yang sama. Default 1000 resamples,
blok 7 hari (otomatis diperpanjang minimal sepanjang durasi posisi terpanjang),
seed 1729, CI percentile 95%. P-value memakai null-centered bootstrap dan koreksi
Holm atas seluruh kontras yang diuji dalam satu artifact. Setidaknya 20 blok
waktu diperlukan. Blok dapat diatur dengan --block-days; validitas inferensi
bergantung pada asumsi dependensi/stasioneritas seri. Hasil bersifat conditional
pada grid dan outcome historis tersimpan, belum mengoreksi seluruh proses
pemilihan strategi atau membuktikan performa OOS.

Expectancy, PF, drawdown, loss streak dan metrik lain memiliki matched descriptive
effects; CI/p-value kosong dan inference_status eksplisit. Max drawdown Observe
ditambahkan sebagai max_drawdown_r dari cumulative closed Net R dengan peak awal
nol. Max drawdown Backtest original tetap mengikuti account equity. PF tanpa
loss tetap null; sampel nol/tidak cukup tidak diberi signifikansi palsu.

Analisis memproyeksikan kolom ledger sekali, membaca job receipt besar secara
streaming dan membuang laporan periode verbose. Cache memakai identitas file
(size/mtime), source calculator dan katalog, serta setting bootstrap. Output
memiliki checksum, generasi immutable, writer lock terpisah dan pointer atomik.
Jika publication terputus, command yang sama dapat melanjutkan tanpa replay.
Jika analisis gagal, status simulasi complete tetap valid dan analysis.json
menandai kegagalan turunan yang bisa dicoba ulang. Run yang sudah berjalan
menggunakan proses/source yang sudah dimuatnya.


### Kestabilan antarperiode

Generasi analisis v2 menambahkan period_metrics.parquet. Setiap akun memiliki
outcome bulanan UTC berdasarkan waktu exit dan rolling window lengkap yang
mengikuti train_months/train_step_months receipt (fallback 8 bulan/step2).
Definisi ini dicatat terpisah dari observation_periods lama yang menggunakan
entry-window dan purging. Bulan parsial ditandai dan dikeluarkan dari ringkasan
kestabilan; bulan tanpa trade dicatat. Coverage mengikuti batas run tersimpan;
jika tidak tersedia, hanya observed_trade_envelope yang diakui.

Summary menyimpan jumlah bulan lengkap/aktif/tanpa trade, fraksi bulan aktif
yang positif, median/deviasi standar dan bulan terburuk Net R, konsentrasi
kontribusi positif di bulan terbaik/tiga bulan terbaik, serta fraksi positif dan
hasil terburuk rolling window. Untuk setiap activation/value contrast, efek
parameter juga dibandingkan pada bulan lengkap yang sama dengan pasangan
konfigurasi yang sama: matched_complete_months, positive_month_effect_fraction,
worst_month_effect dan best_month_effect. Interaksi dan kestabilan tetap
deskriptif; rolling windows saling overlap dan tidak menambah jumlah observasi
independen untuk signifikansi. Belum ada skor gabungan atau threshold kelulusan
yang diterapkan otomatis.

Versi lama dapat dibuatkan generasi v2 dari receipt/ledger melalui command
--analyze-run yang sama, tanpa replay pasar. Generasi sebelumnya tetap tersedia.


### Kontrol GUI lintas strategi

Ketiga halaman utama mengikuti kontrak judul, lokasi dan urutan pada
docs/sessions/ui.md. Risiko quote tetap pada Observe serta ekuitas awal,
persentase risiko dan leverage pada Backtest ada di Position sizing, sebelum
varian sizing. Dataset dan periode memuat data, tanggal, fee dan kontinuitas.
Judul batas durasi posisi adalah Max Holding Period. Caption tanggal
menjelaskan UTC atau sesi New York termasuk DST. Semua pengembangan kontrol
bersama berikutnya memakai renderer dan title map existing.
