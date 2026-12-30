# BRIEF — Mean Reversion by Volume Profile

## Pilihan aktif

- SOLUSDC [CHECKPOINT-007](checkpoints/checkpoint_007_solusdc.json) (0049).
  Previous NY24H, aggTrades, luar VA, favored, first touch/next_print,
  minimum 0,5%, TP/ATR 0,5–<1, RR1, retry 60 menit, 1×. Observe 90 trade,
  +23,94R, PF 1,768, DD 4,12R, rolling positif 13/13, fee 4 bps/sisi.
  Biznet disarmed, alokasi 100 USDC, risiko 1%, leverage 5×.
  Menunggu kesiapan dan preflight.

- ETHUSDC CHECKPOINT-006 (0008). Previous NY24H, aggTrades, outside-inclusive,
  favored, first touch/on_setup, minimum 0,5%, TP/ATR 0,5–<3, RR1,2, retry
  60 menit, 1×. Observe 201 trade, +25,69R, PF 1,278, DD 9,12R, fee 4 bps/sisi.
  Biznet disarmed, alokasi 100 USDC, risiko 1%, leverage 5×. UID berbeda dari Quiet ETH.
  [Kontrak](checkpoints/checkpoint_006_ethusdc.json). Preflight dan aktivasi menunggu.

- BNBUSDC CHECKPOINT-003. Previous NY24H, 50 bins/VA70%, aggTrades,
  both/first/first_touch/on_setup, minimum2% AND TP/ATR14_1H>=2, RR1.2,
  retry60min setelah gagal filter + inside-VA rearm, maksimum1 entry/sesi.
  Backtest94trade/net15.246557R/WR57.4468%/PF1.598312, closedDD4.752989%,
  loss streak4 pada1000USDC/1%/4bps. Kontrak `checkpoints/checkpoint_003_bnbusdc.json`.
- LTCUSDC CHECKPOINT-005 (0002). Previous NY24H,50 bins/VA70%, aggTrades,
  outside-inclusive/favored/first_touch/on_setup, minimum1%, RR1, retry60min
  + inside-VA rearm, maksimum1 entry/sesi. Observe120trade/net27.8024R,
  WR62.50%/PF1.7300/DD2.4095R/loss streak3/4bps.
  Kontrak `checkpoints/checkpoint_005_ltcusdc.json`; menggantikan v31.
- INJUSDT CHECKPOINT-004 (0025), persiapan lokal. Inside/favored/first_touch/
  next_print, RR1.2,1x,retry/filter optional Off. Backtest505trade/net44.333656R,
  closedDD11.4274% pada1000USDT/1%/5bps. Live100USDT/1%, UID terpisah dari Burst INJ.
  Kontrak `checkpoints/checkpoint_004_injusdt.json`; menggantikan001.

## Operasional Daily MR

Biznet 29 Desember 2026 16:53 WIB. Akun khusus Daily MR, saldo fisik
103,1063 USDC saat preflight. BNB/LTC armed, masing-masing 100 USDC dan 1,2%
equity sendiri, ISOLATED 5×, auto-add off. ETH/SOL disarmed dari 4f88b01.
Keempatnya memakai coordinator v19, fee 4 bps/sisi, native POC LIMIT, stop
dan deadline NY. Pada 30 Desember 14:42 WIB, ETH/SOL sudah ISOLATED 5×,
auto-add off dan ATR14 siap. Menunggu satu sesi NY penuh. Sebelum arming,
terapkan roster tiga peer pada BNB/LTC dan
verifikasi keempat jurnal, termasuk parity, margin dan preflight broker.
[Runbook Daily MR](../../../live_trading/deploy/DAILY_MEAN_REVERSION.md).

## Research dan pekerjaan terbuka

Maintained source `strategy.py`; aturan ITER-001 sampai 003 di [README](README.md).
ITER-003 menambah TP/ATR 0,5–<3, 1–<3 dan 2–<3. Observe ETHUSDC selesai
dengan 72 konfigurasi, pemilik memilih 0008.
Fee/R,fee/TP,TP/ATR dan EMA endpoint tersedia di GUI/runner. Retry hanya
setelah gagal filter dengan cooldown60min; quota1x/2x/4x,4x berhenti setelah
2 net loss berturut-turut. Checkpoint dan evidence historis tetap di index/archive.
Gap parity paper_v33 terhadap v31 masih terbuka; rujukan historis tersedia
di [README](README.md). Tautan lama ARTIFACTS.md belum ditemukan di checkout
ini. Bukti lama dan konteks sebelumnya tersimpan dalam arsip dokumentasi. Langkah berikutnya menghubungkan receipt Biznet terbaru
ke status lokal, lalu menutup blocker yang terverifikasi.
