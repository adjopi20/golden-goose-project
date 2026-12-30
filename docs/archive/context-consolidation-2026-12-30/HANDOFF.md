> Arsip sebelum konsolidasi. Aturan aktif ada di [AGENTS](../../../AGENTS.md).

# Shared AI context — Golden Goose

## Mulai atau lanjutkan

Baca [AGENTS](../../../AGENTS.md), pilih satu kontrak sesi di `docs/sessions/`, lalu
muat bagian terkait dari BRIEF/runbook dan [log aktif](../../log/SESSION_LOG.md).
Baca dokumen berdasarkan heading/path/simbol; arsip hanya saat bukti dibutuhkan.
Checkout kanonik `C:/Users/adjop/Projects/golden-goose-project`, main.
Source, .venv dan data memakai checkout ini. Verifikasi Git saat implementasi
atau publikasi dan pertahankan perubahan lokal lintas sesi.

## Status domain

- Volume Profile. Biznet 30 Des 2026 14:42 WIB, akun khusus Daily MR.
  BNB003/LTC005 armed, ETH006/SOL007 disarmed warm-up dari 4f88b01.
  Jurnal independen 100 USDC, risiko 1,2% BNB/LTC dan 1% ETH/SOL.
  Semua ISOLATED 5×. ATR ETH/SOL siap, menunggu profil NY, peer dan preflight.
  [BRIEF](../../../model_development/models/mean_reversion_by_volume_profile/BRIEF.md),
  [runbook Daily MR](../../../live_trading/deploy/DAILY_MEAN_REVERSION.md).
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

Biznet 2026-12-30 15:09 WIB: notifier pusat healthy, 16 target, 12 profil.
Rilis 6612843 memantau empat jurnal Daily MR dengan alert P99 per aset.
Outbox kosong, 24 service lain utuh. [Log](../../log/SESSION_LOG.md) dan
[runbook Daily MR](../../../live_trading/deploy/DAILY_MEAN_REVERSION.md#notifier-telegram-daily-mr).

Verifikasi host terakhir yang tercatat untuk fleet existing adalah2026-12-17
13:58WIB, source d051a7ab1476fcfdf2f112a83deccb6ecfd1464a, engine v18.
Tujuh Futures worker dan notifier dilaporkan armed; external close Burst HYPE
terselesaikan, dua alert Burst UNI masih tercatat. Kondisi sekarang perlu
inspeksi host. Laporan deployment Daily MR dari pemilik belum mencakup receipt
terbaru di laptop. [Deployment](../../../live_trading/deploy/README.md),
[incident lessons](../../operations/LIVE_EXECUTION_LESSONS.md).

Production mengikuti [host boundary](../../operations/PRODUCTION_HOST_BOUNDARY.md).
Aturan profil host terakhir diverifikasi2026-12-01 dari a335733.
Koordinasikan perubahan source/doc lintas sesi sebelum publikasi dengan allowlist.
Pekerjaan lama yang terbuka memerlukan bukti penutupan sebelum diarsipkan.
[Indeks model](../../../model_development/models/README.md) dan
[protokol](../../research_protocol/README.md) memegang detail domain.
