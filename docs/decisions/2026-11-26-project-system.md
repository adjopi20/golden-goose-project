# Keputusan — Project System session, 2026-11-26

Status: **diterapkan** (committed lokal, belum di-push). Jenis sesi: `system`.

## Keputusan

1. **Cleanup repo via commit bertahap dengan allowlist** (bukan `git add -A`).
   Alasan: 707 entri kotor hasil restrukturisasi November + sampah data.
   Dampak: 9 commit lokal; `.gitignore` diperluas (`**/data/`,
   `**/browser_cache/`, `**/*.csv.gz`, `**/jsonl.gz`, `**/chart_exports/`,
   `/pytest-of-*/`); 2.457 file liar (~120 MB) dikeluarkan, tidak di-commit.

2. **Protokol kanonik pindah ke repo** (`docs/research_protocol/`, 7 file,
   SHA-256 verified). Alasan: `git clone` harus self-contained.
   Dampak: salinan ChatGPT di `research_designs/research_protocol/` menjadi
   arsip (`_MOVED_TO_REPO.md`); `model_development/protocol/README.md`
   menunjuk lokasi baru.

3. **Adopsi multi-session workflow** — desain disetujui lalu Fase 1
   diimplementasikan: kontrak sesi `docs/sessions/`, katalog variasi
   `docs/catalogue/`, BRIEF per model, `docs/log/SESSION_LOG.md`.
   Alasan: hemat token, repeatable, kontinuitas lintas-AI (DeepSeek ↔ ChatGPT).

4. **Konvensi prompt caching** (binding): konten stabil di depan, mutable
   (timestamp/status/log) di belakang; jangan taruh timestamp di baris pertama
   system prompt. Alasan: caching provider butuh prefix identik.

5. **MCP ditunda.** Alasan: belum perlu; script validasi format + pre-commit
   hook lebih dulu (Fase 2 opsional). Akan ditinjau bila muncul konflik tulis
   antar-AI atau kebutuhan enforce state.

## Alternatif yang ditolak

- `git add -A` (risiko browser cache + "Login Data" masuk git).
- Protokol tetap di luar repo (clone tidak self-contained).
- Membangun project MCP sekarang (server lokal + overhead, tanpa manfaat token).

## Verifikasi

- Working tree bersih setelah tiap commit.
- Katalog `burst_breakout.json` valid JSON (20 field).
- 28 test offline + 6 subtest lulus (subset, bukan full suite).

## Masih terbuka

- **Push:** 11 commit lokal belum ada di `origin` (`HEAD`=0569b4f vs
  `origin/deploy/orb-live-agent`=a086039). Keputusan: push langsung ke branch
  ini, atau branch baru + PR. Menunggu keputusan pengguna.
