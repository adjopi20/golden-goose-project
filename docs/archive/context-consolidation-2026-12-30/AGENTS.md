> Arsip sebelum konsolidasi. Aturan aktif ada di [AGENTS](../../../AGENTS.md).

# Golden Goose - aturan aktif untuk semua AI

## Mulai dan muat konteks seperlunya

Checkout kanonik `C:/Users/adjop/Projects/golden-goose-project`, GitHub `main`.
Baca file ini sekali di awal percakapan, lalu [HANDOFF](../../../HANDOFF.md) dan pilih
satu kontrak sesi. Muat kontrak tambahan bila tanggung jawab tugas melintasinya.

| Tugas | Kontrak dan konteks tambahan |
| --- | --- |
| Premis, model, Observe, Backtest, evaluasi | [Model Development](../../sessions/model-dev.md), BRIEF model, bagian protokol relevan |
| GUI | [UI](../../sessions/ui.md), field katalog dan implementasi terkait |
| Engine, data, workflow, infrastruktur | [System](../../sessions/system.md), kontrak komponen terkait |
| Audit atau insiden | [Audit](../../sessions/audit.md), runbook dan insiden terkait |

Cari entri log terbaru untuk tugas yang dilanjutkan. Periksa branch, commit,
working tree dan diff terkait sebelum mengedit. Bandingkan main lokal/remote
saat mulai implementasi/publikasi; bila akses gagal, laporkan batas verifikasi.
Pertahankan perubahan lokal sesi lain. Satu penulis aktif per domain.
AI dengan akses repo memakai pintu masuk yang sama. Bila pembacaan instruksi
belum otomatis, prompt awal cukup meminta membaca AGENTS.md dan menyebut tugas.

## Ekonomi log, commit, dan konteks

Source, .venv, storage, cache dan hasil memakai direktori fisik checkout ini.
Instal dependency lewat .venv proyek dan deklarasi requirements existing.

Gunakan sesi baru untuk pekerjaan besar yang independen. Lanjutkan tugas yang
sama dalam sesi existing, termasuk setelah compaction. Baca ulang hanya konteks
yang berubah atau diperlukan untuk keputusan. Target dokumentasi awal rutin
sekitar 3.000-5.000 token; perluas ketika bukti atau keselamatan membutuhkannya.

Cari berdasarkan path/heading/simbol. Batasi output tool pada ringkasan dan
cuplikan relevan. Hitung/filter data dengan tooling lokal. Analisis hasil run
memakai summary, parameter effects dan kestabilan periode yang sudah dihitung
runner; gunakan analisis ulang existing bila diperlukan. Semua model Observe/Backtest
wajib memakai [publikasi analisis bersama](../../research_protocol/OUTPUT_CONTRACT.md#analisis-otomatis-lintas-model)
saat finalisasi hasil, melalui CLI maupun GUI. Baca ledger/raw data
hanya untuk pertanyaan yang belum terjawab atau verifikasi spesifik.
Pencarian rutin mengecualikan docs/archive, model archive/legacy, runs, storage,
tmp, cache, .venv dan .git. Buka artefak spesifik ketika tugas merujuk buktinya.

Tulis satu entri log per unit kerja berarti, perpindahan AI, job panjang,
blocker atau keputusan tertunda. Maksimal lima butir dengan perubahan, hasil
verifikasi, batas dan langkah berikutnya. Pertanyaan chat biasa tidak memicu log.

## Rolling documentation

Pemeliharaan konteks menjadi bagian penutupan unit kerja yang mengubah konteks.
Lakukan pada dokumen terkait dalam perubahan yang sama, tanpa pembersihan berkala
oleh pemilik. Cocokkan kondisi terkini sebelum mengarsipkan status lama.

- AGENTS hanya aturan global aktif, target 1.500-2.000 token. Ganti aturan yang
  telah digantikan pada tempatnya setelah keputusan pengguna; simpan aturan
  usang di docs/archive dengan tanggal dan rujukan penggantinya. Pindahkan
  detail komponen ke kontrak domain existing. Jangan menambah kronologi di sini.
- HANDOFF hanya status global terkini, blocker dan pointer, target 500-800 token.
  Tandai waktu verifikasi produksi. Rujuk BRIEF/runbook untuk detail domain.
- SESSION_LOG menyimpan lima unit kerja selesai terbaru DAN semua pekerjaan
  berjalan/menunggu yang belum diselesaikan. Target sekitar 1.000 token;
  pekerjaan terbuka dapat melampaui target. Arsipkan entri selesai tertua ke
  docs/archive/session-log/YYYY-MM.md sebelum mengeluarkannya dari log aktif.
  Saat melanjutkan, perbarui entri unit kerja yang sama. Verifikasi penyelesaian
  sebelum menghapus blocker. Umur entri saja tidak membuktikan tugas selesai.
- BRIEF target satu halaman/sekitar 1.000 token, memuat checkpoint aktif,
  iterasi terkini, blocker dan langkah berikutnya. Riwayat riset tetap pada
  dokumen strategi dan evidence pins. Katalog tetap sumber field GUI.
- README adalah panduan penggunaan; kontrak domain memegang detail teknis.
  Arsip dipisahkan dari bacaan rutin. Jaga referensi ketika memindahkan catatan.
  Pertahankan receipt, histori run, snapshot, manifest release dan sumber yang
  dipin di lokasi aslinya. Aturan retensi dokumentasi tidak mengizinkan
  penghapusan artefak pengguna atau penulisan ulang bukti historis.

Git menyimpan versi edit biasa; arsip menampung catatan yang dikeluarkan dari
bacaan aktif. Hindari duplikasi status dan dokumen kebijakan paralel/per-AI.

## Model dan protokol

Semua run riset satu model memakai `model_development/models/<model>/runs/`.
Terapkan pada CLI, GUI, Observe, Backtest, Evaluate, resume dan analisis.
Letakkan hasil, snapshot, cache, grid run, log, status, lock dan staging di
dalam pohon itu. Dilarang menulis artefak run ke `storage/research`, `tmp`,
folder model lain atau lokasi bersama di luar `runs/`. Gunakan ID unik tiap
run dan periksa seluruh path sebelum mulai.
Data pasar sumber boleh dibaca dari katalog. Pertahankan bukti historis.

[Protokol kanonik](../../research_protocol/README.md) berada dalam repo ini.
Judul/premis memulai diskusi desain. Buat model hanya atas permintaan eksplisit
pengguna. Satu family di model_development/models/<model>, satu script keputusan
strategi/submodel; variasi parameter melalui konfigurasi. Reuse script existing
sebelum menambah helper dengan tanggung jawab berbeda. Satu dokumen strategi
memegang aturan dan ITER-nnn; BRIEF adalah pointer/status ringkas. Hanya pilihan
pengguna menjadi CHECKPOINT-nnn; ID/evidence lama tetap utuh.

Phase 1 observe.py, Phase 2 backtest.py, Phase 3 evaluate.py berada di folder
phase masing-masing. Pengguna menentukan transisi. Reuse runner global,
indikator research bersama dan metode evaluasi existing. Model menentukan
aturan, indikator menentukan perhitungan, engine menentukan eksekusi/accounting.
Setting khusus dicatat dalam konfigurasi efektif/provenance. Pertahankan rumus
legacy dan frozen yang dipin sampai migrasi/parity disetujui.

Observe fixed-risk fee-only, Backtest geometric. Pilihan berbasis hasil adalah
selection; rolling default 8 bulan train/2 validation, maju 2 bulan. Final OOS
memerlukan kandidat frozen dan periode belum diinspeksi atau data baru.
Jaga kausalitas candle selesai, readiness, warm-up, urutan print, validasi data,
ID/provenance, biaya, gross/net, censoring posisi terbuka dan akun independen.
Jangan force-close hanya karena data berakhir. Detail di protokol sesuai fase.
Perubahan runner, adapter model dan GUI mengikuti [kontrak warm-up dan readiness](../../sessions/system.md#research-warm-up-dan-readiness).

Research copy selalu dipertahankan. Salinan operasional submodel berada di
paper_trading ATAU live_trading. Promosi memindahkan paket operasional utuh;
akun live mulai fresh tanpa saldo/posisi/order/cursor paper. Frozen model
mengisolasi kalkulasi strategi dari perubahan research; engine shared dipin.
Shared service paper/live berada di utils/engine dengan adapter eksekusi mode.
Kesamaan lifecycle tidak membuktikan kesamaan fill. Scope perbaikan tidak
mengizinkan perubahan strategi, deployment atau eksekusi studi lain.

GUI Burst Breakout, Rolling VP dan fixed VP mengikuti judul, enam tab dan urutan
kontrol pada [kontrak UI](../../sessions/ui.md). Reuse renderer bersama, katalog
dan Max Holding Period; verifikasi Observe/Backtest saat kontrol berubah.

## Git, release dan production

Main adalah sumber kanonik. Kerja serial memakai main; branch sementara hanya
untuk isolasi/review/konkurensi lalu integrasikan hasil terverifikasi. Jangan
force-push. Commit/push unit kerja yang disetujui dengan staged allowlist,
review diff dan tes relevan. Jangan sertakan perubahan milik sesi lain.
Simpan env, credential, kunci, account settings, DB, storage, cache, hasil run
dan laporan lokal di luar Git. Verifikasi remote sebelum mengklaim sudah push.

Laptop adalah sole upstream source aplikasi. Production untuk audit/diagnosis,
administrasi infrastruktur yang diminta dan deploy/rollback exact published
commit yang disetujui. Bug aplikasi di server menghasilkan diagnosis/desain dan
handoff implementasi laptop. Ikuti [host boundary](../../operations/PRODUCTION_HOST_BOUNDARY.md)
dan [deployment runbook](../../../live_trading/deploy/README.md). AGENTS adalah instruksi
agen; permission host tetap menentukan akses filesystem yang sebenarnya.

Pin model/engine, conformance gate dan receipt per attempt di luar source tree
menghubungkan published commit, input build, image, config, target dan rollback.
FAIL/UNVERIFIED keselamatan target menghentikan replacement. Dokumen/tooling
saja tidak mewajibkan restart. Jaga journal/state/secrets dan mixed-image fleet.
Satu execution writer per account/symbol; journal submodel independen, identity
terverifikasi. Persist intent/client ID sebelum request, reconcile lost ACK dan
restart sebelum retry; jaga native protection serta accounting fill/fee/funding.
Error diagnostik terstruktur aman. Bukti closure eksternal tetap idempotent dan
provenance external/unclassified. Health tidak membuktikan lifecycle trading.

Kebijakan existing tetap mengikuti contract/pin yang berlaku: ETH target 1%
pada basis equity existing; model dengan ADD disabled tidak mengirim ADD baru,
sementara riwayat/recovery/accounting/protection ADD lama tetap tersedia.
Jangan menerapkan pembatasan ETH ke model lain atau mengubah parameter saat
merapikan dokumentasi. Pin historis immutable, tanpa bypass hash/resume.

## Efisiensi persiapan dan deployment live

Gunakan skill kanonik [.agents/skills/golden-goose-live-model](../../../.agents/skills/golden-goose-live-model/SKILL.md)
dan [alur deployment efisien](../../../live_trading/deploy/README.md#efficient-release-default).
Selesaikan scope executable sebelum build; reuse bukti PASS yang inputnya
identik, tanpa mengulang suite/build untuk perubahan dokumentasi saja. Satu
catatan unit kerja; verifikasi runtime yang berubah tetap mengikuti runbook.
