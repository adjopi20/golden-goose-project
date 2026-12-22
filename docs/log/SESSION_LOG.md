# SESSION_LOG

Log aktif lintas AI. Ikuti rolling documentation pada [AGENTS](../../AGENTS.md).
Simpan lima unit kerja selesai terbaru dan semua pekerjaan terbuka. Entri lama
berstatus berjalan yang belum memiliki bukti penutupan tetap tercatat; verifikasi
job/diff/catatan lanjutan sebelum mengulang atau menyatakan selesai.
Pindahkan entri selesai tertua ke docs/archive/session-log/YYYY-MM.md saat menutup
unit kerja. Catatan sebelum restrukturisasi lengkap di
[arsip awal](../archive/context-2026-12-20/docs/log/SESSION_LOG.md).

Format satu unit kerja maksimal lima butir: tujuan/batas, perubahan, verifikasi,
terbuka, lanjut. Update unit yang sama bila dilanjutkan. Satu status terkini,
bukan pasangan entri progres per prompt.


### 2026-11-30 - Codex - live policy and review - berjalan

- Scope: disable new ADD, fix ETH risk to 1%, verify production audit retrieval, capture replay.

### 2026-11-30 15:59 WIB — Codex — audit — External-close reconciliation — menunggu persetujuan

- Tujuan dan batas: implementasi external-close di laptop dan publikasi source untuk review. Produksi menunggu persetujuan.

### 2026-11-30 17:54 WIB — Codex — Project System — kanonisasi Git berjalan

- Tujuan pengguna: satu branch GitHub kanonik untuk semua AI/sesi; branch tugas sementara, tanpa deploy produksi pada tahap.

### 2026-12-01 — Codex — UI — port GUI riset ke main — berjalan

- Otorisasi: pengguna menyetujui pemindahan seluruh GUI Observe/Backtest dan filter Volume Profile ke.

### 2026-12-03 WIB - Codex - Project System - research persistence - berjalan

- Approved filesystem cutover and bounded research checkpoints; main dccb7a1. Existing local context/skills preserved. No market replay or production.

### 2026-12-05 WIB - Codex - Project System - PostgreSQL ingest design - menunggu persetujuan

- User cancelled BTC exporter and requested design first, with Parquet and Excel paths. Main a22dde8 matched GitHub. Read-only storage check: 20 Parquet / 3077970440 stored rows, 319 CSV, no workbook or exporter scratch found; C: 72.9 GB.

### 2026-12-11 WIB - Codex - Project System - BTC native repair publication - berjalan

- Owner explicitly authorizes publishing BTC repair after their CLI hit RunBusy. Existing source main e169061; no implementation change planned. Reuse token-bound dataset_store publication; preserve old.

### 2026-12-14 23:26 WIB - Codex - audit - INJUSDT gap repair - berjalan

- Oct27 publication COMMITTED (import 562) and verified against active catalog, full typed partition and its monthly seams, with all 574,414 native source IDs covered. Original Parquet hash preserved. Active SHA-256.

### 2026-12-15 14:10 WIB - lead (DeepSeek) - Data - LTCUSDT monthly import resume - berjalan

- Tujuan & batas: lanjutkan impor LTCUSDT Binance USD-M segmen main ke partisi bulanan dari arsip recovered; hanya impor, tanpa repair, penghapusan data, atau market.

### 2026-12-15 14:18 WIB - lead (DeepSeek) - Data - LTCUSDT monthly import handoff - menunggu

- Owner meminta agent berhenti mengeksekusi impor dan hanya memberi command. Background job pwsh-4bda13e1a7ae4eb2 dihentikan sebelum bulan 2021-02.

### 2026-12-20 WIB - Codex - Model Dev/UI - Volume Profile ITER-002 and source consolidation - selesai lokal

- Owner approved code/GUI and folder cleanup. Maintained strategy.py now owns repeated first_touch/wait candidates, inside-VA rearm,60min cooldown restarted only on filter rejection, and1x/2x/4x NY-session filled-entry quotas.4x stops after two consecutive fee-net losses, reset on nonnegative outcome/session boundary. Exit has no cooldown. Adds inclusive.
- Limitation: exact LTC original/corrected source hashes86a1d8f/d0566ac were already absent from inspected local/Git file history. Its saved configuration, original config snapshot, summary, report and audits remain preserved and indexed; exact. [Bukti dan verifikasi lengkap](../archive/context-2026-12-20/docs/log/SESSION_LOG.md).

### 2026-12-20 WIB - Codex - Live Model - BNBUSDC CHECKPOINT-003 and offline live package - selesai lokal

- Owner selected071414 jobBNBUSDC_0003:RR1.2/retry On/one filled trade per NY session, min2% AND TP/ATR14_1H>=2. Frozen checkpoint003 with complete source snapshot SHA/size/mtime, committed batch/ledger, analysis and dependency pins.94trades/net15.246557R/WR57.4468%/PF(R)1.598312; research1000USDC/1%/4bps.002 superseded in active index; original contract.
- Known limits: broad historical package suite has8 failures from legacy v3 source pins and old Burst policy/reference expectations. New v18 registry verifies. Operational freshness adopts existing10sec runtime; live ATR seed origin follows bootstrap. [Bukti dan verifikasi lengkap](../archive/context-2026-12-20/docs/log/SESSION_LOG.md).

### 2026-12-20 WIB - Codex - UI - Shared controls across three strategy GUIs - selesai lokal

- Burst, rolling VP and fixed VP use the same sizing renderer before variant controls; quote risk always Position sizing, Backtest equity/risk/leverage same order. Shared title map drives widgets/history/preview; Max Holding Period replaces old names, common fee filter appears first, daily quota moves to Risk management. Date titles match; UTC/NY/DST basis is.
- Changes remain local with pre-existing unpublished VP source/catalogue/GUI/runner and package relocation work preserved. Publishing a whole current GUI would also include those earlier source changes; stage/integrate with their owning session before. [Bukti dan verifikasi lengkap](../archive/context-2026-12-20/docs/log/SESSION_LOG.md).

### 2026-12-20 - Codex - System - Rolling context workflow - selesai lokal

- Disetujui pemilik: satu pintu masuk AGENTS, muat konteks sesuai tugas, log rolling.
- Aturan/status aktif diringkas; salinan byte asli dokumen lokal di docs/archive/context-2026-12-20. Metode aktif dan open handoff dipertahankan.
- Kontrak sesi dan referensi skill mengikuti workflow bersama; source, dataset, job dan production tidak disentuh.
- Terverifikasi: 12 salinan byte asli cocok; tautan aktif valid; invariant metode dipertahankan. Lihat diff dokumentasi untuk perubahan.
- Pemilik menyetujui satu commit dokumentasi terkait di main. Sertakan aturan GUI dan konteks yang sudah ada; source strategi/engine serta pekerjaan lain tetap di luar paket commit ini.

### 2026-12-22 WIB - Codex - Live Model - Daily Mean Reversion rollout preparation - menunggu rollout

- Published exact commit 0f8303146bde7db5d6ce6d91dfb5a8276062901b to main; remote verified. Scope: BNB003/LTC005, v19 generic coordinator, selected checkpoint/source pins, isolated Compose deployment, collector symbols, conformance tests and relevant docs. INJ and unrelated research/GUI changes retained locally.
- Candidate exported from HEAD plus exact 40-file allowlist; 338 passed, 1 skipped, Compose syntax validated, registry/checkpoint and staged source pins verified. Raw run artifacts, account identity and credentials remain external.
- Server report: prior exact image conformance337 passed/1 skipped, UID/peer and canonical journals valid, wallet/available102 USDC accepted by owner. Journal equity100 each/1.2%/4bps/5x max. Both symbols CROSSED, no BNB/LTC collector events or journal warm-up; 20 existing containers preserved.
- Cold-start BNB repeated rejected profile scans (100k prints ~146ms per check); persist one unready-session marker as LTC. Add disarmed Compose overlay and concrete [server runbook](../../live_trading/deploy/DAILY_MEAN_REVERSION.md). Engine v19 and checkpoint/model config pins retained. Exact candidate 364 passed/1 skipped including collector extension/restart, disarmed persistent profile/ATR, missing ATR gate and physical102 USDC; Compose command-only override and registry PASS.
- Next: build revised exact image, configure ISOLATED, roll collector only, warm up two disarmed workers, repeat broker/peer checks and bootstrap/venue parity, report readiness and await separate arming. No production action in laptop session.
