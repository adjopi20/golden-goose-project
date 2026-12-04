# Desain: Sistem Kolaborasi Multi-Sesi AI

Fase 1 berlaku sejak 26 November 2026. Ikuti
[AGENTS.md](../../AGENTS.md), [titik masuk sesi](../../HANDOFF.md#0-mulai-atau-lanjutkan-sesi),
dan kontrak sesi untuk prosedur yang berlaku. Rencana fase lanjutan ada di §11.

## 1. Tujuan

Empat sasaran kerja pengguna:

1. **Hemat token** — setiap sesi AI baru memuat konteks seminimal mungkin.
2. **Efisien & efektif** — tidak ada kerja ganda, tidak ada pencarian ulang.
3. **Scalable** — jumlah model/sesi bertambah tanpa bootstrap yang membengkak.
4. **Reliable & sistemik-repeatable** — alur yang sama diulang dengan hasil
   konsisten, oleh AI mana pun (ChatGPT atau DeepSeek Harness).
5. **Disaster recovery** — `git clone` dari GitHub di laptop baru sudah cukup
   untuk melanjutkan kerja: aturan, katalog, log, dan mekanisme kerja ikut
   ter-clone.

Empat jenis sesi kerja yang dipakai pengguna:

| Jenis sesi | Cakupan | Karakter |
| --- | --- | --- |
| Audit & perbaikan | Production + development, tersambung server | read-only + perbaikan eksplisit |
| Model Development | 1 model = 1 sesi, siklus penuh (premise → phase 1/2/3 → paper → live) | paling fleksibel |
| UI | research GUI untuk kombinasi/variasi model | butuh jembatan katalog (§6) |
| Project System | engine, backtest, arsitektur, operasional umum | pengambil keputusan teknis |

## 2. Prinsip inti

1. **Satu sumber kebenaran = branch `main` repo GitHub.** Semua aturan, katalog, log,
   kontrak sesi, dan helper yang dibagikan ada di repo. Bukti lokal seperti
   data dan hasil run tetap perlu disalin atau diakses melalui lokasi asalnya.
2. **Bootstrap O(1).** Agent baru cukup baca satu file kecil (≤1 halaman)
   untuk tahu "di mana saya, apa yang sedang dikerjakan, file mana yang harus
   saya baca untuk tugas ini".
3. **Baca malas (lazy read).** Tidak ada sesi yang membaca semuanya; tiap
   sesi baca lapisan minimum sesuai domainnya. Ini kunci hemat token.
4. **Tulis kecil & berstruktur.** Setiap sesi punya file output wajib
   berformat ketat. Log append-only, state per-domain terpisah. Satu sesi bertugas menulis per domain.
5. **Git = memori + transport + backup.** Branch tugas bersifat sementara dan
   harus kembali ke `main` setelah diverifikasi. Riwayat commit per folder model
   adalah memori paling andal: sesi baru rehidrasi konteks dari
   `git log -- <folder model>` + BRIEF model.

## 3. Peta "memori" di dalam repo

| File | Isi | Penulis | Pembaca | Target |
| --- | --- | --- | --- | --- |
| `HANDOFF.md` (root) | Titik masuk dan snapshot global | semua sesi | semua sesi (bagian awal dahulu) | titik masuk ≤1 halaman |
| `AGENTS.md` | Aturan & precedence, append newest-first | user / sesi system | semua (2–3 seksi teratas, lalu grep domain) | sebagaimana adanya |
| `docs/sessions/{audit,model-dev,ui,system}.md` | Kontrak sesi: baca-apa-sebelum-mulai, tulis-apa-sebelum-selesai | sesi system | agent di sesi itu | ~0.5 halaman tiap |
| `docs/catalogue/<strategy>.json` | Katalog variasi machine-readable (§6) | sesi model-dev | sesi UI, runner, GUI | per strategy |
| `model_development/models/<model>/BRIEF.md` | Ringkasan hidup model: checkpoint, ITER terakhir, eksperimen terbuka, keputusan pending | sesi model-dev | sesi model-dev & UI | ≤1 halaman |
| dokumen strategi di `model_development/models/<model>/` | Sejarah penuh iterasi (sudah ada) | sesi model-dev | dibaca seksi terakhir saja, kecuali perlu | sejarah |
| `docs/log/SESSION_LOG.md` | Progres, kendala, dan penutupan, append-only | semua sesi | entri terbaru untuk tugas yang relevan | tumbuh |
| `docs/incidents/` | Satu file per insiden production | sesi audit | audit & system | per insiden |
| `docs/decisions/` | Mini-ADR keputusan teknis | sesi system | semua | per keputusan |
| `.agents/skills/<nama>/SKILL.md` | Instruksi agent (sudah ada + tambahan) | sesi system | sesi terkait | — |
| `.agents/tools/<agent>/` | Helper khusus satu AI | AI bersangkutan | AI bersangkutan | — |

## 4. Kontrak 4 jenis sesi

### 4.1 Audit & perbaikan (tersambung server)

- Baca: `HANDOFF.md` → seksi produksi `AGENTS.md` → skill `production-audit`
  → `docs/incidents/` terakhir.
- Tulis: findings → `docs/incidents/<tanggal>-<kasus>.md`, 1 entri
  `SESSION_LOG`, update status produksi di `HANDOFF.md`.
- Tetap read-only kecuali perbaikan yang disetujui pengguna eksplisit.
  Heartbeat = liveness, bukan bukti siap trading.

### 4.2 Model Development (1 model = 1 sesi)

- Baca: `HANDOFF.md` → `docs/sessions/model-dev.md` → `BRIEF.md` model →
  katalog model → **2 iterasi terakhir** `RULES.md` (bukan seluruhnya) →
  bagian protokol yang relevan (bukan seluruh PROTOCOL.md).
- Kerjakan siklus: premise → observe → backtest → analisa → iterasi. Setiap
  perubahan masuk commit git.
- Tulis: `RULES.md` (ITER baru), `BRIEF.md` (update), katalog (bila variasi
  berubah), `SESSION_LOG`.
- Fleksibilitas tinggi dipertahankan; yang distandarkan hanya *pintu masuk &
  pintu keluar*, bukan cara riset. Protokol v4/v6 tetap mengikat (OBSERVE →
  SELECTION → FINAL OOS, dst.).

### 4.3 UI

- Baca: `HANDOFF.md` → `docs/sessions/ui.md` → `docs/catalogue/<strategy>.json`
  → skill `golden-goose-gui-dev` → `ui_status` (dalam katalog atau file kecil
  di `model_development/`).
- Kerjakan di `model_development/research_gui.py` + runner yang sudah ada.
- Tulis: update `ui_status`, `SESSION_LOG`.
- **UI dilarang menciptakan definisi variabel sendiri** — semua kontrol
  diturunkan dari katalog (§6). Mismatch = update katalog dulu (di sesi
  model-dev) atau tandai unsupported.

### 4.4 Project System

- Baca: `HANDOFF.md` → `docs/sessions/system.md` → dokumen engine/live yang
  relevan (`utils/engine/README.md`, `live_trading/README.md`,
  `docs/architecture/`, release manifest).
- Tulis: decision record di `docs/decisions/`, update `AGENTS.md` (precedence
  baru), `SESSION_LOG`.

### 4.5 Aturan lintas-sesi

- Simpan progres selama sesi berjalan, terutama setelah hasil yang berarti
  atau sebelum job panjang. Catat hambatan dan penutupan saat status berubah.
- Satu domain aktif punya satu sesi penulis. Commit setelah satu unit kerja
  yang berarti sesuai aturan repo. Entri log mencatat pekerjaan lokal yang
  masih berlangsung.
- [SESSION_LOG.md](../log/SESSION_LOG.md) menyimpan format dan catatan lintas sesi.

## 5. Pemulihan sesi

AI pengganti mengikuti [langkah mulai atau lanjutkan sesi](../../HANDOFF.md#0-mulai-atau-lanjutkan-sesi).
Mulai dari entri terbaru untuk tugas tersebut dan cocokkan dengan checkout serta
status job. Jika tidak ada catatan penutupan, gunakan bukti yang masih tersedia
sebelum memutuskan apakah sebuah langkah perlu diulang.

## 6. Jembatan model-dev ↔ UI: katalog variasi

Fondasi sudah ada: **"Strategy and model variation standard v1"** di
`model_development/models/README.md`. Formalisasi berikutnya: **satu katalog
JSON per strategy** sebagai kontrak tiga pihak (model-dev, UI, runner):

```json
{
  "strategy": "burst_breakout",
  "fields": [
    {
      "id": "slope_filter",
      "gui_title": "Slope Filter",
      "alternatives": ["off", "ema200", "weekly_rolling_vwap", "session_rolling_vwap"],
      "runner_key": "slope_filter",
      "supported": true
    }
  ],
  "ui_status": {
    "implemented": ["..."],
    "pending": ["..."],
    "last_sync": "2026-11-26"
  }
}
```

- **Model-dev** menambah/mengubah variasi → edit katalog (bukan hanya RULES.md).
- **UI** membaca katalog → render kontrol, tooltip, sweep, label → nol
  pembacaan ulang RULES.md (hemat token besar).
- **Runner/GUI** memvalidasi config terhadap katalog; mismatch = error
  eksplisit (syarat "GUI acceptance" di standard v1).
- `git diff` katalog = riwayat perubahan variasi yang bisa dibaca cepat.

## 7. Disaster recovery / laptop baru

Rantai onboarding dari `git clone`:

```
README → HANDOFF.md (bagian awal) → AGENTS.md (seksi atas) → kontrak sesi
      → catatan terakhir untuk tugas yang sama → BRIEF / katalog / dokumen domain
```

Syarat self-contained:

1. Protokol kanonik ada di repo: `docs/research_protocol/` (dipindahkan
   2026-11-26; salinan folder ChatGPT menjadi arsip).
2. Drill test: agent baru di checkout kosong harus bisa menjawab checklist
   10 pertanyaan state (model live apa, pin engine apa, pekerjaan aktif apa,
   cara jalankan GUI, dst.) hanya dari file repo.

## 8. Aturan penempatan kode

- Kode yang dipakai (riset, live, GUI, runner) → **repo, selalu**.
- Helper khusus satu AI (skrip konversi, ringkasan, prompt) → repo:
  `.agents/tools/<agent>/`, ikut ter-clone.
- Folder ChatGPT/harness = scratch/raw-data/evidence saja.
- Sebelum push: staged allowlist + review diff (prosedur AGENTS.md).

## 9. Ekonomi token (perkiraan)

| Momen | Beban | Estimasi |
| --- | --- | --- |
| Mulai sesi apa pun | HANDOFF + kontrak sesi | ±2–3k token |
| Mulai sesi model | + BRIEF + katalog + 2 ITER terakhir | ±2–3k token |
| Mulai sesi UI | + katalog + ui_status | ±1–2k token |
| Sesi system/audit | + dokumen domain spesifik | ±3–5k token |

Penghematan utamanya bukan struktur, melainkan **disiplin lazy-read** yang
dipaksakan oleh kontrak sesi.

## 10. MCP: rekomendasi

**Belum perlu sekarang.** Alasan:

1. MCP tidak mengurangi token; tiap tool-call memakan token. Penghematan
   berasal dari kontrak baca-malas, bukan dari API.
2. ChatGPT (web) tidak dapat memakai server MCP lokal dengan bebas;
   DeepSeek Harness bisa via plugin/bundle, tetapi dua sistem dengan mekanisme
   berbeda membuat MCP menjadi beban pemeliharaan tambahan.
3. Server harus selalu jalan; mati = AI kehilangan konteks. File di git
   selalu ada.
4. Kebutuhan state bersama + log + katalog sudah terpenuhi oleh file
   terstruktur + git, dengan reliabilitas sama di kedua AI.

**Kapan layak (fase 2, opsional):** (a) konflik tulis antar-AI sering terjadi,
(b) perlu enforce transisi state (claim/review/done dengan compare-and-set),
(c) agent perlu tool terstandardisasi untuk server/DB. Jika dibangun:
sumber di `tools/mcp/` dalam repo (stdio, resources = file repo, bukan
database terpisah yang tidak ikut ter-clone).

Alternatif lebih murah: **script validasi format** (lint untuk SESSION_LOG,
katalog, BRIEF) + pre-commit hook — reliabilitas yang sama tanpa server.

## 11. Rencana adopsi

- **Fase 0:** desain ini disetujui (selesai 2026-11-26).
- **Fase 1:** SELESAI 2026-11-26 — protokol dipindahkan ke
  `docs/research_protocol/`; 4 kontrak sesi di `docs/sessions/`; BRIEF untuk
  burst_breakout / quiet_breakout / mean_reversion_by_volume_profile; katalog
  v1 `docs/catalogue/burst_breakout.json`; `docs/log/SESSION_LOG.md`.
- **Fase 2:** lint/validasi format + drill test fresh-checkout (belum).
- **Fase 3 (opsional):** MCP/tools bila butuh enforce (belum).


## 12. Audit dan desain konsolidasi — 2026-12-02 WIB

Status: usulan untuk ditinjau. Referensi audit adalah GitHub `main` pada
`55454527f2b094ac560a7ca7c3891a85ddde5e91`. Lokasi mesin saat audit tercatat di
SESSION_LOG. Path dalam desain target relatif terhadap checkout atau dipilih
melalui konfigurasi lokal.

### Keadaan terverifikasi

- Daftar Projects Codex menunjuk checkout OneDrive lama. Sesi audit ini masih
  berakar di workspace ChatGPT. Checkout OneDrive berada di
  `deploy/orb-live-agent` @ `c1a8b8e`, delapan file tracked berubah dan ada dua
  entri untracked (katalog Volume Profile dan direktori bukti). Enam file
  tracked GUI/runner/tes yang berubah terhadap HEAD lama sudah setara menurut
  Git dengan main. Dua dokumen konteks masih berbeda. Dua file bukti lokal byte-identik
  dengan file di main. Katalog untracked berbeda hanya pada `ui_status`
  setelah dibandingkan sebagai JSON.
- Worktree `research-gui-main` bersih sebelum audit dan berada di main
  `5545452`, sama dengan `git ls-remote`. GitHub hanya mengembalikan ref
  branch main. Checkout historis `work/binance-rest-budget` bersih pada
  `fd7aa4d` dengan origin/main lokal yang tertinggal. Branch lama memiliki
  58 commit di sisi lokal dan 46 di sisi main pada perbandingan ancestry.
  Backup main lama punya dua commit di sisinya, termasuk ORB. Ancestry dan
  patch-ID membantu memilih kandidat review. Banyak perubahan sudah masuk
  melalui port terpilih sehingga jumlah commit tidak mengukur fitur tersisa.
- Root yang dipelihara mencakup `model_development/` (Observe, Backtest,
  Evaluate dan strategi), `indicator/`, `paper_trading/`, `live_trading/`,
  `utils/engine/`, dan `tests/`. Registry live, pin model/engine, katalog Burst
  dan Volume Profile, serta tiga BRIEF tersedia dalam Git. Inventaris
  `legacy_frozen_candidates/inventory.json` hanya mencakup kandidat beku.
  HANDOFF §2 sudah merupakan peta pemilik fakta dan dapat diperluas.
- Data aggTrades terdapat di `storage/<symbol>/` lokal. Histori riset di
  `model_development/models/<model>/runs/`; status batch/log GUI di
  `tmp/research_gui/` dan cache di `tmp/`. Git mengabaikan storage, runs, tmp,
  venv, berkas env, secrets, dan SQLite. Workspace ChatGPT berisi ekspor,
  laporan serta snapshot historis. Bukti kurasi yang sudah dilacak, misalnya
  `live_performance_review/`, punya peran tersendiri. Untuk state, broker,
  config akun, dan rahasia, gunakan rujukan lokasi di runbook deploy dan
  binding masing-masing service. Inventaris ini tidak memuat nilai rahasia.
- Risiko portabilitas nyata: default Phase 3 `statistical_jump.py` serta
  fixture `test_vwap_migration.py`, `test_core_relocation.py`, dan beberapa
  fixture eksperimen Volume Profile menunjuk path laptop. Shim runner
  langsung seperti `phase_2/backtest.py` menurunkan sys.path dari repo.
  Binding historis eksplisit dalam `research_dependencies.py` menjaga
  identitas modul dan menolak shadowing. GUI launcher menetapkan cwd ke
  checkout, membersihkan PYTHONPATH, mengutamakan .venv checkout, lalu fallback
  ke interpreter proses. Arsip yang direplay masih bergantung hard link
  di `research_run.py`.
- Konteks drift sudah terlihat. HANDOFF §1 menyebut checkout lama sebagai
  code checkout. BRIEF Burst masih menyebut ADD pada live, sedangkan catatan
  rollout serta kebijakan live terbaru mempertahankan no-new-ADD. Katalog
  berperan sebagai kontrak variasi. Kepatuhan penuh GUI terhadap katalog
  dinilai dengan pengujian kontrol yang benar-benar ditampilkan dan runner.

### Environment dan batas bukti

- Di TEMP sandbox saat ini, Python 3.13.7 dasar dan venv lama berhasil membuat
  file kecil, dengan dan tanpa site. Di TEMP Windows dari proses di luar
  sandbox, Python dasar lulus, venv lama gagal memilih direktori TEMP termasuk
  dengan `-I -S`, dan venv diagnostik baru lulus. Launcher venv baru/lama
  ber-SHA-256 identik, `200d001707ed494066ef00e31e38330e32490c2a74a450ca5d66d2179396fd0e`.
  Konteks peluncuran/path berpengaruh. Mekanisme pastinya belum terisolasi.
- Defender melaporkan antivirus/realtime/behavior/tamper aktif, Controlled
  Folder Access 0, dan query tiga hari untuk 1121/1123/1124 tidak menemukan
  event. Temuan itu membatasi dugaan, tanpa menetapkan penyebab. Pendaftaran
  project, sandbox/approval, izin NTFS, proteksi endpoint, sinkronisasi OneDrive,
  dan pemilihan interpreter adalah lapisan yang berbeda.
- AppTest dengan Python dasar dan dependency path sementara dari venv lama
  merender Burst, Volume Profile, dan VWAP tanpa exception. Ini bukti smoke
  rendering, bukan uji browser, penerimaan environment, atau hasil trading.
  Probe hard link sintetis gagal WinError 5 di sandbox dan berhasil di TEMP
  Windows biasa. Uji ulang fixture replay v31 dengan launcher lama di luar
  sandbox berhenti saat pytest menyiapkan TEMP, sebelum fixture berjalan.
- Perbaikan yang diusulkan: venv baru per checkout aktif dari Python versi
  terdokumentasi dan pin dependensi sesuai domain. Gunakan executable venv
  langsung dan jalankan GUI dari root. Ganti hanya argumen lokal per proses
  ketika mengisolasi masalah. Gunakan profil izin yang ada. Jika kegagalan
  berulang, bandingkan executable, pengaturan TEMP dan kemampuan membuat file
  pada direktori yang sama sebelum mengambil keputusan soal akses. Uji
  launcher dan hard link dari dua konteks ketika relevan.

### Kontrak indikator dan strategi

| Konsumen | Basis dan perilaku yang perlu dipertahankan |
|---|---|
| VWAP generik lama, `indicator/vwap.py` | Harga/volume/group dari caller, kumulatif. Deviasi mengakumulasi residual terhadap mean pada masing-masing bar. Caller historis menentukan anchor, timezone, dan waktu pakai. |
| VWAP riset, `indicator/research/vwap.py` | HLC3 × volume candle sebagai default, bulanan UTC, sesi default 00:00 UTC, minggu mulai Senin. Sumber/anchor bisa dikonfigurasi. Deviasi populasi berbobot terhadap mean anchor saat ini. Nilai bar final setelah close. Ini aproksimasi jika inputnya candle. |
| Mean Reversion by VWAP | Memakai API riset dan CandleContext. Strategi memiliki pilihan anchor/pita, aturan retest/flow dan availability setup. Replay historis mempertahankan dependency dan receipt asalnya. |
| Burst research | VWAP HLC3 dari candle 1m tertutup. Variasi rolling 24 jam/7 hari berbeda dari varian anchor kalender UTC (termasuk Senin). Slope menggunakan cutoff keputusan yang ditentukan strategi dan price-position bisa memakai timestamp breakout. Nama historis harus diresolusi dengan versi. |
| Studi VWAP pada Volume Profile | Caller studi memutuskan reset UTC dan snapshot NY. `observe_vwap_filters.py` membekukan fitur sebelum 13:00 NY dari candle 1m. Runner GUI aktif memilih `frozen_sizing_v31/backtest.py` untuk setup Volume Profile, dengan konfigurasi riset tambahan sesudah v31. Bukti v31 asli tetap pada receipt asal. |

Dua harga 100/110 berbobot sama memberi mean 105 pada kedua API. Deviasi lama
3,5355339 dan deviasi riset 5 pada bar kedua. Dua tes unit legacy lulus.
`08a8725` tidak mengubah modul indikator, paper/live, atau engine. Diff model
dan runner risetnya tetap dapat mengubah keputusan, termasuk filter dan timing.
Formula legacy adalah kompatibilitas historis dan pilihan rolling/calendar
adalah variasi disengaja. Migrasi caller aktif atau klaim kesetaraan perlu
replay yang sepadan. Belum ada dasar untuk penghapusan duplikat formula.

Komponen lain yang perlu masuk pemeriksaan dampak: ATR modern Wilder dengan
seed SMA berbeda dari ATR inisialisasi EWM pada legacy Pre-NY. CVD riset
reset harian UTC dan order-flow mempunyai kontrak quantile, candle lengkap,
serta availability. Value area sederhana memiliki aturan tie kiri dan
ekspansi bin, sedangkan profil lengkap juga memiliki output POC/density/region.
Lacak caller dan pin aktual untuk setiap fungsi. Tes impor saja tidak
menjangkau efek pada fitur, setup, entry, exit, atau ledger.

### Rancangan target dan pemilik fakta

Gunakan README sebagai tautan onboarding dan HANDOFF sebagai satu titik
masuk serta inventaris direktori/komponen pada §2. Tambahkan kolom ringkas
identitas, status maintained/historical, dan rujukan pemiliknya. Gunakan path
relatif dan ID model/dataset/receipt. Validasi tautan secara lokal; belum ada
kebutuhan membuat registry global, launcher baru, atau metadata otomatis.

| Fakta | Pemilik |
|---|---|
| Aturan kerja dan otorisasi | AGENTS dan kontrak sesi yang relevan. |
| Source dan dependensi | Commit main, requirements domain, dan pin existing. |
| Aturan strategi, indikator, candle clock | Script yang dipelihara dan dokumen model/protokol. BRIEF merujuk checkpoint dan iterasi. |
| Variasi dan dukungan UI | Katalog model serta implementasi runner yang divalidasi bersama. |
| Dataset dan bukti riset | Metadata sumber, provenance dan receipt run existing. Catat venue, simbol, range, hash/identitas data, clock, effective config, commit atau hash model/indikator/engine, hasil dan batas. |
| Paket paper/live dan runtime | Registry/contract/pin menyatakan isi paket. Receipt rollout dan hasil audit menyatakan versi yang benar-benar berjalan. |
| Progres dan keputusan | SESSION_LOG untuk status/owner/bukti/next; dokumen keputusan atau model untuk alasan. HANDOFF merujuk sumbernya. |

Satu clone kerja stabil untuk serial work pada main, .venv per checkout,
worktree per kebutuhan paralel dengan branch sementara dari SHA main yang
diketahui. Usulan lokasi clone utama di folder lokal yang dapat ditulis dan
tidak disinkronkan. Path aktual merupakan konfigurasi mesin. Folder laporan
lama menjadi arsip; simpan data besar dan arsip run di lokasi data yang
dipilih pengguna. Pertahankan layout storage/runs yang diharapkan pada tahap
awal. Untuk penyimpanan eksternal, buat pengaturan root eksplisit hanya pada
entrypoint existing bila perlu, dengan default relatif dan pesan ketika input
tidak tersedia. Cache bersifat bisa dibangun ulang; state operasi tetap terikat
pada mode, account, journal, dan release.

Awal sesi: baca HANDOFF, AGENTS, kontrak dan entri aktif terbaru. Cocokkan
root, branch/HEAD, SHA remote dan working status; catat scope/batas otorisasi,
base SHA, pemilik/domain, bukti terakhir, serta langkah sekarang. Satu penulis
aktif per domain. Dua pekerjaan independen dapat memakai worktree berbeda.
Pemilik domain bersama mengintegrasikan kontrak dan tes yang berdampak pada
strategi lain. Saat kerja paralel, masing-masing menambah entri log; integrator
menggabung entri tanpa menghapus riwayat, dan hanya satu penulis memperbarui
snapshot global serta baris inventaris domain. Jika target atau kewenangan
tumpang tindih, selesaikan kepemilikan sebelum menulis file bersama.

Akhir sesi: verifikasi status diff dan tes terkait, catat keputusan/alasan,
batas bukti, commit/artifact dan next step. Kirim perubahan yang disepakati ke
main setelah integrasi dan periksa SHA remote. AI berikutnya mengecek source,
receipt atau job sebenarnya sebelum mengulang. Bukti lokal tak ikut Git;
catatan harus menyatakan cara menemukannya atau menyebut belum tersedia.

### Migrasi dan penerimaan

1. Pilih path clone utama dan konfirmasi domain penulis. Snapshot kerja lama
   secara selektif setelah review staged, unstaged dan untracked. Bedakan
   cache/data/rahasia. Bandingkan patch, commit dan isi dengan main, review
   khusus dokumen konteks lokal, `ui_status`, dan dua commit cadangan (termasuk ORB). Pertahankan
   checkout/branch lama serta salinan historis selama verifikasi recovery.
2. Buat clone terpisah di path terpilih dan venv baru. Uji TEMP, `sys.executable`,
   `__file__` modul, install dari requirements existing dan AppTest dari tiga
   view. Jalankan satu fixture v31 raw/replay dan skenario missing dataset.
   Varian fixture harus menyelesaikan staging input pada platform target tanpa
   bergantung pada hard link ketika tidak didukung; evaluasi opsi input
   eksplisit atau penyalinan fixture kecil sebelum mengubah jalur data besar.
3. Perubahan file minimum setelah disetujui: HANDOFF §1–2 untuk root dan peta
   pemilik, AGENTS/kontrak sesi hanya bila aturan yang ada perlu diperjelas,
   README model-development untuk instruksi clone+venv dan input/output.
   Setelah ada bukti kegagalan portabilitas, perbaiki default/fixture yang
   aktif (`statistical_jump.py`, fixture VWAP/core/Volume Profile) dan titik
   staging existing. Legacy core/replay tetap harus dipilih eksplisit dan
   menolak dependency yang salah. Perbarui BRIEF Burst untuk status ADD dengan
   merujuk kebijakan/receipt yang berwenang.
4. Sebelum integrasi perubahan bersama, buat matriks caller berdasarkan
   import/runtime/pin. Uji VWAP dengan angka analitik, reset UTC/Minggu,
   warm-up dan candle terlambat, lalu bandingkan fixture feature/entry/exit/
   ledger pada input, config, biaya dan timing yang identik. Gunakan tes
   Observe/Backtest dan shared-engine yang sudah ada. Variasi yang sengaja
   berbeda memerlukan identitas terpisah dan receipt. Perubahan live hanya
   mengikuti alur rilis tersendiri.
5. Alihkan pendaftaran project Codex setelah clone diterima. Uji onboarding
   AI baru dari clone dengan root berbeda: dapat menemukan source main,
   pemilik domain, strategi dan variasi, status pekerjaan, pin versus runtime,
   cara mulai GUI, dan bukti run yang tersedia tanpa membaca chat. Uji dengan
   dua pekerjaan paralel dan satu integrator. Jadikan status workspace lama
   eksplisit setelah pekerjaan lokal terselamatkan.

Penerimaan akhir: HEAD utama cocok persis dengan remote, project membuka
clone yang dimaksud, catatan status dan path inventaris valid, tidak ada
import tidak sengaja dari checkout lama, test fixture dan GUI clone baru
lulus, dan data historis serta state operasional tetap dapat dilacak.
Audit ini belum menjalankan clone bersih dengan semua dependensi, replay
market/parity historis, pemindahan data, integrasi perubahan lokal, atau
intervensi keamanan. Keputusan pengguna sebelum migrasi: lokasi clone
stabil dan pekerjaan historis mana yang akan dilanjutkan setelah diff
selektif dipresentasikan. Perpindahan data besar baru perlu dipilih bila
kapasitas/lokasi penyimpanan menjadi kendala.

### Implementasi clone — 2026-12-02

Pengguna menyetujui clone utama di C:/Users/adjop/Projects/golden-goose-project.
Clone main berhasil, venv Python 3.13.7 terpasang dari requirements.txt,
pip check lulus, TEMP Windows lulus, dan asal modul terverifikasi dari clone.
Tes GUI/runner/history/lifecycle/Phase 2/VWAP lulus 60 tes dan 90 subtest,
termasuk v31 raw/replay. Tiga view AppTest lulus dengan venv clone sendiri.
Pytest memakai basetemp unik karena folder pytest lama gagal dibaca.
Storage dan lima runs terhubung lewat junction ke data lama sebagai binding
lokal sementara. Pemindahan data dan pemilihan pekerjaan ORB belum dilakukan.
Project Codex masih perlu dipilih ke root baru melalui UI. Percobaan input
pada menu proyek tidak menghasilkan dialog yang bisa dioperasikan. Catatan
audit asli di worktree lama dipertahankan. Main baru memegang catatan lanjutan.


## 13. Research filesystem and result publication — 2026-12-04

Approved decision: materialize the five historical runs bindings and the two
local skill links, preserving old sources. HANDOFF.md owns the resulting location
inventory. The copies were checked by relative name, size and SHA-256; active
checkout scan found no reparse points. A Windows top-level directory rename was
denied, so verified children were moved/copied into physical destination roots
and compared again before removing temporary staging. No Defender/ACL change.
The original process holding the failed batch's file lock remains unidentified.

The incident also exposed quadratic receipt writes: 499,968 cases caused a
640,620,234-byte manifest to be rewritten per job. Extend the existing runners
with one shared research storage component: immutable plan, constant-size atomic
progress, bounded ledger/metadata commit chunks, and one final reconciled receipt.
Use the existing writer-lock mechanism for CLI and GUI. Commit payload before
its JSON marker; recovery verifies identities/hashes, ignores uncommitted work,
and never changes a legacy receipt to manufacture completion. Repeated commit
acknowledgement recovery must not rewrite an already committed payload.

No database, service, deployment framework, trading formula or market rerun was
needed. Existing final result schemas and phase boundaries remain intact. Generic
compact Phase 2 and VP recover matching checkpoints; raw Observe retains its
new-output resume contract. Folder layout/prepared Observe require a new attempt.
The new persistent chunks add bounded file counts (two files per up to 32 jobs)
and retain a derived final master for existing consumers. Full plans/final
receipts are still O(N) in size, but are not rewritten on every progress update.
