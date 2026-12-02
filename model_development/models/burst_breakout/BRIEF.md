# BRIEF — Burst Breakout

Snapshot hidup model untuk onboarding sesi cepat. Baca
[standar variasi dan catatan riset](../README.md) untuk iterasi Burst Breakout,
dan [katalog Burst Breakout](../../../docs/catalogue/burst_breakout.json) untuk
field dan opsi runner.

## Status
- **Research:** aktif (155 run). Keluarga variasi terstandarisasi v1 (2026-11-18).
- **Live (3):** HYPEUSDT (B 16H 3m/12m RM-E48 P1, initiative 1.5×),
  INJUSDT (B 24H 5m/10m RM-E48 P15), UNIUSDC (B 12H 1m/5m RM-A48 P10).
  The 2026-11-30 live policy disables new ADD and retains recovery for prior
  ADD orders. Capital addition is still a selectable research variation. See
  [live status and rollout evidence](../../../HANDOFF.md).
- **Prepared & disarmed (1):** XAUUSDT (B 24H static-OR 5m/10m, P90 stop, EMA200
  1H slope, 7D VWAP, RM-A48, 0.5%/0.75%). Tidak ada di portfolio/feeds/notifier.

## Checkpoint / iterasi kunci
- `breakout_kontol_cp001_a/b` — checkpoint lama; `strategy_path` di
  checkpoint.json menunjuk path lama yang sudah tidak ada (jangan di-resume).
- 2026-11-21: iterasi `price_persistence` + `xau_top50_sizing_persistence_grid`
  (200 job) dan `static_or_persistence` + grid 150 job (semua baseline sizing,
  replay pasar belum dijalankan — persiapan synthetic saja).

## Bukti inti
- CP001-A HYPEUSDT (2025-10→2026-10): 154 trade, +0.2223 R/trade, PF 1.42,
  equity 1371.8 dari 1000, 4/5 kuartal positif.
- CP001-B: 216 trade, +0.1259 R/trade, PF 1.23, equity 1275.2, 3/5 positif.

## Terbuka / pending
- Parity GUI↔runner (desain 2026-11-19) belum selesai.
- Grid XAU top50 (200 + 150 job) belum di-replay pasar — menunggu keputusan user.
- "Generic sizing compatibility" masih perlu implementasi/validasi penuh.

## Next (disarankan)
Jalankan replay pasar grid XAU (atas keputusan user), atau selesaikan parity
GUI↔runner dari katalog v1.
