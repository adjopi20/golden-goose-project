# Trend Following Weekly

## Identitas dan ruang lingkup

- Family: `trend_following_weekly`.
- Aset awal pilihan pengguna: **BTCUSDC**.
- Candle acuan pilihan pengguna: **daily (1D)**.
- Pasar pilihan pengguna: **Binance USDⓈ-M futures, long dan short**.
- Volume profile rolling atau anchored berbasis kejadian, bisa lebih dari
  seminggu. Anchor bertahan sampai konteksnya invalid; tidak reset kalender.
- Status: **ITER-003**, konsolidasi adaptif C selesai Observe seluruh histori
  4Jan2024–29Nov2026. ITER-002 tetap baseline historis. Belum ada
  checkpoint atau Phase 2 terverifikasi.
- Sumber keputusan dan iterasi model dipelihara di dokumen ini.

## Premis awal

Meneliti apakah kelanjutan tren BTCUSDC pada candle daily, dengan konteks
volume profile sepanjang satu minggu atau lebih, dapat menjadi dasar strategi
trend following setelah biaya. Ini hipotesis awal, belum merupakan temuan
dari data. Uji apakah konfirmasi harga dan perpindahan distribusi volume dapat
mengurangi breakout gagal, serta apakah konteks tren panjang menambah manfaat
setelah memperhitungkan keterlambatan dan peluang yang dilewatkan.

## Aturan aktif ITER-003 — konsolidasi adaptif

Grid [observe_btcusdc_adaptive.json](observe_btcusdc_adaptive.json) memakai
`context_mode=adaptive`, varian **C saja**, long/short, dua akun independen:
rolling dan anchored. Pengguna memilih tanpa filter tren panjang tambahan;
HMM ditunda. SL, aturan fill dan exit C tetap memakai implementasi yang sama.

Pada setiap penutupan daily, periksa semua suffix sepanjang3–10 candle selesai.
ATR referensi = ATR14 pada candle **sebelum awal suffix**, lalu bekukan sebagai
skala kandidat. Suffix valid jika:

| Syarat | Nilai |
| --- | --- |
| Rata-rata TR / ATR referensi | ≤0,75 |
| TR maksimum satu candle / ATR referensi | ≤1,00 |
| Overlap harga bersama / lebar keseluruhan suffix | ≥0,25 |

Overlap = `max(0,min(high)-max(low))/(max(high)-min(low))`. Lebar nol belum
eligible. Gunakan true range dan Wilder ATR dari indikator research bersama.
Pilih suffix valid **terpanjang** yang awalnya lebih baru dari anchor konteks
sebelumnya. Tidak memakai efficiency gate0,30 atau cooldown14 hari.

Anchor di awal suffix terpilih, tetapi waktu pengenalan baru pada close candle
terakhirnya. Candle pengenalan adalah bagian base, tidak sekaligus menjadi D0
breakout. High/low base dibekukan; keputusan berikutnya memeriksa close di luar
tepi base +/−0,10 ATR14 sebelum D0. ATR pembanding konsolidasi berbeda dari ATR
D0 untuk buffer breakout/SL; rumus buffer SL C tidak diganti.

Profil anchored menghimpun raw qty sejak anchor base. Rolling memakai maksimum
7 hari sebelum D0, **dipotong ke awal base** jika base lebih muda, sehingga
volume tren sebelum base tidak ikut. Batas breakout adalah high/low base,
sedangkan VAH/VAL dan POC tetap dari profil qty existing. Profil D0 mengecualikan
candle D0 dan dibekukan sepanjang konfirmasi. Syarat C tetap dua close di luar
ambang, ≥50% qty D0–konfirmasi di luar frozen VAH/VAL, dan seluruh bin POC
periode konfirmasi di luar batas value tersebut.

Prioritas lifecycle: setelah pengenalan, periksa breakout lebih dahulu. Saat
belum ada breakout valid, base berakhir jika mean TR3 candle terakhir > ATR
referensi base. Percobaan breakout yang gagal mempertahankan base hanya jika
mean TR3 masih ≤ATR referensi tersebut. Konfirmasi harga yang berhasil selalu
mengakhiri konteks, termasuk saat filter volume menolak trade. Setelah release,
anchor berikutnya wajib maju minimal satu candle dari awal anchor lama; boleh
menggunakan suffix yang sudah tersedia saat itu, tanpa menunggu14 candle baru.
Tidak membuka percobaan lain pada candle release yang sama.

Pencarian base tidak bergantung pada hasil trade dan boleh berlangsung saat
posisi lama terbuka. Satu posisi per akun tetap berlaku; setup berikutnya dapat
terblokir posisi, bukan digabung atau menjadi ADD. Tidak ada perubahan arah
otomatis setelah loss, trailing stop, TP atau force-close terminal.

### Data dan readiness dari awal dataset

Tanggal laporan dapat mulai pada hari data pertama. Candle sumber pertama yang
parsial dikecualikan. Adapter membaca prehistory tersedia, lalu menunggu fitur
yang diperlukan; kekurangan warm-up saja tidak menggagalkan run. ATR kandidat
dan channel exit harus siap sebelum base eligible. C tidak menunggu EMA50;
varian T existing menunggu EMA/slope dan mencatat `trend_not_ready` jika belum.
Indikator tidak diisi nol/forward-fill dan seed/periode tidak dipendekkan.

Coverage yang benar-benar di luar sumber dan pelanggaran ID/gap tetap error.
Run pendek boleh complete dengan nol trade dan analisis shared lengkap. Jadwal
keputusan hanya memakai daily selesai; cutoff tetap eksklusif. Grid, snapshot,
cache, status dan hasil wajib berada di `runs/` model. Tidak ada GUI registration
atau dukungan Phase 2 yang ditambahkan dalam unit ini.

## Baseline ITER-002 — context_mode=fixed_range

Implementasi tunggal [strategy.py](strategy.py), konfigurasi pembanding
[observe_btcusdc.json](observe_btcusdc.json), definisi parameter di
[katalog](../../../docs/catalogue/trend_following_weekly.json).
Angka di bawah adalah default riset awal yang ditetapkan untuk menerjemahkan
premis menjadi mekanisme yang dapat diuji; belum merupakan pilihan berbasis hasil.

| Bagian | Aturan default |
| --- | --- |
| Candle | Base, indikator dan keputusan 1D, penutupan 00:00 UTC |
| Range | 14 candle sebelum D0; efisiensi ≤0,30 dan lebar >0 sampai 6 ATR14 |
| Rolling | Raw qty pada 7 hari selesai sebelum candle percobaan breakout |
| Anchored | Raw qty sejak awal range yang terdeteksi sampai sebelum candle percobaan |
| Profile | Builder basic existing, 50 bin relatif, value area 70%, bobot base BTC |
| Percobaan long | Close D0 > high profil + 0,10 ATR14 sebelum D0 |
| Percobaan short | Close D0 < low profil − 0,10 ATR14 sebelum D0 |
| Konfirmasi harga | Dua close berturut-turut di luar ambang D0, termasuk D0 |
| Konfirmasi volume | ≥50% qty D0–konfirmasi di luar frozen VAH untuk long / VAL untuk short |
| Perpindahan value | Seluruh bin POC profil D0–konfirmasi berada di atas frozen VAH / di bawah frozen VAL |
| Filter tren panjang | Long: close > EMA50 dan EMA50 > EMA50 lima hari sebelumnya; short simetris |

Efisiensi range = `abs(close_terakhir-close_pertama) / sum(abs(perubahan_close))`
di dalam 14 candle tersebut; perjalanan nol bernilai nol. ATR menggunakan
Wilder research bersama; EMA memakai SMA seed, source close.

### Lifecycle range dan anchor

Saat belum ada konteks, periksa 14 candle **sebelum** D0. Jika lolos,
anchor ditempatkan pada awal range itu, tetapi baru diketahui pada keputusan
saat ini. Tidak ada sinyal yang dibuat mundur ke tanggal anchor.

Saat menunggu breakout, anchored terus memasukkan hari selesai sejak anchor;
rolling menggeser jendela 7 hari. Profil referensi mengecualikan D0.
Ketika close melampaui ambang, bekukan profil, high/low, VAH/VAL dan ATR.
Seluruh konfirmasi memakai level yang sama. Satu konteks hanya memiliki satu
percobaan aktif. Wick tanpa close melampaui ambang belum dihitung sebagai peluang.

Jika satu close berikutnya gagal bertahan di luar ambang, percobaan berakhir.
Anchor tetap aktif dan profil berikutnya menyertakan seluruh excursion gagal.
Tidak memulai percobaan berlawanan pada candle pembatalan yang sama.

Jika dua close mengonfirmasi keluar range, konteks berakhir, **termasuk jika
filter volume/tren menolak trade**. Konteks baru memerlukan 14 candle baru
yang seluruhnya berada setelah keputusan invalidasi dan kembali lolos syarat
range. Exit, stop-loss dan profit trade tidak mengubah lifecycle ini.

### Tiga akun pembanding untuk setiap jenis profil

- **B:** breakout langsung setelah close D0, tanpa filter konfirmasi atau EMA.
- **C:** konfirmasi harga, volume dan perpindahan value seperti tabel.
- **T:** seluruh aturan C ditambah filter tren panjang pada candle konfirmasi.

Grid berisi dua konfigurasi profil × tiga akun B/C/T = enam akun independen.
Satu posisi atau pending entry per akun, long dan short memakai akun yang sama.
Sinyal baru saat masih punya posisi dicatat sebagai position block dengan nol
P&L peluang tambahan. Posisi diperiksa sebelum print keputusan; tidak melakukan
exit dan reversal pada print yang sama.

### Entry, exit dan accounting

Keputusan hanya sesudah candle selesai dan tersedia melalui CandleContext.
Entry memakai print raw pertama yang tersedia sesudah penutupan. Jika fill
sudah kembali ke sisi tidak valid dari ambang atau stop salah sisi, batalkan
entry. Stop long = minimum dari low D0 sampai candle sinyal dan high profil
yang ditembus, dikurangi 0,10 ATR sebelum D0. Short simetris menggunakan
maximum high dan low profil ditambah buffer. Stop fixed setelah entry.

Exit penuh pada kejadian pertama menurut urutan shared runner:

- Initial stop: print menyentuh/melewati stop memicu exit; fill pada print
  berikutnya, termasuk aggTrade berikutnya dengan timestamp sama.
- Close kembali ke/dalam tepi high profil untuk long atau low profil untuk
  short: exit pada print berikut penutupan daily.
- Close long di bawah minimum low 10 candle sebelumnya, atau short di atas
  maximum high sebelumnya: exit pada print berikut penutupan daily.

Tidak ada TP, ADD, partial exit atau forced terminal close. Posisi terbuka
di akhir data tetap censored. Konfirmasi yang belum selesai juga incomplete.
Risk uang tetap diberikan lewat `--risk`; qty = risk / jarak fill ke stop.
Default runner 4 bps per filled side, dicatat terpisah gross/net. Ini Observe
fee-only: funding, slippage terukur, margin/liquidation dan geometric equity
belum dimodelkan oleh integrasi ini.

### Data, startup dan batas bukti

Masuk melalui `model_development/phase_1/observe.py --batch` dengan model dan
grid di atas, `--venue binance_usdm`, `--iteration ITER-002`,
`--inspection-status development`, tanggal midnight UTC dan risk uang eksplisit.
Adapter menerima cutoff harian (akhir eksklusif); perubahan parser27Des tidak
mengubah keputusan strategi. Run lama dan pin sumbernya tetap dipertahankan.
Pilih sumber BTCUSDC serta periode terlebih dahulu. Jangan menjalankan sebagai
Phase 2 atau menganggap hasil Observe sebagai hasil geometric.

Run ITER-002 yang selesai memakai warm-up penuh55 hari sebelum awal window.
Adapter terkini menunggu readiness jika prehistory kurang, sesuai kontrak
bersama; bukti boundary akhir tetap wajib. Candle
daily berasal dari cache shared; profil dari harga/qty raw, tanpa mengira
distribusi volume dari OHLC. Dukungan segmented-source belum diberikan.

Setiap run mulai dengan konteks kosong pada awal window; anchor lama dari
sebelum startup tidak direkonstruksi. Hasil dapat bergantung pada tanggal
startup dan seed EMA. Catat window/provenance dan periksa sensitivitas startup.
Bin profil dihitung ulang relatif terhadap rentang harganya; syarat seluruh
bin POC di luar value mengurangi sinyal perpindahan palsu akibat midpoint
bergeser, tetapi tetap perlu sensitivitas ukuran bin.

Semua keluaran, snapshot, cache dan tes berada di `runs/` model ini.
Runner menyimpan konfigurasi efektif, dependency hashes, status dan ledger.
Diagnostics menyimpan anchor beserta waktu pengenalan/reset, profil D0,
konfirmasi, penolakan, blok posisi dan gross/net per peluang lengkap bersama.
Peluang antarprofil dapat berbeda sehingga tidak otomatis merupakan pasangan.

Bandingkan net per peluang, gross/net per trade, jumlah transaksi, breakout
gagal, peluang ditolak, censoring dan kestabilan periode. Premis melemah bila
konfirmasi hanya mengurangi jumlah trade tanpa memperbaiki hasil per peluang
atau manfaatnya tidak bertahan lintas periode. Selection memakai rolling
8 bulan train / 2 validation maju 2 bulan; final OOS sesudah kandidat frozen.

## Command Observe BTCUSDC ITER-002

Disiapkan untuk dijalankan pemilik. Window development 2026-01-01 sampai
2026-11-01 eksklusif (Januari–Oktober); warm-up 55 hari mulai 2025-11-07.
Katalog aktif BTCUSDC yang diperiksa 2026-12-26 memakai segment
`oct-nov-2026-sequence`, tersedia Januari 2024–November 2026. Nama segment
tidak membatasi cakupan tanggal. Jangan glob seluruh folder karena revisi
historis Oktober ikut tersimpan. Coverage kontigu dan boundary tetap harus
lolos validasi snapshot/runner; listing katalog saja tidak membuktikannya.

```powershell
Set-Location 'C:\Users\adjop\Projects\golden-goose-project'
$py = '.\.venv\Scripts\python.exe'
$model = 'model_development\models\trend_following_weekly'
$run = "$model\runs\BTCUSDC_ITER002_$(Get-Date -Format yyyyMMdd_HHmmss_fff)"
$source = "$run\BTCUSDC-aggTrades-snapshot.parquet"
New-Item -ItemType Directory -Path $run -ErrorAction Stop | Out-Null

@'
from pathlib import Path
import sys
from utils.dataset_store import local_parts, local_window_parts, local_snapshot, utc_ms
root = Path("storage/datasets").resolve()
asset = dict(venue="binance", product="usd-m", symbol="BTCUSDC", segment="oct-nov-2026-sequence")
start = utc_ms("2025-11-07T00:00:00Z")
end = utc_ms("2026-11-01T00:00:00Z")
parts = local_window_parts(local_parts(root, asset), start, end)
print(local_snapshot(root, parts, start, end, Path(sys.argv[1])))
'@ | & $py -B - $source
if ($LASTEXITCODE -ne 0) { throw 'Snapshot BTCUSDC gagal; Observe belum dijalankan' }

& $py -B model_development\phase_1\observe.py --batch `
  --model "$model\strategy.py" --grid-file "$model\observe_btcusdc.json" `
  --input $source --cache-dir "$run\cache" --output "$run\observe" `
  --start 2026-01-01 --end 2026-11-01 --risk 10 `
  --entry-fee-bps 4 --exit-fee-bps 4 --venue binance-usd-m `
  --iteration ITER-002 --inspection-status development
if ($LASTEXITCODE -ne 0) { throw 'Observe BTCUSDC gagal; periksa output run' }
Write-Host "Hasil: $run\observe"
```

## ITER-001 — 2026-12-26

- Parent: tidak ada; inisialisasi family atas permintaan eksplisit pengguna.
- Perubahan: menetapkan nama `trend_following_weekly`, aset awal BTCUSDC dan
  lokasi model. Klarifikasi pengguna: candle daily dengan volume profile
  sepanjang satu minggu atau lebih; konstruksi profil dan aturan masih terbuka.
- Hipotesis: kelanjutan tren daily dalam konteks profil multi-hari layak
  dirumuskan untuk diuji; belum ada konfigurasi eksekusi yang ditetapkan.
- Identitas/evidence: spesifikasi awal di dokumen ini; belum ada script,
  konfigurasi runnable, dataset terpilih atau run. Status **not-run**.
- Keputusan: lanjutkan perumusan aturan. Belum ada CHECKPOINT yang dipilih.

## ITER-002 — 2026-12-26

- Parent: ITER-001. Pengguna meminta implementasi deterministik, memilih
  Binance USDⓈ-M long/short; menyetujui pembanding rolling dan event-anchored.
- Perubahan: satu script, grid dua profil dan B/C/T; default serta mekanisme
  aktif di atas. Anchor reset oleh konfirmasi struktural, bukan hasil trade.
- Hipotesis: konfirmasi harga/volume membantu membedakan percobaan keluar
  range yang gagal; EMA panjang diuji sebagai tambahan terpisah.
- Identitas/evidence: `strategy.py`, `observe_btcusdc.json` dan tes offline
  pada folder `tests/`; verifikasi meliputi future invariance, fill/fee,
  long/short, reset, value migration, censoring dan receipt shared runner.
  Market run pemilik 174911_427 selesai, bukti dan interpretasi di bawah.
  Belum ada CHECKPOINT.
- Keputusan berikutnya: bahas invalidasi anchor dan kontrol price-only;
  regime statistik masih usulan. Perubahan berdasarkan hasil adalah Selection.

### Hasil Observe ITER-002

[Laporan detail WIB](runs/BTCUSDC_ITER002_20261226_174911_427/reports/detail_20261227_083436_3aa8e9ce/REPORT.md)
menyimpan 46 closed trades lengkap, summary enam akun, periode max closed
drawdown/recovery, kurva closed net R, biaya/durasi, blok posisi dan rekonstruksi
entry enam posisi censored. Dibuat 27 Desember dari hasil existing; seluruh
angka headline direkonsiliasi ke shared analysis dan ledger tetap utuh.

[Run pemilik](runs/BTCUSDC_ITER002_20261226_174911_427/observe/run.json),
2026-01-01 sampai 2026-11-01 eksklusif. Fixed risk10 USDC, fee4bps/sisi,
warm-up penuh sejak 2025-11-07. Dua job complete, source kontinu dengan explicit
native-repair contract. Receipt/checkpoint terverifikasi; source strategy saat
analisis cocok dengan pin run. Verifikasi ini tidak mengaudit ulang seluruh raw.

| Profil / akun | Closed trades | Gross R | Net R | Net PF | Closed DD R |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rolling B | 14 | 5,5325 | 5,1757 | 1,839 | 2,980 |
| Rolling C | 10 | 6,7728 | 6,5594 | 2,581 | 1,828 |
| Rolling T | 10 | 1,2360 | 1,0266 | 1,199 | 3,335 |
| Anchored B | 6 | −0,2686 | −0,4274 | 0,847 | 1,915 |
| Anchored C | 3 | 0,7669 | 0,7220 | 1,512 | 1,021 |
| Anchored T | 3 | 0,7669 | 0,7220 | 1,512 | 1,021 |

Satu posisi per akun masih terbuka/censored; hasil tabel hanya closed trades,
bukan equity geometric. Varian berbagi peluang sehingga 46 baris trade tidak
merupakan 46 peristiwa independen. Rolling memiliki19 peluang/18 lengkap;
anchored7/6. Net per peluang lengkap B/C/T rolling0,288/0,364/0,057R,
anchored−0,071/0,120/0,120R. Peluang antarprofil tidak otomatis berpasangan.

Temuan mekanisme dan batas:

- Rolling C lebih baik secara deskriptif dari B pada jumlah trade lebih kecil.
  Tujuh percobaan rolling dan tiga anchored gagal konfirmasi harga. Seluruh
  12/4 percobaan yang price-accepted juga lolos volume dan value: belum ada
  bukti incremental dari filter volume/POC tanpa kontrol price-only.
- T menolak short D0 20 Januari yang menghasilkan +4,519R di C. Akun T kemudian
  mengambil short D0 23 Februari −1,014R saat C masih diblok posisi lama.
  Selisih net5,533R adalah efek filter beserta perubahan jalur posisi.
- Winner short rolling C entry30 Mei/exit15 Juni menghasilkan +5,836R.
  Sensitivitas deskriptif tanpa winner itu menyisakan +0,723R; rolling B
  tanpa winner +6,720R menjadi −1,544R dan T menjadi −4,810R. Tidak menghapus
  trade dari bukti atau menetapkan aturan baru berdasarkan sensitivitas ini.
- Anchored hanya membentuk empat konteks; anchor31 Januari berakhir23 September
  (235 hari). Karena invalidasi hanya dua close keluar batas dan profile terus
  berkembang, konteks lama dapat bertahan berbulan-bulan. Belum diuji apakah
  perubahan struktur/kontraksi perlu menjadi invalidasi tambahan.
- Rolling C long6 trade net−2,384R, short4 trade +8,943R. Sampel terlalu kecil
  untuk menetapkan kebijakan arah berdasarkan hasil ini. Median trade semua
  akun negatif. Sampel dan time blocks tidak cukup untuk inferensi keunggulan
  statistik; bukti development ini belum final OOS atau hasil HMM/regime.

Analisis mengikuti publisher bersama: generasi lama
`71dd8f23d7dede43d9bc2006ba6113ba0440e650871ed3eb30640144fecb1c8e`
stale setelah analyzer berubah; diterbitkan ulang lewat `--analyze-run` menjadi
`14909519770266d8d331e89f02541c0ebbb31e064ff91f0391b8c76c5565aee0`
(v3). Tiga checksum output valid, generasi lama tetap utuh. SHA256 run.json
`930c9e0e984311b335fc9512d9a9983ce4a79cc15e886fd39ee3878650e5c0f9`
dan trades.parquet
`08e6cdc8ad985cb218e1527a3f2ef381a91ed720aa6fa74593169e30c009da5f`
identik sebelum/sesudah. Tidak replay pasar atau mengubah strategi saat analisis.

## ITER-003 — 2026-12-28

- Parent: ITER-002. Pengguna menyetujui konsolidasi adaptif dan meminta
  implementasi serta command seluruh dataset sampai29Nov; memilih C tanpa
  filter tren tambahan. HMM ditunda, bukan checkpoint atau promosi.
- Perubahan: aturan adaptif di atas, rolling dipotong ke base baru, readiness
  dari awal sumber. Parameter merupakan hipotesis selection; grid lama tetap
  ada, semua pin/run lama immutable.
- Identitas: strategy.py tunggal dan observe_btcusdc_adaptive.json. Snapshot
  sebelum perubahan di runs/iter003_prechange_20261227_174134_987464; proof AST
  menyatakan `_signal`, accept_fill, record_exit, decision_exit_reason,
  perhitungan volume dan keputusan exit sama dengan baseline.
- Verifikasi:55 tes offline lulus, termasuk baseline, long/short, base/reset,
  tidak memakai future data, partial start, readiness C/T terpisah, nol trade,
  publisher shared dan pemulihan failed analysis tanpa replay. Market run pemilik
  FULL_20261228_010245_637 complete. Receipt/pin/checksum dan summary terverifikasi;
  rolling/anchored30 trades identik, net+4,115R/PF1,256/DD11,132R per akun.
- Bukti [laporan rinci](runs/BTCUSDC_ITER003_FULL_20261228_010245_637/reports/analysis_20261227_182718_54a4214a/REPORT.md):
  tanpa winner terbesar net−3,837R; November tidak punya kandidat yang lolos
  maxTR≤ATR referensi. Belum ada checkpoint. Berikutnya baseline pada full-window
  yang sama untuk perbandingan; seluruh histori ini development, bukan final OOS.
