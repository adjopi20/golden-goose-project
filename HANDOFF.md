# Golden Goose — konteks aktif

## Mulai atau lanjutkan

[AGENTS](AGENTS.md) memilih kontrak sesuai tugas. Baca BRIEF/runbook dan
[serah-terima](docs/log/SESSION_LOG.md) hanya bagian terkait. Checkout kanonik
C:/Users/adjop/Projects/golden-goose-project, main. Pekerjaan selesai tersimpan
di Git/bukti domain; chat baru tidak perlu membaca riwayat percakapan.

## Status domain

- Research memakai runner Observe/Backtest existing, tiga GUI mengikuti kontrak
  UI. Hasil dibaca lewat research_results --read-analysis --summary --compact.
  Iterasi/checkpoint/status spesifik ada di BRIEF setiap model.
- Dataset memakai katalog SQLite dan partisi Parquet bulanan. Cakupan/gap harus
  diperiksa per aset. Gunakan kontrak Dataset dan tooling existing.
- Biznet 30 Des 2026 19:48 WIB, notifier pusat c0b3693 healthy, 16 target/12
  profil P99, outbox kosong, 24 peer utuh. Empat profil mencapai 20 trade tertutup,
  tanpa pelanggaran P99. Bukti /home/adjopi20/reports/deploy/notifier-p99-c0b3693.
  BNB003/LTC005 armed, ETH006/SOL007 belum armed. Status ini perlu diverifikasi
  kembali sebelum tindakan. [Runbook Daily MR](live_trading/deploy/DAILY_MEAN_REVERSION.md)
  dan [BRIEF](model_development/models/mean_reversion_by_volume_profile/BRIEF.md).

Status lama lengkap dan pekerjaan yang belum punya bukti penutupan ada di
[backlog sebelum konsolidasi](docs/archive/context-consolidation-2026-12-30/SESSION_LOG.md).
Buka hanya domain terkait. [Production boundary](docs/operations/PRODUCTION_HOST_BOUNDARY.md)
berlaku untuk seluruh AI.
