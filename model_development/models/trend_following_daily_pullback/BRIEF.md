# Trend Following Daily Pullback

**ITER-002** selesai [Observe B](RULES.md#observe-xauusdt-b-dengan-toleransi-atr)
dengan [grid toleransi](observe_xauusdt_b_atr.json) 0, 0,15 dan 0,30 ATR14 D0.
[Run 163709](runs/XAUUSDT_B_ATR_20261225_163709/run.json) menghasilkan
−4,4582R, −2,7009R dan +19,4107R. Hasil 0,30 bergantung pada satu transaksi
+22,1944R. Belum ada checkpoint.

**ITER-001** selesai Observe XAUUSDT Binance USDⓈ-M. Long 1D UTC,
A breakout langsung, B pullback ke level breakout, C pullback dengan VAH.
Satu [script](strategy.py) dan [konfigurasi](observe_xauusdt.json) untuk
tiga akun independen.

[Run Januari–September 2026](runs/XAUUSDT_20261225_160203/observe/run.json)
memuat 18 peluang dan 9 transaksi tertutup. Tinjau gross/net R per breakout,
peluang terlewat dan transaksi di ledger. [Command PowerShell](RULES.md#observe-xauusdt)
untuk run baru memakai folder `runs/` model ini.

[Diagnosis jarak ATR14](runs/XAUUSDT_20261225_160203_atr14_20261225_093127/jarak_pullback.csv) menunjukkan 7 peluang B pada
sentuhan persis, 11 pada 0,15 ATR dan 14 pada 0,30 ATR sebelum blok posisi.
ITER-002 mengonfirmasi jumlah sinyal sebelum blok posisi.
