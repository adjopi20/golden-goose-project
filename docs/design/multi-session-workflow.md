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
