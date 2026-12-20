# Sesi: Audit & perbaikan (production + development)

**Jenis:** `audit` — terhubung server, read-only secara default.
**Pemilik state:** `docs/incidents/` + status produksi di `HANDOFF.md`.

## Baca sebelum mulai (urut)

Ikuti [urutan mulai atau lanjutkan sesi](../../HANDOFF.md#0-mulai-atau-lanjutkan-sesi), lalu baca bagian yang relevan di bawah.

1. Bagian produksi `AGENTS.md` dan skill
   [production-audit](../../.agents/skills/production-audit/SKILL.md).
2. `docs/incidents/` bila ada catatan yang relevan.
3. [Panduan deploy](../../live_trading/deploy/README.md) atau runbook di
   `utils/engine/operations/` jika lingkup audit mencakup komponen itu.

## Batasan

- Read-only terhadap server, order, state, dan broker — kecuali perbaikan yang
  disetujui pengguna secara eksplisit.
- Heartbeat/health = liveness, bukan bukti model siap trading.
- Jangan keluarkan kredensial, URL bertanda tangan, atau payload akun mentah.
- Pisahkan revisi yang *berjalan* di server dari checkout lokal.

## Output yang ditulis (bila berubah)

Jangan menulis dokumen hanya karena prompt selesai; ikuti aturan Ekonomi log,
commit, dan konteks di [AGENTS.md](../../AGENTS.md) bagian teratas.

1. Bila ada temuan: `docs/incidents/<YYYY-MM-DD>-<kasus>.md` (fakta, waktu,
   revisi image/commit, bukti yang dibaca, hal yang tidak diketahui, perbaikan
   terkecil, cara memverifikasi).
2. [SESSION_LOG](../log/SESSION_LOG.md) — hanya bila pemicu aturan ekonomi log
   berlaku.
3. Update status produksi di `HANDOFF.md` (§3.3/§3.4) hanya bila berubah.

## Prompt & caching

Konten stabil (runbook, aturan live) di depan prompt; konten berubah
(timestamp, state, log insiden) di belakang. Jangan taruh tanggal/jam di baris
pertama system prompt — satu perubahan kecil di depan menghanguskan cache.
