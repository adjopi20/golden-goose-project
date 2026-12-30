# Sesi: Project System (engine, arsitektur, operasional umum)

Mulai melalui [AGENTS](../../AGENTS.md), sekali per percakapan. Baca hanya
bagian domain yang diperlukan. Pemeliharaan status/log mengikuti rolling
documentation di AGENTS; perbarui konteks pada penutupan unit kerja terkait.

**Jenis:** `system` — isu teknis lintas-model: engine live/paper, backtest,
arsitektur, deployment, keandalan.
**Pemilik state:** `docs/decisions/` + seksi precedence `AGENTS.md`.

## Baca sebelum mulai (urut)

Baca bagian di bawah sesuai tugas. HANDOFF/log hanya entri terkait bila melanjutkan atau ada dependency.

1. Bagian `AGENTS.md` yang mengatur komponen yang dikerjakan.
2. Dokumen domain yang relevan: `utils/engine/README.md`,
   `live_trading/README.md`, `docs/architecture/TRADING_PLATFORM_V1.md`,
   `utils/engine/releases/` (manifest pin).

## Batasan

- Perubahan arsitektur bukan otorisasi mengubah aturan entry/exit/sizing model
  atau membersihkan legacy yang tidak terkait.
- Reuse: cari komponen/pola yang sudah ada; jangan membuat mesin/running
  paralel.
- Release: source-only commit → build image dari commit itu → preflight
  read-only → reconcile → arm. Tidak pernah `git add -A`.

## Output yang ditulis (bila berubah)

Jangan menulis dokumen hanya karena prompt selesai; ikuti aturan Ekonomi log,
commit, dan konteks di [AGENTS.md](../../AGENTS.md) bagian teratas.

1. `docs/decisions/<YYYY-MM-DD>-<topik>.md` — bila ada keputusan teknis,
   lengkap dengan alasan, alternatif yang ditolak, dan dampak.
2. Update `AGENTS.md` — hanya untuk keputusan precedence baru yang disetujui
   user; ganti aturan aktif pada tempatnya dan arsipkan aturan yang digantikan.
3. [SESSION_LOG](../log/SESSION_LOG.md) — hanya bila pemicu aturan ekonomi log
   berlaku.

## Prompt & caching

Aturan/arsitektur stabil di depan; status pekerjaan & timestamp di belakang.


## Invariant teknis research aktif

Baca hanya saat mengubah komponen terkait.

## Research warm-up dan readiness

Kontrak AI untuk pengembangan dan penggunaan runner Observe/Backtest serta GUI.
Aturan ini melengkapi [standar indikator](../research_protocol/TECHNICAL_INDICATOR_STANDARD.md#data-and-candle-behavior).

- Model/indikator menentukan kebutuhan riwayat berdasarkan konfigurasi,
  timeframe, seed dan clock keputusan. Runner/adapter menegakkan readiness;
  GUI memakai validasi yang sama dan menampilkan statusnya. Jangan membuat
  aturan warm-up terpisah yang hanya berlaku di GUI atau memakai angka tetap
  untuk semua konfigurasi.
- Loader mengambil riwayat sebelum tanggal mulai dari sumber tersedia yang
  dipilih/dipin, sampai kebutuhan kombinasi tercukupi atau batas awal sumber.
  Kekurangan prehistory sendiri bukan error run. Kombinasi menunggu sampai
  fitur wajibnya siap dan hanya setelah itu boleh menghasilkan entry.
  Satu kombinasi tidak menunggu warm-up terpanjang milik kombinasi lain.
- Gunakan informasi yang sudah tersedia pada waktu keputusan. Candle awal
  parsial tidak dianggap lengkap. Jangan membuat candle, memakai data masa
  depan, mengisi nilai indikator yang belum siap dengan nol/forward-fill,
  atau memperpendek seed/periode agar entry dipaksakan.
- Pertahankan tanggal laporan pilihan; catat cakupan replay aktual, kebutuhan
  dan riwayat warm-up tersedia/kekurangannya, serta readiness atau kandidat
  pertama. Jika periode berakhir sebelum siap, hasil sah adalah selesai
  tanpa trade dengan alasan tercatat. Posisi terbuka tetap dicatat/censored,
  tanpa force-close karena akhir data.
- Pisahkan kurang warm-up dari error konfigurasi, tanggal di luar cakupan
  sumber dan pelanggaran integritas data. Validasi dan kebijakan ID tetap
  berlaku; jangan melemahkannya untuk menghilangkan pesan warm-up.
- GUI menampilkan kekurangan warm-up sebagai informasi, bukan memblokir Run.
  Bila Run diblokir karena sebab lain, tampilkan alasan spesifik dan lokasi
  field terkait. CLI dan GUI dengan konfigurasi/data sama harus memiliki
  readiness, keputusan dan accounting yang sama.
- Verifikasi perubahan memakai fixture sintetis: awal sumber parsial,
  riwayat pendek, kebutuhan berbeda antar kombinasi, hasil nol trade,
  invariansi terhadap data masa depan dan parity GUI/CLI pada kedua fase.
  Perbaikan tooling tidak mengizinkan studi pasar atau deployment otomatis.

Cakupan audit: Burst, Rolling Volume Profile, fixed Volume Profile dan VWAP
melalui jalur research yang didukung; Pre-NY HYPE melalui adapter CLI existing.
Burst dan Rolling VP memakai histori tersedia dan readiness per kombinasi.
Rolling VP mengecualikan candle awal parsial dari profil/EMA dan seed ATR.
Fixed VP mempertahankan kualitas sesi serta fallback ATR sizing opsional;
filter indikator wajib tetap menunggu kesiapan. VWAP mempertahankan eligibility
periode UTC lengkap yang dideklarasikan model; ini terpisah dari prehistory
indikator. Pengujian memakai fixture sintetis dan membandingkan CLI/GUI.

Adapter/model baru wajib mengikuti kontrak ini dan memiliki regresi prehistory
pendek, nol trade, readiness per konfigurasi dan parity saat histori cukup.
Model yang belum didukung runner memerlukan adapter eksplisit. Source legacy,
frozen/live dan run historis tetap memakai kontrak/pin aslinya.

## Monthly research snapshot builder - 2026-12-13

Keep snapshot projection and validation columnar in local_snapshot. Preserve
warm-up/cutoff prints, row order, output schema, original IDs, native evidence
and checks across batches/parts. Pin the validator source in the snapshot cache
identity. Publish only after successful validation; progress logs are not receipts.



## Research reader/progress invariant - 2026-12-12

Typed event validation is vectorized without float coercion of nullable IDs.
Preserve source domains, chronological/ordinal and cross-batch checks, strict
aggregate/native seams and exact proof-bound sparse native pairs. RawPrints may
reuse row-group validation only within the same open reader/source/proof lifetime;
check pinned path/size/mtime before and after disk reloads, retain neighbor seam
checks, and clear markers on close. Cached arrays remain that reader's pinned
values; runners retain their final source identity check. No persistent trust cache.
Observe stage/timing in progress.json is presentation only: snapshot, candles,
setups, replay and finalization do not count as committed jobs. Keep existing
checkpoint/source hash guards; changed reader code may require one cold cache build.
Do not retrofit active workers or rewrite historical data/runs to apply optimization.



## Native trade research repair — 2026-12-11

Terminal audit: python -B -m utils.audit_dataset --symbol AAVEUSDC.
An active dataset directory may replace --symbol. Optional --from-month and
--to-month (YYYY-MM, inclusive) restrict the scan and read one neighboring
event on either side for seams. The read-only audit reports source-ID duplicates
(including nonadjacent IDs), ID/time reversals, aggregate gaps, missing internal
months and native overlaps/unproved repair seams. Aggregate native-ID skips are
candidates only; exact proof-bound sparse native pairs remain allowed.
No report is written. Exit codes: 0 passes selected checks, 1 findings, 2 error.
This does not certify native completeness or verify price/volume/file hashes.
Native candidate output lists every affected UTC date with event count, total
candidate IDs, largest jump and the daily trades ZIP name. Limited largest-jump
examples show timestamps/ID endpoints, including source spans across dates.
STRUCTURE status is separate from NATIVE COVERAGE: UNVERIFIED when candidates
exist. A candidate is an observation requiring source confirmation, not an
instruction to publish a repair.

Use dataset_store repair-preview before token-bound repair-publish.
Use --auto-bounds instead of --from/--to to discover source-backed omissions and
close the previewed replacement envelope over whole aggregates/same-ms events.
Automatic bounds do not waive source continuity/conflict checks or authorize publish.
--native-archive enables a proof-bound sparse-ID exception: verify official ZIP
checksums/CSV identity and complete daily 1m count/OHLC/volume/side reconciliation,
plus mixed-candidate seam minutes. Recompute under the writer lock. Readers accept
only exact evidenced pairs within their bound UTC/source context; legacy input,
unlisted skips and aggregate/native seams remain strict. This is not a global gap
bypass, source-completeness guarantee or authorization to publish user repairs.
Native and aggregate exchange IDs remain separate in typed immutable parts; never import
them as ordinary seven-column aggTrades. Existing readers use an explicitly
declared research-events snapshot contract with replay ordinals and preserved
source IDs/provenance. Read README native-repair contract before interpreting
legacy-named ledger ID fields. Enforce UTC/native-range seams, no double volume,
writer ownership and atomic catalog publication. Preserve historical part pins.
Capability implementation does not authorize repairing user data or market runs.



## Research checkpoint commit boundary — 2026-12-06

The verified atomic checkpoint receipt is the BatchStore commit point. Acknowledge
and dequeue jobs before cleanup or progress. Retry uncommitted work at the same
sequence; verify jobs, metadata, ledger identity, rows and checksum after a lost
ACK. Staging cleanup is best effort under the runner writer lock and may retry
only known committed temporary paths. Keep the primary traceback when failure
reporting also fails. Complete requires all unique planned jobs and a master
matching verified checkpoints. Never recover a damaged historical attempt in
place; use a separately verified new attempt when authorized.



## Dataset exporter boundary — 2026-12-05

Use utils/export_dataset.py for explicit aggTrades CSV/Parquet inputs. Preserve
argument/source row order and all distinct seven-field source values; dedup only
proven identical copies before lossy normalization. Keep conflicts/gaps visible.
Observe/Backtest own research data-quality eligibility. No folder/range expansion,
subset dedup, implicit sorting or historical receipt rewriting. README.md owns
the CLI/storage contract. The uncalled Excel utils/export.py is retired.



## Physical research storage — 2026-12-04

Active source, venv, data, cache, jobs and results must use physical directories,
not junctions/symlinks into another checkout. HANDOFF.md owns the current location
inventory. Keep historical paths/hashes as provenance; do not rewrite receipts.
Reuse model_development/research_storage.py for research publication/checkpoints.
Completed jobs require a committed ledger; progress is a display snapshot, never
proof of completion. Resume only matching verified checkpoints under the writer
lock. Preserve legacy failed runs and use a new attempt when recovery is unproven.
