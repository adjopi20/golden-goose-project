# Sesi: Model Development (satu tujuan iterasi per sesi)

Mulai melalui [AGENTS](../../AGENTS.md), sekali per percakapan. Baca hanya
bagian domain yang diperlukan. Pemeliharaan status/log mengikuti rolling
documentation di AGENTS; perbarui konteks pada penutupan unit kerja terkait.

**Jenis:** `model-dev` — desain dan iterasi model. Analisis besar memakai
[Analysis](analysis.md), live setup memakai skill live dan checkpoint terpilih.
GUI boleh bersama sesi model. Bug shared engine/runner diserahkan ke System
dengan bukti dan batas tugas. Sesi baru melanjutkan dari BRIEF/iterasi/run,
tanpa membaca chat lama atau seluruh riwayat model.
**Pemilik state:** dokumen strategi dan `BRIEF.md` di
`model_development/models/<model>/`, serta `docs/catalogue/<strategy>.json`.

## Baca sebelum mulai (urut — jangan baca semuanya)

Baca bagian di bawah sesuai tugas. HANDOFF/log hanya entri terkait bila melanjutkan atau ada dependency.

1. `model_development/models/<model>/BRIEF.md` dan
   `docs/catalogue/<strategy>.json`, bila tersedia.
2. **Dua iterasi terbaru** dalam dokumen strategi yang dirujuk oleh BRIEF.
   Jika belum ada BRIEF, cari dokumen yang dipelihara dari
   [indeks model](../../model_development/models/README.md) atau folder model.
3. Bagian [protokol riset](../research_protocol/README.md) sesuai fase yang
   dikerjakan.

## Kontrak lintas model yang wajib dipakai

- Model/indikator mendeklarasikan warm-up; adapter/runner menunda entry sampai
  siap. Kekurangan prehistory saja tidak menggagalkan run. Ikuti hanya bagian
  [warm-up/readiness](system.md#research-warm-up-dan-readiness), termasuk
  pemisahan dari gap/integritas, tanggal di luar sumber dan config tidak sah.
- Finalisasi Observe/Backtest memakai
  [analisis otomatis bersama](../research_protocol/OUTPUT_CONTRACT.md#analisis-otomatis-lintas-model).
  Model baru mengikuti schema dan hook existing, tanpa kalkulator per model.
- Saat menambah/mengubah adapter, verifikasi CLI/GUI, readiness bertahap dan
  nol trade, serta publikasi analysis dan pemulihan gagal tanpa replay.
  Kepatuhan satu model tidak membuktikan model lain sudah diuji.

## Batasan (protokol mengikat)

- Arahkan seluruh keluaran dan file kerja riset ke `runs/` milik model.
  Ikuti [kontrak lokasi run](../research_protocol/OUTPUT_CONTRACT.md#lokasi-run-model).
- OBSERVE fixed-risk fee-only → SELECTION (rolling 8/2 bulan) → FINAL OOS
  terpisah. Setiap pilihan berbasis outcome = selection.
- Satu strategi = satu script keputusan; variasi lewat konfigurasi. Tidak
  membuat runner backtest/observe/evaluate/sweep baru per model/iterasi.
- Pakai implementasi riset bersama untuk nama indikator yang sama. Setting
  seperti source, timeframe, anchor, panjang window, dan waktu keputusan masuk
  konfigurasi model. Catat implementasi dan setting efektif melalui metadata run
  existing. BRIEF merangkum status dan menunjuk aturan, konfigurasi, serta bukti.
- Iterasi dinomori `ITER-nnn`; hanya milestone pilihan pengguna menjadi
  `CHECKPOINT-nnn`. Jangan renumber/daur ulang.
- Commit git per unit kerja yang berarti; pesan commit menyebut jenis sesi.

## Output yang ditulis (bila berubah)

Jangan menulis dokumen hanya karena prompt selesai; ikuti aturan Ekonomi log,
commit, dan konteks di [AGENTS.md](../../AGENTS.md) bagian teratas.

1. Dokumen strategi yang dipelihara — entri `ITER-nnn` bila ada iterasi baru
   (parent, aturan/config, bukti atau status not-run, keputusan).
2. `model_development/models/<model>/BRIEF.md` — perbarui checkpoint, iterasi,
   dan eksperimen terbuka jika berubah.
3. `docs/catalogue/<strategy>.json` — bila ada variasi/variabel baru/diubah.
4. [SESSION_LOG](../log/SESSION_LOG.md) — hanya bila pemicu aturan ekonomi log
   berlaku.

## Prompt & caching

Konten stabil (kontrak sesi, katalog, 2 ITER terakhir) di depan; konten
berubah (hasil run terbaru, log) di belakang. Buka riwayat iterasi lebih lama
jika diperlukan untuk memeriksa keputusan atau bukti.
