# Konsep dan matriks order flow

Versi interpretasi `order_flow_v1`. Dokumen ini merangkum [aturan riset yang disepakati](RESEARCH_CONVENTIONS.md#order-flow-price-movement--agreed-2026-10-28) dan mencocokkannya dengan implementasi bersama `indicator/research/order_flow.py` di proyek Golden Goose. Aturan klasifikasi di bawah mengikuti kesepakatan riset. Angka pada konfigurasi merupakan default awal yang bisa diubah dan belum dikalibrasi terhadap hasil pasar.

## Pengukuran

Kerangka ini membaca **respons harga terlebih dahulu**. Magnitudo dan arah gerak harga menggambarkan apa yang terjadi pada candle. Volume dan delta memberi konteks tentang aktivitas yang menyertai gerak tersebut. Label per candle dan interpretasi urutan candle disimpan terpisah.

| Ukuran | Definisi |
|---|---|
| Buy volume, `B` | Kuantitas transaksi yang dieksekusi oleh agresor beli |
| Sell volume, `S` | Kuantitas transaksi yang dieksekusi oleh agresor jual |
| Volume total, `V` | `B + S` dalam satuan kuantitas yang sama |
| Delta, `Δ` | `B − S`. Positif berarti kuantitas agresor beli lebih besar, negatif berarti kuantitas agresor jual lebih besar |
| CVD | Akumulasi delta sejak awal segmen. Default riset mereset pada 00.00 UTC |
| Return harga bertanda, `r` | `(close − open) / open` dengan harga open positif |
| Magnitudo | `abs(r)` untuk gerak harga dan `abs(Δ)` untuk delta |
| Alignment | `aligned` jika tanda `r` dan `Δ` sama dan keduanya nonnol. `opposed` jika tandanya berlawanan. `neutral` jika salah satunya nol |

Volume sisi diambil dari transaksi yang memiliki data agresor. Saat agregasi ke timeframe pilihan, jumlahkan volume beli dan jual, hitung delta dari kedua jumlah tersebut, lalu hitung CVD pada timeframe itu. Harga memakai open dan close candle pilihan. High dan low tetap tersedia di OHLCV, sedangkan matriks menggunakan badan candle sebagai ukuran respons harga.

Arah CVD dibaca dari **perubahannya selama interval yang dinilai**. Misalnya, CVD dari −100 ke −40 bertambah +60 walaupun level akhirnya masih negatif.

## Baseline persentil

Setiap candle dibandingkan dengan **10 candle selesai sebelumnya** pada timeframe yang sama. Candle yang sedang dinilai dikeluarkan dari baseline. Hitung persentil secara terpisah untuk `V`, `abs(Δ)`, dan `abs(r)`, memakai interpolasi linear.

| Kelas | Kondisi default |
|---|---|
| Low | Nilai saat ini < P15 |
| Typical | P15 ≤ nilai saat ini ≤ P85 |
| High | Nilai saat ini > P85 |
| Warmup | Riwayat referensi belum cukup |

Nilai yang tepat di ambang masuk Typical. Kelas menyatakan posisi relatif terhadap riwayat setempat. Frekuensi High atau Low pada hasil aktual dapat berbeda dari 15%. Perubahan timeframe memerlukan agregasi dan perhitungan ulang.

## Matriks kondisi per candle

Baris menunjukkan kelas **volume total** dan **magnitudo delta**. Kolom menunjukkan kelas **magnitudo gerak harga open-to-close**. Matriks mencakup seluruh 27 kombinasi kelas setelah warmup.

| Volume total | Magnitudo delta | Gerak Low | Gerak Typical | Gerak High |
|---|---|---|---|---|
| Low | Low | Lack of participation | Low-volume typical movement | Path of least resistance |
| Low | Typical | Lack of participation | Low-volume typical movement | Path of least resistance |
| Low | High | Lack of participation | Low-volume typical movement | Path of least resistance |
| Typical | Low | Typical | Typical | Typical |
| Typical | Typical | Typical | Typical | Typical |
| Typical | High | Typical | Typical | Typical |
| High | Low | High-volume churn | Typical | Low-delta expansion |
| High | Typical | Typical | Typical | Typical-delta expansion |
| High | High | Absorption | Typical | Lihat matriks alignment |

| Alignment saat ketiga ukuran High | Label | Arti operasional |
|---|---|---|
| Harga naik dan delta positif | Initiative | Buyer initiative. Gerak harga naik dan flow beli selaras |
| Harga turun dan delta negatif | Initiative | Seller initiative. Gerak harga turun dan flow jual selaras |
| Harga naik dan delta negatif, atau harga turun dan delta positif | Opposing expansion | Gerak harga besar berlawanan dengan arah delta |
| Neutral | Unclassified | Cabang penanganan classifier untuk alignment netral |

- **Absorption** muncul saat volume dan magnitudo delta High, sementara gerak harga Low. Tanda gerak kecil tersebut boleh searah, berlawanan, atau netral.
- **High-volume churn** menunjukkan volume High dengan magnitudo delta dan gerak harga Low. Label ini membandingkan magnitudo terhadap riwayat, sehingga tingkat keseimbangan volume kedua sisi perlu dibaca dari nilai volumenya sendiri.
- **Low-delta expansion** dan **typical-delta expansion** mempertahankan informasi bahwa harga bergerak besar meskipun magnitudo delta berada di kelas Low atau Typical.
- **Path of least resistance** menunjukkan gerak High dengan volume Low. **Lack of participation** menunjukkan gerak Low dengan volume Low. Keduanya berlaku untuk semua kelas delta. **Low-volume typical movement** mengisi kasus gerak Typical pada volume Low.
- **Typical** adalah label utama untuk seluruh baris volume Typical. Flag `high_expansion` tetap aktif bila gerak harga High, dan arah harga, arah delta serta alignment tetap tercatat.

Label mendeskripsikan pola transaksi dan respons harga yang terukur. Penyebab seperti penyerapan oleh peserta tertentu, likuiditas tipis, atau posisi terjebak memerlukan bukti tambahan.

## Matriks kondisi urutan candle

**Initiative** adalah label satu candle. **Aggression** menilai dukungan yang bertahan dalam sebuah urutan. **Exhaustion** menilai dukungan yang melemah atau berlawanan ketika harga masih maju dalam arah urutan.

Jendela temporal default memakai **5 candle selesai** dalam satu hari CVD UTC. Kelima candle harus sudah memiliki label per candle. Dengan baseline 10, kesiapan paling awal memerlukan 15 candle secara keseluruhan dan lima candle evaluasi di hari UTC yang sama. Baseline persentil boleh mencakup hari sebelumnya. Setelah reset, jendela temporal harus terisi kembali.

Untuk setiap jendela, tetapkan arah referensi `d` dari tanda **close candle sebelum candle saat ini dikurangi open candle pertama dalam jendela**. Gunakan `d = +1` untuk naik, `−1` untuk turun, dan `0` untuk netral. Arah ini dipakai konsisten selama penilaian jendela.

| Kondisi | Syarat |
|---|---|
| Aggression support | `d` nonnol. Minimal **2 initiative searah** dalam 5 candle. Candle lainnya harus berlabel Typical atau Low-volume typical movement. Progres harga dari open pertama ke close terkini dan perubahan CVD sejak sebelum jendela sampai candle terkini sama-sama positif setelah dikalikan `d` |
| Bukti pelemahan volume sisi sendiri | Volume agresor beli saat ini lebih kecil dari candle sebelumnya untuk arah naik, atau volume agresor jual saat ini lebih kecil untuk arah turun |
| Bukti pelemahan delta searah | `0 < d × Δ_sekarang < d × Δ_sebelumnya`. Contohnya, delta +100 → +60 → +20 masih menambah CVD sambil menunjukkan pelemahan dorongan beli |
| Bukti opposing CVD | Arah naik membutuhkan close baru yang lebih tinggi dengan CVD lebih rendah daripada saat close tertinggi sebelumnya dalam jendela. Arah turun membutuhkan close baru yang lebih rendah dengan CVD lebih tinggi daripada saat close terendah sebelumnya. Jika close referensi seri, pilih yang pertama |
| Konfirmasi exhaustion | Close saat ini maju relatif terhadap close sebelumnya dalam arah `d`, dan magnitudo badan **Low atau Typical**. Syarat ini dan bukti flow dievaluasi pada candle yang sama setelah tersedia |
| Exhaustion karena weakening support | Konfirmasi exhaustion **dan** setidaknya satu dari pelemahan volume sisi sendiri atau pelemahan delta searah |
| Exhaustion karena opposing CVD | Konfirmasi exhaustion **dan** bukti opposing CVD |

Subtipe exhaustion dapat muncul bersamaan. Badan kecil sendiri belum memenuhi syarat. Perbandingan opposing CVD menggunakan **close dan CVD pada timestamp yang sama** untuk masing-masing titik. Aggression mengizinkan candle Typical di antara initiative selama progres bersih harga dan CVD tetap selaras.

| Kondisi akhir jendela | `temporal_state` | `aggression` |
|---|---|---|
| Jendela belum siap | `warmup` | False |
| Satu atau kedua subtipe exhaustion terkonfirmasi | `exhaustion` | False. Flag `aggression_support` tetap disimpan bila terpenuhi |
| Jendela siap, aggression support terpenuhi, tanpa exhaustion terkonfirmasi | `aggression` | True |
| Jendela siap, tanpa kedua pola temporal di atas | `none` | False |

Satu candle dapat, misalnya, berlabel **Absorption** sekaligus mengonfirmasi **Exhaustion**. Label pertama menggambarkan candle tersebut. Status kedua menggambarkan konteks urutannya.

## Kesiapan data dan penggunaan di model

| Bagian | Kontrak riset |
|---|---|
| Input | OHLCV terukur dengan volume agresor beli dan jual, candle berurutan dan UTC-aligned |
| Waktu | `CandleContext` mengizinkan candle yang sudah tutup dan tersedia pada waktu keputusan. Ketersediaan label mengikuti ketersediaan dependensi historisnya |
| Status | `base_status` untuk klasifikasi candle, `temporal_status` untuk urutan candle, dan `status` gabungan |
| Bukti yang disimpan | Label, tiga kelas dan ambangnya, `high_expansion`, arah harga dan delta, alignment, volume sisi, delta, CVD, arah temporal, jumlah initiative, titik referensi serta flag masing-masing alasan exhaustion |
| API bersama | `interpret_order_flow(context, timeframe=...)` untuk tabel historis dengan pengecekan candle terbaru. `order_flow_features(candles)` untuk kalkulasi atas candle selesai yang telah disiapkan melalui context |

Pada 8H hanya ada tiga candle dalam satu hari UTC. Jendela temporal default lima candle karenanya belum bisa siap dalam satu hari, sementara label **initiative satu candle** bisa siap setelah baseline 10 candle. Pilih field kesiapan sesuai sinyal yang digunakan.

**Alignment harga–delta** merupakan bagian dari definisi initiative. **Kesamaan arah initiative dengan posisi trading** merupakan keputusan strategi yang terpisah. Contohnya, filter VWAP dapat meminta label initiative pada candle pemicu dan kemudian, jika disepakati, menambahkan syarat buyer initiative untuk long atau seller initiative untuk short. Model memiliki keputusan entry dan exit, sedangkan classifier menyediakan bukti order flow.

Sumber implementasi di proyek Golden Goose adalah `indicator/research/order_flow.py`, `indicator/research/cvd.py`, dan `utils/closed_candle_context.py`. Riwayat kesepakatan, default awal, dan batas interpretasi tercatat di [Research Conventions](RESEARCH_CONVENTIONS.md).
