# Trend Following Daily Pullback

## Premis

Saat tren harian berlangsung, harga bisa bergerak sementara melawan arah tren
sebelum melanjutkan pergerakannya. Model ini menguji apakah menunggu pullback
meningkatkan hasil bersih per peluang breakout dan apakah VAH membantu memilih
pullback yang layak diambil.

## Aturan ITER-001

XAUUSDT Binance USDⓈ-M, long, candle 1D UTC yang sudah ditutup. Gunakan
[Closed Candle Context](../../../utils/closed_candle_context.py) dan EMA
close 20 hari dengan seed SMA. D0 adalah setiap hari ketika close di atas
EMA 20, EMA 20 lebih tinggi daripada lima hari sebelumnya, dan close
melampaui high tertinggi 20 hari sebelum D0. Simpan high tersebut sebagai
level breakout. Ketiga versi memakai peluang D0 yang sama.

- **A** masuk setelah D0. Stop di low D0 dikurangi 0,01 USDT.
- **B** menunggu D1–D3. Masuk setelah candle dengan low ≤ level breakout
  dan close > level breakout.
- **C** memakai syarat B dan low ≤ VAH pada candle yang sama. VAH adalah
  batas atas value area 70% dari Volume Profile 50 bin berbobot kuantitas
  transaksi pada 20 hari sebelum D0. Level ini tetap selama menunggu.
  C boleh menunggu sampai D3 walaupun B sudah masuk.
- Untuk B dan C, close di bawah level breakout membatalkan setup. Close
  tepat pada level belum mengonfirmasi. Stop di low terendah sejak D1
  sampai konfirmasi dikurangi 0,01 USDT.
- Setiap versi punya akun sendiri dan maksimal satu posisi. Jika beberapa
  setup memicu pada hari yang sama, prioritaskan D0 tertua. Sinyal saat
  posisi masih terbuka diblokir, termasuk saat keputusan keluar pada hari
  yang sama. Lewati entry jika harga transaksi pertama sudah di bawah atau
  tepat pada stop, atau stop tidak positif.
- Entry pada transaksi pertama setelah penutupan candle sinyal. Stop
  menggunakan transaksi berikutnya setelah harga menyentuh atau menembus
  stop. Selain itu, keluar pada transaksi pertama setelah close harian
  di bawah EMA 20. Stop yang sudah terpicu mendapat prioritas.
  Posisi terbuka di akhir data dicatat sebagai tersensor.

## Observe XAUUSDT

Gunakan [strategy.py](strategy.py) dengan [konfigurasi](observe_xauusdt.json)
melalui runner global. Risiko tetap 10 USDT per transaksi, biaya 4 bps per
sisi. Periode pengembangan 1 Januari sampai 1 Oktober 2026 eksklusif,
dengan data awal sejak 12 Desember 2025 untuk pemanasan. Sinyal pertama
baru bisa muncul 5 Januari setelah EMA dan slope siap. Snapshot menyertakan
transaksi batas dan memeriksa urutan ID. Oktober berada di luar periode
ini agar ada transaksi setelah batas akhir. Pemilihan berdasarkan hasil
merupakan Selection.

Jalankan blok berikut di PowerShell. Setiap pemanggilan membuat direktori
baru berisi snapshot, cache, dan hasil Observe.

```powershell
Set-Location 'C:\Users\adjop\Projects\golden-goose-project'
$py = '.\.venv\Scripts\python.exe'
$model = 'model_development\models\trend_following_daily_pullback'
$run = "$model\runs\XAUUSDT_$(Get-Date -Format yyyyMMdd_HHmmss)"
$source = "$run\XAUUSDT-aggTrades-snapshot.parquet"
New-Item -ItemType Directory -Path $run -ErrorAction Stop | Out-Null

@'
from pathlib import Path
import sys
from utils.dataset_store import local_root, local_parts, local_window_parts, local_snapshot, utc_ms
root = local_root()
asset = dict(venue="binance", product="usd-m", symbol="XAUUSDT", segment="main")
start = utc_ms("2025-12-12T00:00:00Z")
end = utc_ms("2026-10-01T00:00:00Z")
parts = local_window_parts(local_parts(root, asset), start, end)
print(local_snapshot(root, parts, start, end, Path(sys.argv[1])))
'@ | & $py -B - $source
if ($LASTEXITCODE -ne 0) { throw 'Snapshot XAUUSDT gagal' }

& $py -B model_development\phase_1\observe.py --batch --model "$model\strategy.py" `
  --grid-file "$model\observe_xauusdt.json" --input $source --cache-dir "$run\cache" `
  --start 2026-01-01 --end 2026-10-01 --risk 10 --entry-fee-bps 4 --exit-fee-bps 4 `
  --venue binance-usd-m --iteration ITER-001 --inspection-status development --output "$run\observe"
if ($LASTEXITCODE -ne 0) { throw 'Observe gagal' }
(Get-Content "$run\observe\run.json" -Raw | ConvertFrom-Json).jobs[0].diagnostics.per_breakout | ConvertTo-Json
```

Baca `observe/run.json` pada `jobs[0].diagnostics`. `opportunities` memuat
status tiap versi untuk setiap D0. `per_breakout` merangkum gross dan net R
rata-rata per peluang. Gunakan penyebut yang sama untuk ketiga versi.
Peluang tanpa transaksi bernilai nol. Keluarkan seluruh D0 dari pembanding
jika salah satu versi masih menunggu atau posisinya tersensor. Periksa
`comparable_breakouts`, jumlah transaksi dan alasan keluar bersama
`observe/trades.parquet`. Premis melemah bila B gagal memperbaiki net R
per peluang dibanding A. Nilai tambahan VAH diukur dari C dibanding B.

## Riwayat riset

### ITER-001 — 2026-12-25

Premis awal tanpa parent. Pengguna memilih pengujian A, B dan C pada XAUUSDT.
Aturan dan konfigurasi di atas sudah diimplementasikan. Runner mencatat hash
kode, konfigurasi, sumber dan fold di receipt. Uji sintetis mencakup urutan
entry, VAH, stop, keluar EMA, biaya dan prioritas stop pada batas hari.
Observe XAUUSDT selesai pada [run 160203](runs/XAUUSDT_20261225_160203/observe/run.json).
Ada 18 peluang sebanding dan 9 transaksi tertutup. Gross/net R per peluang
untuk A 0,1840/0,1737, B −0,2225/−0,2477 dan C −0,0556/−0,0563.
Belum ada checkpoint. Tinjau ketiga versi sebelum memilih iterasi lanjutan.

Run dipindahkan utuh ke `runs/` atas arahan pengguna. Hash 17 file cocok
sebelum publikasi ulang analisis turunan. Pointer awal disimpan sebagai
`analysis/original-location.json`. Path absolut dalam receipt dan command
historis merekam lokasi awal.

### Diagnosis jarak pullback — 2026-12-25

[Pengukuran 18 peluang](runs/XAUUSDT_20261225_160203_atr14_20261225_093127/jarak_pullback.csv) memakai cache 1m terverifikasi dari run
160203 dan ATR Wilder 14 harian pada penutupan D0. Jarak ialah selisih
low terhadap level breakout dibagi ATR, dengan nilai minimum nol bila
level tersentuh. Ukur seluruh D1–D3 dan, secara terpisah, hari dengan
close di atas level sebelum pembatalan pertama. Sembilan peluang menyentuh
level, tujuh memenuhi syarat B sebelum blok posisi. Toleransi 0,15 dan
0,30 ATR memberi 11 dan 14 peluang yang memenuhi syarat. Ini diagnosis
pengembangan. Pengujian P&L dengan toleransi baru memerlukan Observe baru.

### ITER-002 — 2026-12-25

Parent ITER-001. Pengguna memilih pengujian B saja untuk mengukur apakah
pullback yang berhenti sedikit di atas level breakout memperbaiki net R
per peluang. Gunakan [strategy.py](strategy.py) dan
[grid B](observe_xauusdt_b_atr.json) dengan `pullback_tolerance_atr` 0,
0,15 dan 0,30. Setiap nilai memiliki akun independen. Gunakan ATR Wilder
14 hari yang dibekukan saat D0 tutup. Pada D1–D3, low harus ≤ level
breakout + toleransi × ATR D0 dan close harus > level breakout. Close
di bawah level membatalkan setup. Toleransi nol menguji aturan B awal.
Stop tetap di bawah low terendah sejak D1 sampai konfirmasi. Gunakan
aturan keluar, risiko 10 USDT dan biaya 4 bps per sisi dari ITER-001.

Bandingkan jumlah transaksi, blok posisi, gross dan net R per peluang.
Pastikan penyebut sama sebelum membandingkan. Bila ada posisi tersensor
atau jendela belum selesai, gunakan irisan D0 yang lengkap pada ketiga
konfigurasi. Pengukuran sebelumnya memprediksi 7, 11 dan 14 sinyal
sebelum blok posisi. Belum ada checkpoint.
Gunakan [snapshot ITER-001](runs/XAUUSDT_20261225_160203/XAUUSDT-aggTrades-snapshot.parquet)
untuk jendela pengembangan yang sama. Cache pertama dibuat di `runs/cache`
karena snapshot telah berpindah lokasi. Runner mencatat konfigurasi, hash,
fold dan hasil masing-masing job.

#### Observe XAUUSDT B dengan toleransi ATR

```powershell
Set-Location 'C:\Users\adjop\Projects\golden-goose-project'
$model = 'model_development\models\trend_following_daily_pullback'
$source = "$model\runs\XAUUSDT_20261225_160203\XAUUSDT-aggTrades-snapshot.parquet"
$run = "$model\runs\XAUUSDT_B_ATR_$(Get-Date -Format yyyyMMdd_HHmmss)"

& .\.venv\Scripts\python.exe -B model_development\phase_1\observe.py --batch `
  --model "$model\strategy.py" --grid-file "$model\observe_xauusdt_b_atr.json" `
  --input $source --cache-dir "$model\runs\cache" --output $run `
  --start 2026-01-01 --end 2026-10-01 --risk 10 --entry-fee-bps 4 --exit-fee-bps 4 `
  --venue binance-usd-m --iteration ITER-002 --inspection-status development
if ($LASTEXITCODE -ne 0) { throw 'Observe gagal' }

(Get-Content "$run\run.json" -Raw | ConvertFrom-Json).jobs | ForEach-Object {
  [pscustomobject]@{
    ATR = $_.configuration.pullback_tolerance_atr
    Trades = $_.counts.closed_trades
    Blok = $_.counts.position_blocks
    Peluang = $_.diagnostics.comparable_breakouts
    GrossR_per_peluang = $_.diagnostics.per_breakout.B.gross_R
    NetR_per_peluang = $_.diagnostics.per_breakout.B.net_R
  }
} | Format-Table -AutoSize
$run
```

#### Hasil ITER-002

[Run 163709](runs/XAUUSDT_B_ATR_20261225_163709/run.json) selesai dengan
18 peluang sebanding dan tanpa posisi terbuka. Empat transaksi B nol cocok
dengan ITER-001. Hasil Januari–September 2026 dalam R.

| Toleransi ATR | Transaksi | Blok | Gross R | Net R | Net R per peluang |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 4 | 3 | −4,0043 | −4,4582 | −0,2477 |
| 0,15 | 4 | 7 | −2,3536 | −2,7009 | −0,1501 |
| 0,30 | 5 | 9 | +20,2044 | +19,4107 | +1,0784 |

Pada 0,30, breakout 18 Januari menghasilkan +22,1944R net. Empat transaksi
lain berjumlah −2,7837R. Ini pengukuran konsentrasi hasil pada ledger yang
sama. Tinjau ketergantungan pada transaksi tersebut sebelum memilih parameter.
