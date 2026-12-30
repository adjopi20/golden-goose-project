> Desain historis. Workflow aktif mengikuti [AGENTS](../../AGENTS.md).
> Baca hanya bagian yang dirujuk bukti, bukan sebagai onboarding rutin.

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

- Tulis SESSION_LOG hanya pada pemicu aturan Ekonomi log, commit, dan konteks
  (AGENTS.md bagian teratas); jangan per prompt atau pertanyaan analisis. Satu
  unit kerja = satu entri final.
- Satu domain aktif punya satu sesi penulis. Commit setelah satu unit kerja
  yang berarti sesuai aturan repo.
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
  `runs/.jobs/` dan cache di `runs/cache/` model. Git mengabaikan storage, runs, tmp,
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


## 14. Research data migration — Bagian 1, 2026-12-05

Status: **AUDIT/DESIGN COMPLETE; pilot not executed or authorized by this stage.**
The owner approved the first of seven migration parts: audit/design, pilot,
ingest/repair, reader integration, one full asset, app/GUI packaging, then
wider cutover. This is a research-data/environment migration; no strategy,
indicator, timing, sizing, phase transition, paper/live journal or production
infrastructure change is included. PostgreSQL is a candidate, not an adopted
fleet-wide/raw-history replacement. This section owns the current dataset and
capacity audit; HANDOFF continues to own physical project locations.

### Verified baseline and limits

- Checkout main `54870a8469f9b472ed28b9ed2498274cfbd4ee1a` matched GitHub main
  before this audit. Other-session local SESSION_LOG notes and skill/Claude
  files are retained. No implementation branch was created.
- Inventory at 2026-12-05 08:37 UTC: **441 non-scratch storage files,
  110,256,804,126 bytes** (110.26 GB / 102.68 GiB). This is a current inventory,
  not the historical 444-file storage-move receipt. File-count differences alone
  do not establish loss; no previous per-file inventory was reconciled here.
- **24 Parquets**, 92,192,797,576 bytes; **3,945,142,739 stored rows**, NOT a
  distinct-trade count. All footers opened and reported the same seven-field
  schema: IDs/time int64, price/qty double, maker bool. Every timestamp row
  group has min/max statistics. None of this proves continuity or provenance.
- **416 ZIPs**, 17,016,717,665 bytes; **one CSV**, 1,047,288,885 bytes. ZIP/CSV
  row counts and archive checksums were not scanned. Repeated downloads/source
  versus derived copies must not be treated as extra unique trades.
- The GUI exposes 22 filename-matching Parquets. Two XRP repair files have the
  same seven-field schema but do not match that selector's filename pattern.
  XRP has five files, including two same-period full archives plus subset and
  patch files; no canonical version was selected or deduplicated by this audit.
- Some footer bounds start before the date printed in the filename, including
  BTCUSDC (2024-01-04 UTC versus name 2024-01-05). Use verified UTC metadata and
  source evidence, not filename labels, for migration boundaries. No cause of
  this label difference is asserted. `AINUUSDT` folder versus `AINUSDT` filename
  is an unresolved market-identity discrepancy; do not silently relabel it.
- BTCUSDC product: **Binance USD-M Futures, explicitly confirmed by owner** in
  this chat. That declaration is recorded separately from source verification;
  a download URL/checksum/product proof has not been independently verified.
- No entire market file was scanned, downloaded, hashed or rewritten. Detailed
  local inventory is disposable TEMP evidence `gg-data-migration-stage1-inventory.json`;
  its essential measurements are recorded below and do not depend on that file
  remaining available. No migration helper/report was added to source.

Parquet inventory (GB is decimal; UTC limits are footer extrema, not completeness):

| Path below storage | Stored rows, including overlap | GB | UTC first .. last |
| --- | ---: | ---: | --- |
| `AAVEUSDC/AAVEUSDC-aggTrades-2025-06-17_to_2026-10-31.parquet` | 18,573,544 | 0.492 | 2025-06-16 .. 2026-10-31 |
| `aaveusdt/AAVEUSDT-aggTrades-2020-10-17_to_2026-08-31.parquet` | 378,677,686 | 9.815 | 2020-10-16 .. 2026-08-31 |
| `AINUUSDT/AINUSDT-aggTrades-2025-07-10_to_2026-10-31.parquet` | 60,126,943 | 1.517 | 2025-07-10 .. 2026-10-31 |
| `bnbusdc/BNBUSDC-aggTrades-2025-09-01_to_2026-08-31.parquet` | 50,469,874 | 1.294 | 2025-09-01 .. 2026-08-31 |
| `BTCUSDC/BTCUSDC-aggTrades-2024-01-05_to_2026-10-31.parquet` | 319,202,886 | 8.260 | 2024-01-04 .. 2026-10-31 |
| `CLUSDT/CLUSDT-aggTrades-2026-04-02_to_2026-08-31.parquet` | 18,963,797 | 0.529 | 2026-04-01 .. 2026-08-31 |
| `copperusdt/COPPERUSDT-aggTrades-2026-03-07_to_2026-08-31.parquet` | 2,522,700 | 0.068 | 2026-03-06 .. 2026-08-31 |
| `ETHUSDC/ETHUSDC-aggTrades-2024-01-05_to_2026-10-31.parquet` | 431,108,956 | 11.208 | 2024-01-04 .. 2026-10-31 |
| `hypeusdt/HYPEUSDT-aggTrades-2025-05-31_to_2026-10-31.parquet` | 282,531,528 | 7.298 | 2025-05-30 .. 2026-10-31 |
| `JSTUSDT/JSTUSDT-aggTrades-2025-04-28_to_2026-10-31.parquet` | 21,942,647 | 0.586 | 2025-04-28 .. 2026-10-31 |
| `LTCUSDC/LTCUSDC-aggTrades-2024-04-12_to_2026_11-30.parquet` | 26,394,102 | 0.750 | 2024-04-11 .. 2026-11-30 |
| `ltcusdt/LTCUSDT-aggTrades-2020-01_to_2026_10-recovered.parquet` | 429,277,925 | 6.961 | 2020-01-09 .. 2026-10-31 |
| `NEARUSDC/NEARUSDC-aggTrades-2024-04-11_to_2026-10-31.parquet` | 19,960,039 | 0.542 | 2024-04-11 .. 2026-10-31 |
| `nvdausdt/parquet/NVDAUSDT-aggTrades-2026-03_to_2026-06.parquet` | 4,644,996 | 0.123 | 2026-03-26 .. 2026-06-30 |
| `qqqusdt/parquet/QQQUSDT-aggTrades-2026-04-07_to_2026-08-31.parquet` | 8,429,081 | 0.222 | 2026-04-06 .. 2026-08-31 |
| `solusdc/SOLUSDC-aggTrades-2024-01_to_2026-06.parquet` | 123,422,798 | 3.356 | 2024-01-04 .. 2026-06-30 |
| `spyusdt/SPYUSDT-aggTrades-2026-04-07_to_2026-08-31.parquet` | 3,397,992 | 0.090 | 2026-04-06 .. 2026-08-31 |
| `UNIUSDC/UNIUSDC-aggTrades-2025-06-16_to_2026-10-31.parquet` | 16,524,307 | 0.443 | 2025-06-16 .. 2026-10-31 |
| `XAUUSDT/XAUUSDT-aggTrades-2025-12-12_to_2026-10-31.parquet` | 99,290,025 | 2.577 | 2025-12-11 .. 2026-10-31 |
| `xrpusdt/XRPUSDT-aggTrades-2020-01_to_2026-06.parquet` | 761,710,070 | 21.894 | 2020-01-06 .. 2026-06-30 |
| `xrpusdt/repaired/XRPUSDT-aggTrades-2020-01_to_2026-06-recovered.parquet` | 762,508,614 | 12.469 | 2020-01-06 .. 2026-06-30 |
| `xrpusdt/repaired/XRPUSDT-aggTrades-2025-09-06_to_2026-06-30-dedup.parquet` | 98,721,497 | 1.597 | 2025-09-06 .. 2026-06-30 |
| `xrpusdt/repaired/XRPUSDT-gap-fill-official.parquet` | 1,588,659 | 0.016 | 2022-04-01 .. 2023-05-10 |
| `xrpusdt/repaired/XRPUSDT-quantity-repair-2023-05-official.parquet` | 5,152,073 | 0.085 | 2023-05-01 .. 2023-05-31 |

### Known continuity evidence, not a new full gap audit

The existing protocol `docs/research_protocol/OBSERVER.md`, section “Recorded
source-ID discontinuities and batch resume”, records BTCUSDC's 2024/2025
transition: agg ID 79,579,626 -> 116,597,704 while underlying trade IDs move
133,493,820 -> 126,288,768. Cause/completeness were not established; strictly
chronological backward ID transitions are retained as unverified source segments.
ID reuse across those segments is explicitly possible. Never turn a detected
jump into a verified namespace/epoch merely to make a unique constraint pass.

The two current LTCUSDC cache receipts record 26,394,102 rows and
`contiguous_ids_observed`, without recorded gaps. One source metadata identity
matches now; another points to the same physical file but does not match exact
identity (including path case). Candle bytes/current source contents were not
rehashed; these receipts are historical evidence, not a new certification.
Current cache storage: 4 files / 72,999,158 bytes. GUI jobs: 14 files /
317,265,842 bytes. Historical result ledgers/receipts are excluded from raw-data
migration and remain immutable.

The INJUSDT September duplicate-copy and October-2026 gap findings were supplied
by the owner, not reproduced here. No current INJUSDT Parquet was found under
that filename identity. None of the other assets is declared gap-free. A full
gap map is subsequent bounded ingest/validation work; an empty metadata list
must not be interpreted as a completed gap scan.

### Laptop capacity and active work

Measured 08:37 UTC: Ryzen 7 6800H, 8 cores / 16 threads, 16 GiB installed RAM,
13.75 GiB OS-usable, approximately 2.64 GiB available. C: capacity
510,938,574,848 bytes; free **99,001,659,392 bytes** (99.0 GB / 92.2 GiB).
These are observations, not reservations; exporter writes change free space.
A later pre-publication check showed 96,994,807,808 free bytes; remeasure at launch.

One Streamlit process tree and one BTCUSDC exporter process tree were active;
each launcher/child pair is one workload, not two independent writers. Exporter
started 14:55:54 WIB, with active scratch containing about 1.19 GB pending
Parquet and 5.15 GB SQLite at the inventory point. It continues processing the
319,202,886-row BTC prefix plus November CSV. Nothing was stopped or cleaned.
Its partially written target/scratch is not admitted as a complete dataset.
Recheck process completion/publication and free disk before any pilot.

Docker CLI 29.9.3 / Compose 5.7.1 are installed. Selected Docker endpoint is a
local Windows pipe; engine API was unavailable and WSL `docker-desktop` stopped.
No remote Docker endpoint was queried. Existing Docker VHDX file length is
15,536,750,592 bytes on C:; its virtual capacity is not additional physical free
space. PostgreSQL host CLI and psycopg/psycopg2/DuckDB/SQLAlchemy Python modules
were not found. No daemon, image pull, driver install, database or container was
started in this stage.

**Capacity decision:** do not approve full raw PostgreSQL migration on this
laptop from these measurements. A simple scenario retaining every stored row
as four int64 + two float64 + bool needs 49 bytes/row = 193,311,994,211 payload
bytes before row overhead, indexes, WAL, staging, versions or backup. This is
NOT a unique-row lower bound or measured PostgreSQL estimate; source overlaps
must be resolved first, and exact decimals can change size further. Parquet
footer uncompressed encoded bytes total 169,494,505,557 and are likewise not a
PostgreSQL size prediction. PostgreSQL row headers/alignment add overhead
([official layout](https://www.postgresql.org/docs/current/storage-page-layout.html)).
Pilot must measure bytes/unique row and peak WAL/staging/backup/image space;
project the deduplicated selected inventory with headroom before proposing full
migration or extra storage. No deletion of source/history to force capacity.

### Ownership and integration map

| Existing owner | Audit finding | Planned change, after pilot decision |
| --- | --- | --- |
| `utils/export_dataset.py` | Explicit streaming file conversion; Decimal/JSON/SQLite per-row full-history dedup; no progress until final summary | Retain public conversion contract; reuse normalization boundaries, add one shared incremental ingest owner, never an exporter per asset/request |
| `model_development/research_run.py` | GUI dataset identity from path/size/mtime; one selected file; verified worker lifecycle | Resolve explicit market/dataset version; no silent “latest” switch during a run |
| `model_development/observation_cache.py` | `candle_cache`, `RawPrints`, metadata-indexed row-group skipping and exact next-print lookup | Shared dataset reader/cache identity integration; preserve chronological order, ties, fees/fills and strict availability |
| `model_development/phase_1/observe.py`, `observe_batch.py` | Direct print iteration plus prepared-cache paths; error/record gap policies differ by explicit request | Consume selected version through shared boundary; keep existing policy/independent phase behavior |
| `model_development/phase_2/model.py`, `batch.py` | Model Request.input is a Path; Phase 2 batch allows one file per asset | First use a versioned compatibility snapshot, then separately approve any source interface extension |
| VP `frozen_sizing_v31/backtest.py` | Own Archive row-group window/unique/quality logic | Explicit adapter/parity tests; global data storage must not silently replace its declared quality/fill protocol |
| `model_development/phase_3/run_input.py` | Reads selected complete result ledger/receipt and their hashes | Keep result contract; no need to rewrite outcome analysis merely because raw-data storage changes |
| `model_development/research_storage.py` | Owns research result checkpoint/atomic publication, not raw market ownership | Reuse publication invariants; no raw ticks in job/progress or result checkpoints |
| `utils/engine`, `paper_trading`, `live_trading` | Collector SQLite/outboxes, pinned execution journals and Compose | Outside this migration; no account/journal/feed/production or engine-pin changes |

Future minimum source homes, not files created in Stage 1: one maintained shared
`utils/dataset_store.py` for research import/catalog/version/repair ownership;
existing exporter stays the file front door. Candidate local research Compose /
Dockerfile under `model_development/` with project-root build context, reusing
`.dockerignore` and existing requirements conventions. No new root infra folder,
parallel runner, per-strategy SQL or dependency on a live collector DB. Only app
and db services initially; CLI jobs can reuse the app image. No queue/daemon,
Kubernetes, permanent benchmark script or framework is justified by this stage.

### Minimum data contract for the pilot

1. Market identity is explicit `(exchange, product, symbol)`; never infer product
   from USDC/USDT or mix spot/futures. Scope initial records to declared BTCUSDC
   Binance USD-M Futures; other assets remain unverified until source review.
2. Source archives stay immutable. Import receipts own source fingerprint,
   declared/verified identity, row counts, time/ID bounds, parser version, original
   units/precision, publication status and source associations. A Parquet-derived
   double cannot recover original CSV decimal precision; label that origin.
3. Ingest only the submitted new range/file using bulk staging / `COPY` and
   batch comparisons, not Python-issued SQL per trade. PostgreSQL recommends
   [COPY for bulk loads](https://www.postgresql.org/docs/current/populate.html).
   A permanent catalog remembers accepted data; monthly additions/one-day
   repairs must not re-normalize every historical trade.
4. Exact dedup compares seven source values before lossy output conversion.
   Same-ID/different-value claims remain preserved as conflicts; namespace/segment
   evidence is separate. Do not use naive `UNIQUE(market, agg_id) DO NOTHING`.
   A checksum/hash hit alone is not proof of equality without the exact-value
   check/collision policy. Repeated imports retain source evidence but add no
   duplicate logical trade. A trusted correction still requires an explicit
   resolution/version, never automatic last-write-wins.
5. Preserve source order and declared segments. Database queries have an explicit
   deterministic order verified against the legacy stream. Neither ingestion
   order nor unconditional `ORDER BY timestamp, agg_id` is sufficient for a
   historical gap insertion or ambiguous same-timestamp/reset boundary. Quality
   eligibility remains with existing research policy, not a blanket auto-repair.
6. Publish a dataset version only after reconciliation; interrupted staging stays
   invisible to admitted runs. Retry/resume uses stable import/row identities and
   one owner per market. Readers bind to an immutable version/snapshot manifest.
   Corrections create a new version; prior results/inputs remain reproducible.
   SQL commit plus filesystem snapshot needs an explicit BUILDING -> READY
   publication point; orphan output is never an admitted version.
7. Index trade identity and time-range access; partition design follows measured
   access patterns. Monthly partitions do NOT by themselves enforce cross-month
   identity uniqueness: PostgreSQL requires UNIQUE/PK to include every partition
   key ([partition limits](https://www.postgresql.org/docs/current/ddl-partitioning.html)).
   Timestamp-moving conflicts across partitions and ID reuse are mandatory pilot
   cases. Do not adopt a global per-tick identity catalog without costing its size.
8. Exact source/provenance, conflicts and QA state have one owner each. Research
   snapshots/candles are derived, keyed by dataset version and relevant content;
   replacing an old full-history mtime must not be the only invalidation rule.
   The eventual authority is either PostgreSQL ticks or SQL-managed immutable
   data parts, chosen by pilot; do not create two independently writable masters.

### Pilot specification / acceptance (Bagian 2, requires separate go-ahead)

Initial candidate: PostgreSQL plus the existing app in an isolated local Compose
project. Compare against current selected Parquet reading/import behavior; also
retain SQL-catalog + versioned daily Parquet parts as a capacity fallback if raw
PostgreSQL is not viable. PostgreSQL is not a proven winner from this audit.
Daily/versioned parts allow a patch to publish only the affected pieces; a new
three-year monolith per append is not the acceptance target for either backend.

Use a bounded BTCUSDC slice from the owner-declared USD-M files, immutable source
and exact boundary metadata. Start at **1 million rows**, expand to **10 million**
only after measuring size/resource use. Include a tail/month boundary and separate
synthetic duplicate, conflict, missing-range, sub-ms and ID-reset fixtures. Do not
fabricate a “repaired” real gap or scan all 319 million BTC rows for the pilot.
Verify official download/product/checksum evidence for any new real repair CSV.

Proposed limits: <=4 GiB total pilot runtime memory, <=15 GiB incremental disk
including selected images, data, WAL, staging and restore copy; reserve >=40 GiB
free physical C: space and sufficient host memory headroom. These are pilot
budgets, not current runtime settings or benchmark results. Recheck after the
active exporter completes or an explicitly approved stop. No automatic stop,
security/ACL change, source deletion, Docker prune or global WSL reconfiguration.
If limits are not available, pause the pilot launch and present the resource issue.

| Check | Pass requirement |
| --- | --- |
| Fidelity | Input = identical copies + admitted distinct rows; source checksums, precision and deterministic order reconcile; no invented price/qty/time/ID |
| Repeat import | Same file/range adds zero duplicate trades; exact conflicts remain visible; stable job identity handles interrupted retry |
| Repair | Only the selected missing range is added; overlap is checked; unrelated data and previous dataset versions stay unchanged |
| Conflict / ID reuse | All different claims retained; cross-month timestamp changes and documented source segments cannot be silently discarded |
| Atomicity / recovery | Failure during staging/merge/snapshot publication admits no partial version; DB/container restart can safely resume/reject; restored backup has same admitted rows/version identities |
| Reader parity | Legacy stream versus selected dataset/snapshot matches raw ordering, causal features, entries, exits, quantities, fees and ledger on the same synthetic fixture; no market outcome study |
| Incremental scaling | Same 100k-row delta tested against 1m and 10m prefixes; no full-history payload scan/re-export. Inspect query/IO evidence; report median of three cold/warm runs separately |
| Performance | Record parse, stage/COPY, dedup/merge, commit, read and snapshot times plus rows/sec. Provisional delta target <=60s per 100k rows under the agreed resource budget; this is a future gate, NOT a promise or measured result |
| Storage | Measure heap + indexes + source retention + WAL/staging peak + snapshot/backup; project selected non-overlapping unique inventory and growth with >=30% headroom before full raw migration approval |
| UX | Progress exposes current file/stage, read/accepted/copy/conflict counts, rate and elapsed time; ETA only from measured stable work, never a false complete |
| Docker / CLI | App waits for healthy DB and retries connection loss; persistent volume survives container replacement; CLI and GUI share the same data API; tested restore, not volume existence, proves recoverability |

Cold/warm labels must state which caches were reset. Restart only the isolated
pilot to test process-cold reads; an OS/disk-cold result remains UNVERIFIED
without evidence. No global cache eviction or host tuning is authorized.

DB files belong to a named Linux volume, not an image or a Windows source bind
mount. Inventory its actual Docker/WSL disk/root before use; a volume is not a
backup or extra physical disk. Stable tests use a pinned image/source; development
may mount the canonical laptop source and use polling/restart as needed. Do not
edit source inside a disposable container or mutate source beneath an active run.
See [Docker WSL guidance](https://docs.docker.com/desktop/features/wsl/best-practices/)
and [persistent volumes](https://docs.docker.com/engine/storage/volumes/).
Existing paper/live Compose files are not a local research app stack; reuse
patterns, not their accounts, ports, journals, secret mounts or activation flags.

### Handoff / next gate

Bagian 1 is complete as a bounded inventory and design. No DB throughput, storage
ratio, per-day gap map, global unique count, restored backup, SQL reader parity
or healthy running Docker stack has been demonstrated. No tests/model backtest
were run because implementation did not change. Before Bagian 2: review this
pilot scope, current resource availability, and source identity; start only after
explicit approval. Later steps remain ingest/repair tool, shared-reader integration,
one full asset, app UX/packaging, then selected wider migration/cutover. Preserve
all old archives, historical runs and rollback ability until each gate passes.

### Rencana implementasi PostgreSQL setelah pembersihan storage

Bagian ini memperbarui inventaris dan menetapkan kontrak implementasi Bagian 2.
Ukuran dan daftar di atas tetap merupakan catatan audit sebelum pembersihan.
Keputusan pemilik: arah penyimpanan tick adalah database, dan input harus dapat
berasal dari Parquet dan CSV. Mulai dengan pilot PostgreSQL
lokal. Hasil kapasitas dapat menghentikan perluasan dan memicu keputusan storage
baru, tanpa berpindah backend secara otomatis. Tahap desain ini belum
mengotorisasi instalasi, startup Docker, import, penghapusan atau cutover.

**1. Bekukan daftar sumber dan identitas sebelum membuat database.**

- Pemeriksaan read-only setelah pembatalan exporter: 20 Parquet, 68,599,972,480
  byte, 3,077,970,440 baris menurut footer; 319 CSV, 95,183,521,834 byte.
  Total 163,783,494,314 byte. Semua footer Parquet terbaca dan tujuh kolom
  kanonik seragam. Hitungan fisik bukan hitungan unik. Tidak ditemukan workbook
  .xlsx/.xls/.xlsm/.xlsb/.ods, proses exporter atau direktori scratch .export-*.
  C: tersisa 72,913,027,072 byte pada cek; angka ini harus diukur ulang.
- Baris pertama 252 CSV berisi header agg_trade_id,price,quantity,first_trade_id,
  last_trade_id,transact_time,is_buyer_maker. 67 sisanya tidak dikenali sebagai
  header dan baris pertama punya tujuh kolom. Validasi baris pertama sebagai data,
  lalu seluruh slice saat import. Hanya baris pertama disampel pada audit.
- Gunakan daftar eksplisit per kandidat: path fisik, format, venue/product/symbol,
  rentang yang diminta, unit waktu, dan status bukti sumber.
  Verifikasi produk dari provenance. BTCUSDC adalah
  Binance USD-M Futures berdasarkan deklarasi pemilik. Catat sumber/URL/checksum
  bila tersedia. Identitas selain BTC yang belum terverifikasi tetap tertunda.
  Folder AINUUSDT dan file AINUSDT harus dikonfirmasi sebelum import aset itu.
- Untuk pilot, manifest memilih Parquet BTCUSDC sampai Oktober dan CSV BTCUSDC
  November yang sudah ada. Bekukan hanya slice yang dipakai: path asli, metadata
  ukuran/mtime, row group dan batas baris Parquet atau batas record CSV,
  serta SHA-256 dari slice persis yang diproses. Hash file pilot kecil secara penuh
  bila memang memakai file itu secara penuh. Jangan membaca seluruh Parquet
  319 juta baris hanya untuk hash pilot. Catat batas UTC aktual dari data. Verifikasi
  ukuran/mtime sumber sebelum dan sesudah membaca slice; identitas slice dan
  checksum sumber penuh adalah bukti yang berbeda. Berkas asli tetap tersedia.

**2. Satu CLI import dengan reader per format dan pipeline database bersama.**

- Rumah perubahan: satu modul yang dipelihara, utils/dataset_store.py, sebagai
  CLI dan pemilik preview, import, pemeriksaan coverage, dan repair. Pertahankan
  utils/export_dataset.py sebagai CLI konversi file existing. Gunakan kembali
  alias/pemeriksaan field yang setara di exporter tanpa memanggil loop SQLite
  atau membuat konversi lewat Parquet raksasa. Ekstrak helper kecil hanya jika
  semantics benar-benar sama. Gunakan env untuk DSN; jalankan dry-run tanpa
  menulis tabel/volume. Gunakan Python proyek, PyArrow yang sudah dipin, dan csv
  dari standard library. Usulkan satu driver Psycopg 3 yang dipin setelah
  persetujuan. Terima .parquet dan .csv. Laporkan format lain sebagai unsupported.
- Kontrak CLI usulan, nama perintah ini belum tersedia:
  python -m utils.dataset_store inspect --input PATH --venue binance --product usd-m --symbol BTCUSDC
  python -m utils.dataset_store ingest --input PATH --venue binance --product usd-m --symbol BTCUSDC
  python -m utils.dataset_store coverage --venue binance --product usd-m --symbol BTCUSDC --from UTC --to UTC
  Mode repair memakai ingest yang sama dengan batas UTC setengah terbuka
  [from,to) dan ID/segment yang dipilih bila berlaku.
  Pilot boleh memakai batas baris/row-group eksplisit untuk preview
  dan slice. Perintah coverage menerima versi eksplisit; default versi aktif
  harus ditampilkan. Gunakan output terstruktur dan kode keluar gagal untuk
  input yang tidak valid. Tampilkan progres ke stderr dan ringkasan ke stdout.
- Parquet: iter_batches dengan projection tujuh kolom; untuk pilot pilih row
  group via footer dan filter per baris. Pertahankan int64 tanpa perantara float.
  Untuk float64 yang sudah ada, simpan nilai numerik yang dapat dihasilkan balik
  ke float64 identik dan tandai presisi asal. Gunakan representasi eksak float
  (Decimal.from_float) saat membandingkan terhadap sumber desimal. CSV/Parquet
  desimal asli tidak dibulatkan agar cocok dengan float legacy.
- CSV: baca streaming dari file langsung. Tangani header alias dan tata letak
  Binance tanpa header 7/8 kolom, dengan timestamp unit tertulis di manifest
  atau hasil inferensi yang dicatat serta konsisten dengan spesifikasi sumber.
  Field price/qty teks dibaca sebagai desimal eksak. Tidak ada file konversi
  per bulan atau rebuild histori sebagai prasyarat.
- Per semua format, identitasnya tujuh nilai sumber: agg ID, price, qty,
  first ID, last ID, timestamp berpresisi asli, maker. Normalisasi header serta
  unit, rekonsiliasi row count, dan simpan provenance. Pemasukan yang mengandung
  baris cacat berhenti dengan penyebab dan posisi baris. Simpan status kegagalan.
  Hindari hash/serialisasi JSON atau query SQL Python per baris. Pembentukan
  batch Arrow/CSV dengan pemeriksaan tipe tetap boleh memakai parsing per baris
  jika diperlukan, dengan pengukuran tahap parsing terpisah.

**3. Kontrak SQL pertama dan urutan transaksi.**

| Tabel tanggung jawab | Identitas dan state minimum |
| --- | --- |
| market | market_id dan UNIQUE(venue,product,symbol) |
| ingest_run | import_id, market_id, source/slice fingerprint, decoder version, parameter hash, declared/verified provenance, status RUNNING/FAILED/COMMITTED, file/row bounds, counts, error, dataset version; identitas unik per market + source fingerprint + selection + decoder |
| trade_claim | claim_id, market_id, segment_id, agg_trade_id, first_trade_id, last_trade_id BIGINT, price/qty NUMERIC, timestamp_ms BIGINT + sub_ms_ns INTEGER 0..999999, maker BOOLEAN, first_import, first source ordinal dan versi pertama terlihat; indeks terpisah untuk (market_id, segment_id, agg_trade_id) dan (market_id,timestamp_ms) |
| dataset_version | market_id, version, parent, import_id, waktu, coverage summary; unique(market_id,version). Trade terlihat menurut versi yang disimpan dan klaim yang diterima. |
| data_issue | versi, jenis GAP/CONFLICT/ORDER/UNKNOWN_SEGMENT atau presisi tak pasti, batas waktu/id, claim/provenance referensi, status, resolution reference |

- Mulai dengan tabel sederhana tanpa partisi tanggal pada pilot. Segment_id
  memakai identitas sumber yang sudah dipetakan. Bukti reset tak jelas dicatat
  sebagai segmen belum terverifikasi. Klaim dengan identitas ambigu disimpan
  untuk peninjauan, dikecualikan dari snapshot riset ketat. Bukti yang muncul saat
  overlap dan timestamp pindah bulan harus tetap terdeteksi pada indeks ID.
- Satu writer per market memegang session advisory lock melewati receipt
  RUNNING, transaksi data, dan pencatatan kegagalan. Buat receipt RUNNING
  dalam transaksi singkat. Dalam transaksi pemuatan, stream 50 ribu baris
  per batch transport ke temporary staging table lewat COPY FROM STDIN
  tanpa commit data per batch. Bulk SQL mengelompokkan duplikat di staging
  dan mencocokkannya ke key ID/segmen menggunakan indeks. Pilih ordinal pertama
  untuk salinan persis, simpan klaim yang berbeda dan hitung konflik unik.
  Tautkan receipt ke klaim yang bertabrakan dan pertahankan berkas sumber untuk
  audit; hindari tabel provenance tambahan per tick tanpa pengukuran biaya.
- Bandingkan nilai penuh tujuh field di kandidat dengan key yang sama.
  Kesetaraan decimal dari format berbeda boleh dibuktikan secara numerik.
  CSV decimal 0.1 versus float64 legacy yang dibulatkan ke 0.1 pada display
  tidak otomatis dinyatakan identik; jika bukti tidak cukup, simpan isu presisi
  dan klaimnya. Konflik dapat diterbitkan sebagai bukti, sedangkan hasil riset
  ketat menunggu keputusan versi data. Pemeriksaan gap pakai ID berurutan dalam
  segmen terverifikasi, dengan predecessor/successor di kedua sisi rentang baru.
  Selisih waktu panjang sendiri dilaporkan sebagai interval tanpa bukti lengkap,
  tanpa mencipta tick atau menganggap exchange pasti kehilangan data.
- Rekonsiliasi: read = exact_duplicate + new_distinct (termasuk conflict claims).
  Konflik adalah subset klaim berbeda, bukan pengurangan terpisah. Jika semua
  baris sudah tercatat, versi aktif tetap. Commit klaim, issues, versi baru dan
  receipt COMMITTED secara atomik. Jika proses terputus sebelum commit, data
  transaksi tidak terlihat. Retry file/slice identik membaca receipt committed
  sebelum menambah apa pun. Receipt RUNNING yang tertinggal diperiksa di bawah
  lock lalu gagal/retry, tanpa menambah duplikat. Definisikan transaksi utuh satu
  slice sebagai batas retry pilot. Checkpoint per potongan/segel per bulan untuk
  bootstrap lintas tahun baru dirancang jika diukur perlu.
- Untuk menambal gap, simpan data asli, masukkan sumber tambahan pada market dan
  segmen yang benar, periksa overlap serta dua batas, lalu terbitkan versi baru.
  Jika perlu memilih koreksi dari klaim yang bertentangan, rancang explicit
  resolution record sebelum implementasi koreksi. Hindari update/delete isi versi
  lama. Reader deterministik mengikuti urutan sumber yang terverifikasi dan
  segmen. Uji timestamp sama, melintasi file, dan reset ID; tahan snapshot bila
  tie-break untuk hasil riset belum terbukti. Snapshot Parquet kompatibilitas
  dapat dibuat untuk rentang yang diminta setelah versi data dipilih, dengan
  schema/row-group contract existing. Integrasi runner dan GUI adalah tahap
  setelah pilot. [PostgreSQL COPY](https://www.postgresql.org/docs/current/sql-copy.html).

**4. Paket eksekusi pertama sesudah persetujuan.**

1. Dari checkout main, ukur ulang disk/RAM dan kunci manifest BTC pilot.
   Jalankan inspect/tes parser dengan fixture Parquet dan CSV sintetis.
   Uji CSV berheader dan tanpa header, ID int64 tanpa konversi float, kolom
   wajib hilang, baris cacat di tengah batch, unit waktu berbeda dan waktu
   sub-ms, konflik presisi CSV/Parquet, order ties dan parser terputus.
2. Baru hidupkan PostgreSQL lokal dalam Compose terisolasi dengan named volume,
   healthcheck, bind source read-only jika diperlukan, dan tanpa port DB publik.
   CLI berjalan pada image pilot; Compose aplikasi GUI penuh menyusul setelah
   keputusan pilot. Uji transaksi pada fixture kecil, rollback, retry,
   backup dan restore ke volume pilot terpisah.
3. Seed sampai 1 juta baris dari row-group BTC historis dekat batas bulan dan
   tambah 100 ribu baris valid dari slice CSV November sebagai delta.
   Lakukan uji gap buatan pada fixture
   terpisah, termasuk posisi di tengah histori. Bandingkan delta identik pada
   prefix 1 juta dan maksimal 10 juta setelah batas resource lolos. Pisahkan
   waktu input, parsing, COPY, merge, validasi, publish dan read. Catat peak
   disk dari volume/staging/WAL sampai restore, rows/s, RAM dan apakah query
   menyentuh seluruh payload histori. Gunakan target dan guard resource §14.
4. Bukti keluar: Fixture Parquet dan CSV masuk satu kontrak SQL; zero additions
   pada import ulang; konflik retained; rollback tanpa partial publish; patch
   menambah hanya range perlu; snapshot versi lama dapat diulang; tes reader/
   ledger sintetis tetap setara. Laporkan batas perangkat dan kapasitas aktual
   sebelum minta persetujuan tahap berikut. Data tersisa 3,08 miliar baris
   Parquet saja. Skenario 49 byte per baris sudah sekitar 150,8 GB sebelum
   indeks/WAL dan sebelum dedup; ini ilustrasi payload, bukan hasil benchmark.
   Disk C saat ini harus lulus guard pilot. Perluasan mengikuti ukuran pilot
   dan kapasitas volume tujuan, dengan sumber lama disimpan sampai verifikasi.

Setelah pilot berjalan dan hasilnya disetujui, urutan lanjut adalah importer
yang dapat dipakai harian, satu aset penuh, audit ulang semua periode, repair
dari sumber asli, lalu integrasi pembacaan dan UI secara bertahap. Untuk agen
pelaksana: baca HANDOFF.md, AGENTS.md, kontrak Project System dan bagian ini,
kemudian jalankan hanya butir yang disetujui pemilik. Hasil uji PostgreSQL
ada di bawah.

### Menjalankan pilot PostgreSQL dari checkout lokal

Bagian 2 disetujui untuk pilot terisolasi. Status dan hasil pengukuran ada di
SESSION_LOG.md. Service `cli` berjalan sekali per perintah dan menggunakan
jaringan Compose bersama `db`; file sumber dipasang read-only. Image pilot
memasang PyArrow dan Psycopg terpisah dari environment riset Windows. PostgreSQL
menggunakan volume `golden-goose-research-pilot_pilot_db`. Simpan kata sandi
pilot di luar repo. Gunakan kata sandi alfanumerik acak untuk konfigurasi DSN
pilot. Pada laptop ini nilai lokal saat pilot dibuat tersimpan di file
`golden-goose-research-pilot.password` di TEMP.

Contoh PowerShell dari checkout utama, memakai password yang sudah dibuat:

~~~powershell
$env:GG_RESEARCH_PILOT_PASSWORD = Get-Content -Raw (Join-Path $env:TEMP 'golden-goose-research-pilot.password')
$ggCompose = @('--context','desktop-linux','compose','-f','model_development/research-pilot.compose.yaml')
docker @ggCompose up -d --wait db
docker @ggCompose build cli
docker @ggCompose run --rm cli init
$ggMarket = @('--venue','binance','--product','usd-m','--symbol','BTCUSDC','--segment','oct-nov-2026-sequence')
$ggSource = '/sources/BTCUSDC/BTCUSDC-aggTrades-2026-11.csv'
$ggSlice = docker @ggCompose run --rm cli inspect @ggMarket --input $ggSource --unit ms --limit 100000 | ConvertFrom-Json
$ggSlice | ConvertTo-Json -Depth 5
# Setelah memeriksa market, jumlah, dan batas slice, gunakan fingerprint itu.
docker @ggCompose run --rm cli ingest @ggMarket --input $ggSource --unit ms --limit 100000 --expected-sha256 $ggSlice.sha256
docker @ggCompose run --rm cli coverage @ggMarket --from '2026-10-31T23:59:00Z' --to '2026-11-01T00:01:00Z'
~~~

Seed Parquet memakai file BTCUSDC historis dan
`--unit ms --row-groups 4857 4873 --skip 16718 --limit 1000000`. Flag
row-groups memakai batas akhir eksklusif. Preview dan ingest mengalkulasi ulang
fingerprint dengan reader yang sama. Source version PostgreSQL dilaporkan dalam
receipt; mode snapshot meminta versi dan rentang eksplisit, serta menolak
konflik atau diskontinuitas yang teramati. CSV perbaikan memakai perintah ingest
dengan batas UTC dan segmen eksplisit. No-op reimport mempertahankan receipt
asal dan versi dataset. Lock per market ditahan sepanjang sesi, mencakup
receipt RUNNING, transaksi data, serta pencatatan kegagalan.

Saat memulai pilot lokal, ukur RAM tersedia sebelum menyalakan DB dan sebelum
seed. Tes pilot memakai batas container 512 MiB untuk PostgreSQL dan 640 MiB
untuk CLI. Pemeriksaan seed 1 juta menggunakan ambang 768 MiB RAM host sebelum
proses CLI. Untuk replikasi uji startup/restart gunakan nama proyek pilot.
Gunakan `docker compose stop db` jika ingin menjeda pilot dan mempertahankan
volume. Data hasil pilot, backup, password serta hasil run keluar dari Git.

### Hasil pilot lokal — 2026-12-05

| Pengukuran BTCUSDC, USD-M Futures | Baris baru | Parse dan COPY | Merge | Total sejak awal COPY |
| --- | ---: | ---: | ---: | ---: |
| Seed Parquet hingga Oktober 2026 (v1) | 1.000.000 | 20,5 dtk | 45,5 dtk | 66,1 dtk |
| Delta CSV November 2026 (v2) | 100.000 | 2,7 dtk | 4,5 dtk | 7,2 dtk |
| Impor ulang delta | 0 | | | Versi tetap v2 |

Total mencakup parse/COPY, merge, dan commit. Startup container dan preview
ada di luar total. Pada dua menit di sekitar batas Oktober/November, 203 baris
terpilih tanpa gap ID, perubahan urutan, atau konflik terdeteksi. Pemeriksaan
ini terbatas pada slice dan segmen terpilih. EXPLAIN ANALYZE pada 1.000 ID
yang sudah ada memakai indeks identitas untuk setiap lookup.

Ukuran database terukur 349 MiB, termasuk 341 MiB tabel klaim dan indeksnya.
Angka ini di luar puncak WAL/staging, image, backup, dan sumber CSV/Parquet.
RAM host tersedia sempat 539 MiB saat merge. Tunda skala 10 juta baris sampai
headroom stabil. Median cold/warm, footprint puncak, dan kelayakan migrasi penuh
masih belum teruji.

Uji pemulihan sintetis melalui pg_dump dan pg_restore menyamakan jumlah dan hash
klaim setelah restore ke volume terpisah dan restart. Dua snapshot sintetis
cocok nilai dan urutan sumber. Runner Phase 2 menghasilkan ledger eksekusi dan
metrik identik untuk 8 kombinasi dan 8 transaksi tertutup.

### Katalog SQLite dan Parquet bulanan — disetujui 2026-12-05

Pemilik menyetujui penyimpanan lokal yang memproses CSV bulanan secara manual.
utils/dataset_store.py tetap CLI tunggal. local-import menerima CSV/Parquet,
mempertahankan tujuh field aggTrades, dan menerbitkan hanya bulan terdampak.
PyArrow membaca partisi yang mencakup periode serta warm-up. UI Burst 1H memilih
aset dari katalog dan menampilkan cakupan UTC. Backend PostgreSQL adalah pilot
historis yang masih dapat dipilih secara eksplisit.

Default root storage/datasets, dapat diganti melalui GG_DATASET_ROOT.
Dua tabel SQLite menyimpan imports (market, sumber/seleksi, fingerprint, status,
ringkasan) dan partitions (market/segmen, bulan, file aktif, hash, rentang,
jumlah baris, import). Indeks trade hanya sementara selama impor.
price/qty disimpan sebagai teks desimal terkompresi Zstd agar presisi sumber
tetap tersedia. Reader membuat snapshot float64 sesuai kontrak research existing.
Timestamp bulanan memakai milidetik. Input submilidetik ditolak secara eksplisit.

Satu writer memegang lock. Berkas partisi lengkap diverifikasi dan di-flush
sebelum pointer katalog di-commit. Impor ulang identik tidak menerbitkan partisi
baru. Konflik ditolak dengan katalog lama tetap aktif. Koreksi memakai --replace
beserta --from/--to UTC yang eksplisit. Koreksi hanya menghapus klaim lama dalam
rentang itu dari partisi pengganti. local-remove melepas satu bulan dari katalog
aktif. Partisi lama disimpan untuk run yang sudah terikat pada versinya.
Berkas yang tertinggal akibat crash sebelum commit dapat menjadi orphan dan
tidak dibaca katalog. Pembersihan berkas lama memerlukan kebijakan retensi terpisah.

Worker mencatat daftar partisi immutable saat antre, menggunakan warm-up strategi,
memeriksa ID lintas bulan, dan mencatat manifest tersebut pada hasil run.
Snapshot membaca row-group bertimestamp relevan beserta print di tepi rentang.
EMA200 mengikuti titik inisialisasi existing dan dapat membutuhkan histori panjang.

Sampel BTCUSDC yang sama menghasilkan Parquet Oktober 1M baris sebesar
14.161.802 byte dalam 50,43 detik dan November 100k baris sebesar 1.399.172 byte
dalam 5,17 detik. Katalog 20.480 byte. Ini ukuran hasil aktif, di luar staging,
arsip sumber, backup dan versi lama. Sampel mencakup 29 Oktober–1 November,
sehingga kedua partisi ini belum berarti bulan pasar lengkap.

Migrasi Parquet panjang kini membaca row-group yang beririsan dengan setiap
bulan, lalu menerbitkan satu bulan per transaksi katalog. Impor ulang melanjutkan
bulan yang belum selesai tanpa mengganti bulan yang identik. Uji arsip utuh
COPPERUSDT menghasilkan 2.522.700 trade dalam enam bulan dengan nol kandidat
gap ID; uji CSV BTCDOMUSDT September 2023 menghasilkan 237.190 trade dan nol
kandidat gap. CSV BTCUSDC November 2026 juga terimpor penuh: 16.521.104 baris,
dengan 100.000 overlap identik dari pilot, nol kandidat gap ID, jumlah baris
sumber setelah header cocok dan hash partisi sesuai katalog. Oktober pada
segmen pilot masih parsial. Uji ini membuktikan jalur impor lokal, bukan kelengkapan
seluruh arsip atau hasil strategi.

Inventaris pada 5 Desember 2026: 20 Parquet panjang (3.077.970.440 baris,
68,6 GB) dan 319 CSV dalam 27 folder aset. Katalog yang sudah terisi masih
sebagian. Ruang kosong lokal sekitar 70,7 GB sebelum kedua uji. Arsip penuh,
partisi baru, staging per bulan, dan versi lama akan hidup bersamaan. Jangan
menjalankan seluruh arsip sekaligus sebelum kapasitas terukur memadai.
BTCUSDC Parquet menunjukkan reset ID antara 2025-06-30 23:59:59.697 UTC
(ID 164498004) dan 2025-07-01 00:00:04.484 UTC (ID 123778992) dalam satu
row-group. Impor penuh BTC perlu dua segmen dengan batas 2025-07-01T00:00:00Z;
importer menerima --from/--to sambil tetap mengiris Parquet per bulan. Gap ID dan
overlap tetap terlihat dan tidak diisi secara otomatis.
