# BRIEF — Mean Reversion by Volume Profile (BNB / INJ / LTC)

Snapshot hidup untuk onboarding cepat. Sejarah/aturan:
`model_development/models/mean_reversion_by_volume_profile/README.md` +
`ARTIFACTS.md` (v01–v33).

## Status
- **LTCUSDC CHECKPOINT-005 (2026-12-21), current:** owner selected LTCUSDC_0002.
  Outside-inclusive/favored/first_touch/on_setup, min1%, RR1, retry60min,1x.
  Observe120trades/net27.8024R/WR62.50%/PF1.7300/DD2.4095R/loss streak3/4bps.
  Contract `checkpoints/checkpoint_005_ltcusdc.json`. Live100USDC/1.2%/4bps/5x,
  local `live_trading/live_model/mean_reversion_by_volume_profile/ltcusdc/`.
  Supersedes v31; historical evidence retained. Both LTC005 and BNB003 use
  v19 CoordinatedAccount, 102USDC physical wallet accepted by owner and
  100USDC independent journals each. Server reported matching sub-account and
  journals. ISOLATED settings, disarmed collector/worker rollout, warm-up,
  broker preflight and separately approved arming pending. See
  [Daily MR runbook](../../../live_trading/deploy/DAILY_MEAN_REVERSION.md).
- **BNBUSDC CHECKPOINT-003 (2026-12-20), current selection:** RR1.2/retry On/1x,
  distance>=2% AND TP/ATR14_1H>=2. Source jobBNBUSDC_0003 in071414 run.
  Research94trades, net15.246557R, WR57.4468%, PF(R)1.598312, DD4.752989%,
  loss streak4 with1000USDC/1% risk/4bps. Contract `checkpoints/checkpoint_003_bnbusdc.json`.
  Owner-approved live100USDC/1.2% risk/4bps/max5 leverage, fresh dedicated journal.
  Local package is live_trading/live_model/mean_reversion_by_volume_profile/bnbusdc.
  Account activation, broker preflight, bootstrap conformance and deployment pending.
- **ITER-002 (2026-12-19):** maintained source is now `strategy.py`.
  GUI/Observe/Backtest support retry after filter rejection with60min cooldown,
  inside-VA rearm, and1x/2x/4x NY-session quotas.4x halts after two consecutive
  net losses. No cooldown after exit. TP/ATR>=2 is supported. New market run
  pending. Checkpoints are indexed under `checkpoints/`; legacy root files and
  pinned sources are hash-inventoried under `archive/`. Historical directories
  and result identities retain their original evidence.
- **INJUSDT CHECKPOINT-004 (current, 2026-12-20):** owner chose 0025, inside/favored/
  first_touch/next_print, RR1.2, 1x, retry Off, all optional filters Off.
  Backtest505trade/net44.333656R/return51.24015%/closedDD11.4274%/loss streak6,
  with1000USDT/1% risk/5bps. Active contract `checkpoints/checkpoint_004_injusdt.json`.
  Local live package uses100USDT/1% risk/5bps/max5 leverage. Distinct UID from
  existing Burst INJ is required. Native execution and registry verified offline.
  Full account/venue/bootstrapped feed checks, publication and activation pending.
- Historical INJ001 and BNB002 remain in the checkpoint index as superseded selections.
- **Research GUI ITER-001 (2026-12-19):** optional max fee/R, max fee/TP,
  TP/Wilder ATR(14) 1H and EMA200 1H endpoint over 200 points (lag199h).
  All default Off, shared Observe/Backtest gates. Rules at the top of README.
  Observe evidence and subsequent Backtests are indexed in the model README.
- **Historical research:** v31 `baseline_intersection`; v32 = sizing Kelly/MC;
  v33 = forward paper (fill/exit/risk berbeda).
- **Paper:** `paper_v33` (LTCUSDC, 2.5% risk, 10,000 USDC, 5× cap, 4 bps/side)
  di host lama 157.230.244.232 (compose `mr-ltcusdc-paper`, service `ltc-paper`).

## Logika v31 (intersection)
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
- Live CP005: native limit POC penuh, stop mirror, exit next NY open.
  Feed bootstrap/parity + broker audit sebelum arm; aktivasi butuh otorisasi.

## Next (disarankan)
LTC005, INJ004 and BNB003 local packages await account-specific preflight, feed bootstrap
verification and approved exact-commit publication/deployment.

Verifikasi account UID/symbol ownership + preflight untuk live package, atau
putuskan dulu penanganan gap bukti v33.
