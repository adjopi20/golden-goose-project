# Golden Goose Project

Mulai dari [HANDOFF.md](HANDOFF.md) untuk konteks, status terbaru, dan kontrak sesi. Aturan proyek ada di [AGENTS.md](AGENTS.md).


## Export dataset aggTrades

Gunakan satu exporter `utils/export_dataset.py` dari checkout ini:

```powershell
.\.venv\Scripts\python.exe -B utils/export_dataset.py --input oktober.csv november.csv --output gabungan.parquet
```

Pilih file eksplisit untuk **satu simbol dan produk pasar**. CSV Binance dengan
atau tanpa header (7/8 kolom), serta Parquet, diproses sesuai urutan argumen dan
urutan baris; tidak ada pencarian folder, ekspansi bulan, sorting atau pengisian
gap. Kolom output: agg_trade_id, price, qty, first_trade_id, last_trade_id,
timestamp (epoch milidetik UTC), is_buyer_maker. Semua tujuh kolom wajib tersedia
dan dapat dikonversi. Kualitas/kelayakan input riset tetap diperiksa Observe dan
Backtest; gap ID tidak menghentikan ekspor.

Dedup default membuang hanya salinan dengan ketujuh nilai identik, lintas file
maupun batch, dan mempertahankan kemunculan pertama. Harga/kuantitas dibandingkan
sebagai angka desimal sumber sebelum konversi float64; timestamp dibandingkan
pada waktu presisi penuh (ns), sebelum konversi ms. Representasi unit yang
menyatakan waktu sama tetap setara. Jika konversi membuat dua nilai sumber yang
berbeda terlihat sama, kedua baris tetap disimpan. ID sama dengan isi berbeda
dipertahankan dan jumlah **ID konflik unik** dilaporkan.

Satu jalur streaming memakai batch 50.000 baris dan indeks dedup SQLite sementara
(stdlib, tanpa dependency/service/database permanen). Indeks berada di disk agar
RAM tidak tumbuh mengikuti seluruh arsip; ruang disk sementara tumbuh dengan
jumlah trade unik. Output ditulis sementara di folder tujuan, ditutup, lalu
schema/jumlah baris diverifikasi sebelum atomic replace. Kegagalan baca/konversi,
penulisan atau publikasi mempertahankan tujuan sebelumnya. Tujuan yang sama
atau hard-link ke input ditolak. Ringkasan JSON memuat file/jumlah baris input,
salinan identik yang dibuang, ID konflik, dan baris output.

Tujuh kolom aggTrades tidak menyatakan identitas pasar: pengguna bertanggung
jawab memilih file dari simbol/produk yang sama; exporter tidak menebaknya.
CLI lama beserta opsi folder/rentang/part/subset-dedup telah dihentikan. Perintah
historis dalam receipt tetap merupakan provenance, bukan alias runtime.
Exporter laporan Excel `utils/export.py` dihapus setelah audit menemukan nol
pemanggil aktif; exporter event-study `utils/export_result.py` tetap terpisah.

Audit INJUSDT yang diberikan: salinan identik CSV bulanan September 2022 dan gap pada Parquet
lokal Oktober 2026 adalah dua temuan berbeda. Dedup identik tidak menciptakan
gap pada kasus yang diaudit; tahap awal hilangnya data Oktober belum diketahui.
Perubahan exporter ini tidak membangun ulang atau menyatakan arsip pasar pulih.

## Data riset bulanan

Jalankan dari root checkout. `local-import` menerima Parquet panjang maupun CSV
bulanan. Parquet panjang diproses per bulan melalui metadata row-group; progres
yang sudah terbit dapat dilanjutkan dengan menjalankan perintah yang sama.
Semua arsip `storage/` saat ini dinyatakan pemilik sebagai Binance USD-M Futures.

```powershell
.\.venv\Scripts\python.exe -B -m utils.dataset_store local-import --venue binance --product usd-m --symbol COPPERUSDT --segment main --unit ms --input "storage/COPPERUSDT/COPPERUSDT-aggTrades-2026-03-07_to_2026-08-31.parquet"
.\.venv\Scripts\python.exe -B -m utils.dataset_store local-import --venue binance --product usd-m --symbol BTCDOMUSDT --segment main --unit ms --input "storage/BTCDOMUSDT/BTCDOMUSDT-aggTrades-2023-09.csv"
.\.venv\Scripts\python.exe -B -m utils.dataset_store local-list
.\.venv\Scripts\python.exe -B -m utils.dataset_store local-list --symbol COPPERUSDT
.\.venv\Scripts\python.exe -B -m utils.dataset_store local-list | ConvertFrom-Json | Format-Table symbol,last_month
```

Partisi aktif berada di `storage/datasets/assets/<SIMBOL>/binance-usd-m/<SEGMEN>/`.
Contohnya `COPPERUSDT/binance-usd-m/main/2026-08--<id>.parquet`.
Awalan `YYYY-MM` menunjukkan bulan; ID di belakangnya menjaga versi lama tetap
tersedia saat suatu bulan diperbaiki. `local-list` menampilkan `last_month` dan
`available_months` untuk tiap aset; gunakan `--symbol` untuk satu aset.
Katalog menentukan versi aktif. File UUID lama dalam `storage/datasets/parts/`
tetap ada untuk hasil riset yang mungkin menyimpan path lama.

Untuk menambah CSV bulan berikutnya, jalankan perintah kedua dengan simbol,
segmen, dan path CSV baru. File bulan lain tidak diproses ulang. Gunakan nama
simbol dari file: folder `AINUUSDT` berisi `AINUSDT`, dan folder `EVAUSDT`
berisi `EVAAUSDT`. Satu proses impor pada satu waktu memakai writer lock.
BTCUSDC mempertahankan dua nama segmen historis sebelum/sesudah Juli 2025.
Audit menemukan sumber Spot pada Januari–Juni yang kemudian diganti Futures;
itu bukan bukti reset ID resmi. Gunakan segmen yang sudah tercatat di katalog.

Hasil JSON memuat jumlah baris, duplikat identik, bulan yang berubah dan
`gap_candidates`. Rentang tanggal pada GUI menunjukkan batas data yang telah
diimpor, bukan bukti seluruh interval bebas gap. Konflik isi untuk ID yang sama
ditolak; perbaikan rentang memakai `--replace --from ... --to ...` setelah sumber
diperiksa. Simpan arsip asli sampai jumlah baris, gap, dan sumber pengganti
terverifikasi. Partisi lama juga disimpan untuk hasil riset yang sudah memakainya.
Katalog berada di `storage/datasets`; lihat [panduan research](model_development/README.md)
untuk pemakaian GUI.

### Repair penelitian dari Binance USD-M native trades

Untuk mencari gap dan batas penggantian otomatis, gunakan CSV native sebagai
pembanding pada katalog aset/segmen yang sudah ada:

```powershell
$repairArgs = @('--venue','binance','--product','usd-m','--symbol','BTCUSDC',
    '--segment','oct-nov-2026-sequence','--unit','ms','--auto-bounds',
    '--native-archive','C:\Users\adjop\Downloads\BTCUSDC-trades-2026-10-27.zip',
    '--input','C:\Users\adjop\Downloads\BTCUSDC-trades-2026-10-27\BTCUSDC-trades-2026-10-27.csv')
$preview = .\.venv\Scripts\python.exe -B -m utils.dataset_store repair-preview @repairArgs | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Preview gagal; periksa sumber.' }
$preview | ConvertTo-Json -Depth 15
```

`--auto-bounds` menggantikan pasangan `--from/--to`; jangan menggabungkannya.
Tool membandingkan native ID dengan rentang `first_trade_id/last_trade_id`
existing, bukan menyimpulkan gap dari jeda waktu. Semua native yang tidak
tercakup dalam CSV masukan menjadi kandidat. Satu envelope penggantian meliputi
seluruh kandidat dan diperluas sampai aggregate utuh dan event pada milidetik
yang sama tercakup. Bila terdapat beberapa gap berjauhan, envelope juga
mengganti data di antaranya; periksa cakupannya pada preview.

Field `detection` mencatat jumlah/contoh native yang tidak tercakup, batas sumber,
batas kandidat dan hasil perluasan. Harga, maker dan total kuantitas aggregate
yang seluruh rentang ID-nya tersedia dibandingkan dengan native; konflik
menahan publikasi. CSV yang memotong aggregate atau tidak menyediakan konteks
tepi perlu dilengkapi, bukan dipaksa lolos. `no_repair_needed` hanya berarti
baris native yang diberikan sudah tercakup, bukan sertifikasi kelengkapan global.
Ekspansi binary64 dari Parquet legacy hanya cocok dengan representasi desimal
terpendek float yang persis sama; ini bukan toleransi harga/volume. Perbandingan
tersebut dihitung di `legacy_binary64_comparisons`; nilai sumber tidak ditulis ulang.
Input diindeks di scratch SQLite sementara; tidak perlu memuat CSV dalam RAM.

Preview otomatis tetap read-only. Tanpa `--native-archive`, native ID yang tidak
kontinu tetap menahan publikasi dan tool tidak menghubungi Binance. Mengurutkan
data tidak membuktikan kelengkapannya.

Opsi `--native-archive` menerima satu ZIP native lokal per CSV dengan nama
`SYMBOL-trades-YYYY-MM-DD.zip/.csv` dan unit `ms`. Mode bukti ini memverifikasi
SHA-256 ZIP terhadap `.CHECKSUM` resmi Binance, lalu mencocokkan isi CSV dengan
member ZIP. Tool mengambil checksum dan ZIP kline 1m resmi yang kecil ke memori;
tidak mengunduh ulang arsip native. Semua 1.440 menit setiap hari sumber harus
cocok persis dalam OHLC, jumlah transaksi, base/quote volume, dan taker-buy
base/quote volume. Quote quantity tiap native harus sama dengan price x quantity.
Bin kosong yang sah diverifikasi tanpa membuat event sintetis.

Kandidat campuran harus cocok dalam delapan field harga/volume pada seluruh menit
yang melingkupi interval repair, termasuk menit batas yang hanya diganti sebagian.
Hanya pasangan loncatan native yang tercantum dalam `source_proof` sah di interval
dan sumber tersebut. Sambungan aggregate/native tetap wajib rapat; konflik,
duplikat, timestamp/ID mundur, dan aggregate terpotong tetap ditolak. Bukti dibangun
ulang saat publish di bawah writer lock, bukan diterima dari klaim JSON eksternal.

Receipt/partisi dan snapshot membawa bukti hash, sumber, batas, pasangan ID, serta
hasil rekonsiliasi. Reader snapshot/Observe/cache/Backtest memeriksa integritas dan
ikatan bukti secara offline, tanpa membutuhkan ZIP asal di mesin pembaca. Hash
bukti adalah pemeriksaan integritas dalam protokol pin dataset, bukan tanda tangan
atau attestation independen. Coverage ditulis `reconciled_to_official_1m`; tidak
diklaim sebagai seluruh event exchange atau bukti penyebab ADL untuk setiap ID.
Sesudah preview diperiksa dan `publishable` bernilai true, gunakan argumen
yang sama pada `repair-publish --expected-preview $preview.preview_sha256`.
Publish mengulang deteksi di bawah writer lock dan menolak token yang berubah.
Retry setelah commit yang konfirmasinya hilang mengenali receipt/partisi aktif
yang sama, sehingga tidak menambahkan transaksi dua kali.

Gunakan `repair-preview` dahulu. Contoh di bawah memakai placeholder SYMBOL,
segmen main, CSV native resmi dengan header
`id,price,qty,quote_qty,time,is_buyer_maker`, dan unit timestamp eksplisit.
Ganti simbol, segmen, path, serta batas UTC sesuai sumber yang telah diperiksa.
Beberapa CSV dapat diberikan setelah `--input` untuk menyediakan konteks tepi.

```powershell
$repairArgs = @('--venue','binance','--product','usd-m','--symbol','SYMBOL',
    '--segment','main','--unit','ms',
    '--from','2026-10-27T00:15:00Z','--to','2026-10-27T00:30:00Z',
    '--input','C:\data\SYMBOL-trades-2026-10-27.csv')

$preview = .\.venv\Scripts\python.exe -B -m utils.dataset_store repair-preview @repairArgs | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Preview gagal; periksa error sumber.' }
$preview | ConvertTo-Json -Depth 15

# Jalankan hanya setelah seluruh preview diperiksa dan disetujui.
if (-not $preview.publishable) { throw ($preview.issues -join '; ') }
.\.venv\Scripts\python.exe -B -m utils.dataset_store repair-publish @repairArgs --expected-preview $preview.preview_sha256
```

Preview membaca katalog/sumber tanpa mengubah partisi aktif. JSON menampilkan
batas UTC dan native ID, jumlah baris, volume, data aggregate yang dihapus,
overlap, duplikat identik, konflik, ID yang terlewati, dan cakupan yang belum
terverifikasi. CSV harus mencakup transaksi sebelum dan sesudah interval.
Repair v1 menolak native ID yang tidak kontinu atau seam yang tidak tersambung;
ini gerbang konservatif, bukan klaim semua arsip Binance pasti ber-ID rapat.
Jika aggregate yang dipertahankan mencakup sebagian native ID pengganti, atau
aggregate yang dihapus mencakup ID di luar interval, perluas batas UTC dan buat
preview baru. Checksum file tersedia di preview; CLI tidak mengklaim telah
mengautentikasi arsip ke server Binance atau membuktikan kelengkapan global.

Publish membutuhkan token preview yang cocok. Native trades menggantikan
seluruh event dalam interval `[from,to)` sehingga aggregate lama tidak ikut
dihitung. Partisi UUID baru ditutup, di-flush dan di-checksum sebelum satu
transaksi katalog mengubah seluruh pointer bulan. Receipt repair ada dalam
tabel `imports` dan provenance footer partisi. Partisi lama tetap ada untuk
run yang sudah memakainya. Retry identik mengenali commit yang sudah aktif;
failure sebelum commit mempertahankan katalog lama. Orphan akibat crash tetap
tidak aktif dan memerlukan kebijakan pembersihan terpisah.

Pada partisi repair, `agg_trade_id` tetap ID exchange asli dan null untuk
native rows; `native_trade_id` menyimpan ID native asli dan null untuk aggregate.
`source_type` membedakan keduanya; `first_trade_id/last_trade_id` menyimpan rentang
native yang ditutup event. Jangan berikan partisi campuran langsung ke runner;
pilih aset melalui katalog agar reader membuat snapshot bertipe.

Snapshot memakai kontrak footer `gg_research_events_v1`: `event_id` adalah
ordinal replay deterministik, berurutan menurut timestamp lalu native first ID.
Kolom kompatibilitas `agg_trade_id` pada snapshot adalah alias ordinal tersebut,
**bukan ID aggregate exchange**. ID aggregate asli ada pada `source_agg_trade_id`,
dan ID native asli pada `native_trade_id`. Hal yang sama berlaku untuk nama
field ledger legacy `entry_agg_trade_id/exit_agg_trade_id` ketika receipt sumber
mendeklarasikan kontrak event ini: gunakan ordinal bersama snapshot yang dipin
untuk menelusuri identitas exchange. Tujuh kolom dan makna ID dataset lama tetap
berlaku untuk data tanpa repair. Exporter/importer aggTrades biasa menolak file
bertipe ini agar domain ID dan provenance tidak hilang.

Observe dan reader Phase 2 existing memvalidasi identitas sumber selain ordinal.
Receipt mencantumkan repair, domain ID dan ketidakpastian cakupan di luar batas.
Partisi baru serta builder menjadi identitas snapshot/cache baru; run historis
tetap terikat pada sumber lamanya. Tidak ada runner riset tambahan.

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

# golden-goose-project

## Structure migration — 2026-11-01

- [Model development](model_development/README.md): three phase destinations and current compatibility limits.
- [Live trading](live_trading/README.md): six-model local inventory and consolidation boundaries.
- [Canonical protocol](model_development/protocol/README.md): pointer to the single maintained source.

Existing code, models and artifacts remain in place. The new structure is an
additive foundation, not completed dynamic model backtesting or live deployment.
