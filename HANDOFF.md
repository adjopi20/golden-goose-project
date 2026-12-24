# Shared AI context — Golden Goose

## Mulai atau lanjutkan

Baca [AGENTS](AGENTS.md), pilih satu kontrak sesi di `docs/sessions/`, lalu
muat bagian terkait dari BRIEF/runbook dan [log aktif](docs/log/SESSION_LOG.md).
Baca dokumen berdasarkan heading/path/simbol; arsip hanya saat bukti dibutuhkan.
Checkout kanonik `C:/Users/adjop/Projects/golden-goose-project`, main.
Source, .venv dan data memakai checkout ini. Verifikasi Git saat implementasi
atau publikasi dan pertahankan perubahan lokal lintas sesi.

## Status domain

- Volume Profile. BNB003/LTC005 menggunakan v19 CoordinatedAccount, jurnal
  independen100USDC/1.2%, saldo fisik bersama102USDC diterima pemilik. Pemilik
  melaporkan sudah deploy. Bukti server terbaru dan status arming/warm-up
  perlu diselaraskan. Source publikasi terakhir e2ce50980d85b6b83b354c4d38b8e33fb1d261bf.
  [BRIEF](model_development/models/mean_reversion_by_volume_profile/BRIEF.md),
  [runbook Daily MR](live_trading/deploy/DAILY_MEAN_REVERSION.md).
  INJ004 tetap persiapan lokal dan memerlukan UID berbeda dari Burst INJ.
- Rolling VP. Observe/Backtest shared runner, ITER-018; hasil market Backtest
  perlu diperiksa ketika dilanjutkan. Baca BRIEF model.
- Research GUI/results. Tiga GUI memakai renderer/tab/urutan bersama.
  Summary, parameter effects dan period stability dari runner existing.
- Dataset. Katalog SQLite + partisi bulanan Parquet; audit dan gap per aset
  ada pada log/runbook. Baca bukti interval sebelum mengklaim coverage lengkap.
- Konteks. Rolling documentation dikerjakan agen saat menutup unit kerja.
  Log mempertahankan lima pekerjaan selesai terbaru dan semua pekerjaan terbuka.
  Histori dipindahkan ke `docs/archive/`; source pin, receipt dan run tetap utuh.

## Produksi dan pekerjaan terbuka

Verifikasi host terakhir yang tercatat untuk fleet existing adalah2026-12-17
13:58WIB, source d051a7ab1476fcfdf2f112a83deccb6ecfd1464a, engine v18.
Tujuh Futures worker dan notifier dilaporkan armed; external close Burst HYPE
terselesaikan, dua alert Burst UNI masih tercatat. Kondisi sekarang perlu
inspeksi host. Laporan deployment Daily MR dari pemilik belum mencakup receipt
terbaru di laptop. [Deployment](live_trading/deploy/README.md),
[incident lessons](docs/operations/LIVE_EXECUTION_LESSONS.md).

Production mengikuti [host boundary](docs/operations/PRODUCTION_HOST_BOUNDARY.md).
Aturan profil host terakhir diverifikasi2026-12-01 dari a335733.
Koordinasikan perubahan source/doc lintas sesi sebelum publikasi dengan allowlist.
Pekerjaan lama yang terbuka memerlukan bukti penutupan sebelum diarsipkan.
[Indeks model](model_development/models/README.md) dan
[protokol](docs/research_protocol/README.md) memegang detail domain.
