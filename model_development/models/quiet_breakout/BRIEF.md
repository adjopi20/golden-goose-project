# BRIEF — Quiet Breakout

Snapshot hidup untuk onboarding cepat. Sejarah/aturan:
`model_development/models/quiet_breakout/README.md` (katalog A–F).

## Status
- **Research:** aktif (109 run). Katalog variasi A–F (279 kombinasi/aset; grid D
  harian ditunda).
- **Live (4):** HYPEUSDT Stable, HYPEUSDT Tail Dependent, ETHUSDC Stable,
  UNIUSDC Stable (+ addition) — lihat `live_trading/README.md` untuk policy tiap
  varian (tag `stabil`, `tail_dependent`, `position_addition`).

## Logika inti
Ekspansi bertahap yang tidak lolos dual-P85 Burst: close 1H menembus rentang
penuh profil (open di dalam/pada batas), breakout volume ≥ P75, konfirmasi flow
statis (1m/5m, 3m/12m, 5m/10m), stop POC, RM-A/D/E + tangga lipat, exit 24H/48H.
Varian E = cap jarak POC P85; F = efisiensi jalur P15; live UNI/HYPE memakai P85
stop-distance + P5 path + initiative 1.5×.

## Bukti inti
- README **tidak memuat agregat P&L/WR/PF** (cacat dokumentasi). Hanya angka
  live README: UNI + addition 4/5 kuartal positif di replay development.

## Terbuka / pending
- Dokumentasikan hasil replay tiap varian live (saat ini kosong).
- Cross-asset 1H (UNI/AAVE/BTC/ETH/INJ) belum dilaporkan; D ditunda.
- Sinkronkan katalog (belum ada `docs/catalogue/quiet_breakout.json`).

## Next (disarankan)
Buat katalog quiet_breakout + catat bukti replay varian live ke README.
