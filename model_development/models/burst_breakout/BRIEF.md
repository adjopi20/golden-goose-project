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
- **Prepared & disarmed (2):** XAUUSDT (B 24H static-OR 5m/10m, P90 stop, EMA200
  1H slope, 7D VWAP, RM-A48, 0.5%/0.75%) dan ZECUSDC M1 baseline (CHECKPOINT-002,
  B24H/Static5m10m/RM-E24H/POC/1%). Keduanya belum di portfolio/feeds/notifier.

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

## ZECUSDC — pilihan pengguna dan uji sizing

- Pengguna memilih M1: B, profil24H, 5m/10m Static, RM-E24H, POC, both, daily1x,
  tanpa Next Gate/filter/sizing. Sumber: runs/zecusdc_top5_geometric_20261228_002952_7400106,
  job ZECUSDC_aad915e3479316d7. Periode2025-11-20 sampai2026-10-30;
  equity1000USDC, risk1%, fee4bps/sisi, leverage5x. Hasil189 trade,
  net+755,34USDC/+75,53%, DD closed5,26%, PF uang1,729, WR47,62%, maxLS4.
- Uji berikutnya mempertahankan entry/exit dan mengubah position_sizing saja:
  baseline, initiative_1p5, add_at_2r, initiative_1p5_add_at_2r. Initiative tanpa
  exhaustion menaikkan risk1% menjadi1,5%. ADD tetap retracement-limit+2R,
  maksimum80% kuantitas dan risiko awal, mengikuti stop aktif serta kapasitas.
- Hasil run pemilik zecusdc_m1_sizing_20261228_004822_128371 complete empat job,
  masing-masing189 trade/WR47,62%. Return/DD closed: baseline75,53%/5,26%,
  initiative86,52%/6,56%, ADD102,05%/7,59%, gabungan118,84%/9,25%.
  Setelah diagnostik, pemilik membekukan **M1 baseline tanpa sizing tambahan**;
  bukan varian gabungan/merah. CHECKPOINT-002 mengabadikan pilihan ini.
- Puncak gabungan2411,31USDC pada29Sep UTC lalu akhir2188,37. Oktober20 trade,
  13 loss; tiga ADD rugi net68,09USDC mengurangi profit trade awal. Terminal
  drawdown belum pulih. Initiative boosted62 trade: mean baseline0,222R
  versus0,354R pada127 lainnya. Boost62:29 menang/33 kalah (46,77%);
  tanpa boost127:61/66 (48,03%). Semua varian mempunyai51 losing streak,
  median2/max4. Mean loss relatif equity entry0,784% baseline/ADD versus0,918%
  initiative/gabungan; worst loss1,114% versus1,671%.
- Diagnostik sizing pada analysis/sizing-diagnostics-20261227T180617170110Z/results.json:
  reuse Phase3 circular-calendar blocks7hari,10.000 draw, seed1729, ledger tetap.
  CI95% selisih mean baseline R boosted-minus-other -0,578..+0,349R;
  selisih WR -15,93..+13,65pp. Uplift profit dan perbedaan return bootstrap
  belum terpisah jelas dari nol; keempat model tetap memakai konfirmasi flow.
  Kontrol Observe M1-equivalent tanpa flow248 trade/+43,33R versus M1
  189/+58,73R memberi indikasi manfaat paket konfirmasi, bukan isolasi causal
  order flow. Hasil bersifat development/conditional, belum bukti OOS.

### Freeze M1 baseline dan paket operasional

CHECKPOINT-002: [checkpoint](checkpoints/checkpoint_002_zecusdc_m1.json),
[index](checkpoints/index.json). Source riset dipertahankan byte-identik pada
archive/pinned_sources/7b65541c8b39e8536c61fd99e8a4d1c27a6ddd37f87d5c88546d41cd21921144/strategy.py.
Legacy CP001-A/B tidak diubah. Evidence pilihan tetap development, bukan OOS.

Paket live: live_trading/live_model/burst_breakout/zecusdc, ID
burst_zecusdc_24h_b_5m10m_rm_e24_baseline. Pinned shared engine v19;
risiko1% equity alokasi berjalan, tanpa initiative boost/ADD/filter tambahan.
RM-E:10% di1R, stop POC sampai2R, lalu lock1R/2R/4R pada2R/4R/8R;
sisa keluar24H dari first actual entry fill. Adapter lokal mengikat deadline
24H tanpa mengubah engine/shared paket existing yang memakai48H. Native fills,
rounding/latency dan fee/funding live berbeda dari replay next-print.

Default tetap disarmed. Worker persiapan, private GET-only preflight dan live
manual kini tersedia dengan guard eksternal/ACK/UID/main-peer coordination.
Pemilik memilih akun utama,100USDC, isolated/auto-add OFF,1% equity jurnal ZEC
sendiri. No initiative/ADD. Frozen research/checkpoint dan engine v19 utuh.

Docker Desktop dinyalakan sesuai instruksi; image awal620afad lulus367 tes/1
skip dan smoke JetStream sintetis lengkap (restart, broker outage/recovery,
writer lease, notifier read-only, nol order/fill/funding). Rilis live-capable
berikutnya harus dipublikasikan/build/dites dari exact commit juga. Rujuk
[live runbook](../../../live_trading/deploy/ZECUSDC_M1.md). Actual main UID,
peer registry existing, wallet/venue dan API masih belum diaudit; tidak ada
production deployment, aktivasi, private Binance request atau Telegram delivery.
