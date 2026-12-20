# Sesi: Project System (engine, arsitektur, operasional umum)

**Jenis:** `system` — isu teknis lintas-model: engine live/paper, backtest,
arsitektur, deployment, keandalan.
**Pemilik state:** `docs/decisions/` + seksi precedence `AGENTS.md`.

## Baca sebelum mulai (urut)

Ikuti [urutan mulai atau lanjutkan sesi](../../HANDOFF.md#0-mulai-atau-lanjutkan-sesi), lalu baca bagian yang relevan di bawah.

1. Bagian `AGENTS.md` yang mengatur komponen yang dikerjakan.
2. Dokumen domain yang relevan: `utils/engine/README.md`,
   `live_trading/README.md`, `docs/architecture/TRADING_PLATFORM_V1.md`,
   `utils/engine/releases/` (manifest pin).

## Batasan

- Perubahan arsitektur bukan otorisasi mengubah aturan entry/exit/sizing model
  atau membersihkan legacy yang tidak terkait.
- Reuse: cari komponen/pola yang sudah ada; jangan membuat mesin/running
  paralel.
- Release: source-only commit → build image dari commit itu → preflight
  read-only → reconcile → arm. Tidak pernah `git add -A`.

## Output yang ditulis (bila berubah)

Jangan menulis dokumen hanya karena prompt selesai; ikuti aturan Ekonomi log,
commit, dan konteks di [AGENTS.md](../../AGENTS.md) bagian teratas.

1. `docs/decisions/<YYYY-MM-DD>-<topik>.md` — bila ada keputusan teknis,
   lengkap dengan alasan, alternatif yang ditolak, dan dampak.
2. Update `AGENTS.md` — hanya untuk keputusan precedence baru yang disetujui
   user (seksi baru di paling atas, newest-first).
3. [SESSION_LOG](../log/SESSION_LOG.md) — hanya bila pemicu aturan ekonomi log
   berlaku.

## Prompt & caching

Aturan/arsitektur stabil di depan; status pekerjaan & timestamp di belakang.
