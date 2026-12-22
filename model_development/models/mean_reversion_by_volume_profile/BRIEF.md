# BRIEF — Mean Reversion by Volume Profile (LTC)

Snapshot hidup untuk onboarding cepat. Sejarah/aturan:
`model_development/models/mean_reversion_by_volume_profile/README.md` +
`ARTIFACTS.md` (v01–v33).

## Status
- **Active BNB003 / LTC005:** frozen selections in `checkpoints/index.json`. BNB RR1.2, min2% and >=2 ATR; LTC RR1, min1%, outside-inclusive/favored. Both retry60min, one entry/session.
  v19 CoordinatedAccount, 102USDC physical wallet accepted by owner, independent100USDC journals/1.2%/4bps/5x max. Server reported matching sub-account and journals. ISOLATED broker settings, disarmed collector/worker rollout, warm-up, preflight and separately approved arming pending. [Daily MR runbook](../../../live_trading/deploy/DAILY_MEAN_REVERSION.md). Historical v31 superseded.

- **Historical research:** v31 `baseline_intersection`; v32 = sizing Kelly/MC;
  v33 = forward paper (fill/exit/risk berbeda).
- **Paper:** `paper_v33` (LTCUSDC, 2.5% risk, 10,000 USDC, 5× cap, 4 bps/side)
  di host lama 157.230.244.232 (compose `mr-ltcusdc-paper`, service `ltc-paper`).

## Logika historis v31 (intersection)
Profil 09:30→09:30 NY (50 bin, 70% VA). Open vs POC menentukan arah (long di
VAL / short di VAH). TP = POC beku; SL simetris 1:1. D = jarak entry→POC ≥ 1%;
L = open NY strictly di luar [VAL,VAH]. Intersection = D AND L. Satu trade per
periode profil; time exit sebelum 09:30 NY berikutnya.

## Bukti inti
- v31 LTCUSDC intersection (2024-04→2026-09): 116 trade, **+12.44% compounded**,
  DD closed-equity 1.21%, PF(R) 1.61. LTCUSDT intersection: **−10.81%**.
- paper_v33 mengklaim "historical +75.43%" tetapi **tidak mewarisi profitabilitas
  v31** (fill/exit/risk berbeda).

## Terbuka / pending
- Gap bukti v33 vs v31 belum tuntas.
- Live package: new order semantics (limit POC penuh, stop mirror, exit next NY
  open) berbeda dari paper v33 & replay v31 — perlu implementasi/parity + broker
  audit sebelum arm. Aktivasi butuh otorisasi eksplisit.

## Next (disarankan)
Verifikasi account UID/symbol ownership + preflight untuk live package, atau
putuskan dulu penanganan gap bukti v33.
