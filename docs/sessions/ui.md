# Sesi: UI (research GUI)

**Jenis:** `ui` — menerjemahkan katalog variasi model ke GUI Observe/Backtest.
**Pemilik state:** `ui_status` di `docs/catalogue/<strategy>.json` +
`model_development/research_gui.py` (implementasi).

## Baca sebelum mulai (urut)

Ikuti [urutan mulai atau lanjutkan sesi](../../HANDOFF.md#0-mulai-atau-lanjutkan-sesi), lalu baca bagian yang relevan di bawah.

1. `docs/catalogue/<strategy>.json` — sumber definisi field dan variasi jika
   tersedia. Jika katalog belum ada, lihat
   [standar variasi](../../model_development/models/README.md) dan catat
   kebutuhan katalog untuk sesi Model Development.
2. [Panduan GUI riset](../../model_development/README.md) dan implementasi di
   `model_development/research_plan.py` serta `model_development/research_gui.py`.
   Gunakan skill `golden-goose-gui-dev` bila terpasang pada AI yang dipakai.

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
