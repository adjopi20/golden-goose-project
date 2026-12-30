# Model Development

Mulai pekerjaan AI dari [AGENTS](../AGENTS.md). Gunakan tiga entrypoint existing:
phase_1/observe.py, phase_2/backtest.py, phase_3/evaluate.py. Setiap fase dipilih
pengguna secara terpisah. Model berada di models/<model>; BRIEF menunjuk aturan.
Kontrak/metode ada di [protokol](../docs/research_protocol/README.md).
Riwayat restrukturisasi ada di [arsip](../docs/archive/context-2026-12-20/model_development/README.md).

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
`model_development/models/<strategy>/runs/<run_id>/`. Semua file kerja,
snapshot dan cache berada di bawah `runs/` strategi yang sama.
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
`runs/cache/monthly_snapshots` milik model berdasarkan partisi yang dipin dan jendela
UTC termasuk warm-up. Run dengan input yang sama memakai path yang sama untuk
cache candle. Simpan snapshot yang dirujuk receipt ketika memindahkan histori.
Cache persiapan sinyal berada di `runs/cache/<aset>/prepared`, dengan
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
secara independen, dan dalam satu job kedua filter aktif harus lolos. Burst memakai
riwayat sebelum tanggal mulai yang tersedia; bila warm-up VWAP belum cukup,
kombinasi menunggu hingga indikator siap tanpa memblokir seluruh run.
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
ID iterasi, biaya, dan risiko sesuai mode. Tanggal harus berada pada hari yang
tercakup dataset. Untuk Burst, kekurangan warm-up menjadi informasi, bukan
pemblokir **Run**. Snapshot memuat riwayat yang tersedia sebelum periode; jika
kurang, tiap kombinasi menunggu profil dan indikatornya siap. Candle awal yang
hanya tercakup sebagian tidak dihitung sebagai candle lengkap. Periode laporan
tetap sesuai pilihan, replay dibatasi transaksi sumber, dan kombinasi tanpa
kandidat tetap selesai tanpa trade. Metadata job mencatat kebutuhan dan kekurangan
riwayat serta waktu kandidat entry pertama. Grid dapat diunduh untuk CLI.

Hanya satu batch GUI aktif sekaligus. Worker menggunakan environment riset
`.venv` bila tersedia dan terus berjalan saat browser ditutup. Status, grid, dan
log disimpan di `runs/.jobs/<run_id>/` milik model. Hasil muncul di tabel ruang kerja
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
The GUI request `runs/.jobs/<run_id>/job.json` under the selected model owns process state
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
