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

Gunakan `model_development/phase_1/observe.py --batch` dengan path `strategy.py` yang dikutip, `observe_grid.json`, file aggTrade Parquet, direktori cache dan output fisik, `--start`, `--end`, `--venue`, `--risk`, `--iteration ITER-001`, dan `--inspection-status` yang sesuai. Risk tetap dan default fee 4 bps per sisi. Tentukan instrumen, venue, periode development, dan batas OOS sebelum run pertama.

Laporkan jumlah trade, alasan exit, dan expectancy kotor serta net per arah dan instrumen. Gunakan versi sesi New York sebagai pembanding mekanisme bila cakupan dan asumsi eksekusi bisa disamakan. Expectancy net yang lemah atau negatif pada cakupan yang telah ditetapkan akan melemahkan premis.

## Riwayat iterasi

### ITER-001 — 2026-12-04

- Parent: awal keluarga. Implementasi dan parameter efektif ada di `strategy.py` dan `observe_grid.json`.
- Keputusan pengguna: jendela rolling 200 × 1H, masuk dari dalam Value Area menuju VAL/VAH, target POC, stop 0,1% di luar ekstrem seluruh profil.
- Setelan awal implementasi: 50 bin, Value Area 70%, sinyal intrajam, target dan stop dibekukan per posisi.
- Bukti pasar: `not-run`. Checkpoint: belum dipilih.
