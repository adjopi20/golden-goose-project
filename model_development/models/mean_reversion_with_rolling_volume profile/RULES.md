# Mean Reversion with Rolling Volume Profile

## Premis

Harga yang bergerak dari dalam Value Area ke salah satu sisinya dapat kembali ke POC, yaitu pusat volume yang diperdagangkan dalam 200 jam terakhir. Keluarga ini memakai profil rolling setiap jam. Referensi riset Volume Profile sebelumnya memakai profil sesi New York.

## Aturan ITER-001

- **Profil** memakai aggTrade `price` dan `qty` dari 200 bar 1H UTC terakhir yang sudah tutup. Pada awal jam, keluarkan bar tertua dan masukkan bar yang baru tutup. Profil tetap selama jam berjalan. Gunakan `build_basic_volume_profile` dengan 50 bin harga dan Value Area 70% sebagai setelan awal. Cache dasar 1m menyediakan cakupan bar, sedangkan volume per harga dihitung dari aggTrade.
- **Long** saat print sebelumnya berada ketat di dalam Value Area dan print sekarang menyentuh atau melewati VAL. **Short** saat transisi serupa menyentuh atau melewati VAH. Ukur kedua print terhadap profil jam yang sama. Sinyal baru memerlukan transisi baru dari dalam Value Area.
- **Target** long dan short adalah POC profil saat sinyal. **Stop** long adalah low seluruh profil × `0.999`. Stop short adalah high seluruh profil × `1.001`. Target dan stop tetap selama posisi terbuka.
- **Eksekusi Observe** memakai print pertama dengan timestamp milidetik lebih besar daripada print pemicu, sebelum profil berganti. Bila lebih dari satu setup sah punya timestamp yang sama, pertahankan setup pertama berdasarkan urutan aggTrade. Harga sinyal dan harga entry harus berada di antara stop dan target. Satu posisi per instrumen dalam setiap konfigurasi. Gunakan replay bersama untuk exit setelah pemicu stop atau target.
- **Cakupan** memerlukan 200 jam warm-up sebelum `--start` dan data kontinu sampai `--end` eksklusif. Abaikan profil degenerat. Hanya stop atau target menutup posisi. Posisi yang terbuka di akhir data disensor.

## Observe

### TP POC dan metode stop (ITER-004, aturan aktif)

- TP selalu POC profil panjang yang dibekukan saat setup. Pada harga fill, tentukan jarak reward dari entry ke POC, lalu tentukan SL.
- `stop_mode=profile` memilih low seluruh profil untuk long atau high seluruh profil untuk short. `stop_buffer_fraction=0` tepat pada ekstrem, `0.001` di luar ekstrem sejauh 0,1%. Entry harus berada di sisi yang valid dari SL dan POC, dengan jarak risk positif.
- `stop_mode=reward_risk` memakai `abs(POC-entry)/reward_risk` sebagai jarak SL. Long mengurangi jarak SL dari entry dan short menambahkannya. Pilihan Reward:Risk mencakup 1:1, 1,2:1, 1,5:1, 1:1,2 dan 1:1,5. Rasio dihitung sebelum biaya dan perbedaan fill exit. Ekstrem profil tidak membatalkan konfirmasi pada metode ini. Sebelum entry hanya POC dan batas waktu yang mengakhiri konfirmasi.
- Kedua metode dapat dipilih bersama. Dua buffer berlaku untuk profile dan lima rasio berlaku untuk reward_risk. Semua pilihan menghasilkan tujuh varian stop. Filter jarak POC tetap memakai POC/harga calon fill.
- Diagnosis stop metode reward_risk dimulai setelah harga calon fill diketahui, dengan SL diturunkan dari POC dan harga tersebut. Config historis eksplisit `target_mode=1r` masih bisa dibaca dan direplay sesuai aturan lamanya, sedangkan konfigurasi baru GUI/grid memakai TP POC.
- GUI memiliki enam tab standar. Setup menampung profil, pemicu, konfirmasi, kuota dan horizon diagnosis; Filter entry menampung filter jarak; Risk management menampung Stop loss beserta buffer/rasio. Order Flow dan Position sizing saat ini kosong. Dataset dan periode memuat sumber, tanggal dan parameter run.

### Target dan batas trade per 24 jam (ITER-003, target 1R historis digantikan ITER-004)

- Setup tetap transisi dari dalam VA ke VAL/VAH profil panjang. `daily_entry_profile` memilih `1x`, `2x`, `4x` atau `unlimited`. Per instrumen dan konfigurasi, jendela dimulai pada sentuhan pertama yang memenuhi struktur setup, termasuk jika calon entry akhirnya gagal atau diblokir. Setelah jendela 24 jam berakhir, sentuhan valid berikutnya memulai jendela baru. Batas akhir eksklusif dan kuota dihitung dari fill. Kandidat konfirmasi/fill yang melewati akhir jendela kedaluwarsa.
- `4x` menolak entry berikutnya setelah empat fill atau dua posisi berturut-turut ditutup dengan P&L negatif setelah biaya. P&L net nol atau positif memutus streak. Untuk streak, exit harus terjadi dalam jendela tempat posisi dibuka. Akhir jendela, tercapainya kuota dan loss streak tidak menutup posisi. Maksimal satu posisi tetap berlaku pada semua pilihan, termasuk `unlimited`.
- `target_mode=poc` memakai POC beku. `target_mode=1r` menetapkan TP dari harga fill ditambah jarak entry-stop untuk long, dikurangi jarak itu untuk short. Ini rasio harga 1:1 sebelum fee dan perbedaan harga eksekusi. Stop menggunakan ekstrem profil panjang seperti sebelumnya. Sumber POC dan stop tetap profil pada sentuhan, termasuk saat konfirmasi melewati jam.
- `max_poc_distance=0` mematikan filter. Nilai `0.03`/`0.05` menolak calon fill dengan `abs(POC beku - harga calon fill) / harga calon fill` di atas 3%/5%. Tepat di ambang lolos. Filter tetap mengukur POC saat TP memakai 1R; calon entry ditolak tanpa mengubah TP atau memakai kuota.
- `horizon_hours` tetap horizon statistik episode representatif. Jadwal calon entry pada mode batas harian tidak ditahan oleh episode diagnosis. Profil pendek tetap fitur diagnosis. Ledger menyimpan target aktual; receipt menyimpan level dan sentuhan POC serta kuota, loss streak dan penolakan per jendela. Konfigurasi lama tanpa `daily_entry_profile` masih memakai `episode_policy` yang sudah tercatat.

### Observasi dua profil dan episode

- Profil panjang tetap menjadi sumber VAL/VAH, POC dan stop. Profil pendek default 24 jam (alternatif 48 jam), dengan metode, bin dan VA yang sama, hanya memakai jam selesai sebelum awal jam berjalan.
- Episode dimulai dari print ketat di dalam VA panjang ke print yang menyentuh/melewati VAL untuk long atau VAH untuk short. Bekukan seluruh level dan fitur pada sentuhan. Satu episode aktif per instrumen/config selama horizon default 24 jam (alternatif 48 jam), termasuk setelah stop atau POC tersentuh. Ini menggabungkan sentuhan berulang dan berlaku sama pada kedua cara entry.
- Fitur kontinu saat sentuhan: fraksi volume pendek di bawah VAL panjang (long) atau di atas VAH panjang (short), fraksi lebar VA pendek yang bertumpang tindih dengan VA panjang, serta selisih POC pendek/panjang dibagi lebar VA panjang. Fraksi overlap memakai penyebut lebar VA pendek. Profil pendek tidak menyaring entry.
- Entry `touch` memakai print pertama pada timestamp lebih besar daripada sentuhan. Entry `reentry` menunggu print pada timestamp lebih besar yang kembali ketat ke dalam VA beku, lalu memakai print pertama pada timestamp lebih besar daripada konfirmasi. Batas konfirmasi dan fill default 1 jam dari sentuhan (alternatif 2 jam), eksklusif. Stop atau POC yang tersentuh sebelum fill menggugurkan calon entry. Fill harus tetap berada di antara stop dan target. Konfirmasi dapat melewati pergantian jam dan tetap memakai batas episode awal.
- Horizon pengukuran dihitung dari sentuhan dan eksklusif. Urutan `poc_first`, `stop_first`, `neither` memakai sentuhan harga pada level beku. Terus catat sentuhan POC setelah stop dan pemulihan ke harga calon entry setelah stop, meski trade sudah tutup atau entry diblokir posisi. Waktu pemulihan harus lebih besar daripada timestamp sentuhan stop. Harga entry pada diagnosis adalah calon fill, dengan status aktual `filled` atau `position_blocked` tercatat terpisah.
- Episode yang terpotong akhir data ditandai `complete_horizon=false`. `neither` hanya untuk horizon lengkap; tanpa sentuhan pada horizon terpotong memakai `censored`. Agregat GUI memakai horizon lengkap. Observasi memakai sentuhan level; P&L tetap menggunakan eksekusi next-print bersama.
- Horizon tidak menutup trade. Trade tetap keluar lewat stop/POC dan posisi terbuka pada akhir data disensor oleh runner. Episode berikutnya dapat menghasilkan calon entry yang diblokir posisi terdahulu.
- Pada config historis dengan `episode_policy=legacy`, setiap transisi dievaluasi untuk entry touch dengan profil panjang saja. Config lama tanpa pemilihan episode memakai legacy. Pada mode harian, pilihan konfirmasi tidak menambah job untuk entry touch.
- Diagnosis tersimpan pada `jobs[].diagnostics.episodes` dalam checkpoint receipt bersama. GUI menampilkan jumlah hasil, pemulihan setelah stop, hubungan fitur kontinu dengan hasil dan tabel episode. Kategori perpindahan keseimbangan tetap hipotesis yang dinilai dari hubungan fitur dan outcome.

Gunakan `model_development/phase_1/observe.py --batch` dengan path `strategy.py` yang dikutip, `observe_grid.json`, file aggTrade Parquet, direktori cache dan output fisik, `--start`, `--end`, `--venue`, `--risk`, `--iteration ITER-004`, dan `--inspection-status` yang sesuai. Risk tetap dan default fee 4 bps per sisi. Tentukan instrumen, venue, periode development, dan batas OOS sebelum run pertama.

Laporkan jumlah trade, alasan exit, dan expectancy kotor serta net per arah dan instrumen. Gunakan versi sesi New York sebagai pembanding mekanisme bila cakupan dan asumsi eksekusi bisa disamakan. Expectancy net yang lemah atau negatif pada cakupan yang telah ditetapkan akan melemahkan premis.

## Candle kosong (ITER-013)

- Rolling Observe mempertahankan slot kalender UTC untuk candle tanpa aggTrades. OHLC kosong tetap tidak diketahui. Slot tersebut tidak dikeluarkan dari hitungan jumlah bar.
- Entry memerlukan current candle teramati dan seluruh N candle sebelumnya lengkap. Jika salah satu candle kosong, profil N bar belum layak untuk entry sampai slot kosong keluar dari jendela. Untuk 64 × 15m, profil kembali lengkap 16 jam setelah akhir candle kosong. Setup menunggu yang melewati candle kosong dibatalkan.
- Posisi yang sudah terisi tetap dikelola replay raw-print yang sama. Exit memakai print sesudah trigger yang tersedia; candle kosong tidak menghasilkan harga atau fill buatan. Entry tersaring dalam interval input yang belum lengkap tanpa menggunakan kuota fill.
- ATR diagnostik direseed pada rangkaian candle teramati sesudah jeda. Filter ATR harian juga direseed jika satu candle harian kosong, dengan persentil siap setelah 29 candle harian teramati berturut-turut.
- `jobs[].diagnostics.data_quality` merekam `empty_candles` dan `entry_blocked_intervals` dalam UTC, alasan dan kebijakan. Detail GUI menampilkan warning dan rentang UTC. Receipt dan worker log mencatat kelayakan lokal; run tetap dapat complete dengan 0 trade jika seluruh periode tidak layak.
- Kontinuitas ID dan validasi nilai harga tetap mengikuti kontrak sumber. Kebijakan candle kosong diaktifkan untuk Rolling melalui opsi agregasi, sedangkan pemanggil lain memakai validasi semula.

## Jendela rolling gabungan (ITER-012)

- GUI Setup memakai satu kontrol Jendela rolling, setelah Mekanisme Harga. Alternatifnya hanya 200 × 1H (default), 24 × 1H, dan 64 × 15m. Durasi profil masing-masing 200 jam, 24 jam, dan 16 jam.
- Katalog mendefinisikan pasangan jumlah bar dan interval sebagai satu alternatif. Planner mengekspor masing-masing ke `lookback_bars` dan `calculation_timeframe` yang telah dipakai runner. Multi-pilihan menghasilkan union pasangan tersebut, dengan parameter lain disweep seperti biasa.
- Pergeseran profil, konfirmasi candle, umur kandidat, ATR diagnostik dan warm-up memakai interval serta jumlah bar yang terselesaikan pada konfigurasi. Config dan receipt historis tetap memakai nilai jumlah bar/interval yang direkam pada run masing-masing.

## Maksimum fee/TP (ITER-011)

- Filter entry `max_fee_tp` menawarkan Off (default), 10%, dan 15% di GUI. Nilai konfigurasi adalah pecahan `None`, `0.10`, atau `0.15`.
- Pada calon fill aktual E dengan TP final T, ukur `(entry_fee_bps * E + exit_fee_bps * T) / 10000 / abs(T-E)`. Ini fraksi reward gross yang dipakai estimasi fee pulang-pergi dengan exit tepat di TP. Ambang inklusif. Menghitungnya tidak memerlukan ukuran posisi karena quantity saling menghapus.
- Bila cap fee/R juga aktif, kandidat harus lolos keduanya. Cap fee/R dievaluasi dulu dan tetap memakai harga entry untuk proksi fee exit. Kandidat yang ditolak fee/TP tidak menggunakan kuota fill dan metode TP/SL tidak menggeser level untuk melewati filter.
- Receipt menyimpan filter dan bukti penolakan di `diagnostics.fee_tp_filter`; jendela harian mencatat `blocked_by_fee_tp`. `entry_geometry.entries[].estimated_fee_tp` mencatat ukuran yang sama pada fill yang diterima, termasuk saat filter Off. Variasi fee/TP berbagi cache persiapan setup dengan konfigurasi lain yang kompatibel.

## Observasi jarak TP dan SL (ITER-010)

- Untuk setiap fill, ukur masing-masing jarak absolut TP dan SL dari harga entry aktual. Simpan dalam persen dari entry dan kelipatan ATR Wilder 14 candle pada interval profil terpilih (1H atau 15m). ATR dimulai dari awal warm-up profil dan tersedia hanya setelah candle selesai. Jika ATR belum terbentuk atau nol, simpan nilai ATR dan jarak dalam ATR sebagai null. ATR diagnostik tidak membutuhkan warm-up tambahan dan terpisah dari filter ATR harian.
- Simpan rasio reward/risk aktual, estimasi fee/R jika exit tepat pada harga TP, dan reward dibagi estimasi fee tersebut. Estimasi berbasis tarif per sisi yang dipakai runner. Ini berbeda dari estimasi fee/R untuk gate yang memakai harga entry sebagai proksi harga exit.
- Baca `jobs[].diagnostics.entry_geometry.entries` di receipt Observe. Setelah exit, record menyimpan gross/net R, fee aktual dalam R, alasan exit, dan jam holding. Entry yang masih terbuka tetap tercatat tanpa outcome. `atr_groups` membagi TP dan SL secara independen ke <0,5 ATR, [0,5, 1), [1, 2), dan ≥2 ATR, dengan band null jika ATR tidak tersedia. Per sel simpan jumlah closed/open, WR gross/net, fraksi exit target, expectancy gross/net, mean fee/R, dan median jam holding. Ini ringkasan deskriptif atas posisi yang diterima; setiap konfigurasi dianalisis terpisah.
- Pengukuran berlangsung saat fill dan pencatatan outcome. Band dan hasil pengukuran tidak ikut memutuskan entry, ukuran posisi, TP, atau SL.

## Batas Risk/Reward aktual (ITER-009, aturan aktif)

- Filter entry independen `min_reward_risk=None` (Off, default), `1`, `1/1.2`, `1/1.5`, atau `1.5`. Semua pilihan GUI dapat disweep bersama filter fee/ATR, mekanisme, TP dan metode SL yang tersedia.
- GUI membedakan **maksimum Risk:Reward** `1:1`, `1.2:1`, `1.5:1` (risk paling besar 1 / 1,2 / 1,5 kali reward) dari **minimum Reward:Risk** `1.5:1` (reward minimal 1,5 kali risk). Normalisasi internal memakai minimum Reward:Risk masing-masing `1`, `5/6`, `2/3`, `1.5`; angka bukan rasio penentu stop.
- Pada calon fill aktual, setelah TP dan SL final dihitung, ukur `abs(TP-entry)/abs(entry-SL)` sebelum fee dan slippage exit. Tolak bila kurang dari minimum; tepat di ambang lolos dengan toleransi numerik relatif 1e-12. Level TP/SL tidak diubah. Metode SL Reward:Risk tetap membentuk stop dahulu, lalu filter menilai rasio hasilnya.
- Gate dijalankan setelah ATR dan sebelum maksimum fee/R serta pemakaian kuota fill. Kandidat yang ditolak dikonsumsi tanpa membuka posisi atau menambah kuota/loss streak. Filter fee/R tetap independen: lolos rasio ini belum memastikan biaya terjangkau.
- Receipt menyimpan threshold efektif, jumlah evaluated/rejected dan bukti setiap penolakan pada `diagnostics.reward_risk_filter` (setup, waktu, entry, TP, SL, actual_reward_risk). Jendela harian mencatat `blocked_by_reward_risk`. Off mempertahankan perilaku sebelumnya.

## Filter ATR harian (ITER-008, aturan aktif)

- `atr_filter=off` adalah default. Alternatif `p15_p85` mengizinkan entry saat ATR terbaru berada dalam batas inklusif P15 sampai P85. Nilai ATR memakai harga absolut instrumen, tanpa normalisasi persentase.
- ATR adalah Wilder ATR(14) dari candle 1D UTC yang sudah selesai, menggunakan kalkulator riset bersama dengan SMA seed 14 true range setelah previous close tersedia. Pembanding adalah 14 nilai ATR harian sebelumnya, mengecualikan nilai ATR yang sedang dinilai. Kuantil memakai interpolasi linear. Daily update tersedia 00:00 UTC / 07:00 WIB.
- Pemeriksaan pada calon fill memakai snapshot yang tersedia pada awal hari UTC fill. ATR di bawah P15, di atas P85 atau belum tersedia menolak kandidat sebelum kuota fill terpakai. Setup dan expiry tetap mengikuti mekanisme yang dipilih. Posisi terbuka tetap dikelola dengan exit yang diputuskan saat entry. Filter fee/R tetap berlaku pada kandidat yang lolos ATR.
- Warm-up membutuhkan 29 candle harian lengkap sebelum awal hari observasi untuk seed, 14 sampel pembanding dan nilai saat ini. Jika warm-up profil lebih panjang, ambil yang paling awal. Selector katalog bulanan, snapshot dan validasi launch memakai metode warm-up konfigurasi yang sama. Hari berjalan tidak masuk ATR. Definisi ini tidak menjamin tepat 70% setup lolos, termasuk ketika kuantil bertie.
- `diagnostics.atr_filter` mencatat definisi, snapshot harian ATR/P15/P85 dan periode referensi, jumlah evaluasi/penolakan, alasan low/high/not_ready, serta snapshot setiap entry yang ditolak. Counter per-jendela blocked_by_atr tidak menggunakan kuota fill.

## Maksimum fee/R (ITER-007, aturan aktif)

- `max_fee_r=None` mematikan filter. GUI Filter entry menyediakan Off (default), 0.05R, 0.10R dan 0.20R. Pilihan independen dapat disweep pada semua mekanisme/interval/TP/SL yang didukung.
- Pada calon fill, setelah harga entry E, TP dan SL awal S sah, hitung `(entry_fee_bps + exit_fee_bps) / 10000 * E / abs(E-S)`. Tarif diambil dari argumen eksekusi runner, sama dengan pencatatan biaya. Asumsi harga exit sama dengan harga entry mengikuti konvensi Burst. Tidak memakai harga exit masa depan. Risiko uang dan ukuran posisi saling menghapus dalam rasio.
- Tolak jika estimasi fee/R lebih besar dari batas; tepat pada ambang lolos dengan toleransi float relatif 1e-12. Periksa SL aktual setelah penentuan Reward:Risk. Penolakan tidak memakai kuota fill dan tidak membuat posisi. Kandidat tetap dikonsumsi sesuai mekanisme entry. Tanpa tarif eksekusi yang dikonfigurasi, filter aktif menolak pemanggilan dengan error eksplisit.
- `diagnostics.fee_filter` menyimpan threshold, tarif entry/exit, rumus/asumsi, jumlah evaluasi/penolakan dan setup/timestamp/harga entry/SL/estimasi feeR setiap penolakan. Jendela trade mencatat blocked_by_fee. Tarif aktual tetap dibebankan oleh runner pada fill entry/exit; estimasi filter dan fee terealisasi dapat berbeda.

## Konfirmasi Extreme (ITER-006, aturan aktif)

- Setelah kandidat dipicu oleh sentuhan ekstrem, setiap candle berikutnya atau candle pemicu sendiri boleh menjadi candle konfirmasi. Semua keputusan konfirmasi menunggu candle selesai.
- Long memerlukan crossing aktual dari bawah VAL ke dalam VA setelah pemicu, `close > open` dan `VAL <= close < VAH`. Short memerlukan crossing dari atas VAH, `close < open` dan `VAL < close <= VAH`. Semua harga dalam pemeriksaan crossing menggunakan profil yang berlaku selama candle tersebut. Pergeseran batas profil tanpa crossing harga tidak mengonfirmasi. Doji gagal konfirmasi.
- Fill hanya pada print pertama candle berikutnya. Keputusan tersedia pada batas akhir candle konfirmasi. Profil tetap diperbarui setiap bar dan TP memakai profil saat fill. Stop ekstrem percobaan mencakup harga hingga sebelum fill. TP/SL tetap setelah fill.
- Candle yang gagal mengonfirmasi mempertahankan kandidat dan memperbarui ekstrem percobaan. Pergantian arah kandidat, expiry bar pemicu, kuota dan pemblokiran posisi mengikuti aturan keluarga. Kandidat yang kedaluwarsa pada batas candle berikutnya tidak boleh fill.
- GUI tetap menggunakan pilihan Mean Revert from Extreme yang sama, dengan tooltip dan caption tentang konfirmasi close searah mean reversion. Ketentuan ini menggantikan dua jalur entry ITER-005. Pilihan fee, risk, target dan interval tetap mengikuti konfigurasi yang tersedia.

## Mekanisme Extreme dan interval bar (ITER-005)

- `entry_mode=extreme` menguji low/high seluruh profil dari N bar selesai. Interval `calculation_timeframe` adalah `1h` atau `15m`; profil diperbarui setiap bar. N=24 berarti 24 jam pada 1H dan 6 jam pada 15m. Warm-up dan pin snapshot memakai durasi terpanjang dari seluruh kombinasi.
- Satu kandidat per instrumen/config. Sentuhan low memulai long, high memulai short. Catat minimum/maksimum sejak print pemicu. Pengujian ulang sisi yang sama memperbarui ekstrem tanpa mengubah bar pemicu. Pengujian sisi lawan mengganti kandidat. Kandidat kedaluwarsa tepat saat bar pemicu keluar dari jendela N bar, sebelum sinyal/fill baru di batas itu.
- Jalur pertama: close bar pemicu berada di VA profil yang berlaku selama bar tersebut. Long `VAL <= close < VAH`; short `VAL < close <= VAH`. Fill memakai print pertama bar berikutnya dan profil yang sudah diperbarui.
- Jalur kedua: pada bar sesudah pemicu, long melintas dari bawah VAL ke dalam VA, short dari atas VAH ke dalam VA. Kedua harga dibandingkan dengan batas profil terbaru yang sama, sehingga perpindahan batas saja tidak mengonfirmasi. Fill memakai aggTrade berikutnya menurut ID, termasuk timestamp yang sama. Konfirmasi pada print terakhir bar memakai print pertama bar berikutnya dan profil terbaru.
- `target_mode=poc` memilih POC; `opposite_va` memilih VAH long/VAL short. Untuk Extreme sumbernya profil yang berlaku saat fill. Mekanisme touch/reentry tetap memakai profil setup. Default GUI Extreme adalah opposite_va, mekanisme lama poc. TP/SL tetap setelah entry. Fill yang sudah melewati target atau kembali ke ekstrem percobaan dilewati.
- `stop_mode=attempt_extreme` memakai minimum long/maksimum short sejak print pemicu hingga sebelum fill, tanpa buffer. Hanya tersedia untuk Extreme. `reward_risk` memakai jarak fill ke TP dibagi rasio terpilih sebelum fee dan slippage. Stop `profile` hanya untuk mekanisme lama. Target 1R historis tetap terbaca pada konfigurasi historis.
- Enam tab GUI tetap. Setup dimulai dengan Mekanisme Harga, Interval bar, lalu Jendela rolling (24/100/200). Take profit dan Stop loss di Risk management. Pilihan bisa disweep secara independen pada kombinasi sah. Saat hanya Extreme, profil diagnostik pendek, batas konfirmasi lama, horizon diagnosis dan filter jarak POC disembunyikan dan tidak menambah job. Mekanisme campuran menampilkan kontrol terkait dan melaporkan kombinasi tidak sah di preview.
- Kuota 24 jam, net-loss streak dan maksimum satu posisi mengikuti mekanisme keluarga yang ada. Jendela kuota dimulai saat pemicu ekstrem pertama, fill yang melampaui akhir jendela dilewati. Kandidat yang diblokir posisi dikonsumsi. Posisi terbuka pada akhir data dicatat sebagai tidak selesai, tanpa time exit.

## Checkpoint yang dipilih pengguna

### CHECKPOINT-001 — 2026-12-06 — BTCUSDC POC / Reward:Risk 1.5:1

- Parent implementasi: ITER-004. Dipilih eksplisit pengguna setelah melihat hasil sweep, sebagai acuan beku sebelum mencoba premis lain. Status bukti: development/selection, 14 trade satu bulan; belum FINAL OOS. Konfigurasi checkpoint tetap menjadi acuan meski keluarga ini kemudian dikembangkan.
- Market: Binance USD-M Futures BTCUSDC, kedua arah. Entry langsung (`touch`) dari dalam VA ke VAL/VAH, TP POC beku, jarak SL = jarak harga fill ke POC / 1.5. Rasio sebelum biaya. Satu posisi; maksimal satu fill per 24 jam dari setup valid pertama. Filter jarak POC Off. Profil pendek dan horizon hanya diagnosis. Tidak ada time exit.
- Run sumber: [run.json](runs/gui_20261206_095559_876747_46c0fc89/run.json). Job/configuration_id: `aa985131e56a36f084c89f7fdf20871c73d785ed227526b9b566c093b17521df`. Run historis tetap memakai identitas yang dicatat saat dibuat; pemilihan checkpoint dicatat di sini setelah hasil diperiksa.
- Periode Observe UTC: `[2026-11-01T00:00:00Z, 2026-11-30T00:00:00Z)`, warm-up mulai `2026-10-23T16:00:00Z`. Fixed quote risk 1, fee 4 bps per sisi, fractional quantity tanpa compounding.
- Bukti tersimpan: 14 trade ditutup, 7 target / 7 stop, 0 posisi terbuka. Gross +3.5012508411R, fee 0.7846938878R, net +2.7165569533R. Long 12 trade total -0.1937R net; short 2 trade +2.9103R net. Median durasi 14.325 jam, maksimum 89.875 jam. Ini belum membuktikan edge yang bertahan atau pantulan singkat pada setiap trade.
- Source commit: `face08c0a2c26e1a74c967173bd5e77724be07a8`. SHA-256 `strategy.py`: `37a6119b45eb22206303341226cea797813bb5db7066574d3117f4b81964bb59`.
- SHA-256 receipt run: `0476cd17561ad11575335da3ce02a0c06dc5bc32854493eff88568389b4a2d25`. SHA-256 ledger master: `a21e2d14316ac2dbc5ffcff7cc5c77f4324bcad9104889d4053201cd45a2b5d6`.

Konfigurasi input beku (timeframes tetap 1m base / 1h calculation / trade evaluation):

```json
{
  "lookback_bars": 200,
  "profile_bins": 50,
  "value_area_fraction": 0.7,
  "stop_buffer_fraction": 0.0,
  "episode_policy": "legacy",
  "recent_bars": 24,
  "entry_mode": "touch",
  "confirmation_hours": 1,
  "horizon_hours": 24,
  "daily_entry_profile": "1x",
  "target_mode": "poc",
  "stop_mode": "reward_risk",
  "reward_risk": 1.5,
  "max_poc_distance": 0.0
}
```

Sumber data pinned, relatif terhadap `storage/datasets/`, backend monthly, segment `oct-nov-2026-sequence`:

- 2026-09 / `assets/BTCUSDC/binance-usd-m/oct-nov-2026-sequence/2026-09--9868fe0124384c56aacc389c9916cdd8.parquet` / SHA-256 `f558e6180dcbb3af32617db77a30cd2236248fba8981d9293c29c55c4f1b8128`.
- 2026-10 / `assets/BTCUSDC/binance-usd-m/oct-nov-2026-sequence/2026-10--5c7b8ab3148245a2a5a40bf85921a0da.parquet` / SHA-256 `baaa6be11a0147df65d1b15fff7c2ca7707eb783a43aeb4022da3912db288d36`.
- 2026-11 / `assets/BTCUSDC/binance-usd-m/oct-nov-2026-sequence/2026-11--b3a856dfe05e4c30a4e6f44c819b08b0.parquet` / SHA-256 `02de355d6492d4ef1697bfe89f85c631630c484a43ec3baa3b24ea72fc31ffba`.

Snapshot riset pada `tmp/research_gui/gui_20261206_095559_876747_46c0fc89/job.json` mencatat 18.877.831 baris dan batas print efektif, termasuk warm-up dan print tepi. Gunakan pin historis itu untuk reproduksi hasil ini; katalog aktif dapat menunjuk revisi lain di kemudian hari. Langkah berikutnya: diskusi premis baru pengguna; checkpoint ini menjadi pembanding tersimpan.

### CHECKPOINT-002 — 2026-12-14 — Lima kandidat BTCUSDC Extreme → POC

Pengguna memilih kelima konfigurasi di bawah dan menutup pencarian konfigurasi BTCUSDC. Pilihan ini merupakan **checkpoint riset tahap selection** dari Observe pada data development. Kelimanya tetap menjadi kandidat independen untuk validasi selanjutnya. Periode FINAL OOS belum ditetapkan. CHECKPOINT-001 disimpan sebagai acuan historis.

#### Kontrak riset dan grid

- **Pasar dan setup** memakai Binance USD-M Futures BTCUSDC, long dan short. Profil 24 candle selesai × 1H UTC, 50 bin, Value Area 70%. Mekanisme Extreme membutuhkan crossing kembali ke VA dan candle konfirmasi selesai dengan body searah pantulan. Kandidat kedaluwarsa saat candle pemicu keluar dari jendela profil. Entry pada print pertama candle berikutnya.
- **Exit dan kuota** memakai POC profil saat fill dan SL pada ekstrem percobaan sebelum fill tanpa buffer. TP/SL tetap setelah entry. Deadline 48 jam dari fill. Replay memakai print sesudah pemicu TP/SL atau print pertama pada/setelah deadline sesuai presedensi pemicu. Satu posisi per kandidat dengan kuota 4× per jendela 24 jam dan aturan berhenti setelah dua net loss berturut-turut dalam jendela sesuai ITER-003.
- **Filter bersama** memakai minimum SL ekstrem terhadap TP ≥1,2×, maksimum fee/R 0,20R, maksimum fee/TP 20%, EMA slope Off, filter ATR harian Off, dan filter jarak POC Off. TP/ATR dan SL/ATR, jika aktif, memakai ATR Wilder(14) dari candle 1H selesai. Batas SL/TP menyaring entry tanpa menggeser stop.
- **Eksekusi dan cakupan** memakai Observe next-print, fixed quote risk 1 USDC per trade dan fee 4 bps pada masing-masing fill. Aset dan varian direplay secara independen. Posisi terbuka di cutoff disensor. Periode UTC `[2024-02-01T00:00:00Z, 2026-11-30T00:00:00Z)`, warm-up dari `2024-01-31T00:00:00Z`, kebijakan kontinuitas ID `error` dengan bukti native repair dari snapshot historis.

[Grid replay beku](observe_btcusdc_checkpoint_002.json) berisi tepat lima konfigurasi lengkap dalam urutan tabel. Angka jumlah trade di tabel adalah identitas hasil historis. Pada GUI, masukkan satu baris pada satu waktu agar kombinasi tambahan tidak terbentuk.

| Posisi grid | Bukti trade | TP / ATR 1H | SL / ATR 1H | Maks. SL / TP | `min_reward_risk` |
|---:|---:|---|---|---:|---:|
| 1 | 75 | Off | Off | 1,5× | 2/3 |
| 2 | 206 | Off | Off | Off | null |
| 3 | 118 | Off | 1–<2 | Off | null |
| 4 | 53 | 0,5–<1 | Off | 2× | 0,5 |
| 5 | 104 | 0,5–<1 | Off | Off | null |

#### Hasil development yang dipilih

Gross, fee, net dan max DD memakai unit R pada risiko tetap. Expectancy dalam R/trade. Net tahunan ditetapkan berdasarkan entry UTC. Max DD dihitung dari P&L posisi yang sudah ditutup.

| Posisi grid | Trade | WR net | PF net | Gross R | Fee R | Net R | Expectancy | Max DD R | Net R 2024 / 2025 / 2026 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | 75 | 73.33% | 1.653 | +19.39 | 5.42 | +13.97 | +0.186 | 2.60 | +9.64 / +4.40 / −0.07 |
| 2 | 206 | 72.82% | 1.250 | +28.22 | 13.51 | +14.71 | +0.071 | 4.13 | +11.24 / +3.41 / +0.06 |
| 3 | 118 | 72.03% | 1.220 | +16.31 | 8.56 | +7.76 | +0.066 | 3.85 | +2.50 / +2.19 / +3.07 |
| 4 | 53 | 75.47% | 1.542 | +12.56 | 4.89 | +7.68 | +0.145 | 4.42 | +5.02 / +1.74 / +0.91 |
| 5 | 104 | 76.92% | 1.332 | +16.05 | 7.48 | +8.57 | +0.082 | 5.16 | +2.35 / +0.84 / +5.38 |

Pemilihan pengguna juga mempertimbangkan dua ilustrasi dari ledger yang sama. Compound 1% membentuk kurva saldo posisi tertutup dengan faktor `1 + 0.01 * net_R` per trade. Stress biaya 2026 menambah 1 bps pada masing-masing notional fill entry dan exit. Keduanya memakai fill yang tersimpan, dengan status simulasi ledger.

| Posisi grid | Compound 1% | Max DD compound | Net 2026 pada biaya tambahan |
|---:|---:|---:|---:|
| 1 | +14.73% | 2.61% | −0.50R |
| 2 | +15.25% | 4.06% | −1.03R |
| 3 | +7.73% | 3.84% | +2.29R |
| 4 | +7.83% | 4.34% | +0.53R |
| 5 | +8.71% | 5.07% | +4.83R |

#### Bukti dan reproduksi

**Prioritas uji Backtest dari hasil Observe.** Posisi 3 memberi hasil paling merata di tiga tahun dan tetap +2,29R pada 2026 dengan tambahan 1 bps per sisi. Posisi 5 memberi pembanding dengan net 2026 lebih tinggi dan DD lebih besar. Periksa apakah urutan ini bertahan dengan ekuitas berjalan dan batas leverage. Penilaian memakai tabel checkpoint karena dua folder sumber BTC di bawah belum tersedia di checkout ini.

Snapshot bersama `research_events_v1`, segmen `oct-nov-2026-sequence`, 330.253.250 baris. SHA-256 snapshot `7b3c2199b54218714e329e50e2882e3cd6b254b0b6c83432331d1aa7f78f5ab2` telah diverifikasi. Batas print efektif `1706659199776` hingga `1795996800126` ms. Pin lengkap part bulanan dan bukti native repair tersedia di `research_data` dalam receipt historis.

| Posisi grid | Receipt sumber | Configuration ID historis | Ledger checkpoint dan SHA-256 |
|---:|---|---|---|
| 1 | [ITER-017](runs/gui_20261213_163855_119642_3161079c/run.json) | `cdf64e3954b6c682fdba61cf17986a0ab7d248c40604751a27c727f0938ffca1` | `00000123.parquet` · `1c53af4736d85b7951d5ad988a8b41780640d754a816a24a59b28efecaba57d3` |
| 2 | [ITER-017](runs/gui_20261213_163855_119642_3161079c/run.json) | `60c04d6f76555bf8a7c46ccee7746b36dbb838e35ff874ded1e4d58570503c7f` | `00000121.parquet` · `02d47943371c55876430412b17916ae728d2d30cf13a60f9540d1b946e10d945` |
| 3 | [ITER-017](runs/gui_20261213_163855_119642_3161079c/run.json) | `d181007e95ac5ee71e606008a6273f34f19185f84cfc4139b98b0427c4246194` | `00000125.parquet` · `8bb2be87e0e6502383b328076af6feddca33a0940470d41d04bb9d7c724932a1` |
| 4 | [ITER-016](runs/gui_20261213_142412_869953_dbf05afc/run.json) | `4b75d35bb3125a7a3701dac6dda3257eeadda6a7478adcd0014abbb1def66ea9` | `00000087.parquet` · `7e8adbe86461dc19fa43f7fb47b17eb00766756136e7a8f8ad0da5ee98834050` |
| 5 | [ITER-017](runs/gui_20261213_163855_119642_3161079c/run.json) | `887433b3591fc9031e2cefc49d9f305cb20477dd1cc6c1bfdc7aef18461f3d31` | `00000129.parquet` · `ded6c3bd810c57058e6e10d56b9c414f8d8ff9bc99fb162e56aa5e4f260bbbe5` |

- **ITER-017** `gui_20261213_163855_119642_3161079c` cocok dengan dependensi repo pada commit `5b8ab9604b8e5114a0498734a3fe0d343c7aa4fa`. SHA-256 `strategy.py` `c9be4959fc0ed30dcb3548af0394c43ce42dd31fe5471ab7aa09f6234750fb48`. SHA-256 receipt `9d25179b69f37121393f6f1ef5e728deeb9270d57e8d5e21f965f5bbfb33247a`. SHA-256 master `3fe89cecf58bbb91a3237cea8a0ada6bb30d57f8ef902a61aae15604cee4734d`.
- **ITER-016** `gui_20261213_142412_869953_dbf05afc` cocok dengan dependensi repo pada commit `dec9a93fce7b676ac09434553a35e60941f04a22`. SHA-256 `strategy.py` `ee2357669004dc2453495d690679c2681ff8cda247da0ac3635b1f20b2705c77`. SHA-256 receipt `ca8eb5750e8e3830529042f163dad721090df0c9600f67a3e342e93476d9ed4a`. SHA-256 master `38bb991c9d58177e9abbc34afe448ac59819dfe778cf8944cf0365017719f461`.
- Grid memakai model ITER-017 dengan `ema_slope_filter=false` eksplisit. Bukti 53 trade tetap diikat ke job ITER-016. Gunakan commit historis terkait saat audit membutuhkan versi yang persis sama.
- Contoh replay berikut memakai runner Observe bersama, snapshot dengan SHA-256 di atas, kode yang cocok dengan pin ITER-017 dan direktori output baru. Status `development` mengikuti periode yang telah diperiksa.

```powershell
$model = 'model_development/models/mean_reversion_with_rolling_volume profile'
$snapshot = 'tmp/cache/observe/monthly_snapshots/eeedb76d76e1c2a4bbac430f48f2d72b8f3fc6d2c135d368998f264a0125e99b/BTCUSDC-aggTrades-snapshot.parquet'
$output = Join-Path $model 'runs/checkpoint_002_btcusdc_reproduction_001'
$observeArgs = @(
    '-B', '-m', 'model_development.phase_1.observe', '--batch',
    '--model', "$model/strategy.py", '--grid-file', "$model/observe_btcusdc_checkpoint_002.json",
    '--input', $snapshot, '--output', $output, '--cache-dir', "$model/runs/cache",
    '--start', '2024-02-01', '--end', '2026-11-30', '--venue', 'binance', '--id-policy', 'error',
    '--risk', '1.0', '--entry-fee-bps', '4.0', '--exit-fee-bps', '4.0',
    '--iteration', 'ITER-017', '--checkpoint', 'CHECKPOINT-002', '--inspection-status', 'development'
)
& .venv/Scripts/python.exe @observeArgs
```

Langkah riset yang dipilih pengguna adalah melanjutkan ke aset lain dalam keluarga yang sama. Penggunaan checkpoint BTC pada periode baru memerlukan batas periode yang dideklarasikan sebelum melihat hasil. Kontrak ini berlaku untuk riset Observe.

### CHECKPOINT-003 — 2026-12-15 — Tiga kandidat INJUSDT Extreme → POC

Pengguna memilih tiga kandidat INJUSDT setelah inspeksi sweep. Status checkpoint adalah riset tahap selection. Periode FINAL OOS belum ditetapkan. Ketiga kandidat diperlakukan sebagai eksperimen independen.

#### Kontrak riset dan konfigurasi

- Pasar Binance USD-M Futures INJUSDT, kedua arah. Profil rolling 24 candle 1H UTC selesai, 50 bin, Value Area 70%. Pemicu menguji ekstrem profil. Konfirmasi membutuhkan crossing harga kembali ke VA dan close candle dengan body searah mean reversion sesuai ITER-006. Entry pada print pertama candle berikutnya. Profil diperbarui tiap jam, dengan expiry ketika candle pemicu keluar dari jendela.
- TP POC memakai profil saat fill. SL ekstrem percobaan memakai low/high sejak pemicu hingga sebelum fill, tanpa buffer. Level exit ditetapkan saat fill. Satu posisi per kandidat. Kuota 4× dalam jendela 24 jam dari pemicu valid pertama, dengan penghentian entry setelah dua net loss berturut-turut sesuai ITER-003.
- Filter bersama memakai syarat SL ekstrem minimal 1× jarak entry–TP, maksimum SL/TP 1,5×, maksimum fee/TP 10%, dan EMA 200 slope Off. Filter jarak POC dan filter ATR harian Off. ATR pada band TP/SL memakai Wilder ATR(14) dari candle 1H yang sudah selesai. Rasio geometris menyaring entry dengan mempertahankan stop struktural.
- Maksimum fee/R dibekukan pada Off. Job sumber Off, 0,10R dan 0,20R menghasilkan trade identik pada ketiga kandidat terpilih. Off menjadi satu nilai kanonik untuk replay berikutnya.
- Maksimum holding 48 jam sejak fill. Pemicu TP/SL yang sudah terjadi sebelum deadline tetap mengikuti next-print. Tanpa pemicu sebelumnya, exit pada print pertama saat atau setelah deadline. Risiko Observe tetap 1 USDT per trade dan fee 5 bps pada masing-masing sisi. Posisi terbuka di akhir data disensor.
- Periode bukti UTC `[2024-01-01T00:00:00Z, 2026-11-30T00:00:00Z)`, warm-up `2023-12-31T00:00:00Z`. Sumber snapshot bulanan segmen `main`, `id_policy=error`, dengan tiga bukti native repair yang dipin.

[Grid replay beku](observe_injusdt_checkpoint_003.json) berisi tiga konfigurasi eksplisit dalam urutan berikut. Jumlah trade merupakan hasil historis untuk identifikasi kandidat.

| Posisi grid | Bukti trade | TP / ATR 1H | SL / ATR 1H | Min. SL ekstrem / TP | Maks. SL / TP | Maks. fee/TP | Holding |
|---:|---:|---|---|---:|---:|---:|---:|
| 1 | 35 | 0,5–<1 | Off | 1× | 1,5× | 10% | 48 jam |
| 2 | 100 | 0,5–<2 | ≥1 | 1× | 1,5× | 10% | 48 jam |
| 3 | 124 | 0,5–<2 | Off | 1× | 1,5× | 10% | 48 jam |

Saat memasukkan konfigurasi di GUI, pilih satu baris per run. Grid CLI di atas mempertahankan tepat tiga pilihan tersebut. Base candle adalah 1m, calculation 1H, dan evaluation trade. Parameter efektif lengkap tersimpan dalam grid.

#### Bukti development

Gross, fee, net dan DD di bawah dalam R pada risiko tetap. Expectancy dalam R/trade. Hasil tahunan dikelompokkan berdasarkan entry UTC. DD memakai P&L posisi tertutup.

| Posisi grid | Trade | WR net | PF net | Expectancy | Gross R | Fee R | Net R | Max DD R | Net 2024 / 2025 / 2026 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | 35 | 71.43% | 1.848 | +0.257 | +11.09 | 2.09 | +8.99 | 2.36 | +3.58 / +3.62 / +1.80 |
| 2 | 100 | 65.00% | 1.366 | +0.132 | +17.47 | 4.22 | +13.25 | 4.78 | +6.17 / +6.47 / +0.61 |
| 3 | 124 | 65.32% | 1.398 | +0.144 | +23.47 | 5.67 | +17.80 | 4.26 | +9.98 / +8.60 / −0.78 |

Ketiga kandidat dipilih dengan mempertimbangkan trade-off frekuensi dan konsistensi. Kandidat 124 trade memiliki net 2026 negatif. Kandidat 100 trade menjadi negatif pada 2026 jika kemenangan terbesar tahun itu dikeluarkan. Kandidat 35 trade hanya memiliki sembilan trade pada 2026. Angka tersebut merupakan bukti development yang telah diperiksa pengguna.

#### Pin bukti dan replay

**Prioritas uji Backtest dari hasil Observe.** Posisi 1 paling konsisten. Pada 2026 net masih +1,69R dengan tambahan 1 bps per sisi atau +0,88R jika kemenangan terbesar dikeluarkan. Posisi 2 memberi pembanding dengan lebih banyak trade dan net 2026 −0,31R tanpa kemenangan terbesar. Verifikasi memakai tiga ledger terpin di bawah, tahun entry UTC dan stress biaya terpisah. Periksa dampak sizing pada sampel posisi 1 yang jarang.

- Receipt sumber [run.json](runs/gui_20261214_170018_672098_60803b57/run.json), ITER-017. SHA-256 `220ba97e855bddf8ce81e22123d08a63fb223de45884da14ac060953b97764cf`. Master SHA-256 `b77f9c379b1b02f1ee354e837b8ee9b61b86c81401b528c1f3c05a4a0a805ff3`.
- Dependensi repo pada receipt cocok dengan commit `e62af59080aabea7e4505b1c15326e66a9fe7120`. SHA-256 `strategy.py` `c9be4959fc0ed30dcb3548af0394c43ce42dd31fe5471ab7aa09f6234750fb48`. SHA-256 grid `b66f9e26a98568fac84fe1d2d2c896cf95312e4b741f7f06b4f7c612784446a3`.
- Snapshot `tmp/cache/observe/monthly_snapshots/9650e9d99243ed5353240a7d3b272c8e0042119664c651c1c253e6a4e3afe386/INJUSDT-aggTrades-snapshot.parquet`, 210,514,515 baris, SHA-256 `e13bb2660b590b766f3e65d2e7a6689b94300715327e184570e0fe370b217660` telah diverifikasi. Batas print efektif `1703980799900` hingga `1795996800007` ms. `research_data` pada receipt menyimpan pin part dan bukti repair lengkap.
- Replay ordinal historis pada ledger mengikuti kontrak `research_events_v1`. ID native dan aggregate asli tersedia pada sumber typed dan provenance.

| Posisi grid | Configuration ID historis | Ledger checkpoint | SHA-256 ledger |
|---:|---|---|---|
| 1 | `a4ecd5aa4b248298121cb1ef66974b2ff115cef31d879c072227542164201f8f` | `00000187.parquet` | `6b120fec486ea400e3767e145061601e04335587e47a2bf672d241599270c6b2` |
| 2 | `d183eb4ed7d6f2b169a4fadb6bba1b9a1369e69c3779b94ce90bb88d4a6650be` | `00000214.parquet` | `49f4eac62d583c1b32f8aca90e6c7b5ef3d045eb0537901664443607b824eb45` |
| 3 | `9373e99fa1468f2ec03f045d3ab311716cb377a8090a1e4df79c467412dc05d6` | `00000205.parquet` | `ed972260efa7f1ff4af5527ca2e6227ac7077b2cfb8896f036948c92155fbac0` |

Contoh replay berikut menggunakan runner Observe bersama dengan sumber dan kode yang cocok dengan pin di atas. Pakai direktori output baru pada setiap eksekusi.

```powershell
$model = 'model_development/models/mean_reversion_with_rolling_volume profile'
$snapshot = 'tmp/cache/observe/monthly_snapshots/9650e9d99243ed5353240a7d3b272c8e0042119664c651c1c253e6a4e3afe386/INJUSDT-aggTrades-snapshot.parquet'
$output = Join-Path $model 'runs/checkpoint_003_injusdt_reproduction_001'
$observeArgs = @(
    '-B', '-m', 'model_development.phase_1.observe', '--batch',
    '--model', "$model/strategy.py", '--grid-file', "$model/observe_injusdt_checkpoint_003.json",
    '--input', $snapshot, '--output', $output, '--cache-dir', "$model/runs/cache",
    '--start', '2024-01-01', '--end', '2026-11-30', '--venue', 'binance', '--id-policy', 'error',
    '--risk', '1.0', '--entry-fee-bps', '5.0', '--exit-fee-bps', '5.0',
    '--iteration', 'ITER-017', '--checkpoint', 'CHECKPOINT-003', '--inspection-status', 'development'
)
& .venv/Scripts/python.exe @observeArgs
```

Grid beku di atas memakai format Observe. Sejak ITER-018, replay Backtest tersedia
melalui runner Phase 2. Gunakan ketiga objek grid sebagai `model_cases` dalam
format `schema_version=1`, lalu isi `model.start_date/end_date` dan pengaturan
execution. GUI Backtest mengekspor format ini. Ekuitas, risiko per trade dan
leverage ditentukan untuk eksperimen Backtest yang bersangkutan.

## Riwayat iterasi

### ITER-019 — 2026-12-26

- Parent ITER-018. Observe dan Backtest menawarkan `stop_mode=reward_risk` dengan `reward_risk=1.2` dan `tp_atr_band="0.5-3"`. Jarak SL adalah 5/6 jarak TP dari fill. Filter menerima jarak TP minimal 0,5 dan kurang dari 3 kali ATR Wilder(14) dari candle 1H terakhir yang selesai.
- Hipotesis pengujian ETHUSDC. Rentang lebih luas dapat menambah trade dengan target POC lebih jauh. Bandingkan jumlah trade, expectancy net dan kestabilan periode terhadap varian lama. Opsi ini belum diuji pada data pasar.

### ITER-018 — 2026-12-15

- Parent ITER-017. Pengguna meminta sweep Backtest Phase 2 dengan seluruh konfigurasi strategi yang tersedia di Observe. GUI dan planner memakai katalog yang sama, termasuk conditional sweep metode entry, TP/SL, ATR, EMA, fee/R, fee/TP dan kuota. Enam tab standar tersedia pada kedua mode.
- Phase 2 memakai observer strategi yang sama untuk persiapan profil, kandidat, pemeriksaan pada fill, kuota dan outcome. Persiapan memakai cache raw-print yang terikat sumber/config/kode. Print fill diselesaikan melalui ordinal yang disiapkan model, termasuk beberapa print pada milidetik yang sama. Engine lifecycle Phase 2 memiliki otoritas quantity, saldo dan biaya.
- Backtest menentukan quantity dari nilai terkecil antara ekuitas tertutup berjalan × risk_fraction / jarak stop dan ekuitas × max_leverage / harga entry. Tiap varian mempunyai akun independen. GUI menyediakan ekuitas awal, risiko per trade (%) dan leverage maksimum. CLI juga menerima sweep execution pada format grid Phase 2 yang sudah tersedia.
- Hasil exit aktual dikembalikan ke strategi untuk menghitung net loss streak di jendela kuota dan diagnosis jarak. TP/SL serta deadline memakai keputusan pada fill. Candle kosong memblok entry lokal dan exit tetap mengikuti raw prints. Posisi terbuka di cutoff disensor. Fee-only next-print mengikuti batas simulasi engine, termasuk ketiadaan funding dan order book.
- Grid Backtest memakai `schema_version=1`, `model_cases` yang sama dengan Observe, `model.start_date/end_date` (UTC, akhir inklusif), dan `execution.risk_fraction`. Masuk melalui runner `model_development.phase_2.backtest --model ... --batch --grid-file ...`.
- Verifikasi memakai data sintetis untuk GUI/CLI, entry touch/reentry/Extreme, interval 1H/15m, kedua arah, geometri stop/target, compounding, batas leverage, cache dan metadata. Hasil pasar Backtest belum dijalankan. Checkpoint BTCUSDC dan INJUSDT tetap dirujuk melalui pin historisnya.

### ITER-017 — 2026-12-13

- Parent ITER-016. Filter entry `ema_slope_filter` Off/On (default Off) mengikuti interval setup 1H atau 15m. Pakai EMA standar riset pada harga close dengan seed SMA 200 candle dan alpha 2/201.
- Saat keputusan entry, bandingkan EMA dari candle terakhir yang sudah selesai dengan EMA dari candle sebelumnya. Slope positif menerima long dan slope negatif menerima short. Slope datar, arah berlawanan, atau EMA belum siap menolak entry tanpa memakai kuota. Warm-up memerlukan 201 candle untuk dua nilai EMA pertama. Candle kosong memulai ulang seed, sementara jalur exit posisi tetap berjalan.
- Hipotesis: pantulan ke target searah slope lebih sering mencapai tujuan. Sweep Off/On tersedia di Observe.
- Bukti development 2026-12-14 WIB: [sweep EMA On](runs/gui_20261213_174821_337375_eae2bd3a/run.json) pada 24 × 1H BTCUSDC. Dari 128 kombinasi, 16 positif secara total dan nol positif di ketiga tahun. Net terbaik +2,55R dari 63 trade. Kelima pilihan CHECKPOINT-002 memakai EMA Off.

### ITER-016 — 2026-12-13

- Parent ITER-015. Tambahkan rentang TP `[0,5, 1,5)` dan `[0,5, 2)` pada ATR Wilder(14) dari candle 1H terakhir yang selesai. Pilihan lama dan default Off tetap berlaku.
- Katalog Observe menampilkan Maksimum jarak SL terhadap TP: Off, 1,5×, 2×, dan 2,5×. Gunakan filter `min_reward_risk` yang sudah ada dengan nilai kebalikan `None`, `1/1.5`, `0.5`, dan `0.4`. Ukur dari calon fill ke TP dan SL akhir, sebelum biaya dan perbedaan harga eksekusi exit. Kesetaraan pada ambang lolos; penolakan tidak memakai kuota. Filter tidak mengubah level.
- Hipotesis: rentang TP yang lebih luas dapat menambah kesempatan entry. Uji apakah batas maksimum SL/TP meningkatkan payoff net tanpa membuang terlalu banyak pemenang. Bukti awal dari ledger 46 trade pada run `gui_20261213_041146_086891_d1278763`: subset maksimum 1,5× menghasilkan 17 trade dan +0,70R, maksimum 2× menghasilkan 32 trade dan +4,83R, baseline +4,07R. Subset bukan hasil replay. Kombinasi baru belum diuji pada data pasar.

### ITER-015 — 2026-12-12

- Parent ITER-014. Tambahkan `sl_atr_band="1+"` di Observe dan GUI untuk menerima jarak SL akhir minimal 1 ATR Wilder(14) 1H pada calon fill. ATR wajib tersedia dari candle 1H yang sudah selesai. Tidak ada batas atas. Pilihan Off dan `1-2` tetap berlaku.
- Tambahkan `minimum_stop_to_target=0.8` untuk metode `attempt_extreme_minimum`. Jarak SL akhir adalah jarak terbesar antara ekstrem percobaan dan 0,8 kali jarak ke TP. Evaluasi filter SL/ATR setelah SL akhir dihitung. Nilai ini juga dapat disweep bersama pilihan lama.
- Hipotesis: batas bawah 1 ATR mengurangi stop sempit sambil mempertahankan kandidat dengan SL di atas 2 ATR. Minimum 0,8× TP menguji payoff dengan pelebaran SL yang lebih kecil. Belum ada replay data pasar untuk pilihan baru.

### ITER-014 — 2026-12-12

- Parent ITER-013. Katalog sweep Observe baru memensiunkan ATR harian P15–P85 dan batas Risk/Reward aktual. Grid lama yang memakai `atr_filter` atau `min_reward_risk` tetap menjalankan aturan historisnya. Fee/TP tersedia dengan Off, 5%, 10%, 15%, 20%, dan 25%.
- Filter jarak TP/ATR menawarkan Off, `[0,5, 1)` atau `[1, 2)`. Padanan SL/ATR menawarkan Off atau `[1, 2)` dan memakai stop akhir. Keduanya memakai Wilder ATR(14) dari candle 1H terakhir yang selesai pada calon fill, dengan seed dari 24 jam sebelum jam mulai observasi. Seed ulang setelah candle 1H kosong. Kandidat tanpa ATR yang siap ditolak ketika filter aktif. Penolakan tidak memakai kuota entry.
- SL tepat tetap memakai `reward_risk`, dengan `5/6` untuk jarak SL `1,2 ×` jarak TP. Extreme juga dapat memilih `attempt_extreme_minimum`, yang mempertahankan stop struktural kecuali perlu diperlebar sampai `minimum_stop_to_target ×` jarak TP. Pada `attempt_extreme`, `min_extreme_stop_to_target` adalah syarat masuk opsional yang mempertahankan stop asli. Kedua pilihan baru menawarkan `1`, `1,2`, dan `1,5` kali jarak TP.
- `max_holding_hours` Off/24/48 menetapkan batas dari waktu fill. Pemicu TP/SL yang sudah tercatat sebelum deadline tetap dieksekusi pada print berikutnya. Tanpa pemicu sebelumnya, tutup pada print pertama saat atau setelah deadline dengan fee dan alasan `time_exit_next_print`. Posisi tanpa print exit dalam periode tetap terbuka. Horizon diagnosis episode tetap terpisah.
- Hipotesis: target dalam rentang ATR yang terjangkau dan stop yang cukup terhadap target memperbaiki payoff setelah biaya. Kandidat 33, 46/57 dan 13 trade berasal dari penyaringan entry tersimpan. Replay pasar ITER-014 belum dijalankan.

### ITER-013 — 2026-12-10

- Parent ITER-012. Pemilik meminta satu candle kosong tidak membatalkan Observe dan jendela 64 × 15m tetap 16 jam.
- Bukti: CSV asli BTCUSDC 2026-10-27 memuat ID 313711204 pada 00:02:46.192 UTC dan ID 313711205 pada 00:30:06.090 UTC. Snapshot dan partisi bulanan sama; candle 00:15–00:30 UTC kosong. CSV dan sumber historis dipertahankan.
- Kebijakan: blok entry selama profil tidak lengkap, reset kandidat dan seed indikator pada rangkaian data baru, lanjutkan exit pada print aktual, dan catat rentang. Pada kejadian tersebut entry 64 × 15m boleh kembali dinilai mulai 16:30 UTC / 23:30 WIB 27 Oktober jika candle sesudah jeda lengkap.
- Cache candle terverifikasi sebelumnya dapat dipakai karena builder candle tidak berubah; cache persiapan model memakai fingerprint sumber baru. Tidak ada pemulihan in-place run gagal.

### ITER-012 — 2026-12-10

- Parent ITER-011. Pemilik menyederhanakan GUI menjadi tiga jendela gabungan 200 × 1H / 24 × 1H / 64 × 15m. Pilihan 100 bar dan kontrol interval terpisah dikeluarkan dari sweep baru.
- Hipotesis: profil 16 jam dengan candle 15m dapat menghasilkan peluang lebih sering dan konfirmasi lebih cepat dibanding profil 24 jam dengan candle 1H. Belum ada market replay baru.
- Planner memakai pasangan katalog untuk grid/CLI/preview yang sama, dan warm-up mengikuti durasi profil terpanjang yang dipilih.

### ITER-011 — 2026-12-09

- Parent ITER-010. Tambah cap estimasi fee terhadap reward ke TP. Uji awal Off / 10% / 15% dipilih agar bisa membandingkan pertukaran antara biaya dan frekuensi pantulan.
- Hipotesis: saat stop ditetapkan secara struktural, fee/TP menyaring potensi profit yang terlalu tipis meski fee/R rendah. Pada stop Reward:Risk tetap, kedua batas hampir ekuivalen setelah konversi.
- Cek deskriptif ledger development `gui_20261209_032121_693866_2ad112cf`, Extreme POC, stop ekstrem, fee/R Off. Di kelompok TP 0,5–<1 ATR dan SL 1–<2 ATR, 0 dari 18 fill lama memenuhi 10% dan 5 memenuhi 15%. Hasil ini menyaring ledger yang telah terisi. Dampak pada entry berikutnya dan kuota diuji melalui replay terpisah.

### ITER-010 — 2026-12-09

- Parent ITER-009. Ukur TP%/SL% dan TP/ATR/SL/ATR untuk mencari pola antara jarak, biaya, peluang target tercapai, dan waktu holding. Tetap memakai konfigurasi Observe dan exit yang dipilih.
- Cache menyimpan persiapan sinyal, profil yang sudah dipakai dalam persiapan, dan data diagnostik pra-replay. Identity mengikat sumber, periode, konfigurasi pembentukan setup dan versi kalkulasi. Fee/R, minimum Reward:Risk, cap POC dan besaran kuota di antara mode harian memakai persiapan yang sama. Snapshot bulanan kini memakai identitas stabil agar cache candle ikut terpakai lintas run.
- Hipotesis: dua trade dengan rasio identik dapat berperilaku berbeda karena target/stop berbeda relatif terhadap volatilitas dan biaya. Tidak ada market replay baru.

### ITER-009 — 2026-12-08

- Parent ITER-008. Pengguna membedakan maksimum Risk:Reward 1:1 / 1.2:1 / 1.5:1 dari minimum Reward:Risk 1.5:1. Tambahkan filter entry aktual dan Off sebagai pembanding, tanpa mengubah level exit.
- Perubahan: satu threshold minimum reward/risk yang dinormalisasi, dievaluasi pada harga fill dan TP/SL final, bukti penolakan dan sweep katalog/GUI independen. Filter berada di Filter entry, berbeda dari metode SL pada Risk management.
- Hipotesis: menolak reward yang terlalu kecil terhadap risk dapat memperbaiki payoff rata-rata, dengan kemungkinan mengurangi frekuensi dan win rate. Verifikasi sintetis/GUI belum merupakan bukti edge; tidak ada market replay baru pada implementasi.

- Verifikasi ITER-009: 177 tests dan 4 subtests lulus (strategy/GUI/dispatch/Observe batch-resume), termasuk kedua arah, ambang inklusif, fill aktual, TP/SL final, quota, raw 1H/15m dan sweep 320 kombinasi. Agent API Streamlit mengonfirmasi Off + empat pilihan aktif bersama; server pengujian dihentikan. Tidak ada market replay baru.

### ITER-008 — 2026-12-08

- Parent ITER-007. Pengguna memilih ATR 14 hari dengan persentil pembanding 14 hari dan middle band 15/70/15 untuk strategi dan GUI.
- Perubahan: filter Off/P15-P85 pada calon entry, ATR Wilder harian dari kalkulator bersama, referensi causal 14 nilai ATR sebelumnya, diagnostics dan warm-up snapshot bersama. Konfigurasi ATR independen dari interval profil, target, stop dan fee/R.
- Hipotesis: kondisi volatilitas tengah lebih cocok bagi pantulan ke equilibrium dibanding dua ekor distribusi terbaru. Uji sintetis meliputi kausalitas, kuantil inklusif, volatilitas rendah/tinggi, quota dan sweep. Belum ada market replay untuk filter ini.

### ITER-007 — 2026-12-07

- Parent ITER-006. Pengguna meminta filter maksimum fee/R dalam tiga threshold di strategi dan GUI. Alternatif awal dipilih 0.05R, 0.10R, 0.20R dengan Off sebagai pembanding.
- Perubahan: periksa fee/R pada calon fill memakai tarif runner dan SL aktual sebelum kuota terpakai. Strategi tetap memiliki keputusan filter; runner hanya menyuplai tarif melalui hook opsional. GUI memakai katalog dan menyimpan threshold efektif untuk tiap job.
- Hipotesis: membatasi biaya terhadap risiko awal mengurangi entry dengan jarak stop terlalu dekat. Verifikasi sintetis dan GUI; belum ada market replay atau klaim profitabilitas threshold.

### ITER-006 — 2026-12-06

- Parent ITER-005. Pengguna meminta Extreme selalu menunggu candle konfirmasi dengan crossing VAL/VAH dan body searah mean reversion, lalu entry candle berikutnya.
- Perubahan: entry intrabar dihapus dari Extreme. Candle pemicu dan candle sesudahnya memakai satu aturan konfirmasi close. Profil tetap rolling, exit tetap ditetapkan saat fill.
- Hipotesis: konfirmasi close menekan entry dari crossing sesaat saat dorongan menuju ekstrem masih berlanjut. Verifikasi sintetis mencakup candle salah arah/doji, close di luar VA, perpindahan batas, expiry dan first-print fill 1H/15m. Belum ada market replay iterasi ini.

### ITER-005 — 2026-12-06

- Parent ITER-004, CHECKPOINT-001 tetap pembanding beku.
- Hipotesis: penolakan ekstrem profil rolling dan kembalinya harga ke VA memberi peluang pantulan menuju POC atau batas VA seberang. Interval dan panjang profil dapat disweep bersama metode stop.
- Implementasi: Extreme dua jalur, TP independen, stop ekstrem percobaan, interval 1H/15m dan conditional sweep. Identitas print opsional pada runner bersama menjaga urutan fill dalam milidetik yang sama.
- Verifikasi: fixture sintetis dan GUI; belum ada hasil market-data atau seleksi checkpoint baru. Bukti pantulan yang jarang mencapai target atau membutuhkan berhari-hari akan melemahkan tujuan pantulan pendek.

### ITER-004 — 2026-12-06

- Parent: ITER-003. Koreksi pengguna: TP mean reversion selalu POC. Tambahkan dua metode stop, dua buffer dan tiga rasio Reward:Risk, serta enam bagian GUI standar.
- Hipotesis: rasio stop berbasis jarak POC menjaga target equilibrium dan memungkinkan perbandingan budget risiko yang berbeda. Kontrol: stop ekstrem profil 0,1%; hanya metode stop berubah pada perbandingan yang sama.
- Bukti: verifikasi sintetis model, runner dan GUI. Konfigurasi baru belum dijalankan pada data pasar. Checkpoint belum dipilih.

### ITER-003 — 2026-12-06

- Parent: ITER-002. Pengguna meminta target 1:1, batas trade harian seperti preset Burst dengan jam mulai dari setup pertama, dan filter jarak maksimum POC 3%/5% pada strategi dan GUI.
- Hipotesis: TP yang lebih dekat dapat menangkap pantulan pendek; pembatasan entry dapat mengurangi fade berulang saat pasar bergeser. Kontrol: POC, filter jarak Off, kemudian bandingkan pada kuota dan sampel yang sama.
- Default GUI: 1×, TP POC, filter jarak Off. Grid CLI contoh membandingkan POC dan 1R. Bukti konfigurasi baru: tes sintetis; market Observe belum dijalankan. Checkpoint belum dipilih.

### ITER-002 — 2026-12-05

- Parent: ITER-001. Pengguna meminta implementasi desain Observe dua profil pada strategi dan GUI.
- Perubahan: profil pendek sebagai konteks, penghitungan episode, perbandingan touch/reentry, konfirmasi berbatas waktu, dan diagnosis pascastop. Aturan awal dari dalam VA panjang ke VAL/VAH tetap menjadi pemicu episode.
- Keputusan implementasi: konfirmasi dan horizon eksklusif, satu episode per instrumen/config, overlap dinormalisasi lebar VA pendek. Exit trade tetap stop/POC, terpisah dari horizon diagnosis.
- Bukti: pemeriksaan sintetis strategi/runner/GUI. Run pasar belum dijalankan untuk konfigurasi ini. Checkpoint belum dipilih.

### ITER-001 — 2026-12-04

- Parent: awal keluarga. Implementasi dan parameter efektif ada di `strategy.py` dan `observe_grid.json`.
- Keputusan pengguna: jendela rolling 200 × 1H, masuk dari dalam Value Area menuju VAL/VAH, target POC, stop 0,1% di luar ekstrem seluruh profil.
- Setelan awal implementasi: 50 bin, Value Area 70%, sinyal intrajam, target dan stop dibekukan per posisi.
- Bukti pasar: `not-run`. Checkpoint: belum dipilih.
