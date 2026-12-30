# Sesi: UI (research GUI)

Mulai melalui [AGENTS](../../AGENTS.md), sekali per percakapan. Baca hanya
bagian domain yang diperlukan. Pemeliharaan status/log mengikuti rolling
documentation di AGENTS; perbarui konteks pada penutupan unit kerja terkait.

**Jenis:** `ui` — menerjemahkan katalog variasi model ke GUI Observe/Backtest.
**Pemilik state:** `ui_status` di `docs/catalogue/<strategy>.json` +
`model_development/research_gui.py` (implementasi).

## Baca sebelum mulai (urut)

Baca bagian di bawah sesuai tugas. HANDOFF/log hanya entri terkait bila melanjutkan atau ada dependency.

1. `docs/catalogue/<strategy>.json` — sumber definisi field dan variasi jika
   tersedia. Jika katalog belum ada, lihat
   [standar variasi](../../model_development/models/README.md) dan catat
   kebutuhan katalog untuk sesi Model Development.
2. [Panduan GUI riset](../../model_development/README.md) dan implementasi di
   `model_development/research_plan.py` serta `model_development/research_gui.py`.
   Gunakan skill `golden-goose-gui-dev` bila terpasang pada AI yang dipakai.

## Kontrak kontrol bersama — 2026-12-20

Berlaku pada Mean Reversion with Rolling Volume Profile, Mean Reversion By
Volume Profile dan Burst Breakout. Judul, satuan, tab dan urutan kontrol
bersama mengikuti definisi di research_gui.py. Katalog memetakan runner key
strategi ke judul yang sama. Periksa kontrol existing sebelum menambahkan
kontrol baru atau membuat label sendiri.

| Tab | Judul dan urutan kontrol bersama |
| --- | --- |
| Setup | Candle/profil dan pembentukan setup khusus strategi |
| Order Flow | Konfirmasi order flow, lalu kontrol konfirmasi khusus strategi |
| Filter entry | Maksimum fee/R, Maksimum fee/TP, Jarak TP / ATR 1H, lalu filter khusus strategi |
| Risk management | Take Profit, Stop Loss, Reward:Risk, kontrol stop khusus metode, Max Holding Period, lalu batas entry |
| Position sizing | Observe: Risiko tetap per trade (quote). Backtest: Ekuitas awal, Risiko per trade (%), Leverage maksimum. Varian sizing setelah kontrol dasar |
| Dataset dan periode | Sumber data, Aset/dataset, Tanggal mulai, Tanggal terakhir (inklusif), Fee per sisi (bps), Kontinuitas ID |

Gunakan SWEEP_TABS, SHARED_CONTROL_TITLES, RISK_CONTROL_ORDER,
FILTER_CONTROL_ORDER, sweep_position_sizing dan sweep_dataset existing.
Judul canonical berlaku pada widget, pesan validasi, preview dan histori.
Pesan field wajib menyebut tab lokasi field. Kontrol yang didukung strategi
mengikuti urutan relatif yang sama. Partial TP adalah kontrol parsial dengan
makna tersendiri. Batas harian UTC dan batas per sesi NY harus mempertahankan
keterangan waktunya. Basis tanggal UTC/NY dan DST dijelaskan lewat caption
atau help sementara judul field tanggal tetap sama.

Default, pilihan sah, runner key, widget key dan rumus mengikuti kontrak
strategi. Fitur khusus strategi tetap ditempatkan di tab fungsionalnya.
Satu renderer bersama menangani sizing dan dataset. Setiap perubahan
kontrol bersama diuji di ketiga strategi pada Observe dan Backtest,
termasuk nilai yang dikirim ke settings/grid.

## Batasan

- Setiap konfigurasi strategi GUI memakai enam bagian tetap, berurutan: **Setup**, **Order Flow**, **Filter entry**, **Risk management**, **Position sizing**, **Dataset dan periode**. Isi mengikuti strategi dan katalog. Bagian tanpa fitur tetap ditampilkan sebagai tab kosong. Pilihan turunan metode hanya menambah job pada metode yang menggunakannya; pemilihan beberapa metode menghasilkan gabungan variasi sah.

- **UI tidak boleh mendefinisikan field/variabel baru sendiri.** Semua kontrol,
  label, alternatif, dan sweep diturunkan dari katalog. Mismatch = tandai
  `supported:false` + catat di `ui_status`, atau minta sesi model-dev
  memperbarui katalog dulu.
- Implementasi di `research_gui.py` + runner planner yang sudah ada; tidak
  membuat frontend/runner paralel.
- Parity: resolved configuration yang sama + data yang sama harus menghasilkan
  entry/exit/akuntansi yang sama dengan runner (syarat "GUI acceptance" v1).
- Warm-up/readiness mengikuti [kontrak runner](system.md#research-warm-up-dan-readiness).
  GUI menampilkan hasil validasi/readiness yang sama; jangan menambahkan
  pemblokiran warm-up tersendiri hanya pada tombol Run.

## Output yang ditulis (bila berubah)

Jangan menulis dokumen hanya karena prompt selesai; ikuti aturan Ekonomi log,
commit, dan konteks di [AGENTS.md](../../AGENTS.md) bagian teratas.

1. Update `ui_status` di `docs/catalogue/<strategy>.json`
   (`implemented`/`pending`/`last_sync`) hanya bila status implementasi berubah.
2. [SESSION_LOG](../log/SESSION_LOG.md) — hanya bila pemicu aturan ekonomi log
   berlaku.

## Prompt & caching

Konten stabil (katalog, kontrak sesi) di depan; status implementasi yang
berubah-ubah di belakang. Katalog adalah prefix yang baik karena jarang
berubah antar-turn.
