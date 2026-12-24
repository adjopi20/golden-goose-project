# Shared AI context - Golden Goose

## 0. Mulai atau lanjutkan sesi

Pintu masuk semua AI adalah [AGENTS.md](AGENTS.md). Pilih kontrak sesuai tugas,
lalu baca hanya konteks terkait. Cocokkan [log aktif](docs/log/SESSION_LOG.md),
Git/diff dan status job nyata sebelum melanjutkan atau mengulang pekerjaan.

## Checkout dan sumber konteks

Checkout fisik laptop `C:/Users/adjop/Projects/golden-goose-project`, main.
Gunakan .venv proyek. Storage/datasets, cache dan hasil run berada pada checkout
ini dan di luar Git. Workspace OneDrive ChatGPT hanya laporan/bukti/arsip.
Main GitHub terverifikasi e2ce50980d85b6b83b354c4d38b8e33fb1d261bf setelah
publikasi perbaikan cold start Daily Mean Reversion 2026-12-22. Source/doc lokal
sesi lain masih belum dipublikasikan. Periksa Git lagi sebelum perubahan/publikasi berikutnya.

| Domain aktif | Status terakhir dan konteks lanjutan |
| --- | --- |
| Volume Profile | BNB003/LTC005 v19 CoordinatedAccount, saldo fisik 102USDC diterima pemilik, jurnal independen100USDC/1.2% risk masing-masing. Server melaporkan UID/peer dan image 0f83031 terverifikasi; masih CROSSED, feed BNB/LTC dan warm-up kosong. Perbaikan cold start BNB dan overlay disarmed siap; build/feed/warm-up, preflight dan arming terpisah pending. INJ004 lokal100USDT/1% risk memerlukan UID berbeda dari Burst INJ. Baca BRIEF dan [runbook Daily MR](live_trading/deploy/DAILY_MEAN_REVERSION.md). |
| Rolling VP | Observe/Backtest shared runner, ITER-018; market Backtest belum dijalankan pada catatan terakhir. Baca BRIEF model. |
| Research GUI/results | Tiga GUI memakai judul/tab/urutan bersama. Summary, parameter effects, period stability tersedia melalui runner existing. Baca kontrak UI dan README Model Development. |
| Dataset | SQLite katalog + partisi bulanan Parquet. BTC repair tercatat committed; audit ETH/INJ/LTC mencatat coverage belum lengkap. Baca README dataset dan insiden aset sebelum memakai interval terkait. |
| Konteks AI | Rolling documentation aktif. Arsip sebelum restrukturisasi di docs/archive/context-2026-12-20. Baca histori hanya untuk bukti terkait. |

[Indeks model](model_development/models/README.md) menunjuk aturan/BRIEF tiap
family. [Protokol](docs/research_protocol/README.md) memegang metode riset;
[Model Development README](model_development/README.md) memegang CLI/GUI.

## Produksi - hasil pemeriksaan terakhir

Catatan terverifikasi 2026-12-17 13:58 WIB menyatakan tujuh Futures worker dan
notifier memakai published d051a7ab1476fcfdf2f112a83deccb6ecfd1464a, engine v18,
armed normal, journal dipertahankan. External close Burst HYPE terselesaikan.
Dua alert performa Burst UNI masih aktif. Lifecycle order baru setelah rollout
belum terobservasi pada pemeriksaan itu. Status ini perlu inspeksi host untuk
menjawab kondisi sekarang. MVRV signal-only, private stream dan infrastruktur
lain mempertahankan image existing.

Detail image/receipt dan rollback ada pada log historis serta
[incident lessons](docs/operations/LIVE_EXECUTION_LESSONS.md).
[Runbook](live_trading/deploy/README.md) memegang prosedur deployment.
Aturan profil Codex production terakhir diverifikasi 2026-12-01 dari a335733;
lihat [host boundary](docs/operations/PRODUCTION_HOST_BOUNDARY.md).

## Pekerjaan terbuka

- Koordinasikan source/doc lokal lintas sesi sebelum publikasi; jangan commit
  keseluruhan working tree. Log terbaru mencatat keterbatasan suite legacy.
- BNB003 memerlukan bootstrap/near-threshold parity, venue/testnet conformance
  dan account settings sebelum arming. Live README/BRIEF memegang detail.
- Gap dataset dan market studies memerlukan permintaan terpisah. Catatan lama
  yang belum memiliki bukti penutupan tetap perlu diperiksa saat tugas dilanjutkan.

Raw data, snapshot, receipt dan release pin tetap memakai identitas aslinya.
Catatan historis berada di [arsip dokumentasi](docs/archive/README.md).
