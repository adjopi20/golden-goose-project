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

## Tulis sebelum selesai

1. `docs/decisions/<YYYY-MM-DD>-<topik>.md` — keputusan, alasan, alternatif
   yang ditolak, dampak.
2. Update `AGENTS.md` — seksi precedence baru di paling atas (newest-first).
3. [Catatan progres dan penutupan](../log/SESSION_LOG.md) sesuai status sesi.

## Prompt & caching

Aturan/arsitektur stabil di depan; status pekerjaan & timestamp di belakang.
