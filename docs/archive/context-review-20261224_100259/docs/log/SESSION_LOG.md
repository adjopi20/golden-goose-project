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

### 2026-12-20 WIB - Codex - Live Model - INJUSDT CHECKPOINT-004 - selesai lokal

- Owner selected INJUSDT_0025 from125059 Backtest, superseding001. Frozen505trades/net44.333656R/return51.24015%/closedDD11.4274%/loss streak6 with1000USDT/1%/5bps. Source snapshot, committed ledger, analysis and exact dependency pins verified and archived. Previous checkpoint bytes retained; active index points to004.
- Local v18 package mr_volume_profile_injusdt_checkpoint_004:100USDT/1% own-equity risk, fee5bps, max5 leverage; inside/favored/first_touch/next distinct aggregate print, RR1.2, one candidate/session, retry and optional filters Off. Market/full reduce-only POC limit/native fixed SL/next NY deadline. External UID/peer account settings; burst group and known Burst UID rejected to protect symbol ownership. BNB package and shared engine unchanged.
- 44 targeted tests pass (25 INJ,18 BNB,registry), including next-print order/inside/favored, partial/ACK/restart/TP/SL, NY quota, UID collision and gaps. All505 selected ledger entry IDs, inside/favored and stop geometry verified. Checkpoint/source and registry hashes match. CLI checked. Live freshness follows existing10sec runtime; account, full feed bootstrap/parity, venue conformance and published exact-commit deployment pending. No market orders, broker requests, production activation or publication.

### 2026-12-21 WIB - Codex - Live Model - LTCUSDC CHECKPOINT-005 - selesai lokal

- Owner selected LTCUSDC_0002 from gui_20261221_140652, superseding LTC v31. Frozen Observe 120 trades/net27.8024R/PF1.7300/WR62.50%/DD2.4095R/loss streak3; fee4bps. Full configuration, receipt, committed batch ledger, snapshot and dependency hashes pinned. v31 remains historical in index.
- Local v18 package mr_volume_profile_ltcusdc_checkpoint_005:100USDC/1.2% own-equity risk/4bps/max5 leverage. Outside-inclusive/favored/first_touch/on_setup, min1%, RR1, retry60min after failed filter with inside-VA rearm,1x. Native reduce-only POC LIMIT, mirrored SL, next-NY deadline; external account settings. BNB/INJ unchanged.
- 64 targeted tests originally passed, then LTC plus registry 22 passed after invalid-geometry parity fix. All120 ledger entry IDs, opening eligibility, minimum distance and RR verified. CLI and release verified. Ten-second freshness uses existing runtime. Account/peer ownership, full feed bootstrap/parity, venue conformance and exact published deployment pending. No market orders or activation.

### 2026-12-21 WIB - Codex - System/Live Model - Generic coordinated account - selesai lokal

- Owner chose USDC-only BNB003 and LTC005 for shared physical100USDC; independent100USDC geometric journals and 1.2% risk each. External Binance sub-account to be chosen later. INJ004 preparation remains available.
- Added general CoordinatedAccount to the additive v19 engine release; reused existing admission/margin/accounting lifecycle, explicit named group and co-located journals, fresh group UID binding and legacy UID ownership checks. BNB003/LTC005 package pins updated. Historical engine and research pins retained.
- 72 targeted tests passed, including both entry orders against synthetic100USDC wallet at 5x, 1.2USDC risk per independent journal, isolated TP accounting, cross-family executor use, duplicate UID rejection and legacy coordinator regression. Registry validates v18/v19. External account UID/peer settings, venue/feed conformance and deployment pending; local only.

### 2026-12-22 WIB - Codex - Data - AAVEUSDC November import dan audit - selesai lokal

- Impor AAVEUSDC aggTrades November 2026 dari CSV pengguna ke partisi aktif; receipt 876 COMMITTED, 1.392.118 baris, tanpa duplikat/kandidat gap saat impor. CSV cocok byte-for-byte dengan ZIP lokal.
- Audit 18 partisi/19.965.662 baris: hash katalog, jumlah baris, batas bulan, nilai, urutan waktu dan ID valid; tidak ditemukan duplikat atau pembalikan urutan.
- Terbuka: tiga gap ID agregat, yaitu 1 dan 129 ID pada 2025-07-16 serta 65.745 ID sepanjang 2026-10-28. Gap ID native tambahan adalah kandidat yang memerlukan arsip trades untuk konfirmasi; jangan klaim dataset lengkap sebelum repair.

### 2026-12-22 WIB - Codex - Live Model - Daily Mean Reversion rollout preparation - menunggu rollout

- Published exact commit 0f8303146bde7db5d6ce6d91dfb5a8276062901b to main; remote verified. Scope: BNB003/LTC005, v19 generic coordinator, selected checkpoint/source pins, isolated Compose deployment, collector symbols, conformance tests and relevant docs. INJ and unrelated research/GUI changes retained locally.
- Candidate exported from HEAD plus exact 40-file allowlist; 338 passed, 1 skipped, Compose syntax validated, registry/checkpoint and staged source pins verified. Raw run artifacts, account identity and credentials remain external.
- Server report: prior exact image conformance337 passed/1 skipped, UID/peer and canonical journals valid, wallet/available102 USDC accepted by owner. Journal equity100 each/1.2%/4bps/5x max. Both symbols CROSSED, no BNB/LTC collector events or journal warm-up; 20 existing containers preserved.
- Cold-start BNB repeated rejected profile scans (100k prints ~146ms per check); persist one unready-session marker as LTC. Add disarmed Compose overlay and concrete [server runbook](../../live_trading/deploy/DAILY_MEAN_REVERSION.md). Engine v19 and checkpoint/model config pins retained. Exact candidate 364 passed/1 skipped including collector extension/restart, disarmed persistent profile/ATR, missing ATR gate and physical102 USDC; Compose command-only override and registry PASS.
- Revised exact commit e2ce50980d85b6b83b354c4d38b8e33fb1d261bf published to main and remote verified. Next: build exact image, configure ISOLATED, roll collector only, warm up two disarmed workers, repeat broker/peer checks and bootstrap/venue parity, report readiness and await separate arming. No production action in laptop session.
