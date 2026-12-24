# BRIEF — Mean Reversion by Volume Profile

## Pilihan aktif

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

## Operasional BNB/LTC

Jurnal independen100USDC, risiko1.2% equity masing-masing, fee4bps/sisi,
leverage maksimum5x. Saldo fisik bersama102USDC diterima pemilik.
Coordinator v19 dan native full POC LIMIT/stop mirror/next NY deadline.
Source terakhir dipublikasi e2ce50980d85b6b83b354c4d38b8e33fb1d261bf.
Pemilik melaporkan sudah deploy di server. Receipt/image, ISOLATED/5x/auto-add,
readiness warm-up dan status arming terbaru perlu dicocokkan dengan bukti Biznet.
[Runbook Daily MR](../../../live_trading/deploy/DAILY_MEAN_REVERSION.md).

## Research dan pekerjaan terbuka

Maintained source `strategy.py`; rules/ITER-001 dan002 di [README](README.md).
Fee/R,fee/TP,TP/ATR dan EMA endpoint tersedia di GUI/runner. Retry hanya
setelah gagal filter dengan cooldown60min; quota1x/2x/4x,4x berhenti setelah
2 net loss berturut-turut. Checkpoint dan evidence historis tetap di index/archive.
Gap parity paper_v33 terhadap v31 masih terbuka; rujukan historis tersedia
di [README](README.md). Tautan lama ARTIFACTS.md belum ditemukan di checkout
ini. Bukti lama dan konteks sebelumnya tersimpan dalam arsip dokumentasi. Langkah berikutnya menghubungkan receipt Biznet terbaru
ke status lokal, lalu menutup blocker yang terverifikasi.
