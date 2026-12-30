# Trend Following Weekly

**ITER-003** selesai Observe development untuk **BTCUSDC Binance USDⓈ-M, long/short**, daily UTC:
konsolidasi adaptif3–10 candle, C tanpa filter tren tambahan, HMM ditunda.
55 tes offline lulus; run pemilik FULL_20261228_010245_637 complete, belum
checkpoint atau bukti OOS. Aturan dan provenance ada di
[RULES](RULES.md#aturan-aktif-iter-003--konsolidasi-adaptif).

Grid baru [observe_btcusdc_adaptive.json](observe_btcusdc_adaptive.json): rolling
maksimum7 hari dipotong ke awal base versus anchored sejak base, dua akun C.
MeanTR≤0,75 ATR sebelum base, maxTR≤1ATR, overlap≥0,25. High/low base dibekukan;
base berakhir pada konfirmasi breakout atau ekspansi. Tidak ada cooldown14.
SL, fill dan keputusan exit C identik dengan baseline menurut proof AST.

Run memakai4Jan2024 sampai30Nov2026 eksklusif. Candle awal parsial dikecualikan;
ATR tersedia20Jan2024, konteks pertama26Jan, entry pertama28Jan. Rolling dan
anchored menghasilkan30 trade identik per akun:10win/20loss, WR33,33%, gross
+4,592R/net+4,115R (+41,15USDC), fee4,76USDC, PF1,256, max closedDD11,132R,
loss streak5. Tidak ada open positions.64 peluang,17 position blocks dan satu
value rejection per akun; tidak ada volume-fraction rejection.

Net per tahun exitUTC2024/2025/2026: +1,771/−1,903/+4,247R. Tanpa winner
terbesar+7,952R menjadi−3,837R; tanpa dua terbesar−8,938R. Max closedDD dari
peak20Mar2024 sampai trough19Mar2026WIB, belum kembali ke peak pada akhir run.
November2026 tetap tanpa entry baru: seluruh kandidat3–10 gagal syarat maxTR
≤ATR sebelum base. Ini batas kontraksi, bukan cooldown14/EMA/HMM.

[Laporan penuh30 trade dan kurva](runs/BTCUSDC_ITER003_FULL_20261228_010245_637/reports/analysis_20261227_182718_54a4214a/REPORT.md)
memuat breakdown tahun/arah, gateNovember, source hashes dan rekonsiliasi dua
akun ke shared analysis. Kedua akun berbagi trade, bukan60 event independen.
Berikutnya perbandingan baseline C pada full-window/startup yang sama sebelum
menilai kontribusi detektor adaptif; seluruh data ini tetap development.

Source/grid sebelum perubahan disimpan di
runs/iter003_prechange_20261227_174134_987464. Analisis tidak mengubah aturan atau
receipt/ledger dan tidak mengulang replay pasar.

**Baseline ITER-002**: Observe development Januari–29November
2026 selesai pada [run 175939_398](runs/BTCUSDC_ITER002_TO_NOV29_20261227_175939_398/observe/run.json).
Belum ada checkpoint pilihan pengguna atau klaim edge OOS.

Dokumen strategi tunggal: [RULES.md](RULES.md).
Implementasi tunggal: [strategy.py](strategy.py).
Grid: [observe_btcusdc.json](observe_btcusdc.json).
Parameter: [katalog](../../../docs/catalogue/trend_following_weekly.json).

Range awal 14 hari, efisiensi ≤0,30 dan lebar ≤6 ATR14. Bandingkan rolling
7 hari dengan anchor sejak awal range sampai invalidasi struktural. Breakout
gagal mempertahankan anchor; dua close di luar ambang mengakhirinya, lalu
menunggu range 14 hari baru. B entry langsung; C konfirmasi harga/volume dan
perpindahan value; T menambahkan EMA50/slope5. Seluruh angka adalah default
hipotesis awal, belum dipilih berdasarkan hasil.

Phase 1 `observe.py --batch`, fixed-risk fee-only, akun independen B/C/T.
Sumber harus mencakup 55 hari warm-up penuh dan batas window. Startup anchor
cold; sensitivitas tanggal awal dan bin profil perlu diperiksa. Phase 2 belum
didukung/terverifikasi. Belum ada GUI registration atau promosi operasional.

Risk10 USDC, fee4bps/sisi; warm-up penuh mulai2025-11-07. Rolling B/C/T net
+4,553/+5,890/+0,357R pada15/11/11 closed trades; anchored−1,050/+0,052/+0,052R
pada7/4/4. Nol posisi terbuka. Seluruh46 closed trades Jan–Okt dan lima blocks
identik dengan [baseline lama](runs/BTCUSDC_ITER002_20261226_174911_427/observe/run.json),
kecuali identitas run/model version. Receipt, pin strategi dan checksum valid.

Rolling C unggul deskriptif; tanpa winner+5,836R hanya tersisa+0,053R.
Semua konfirmasi harga lolos volume/value; kontribusi filter volume belum
terisolasi. EMA menolak short +4,519R dan membuka trade lain −1,014R. Satu
anchor bertahan 235 hari. Regime HMM baru diskusi, belum diimplementasikan.

Short Oktober seluruh akun keluar5Nov07:00WIB karena failed breakout close:
B−0,622R, C/T−0,670R. Tidak ada entry baruNovember: candle1–13Nov terhalang14
candle baru, kemudian efficiency14–28Nov0,328–0,812 melebihi maksimum0,30.
Aturan memang menunggu range baru; belum ada jalur entry kelanjutan tren.

[Laporan extension](runs/BTCUSDC_ITER002_TO_NOV29_20261227_175939_398/reports/analysis_20261227_111252_058be5d9/REPORT.md)
memuat52 trades lengkap, statistik, parity dan diagnosis gate dari cache daily.
Shared analysis v3 complete; hash receipt/ledger tetap utuh saat analisis.
Parser cutoff harian diuji35 tes, source lama dipertahankan di
runs/date_cutoff_adapter_20261227_105156_190962. Hasil tersebut belum memakai
konsolidasi adaptif ITER-003. Seluruh histori2024 belum diuji.
[Laporan rinci](runs/BTCUSDC_ITER002_20261226_174911_427/reports/detail_20261227_083436_3aa8e9ce/REPORT.md)
memuat seluruh 46 trade, WR, closed drawdown, biaya, harga, durasi, lima blok
posisi dan enam open entries yang direkonstruksi dari first raw print. Waktu WIB.
Seluruh hasil dan cache memakai `runs/` model ini sesuai
[kontrak lokasi run](../../../docs/research_protocol/OUTPUT_CONTRACT.md#lokasi-run-model).
