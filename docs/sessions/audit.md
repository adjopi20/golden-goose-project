# Sesi: Audit & perbaikan (production + development)

Mulai melalui [AGENTS](../../AGENTS.md), sekali per percakapan. Baca hanya
bagian domain yang diperlukan. Pemeliharaan status/log mengikuti rolling
documentation di AGENTS; perbarui konteks pada penutupan unit kerja terkait.

**Jenis:** `audit` — terhubung server, read-only secara default.
**Pemilik state:** `docs/incidents/` + status produksi di `HANDOFF.md`.

## Baca sebelum mulai (urut)

Baca bagian di bawah sesuai tugas. HANDOFF/log hanya entri terkait bila melanjutkan atau ada dependency.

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
3. Update status produksi di `HANDOFF.md` bagian Produksi hanya bila berubah.

## Prompt & caching

Konten stabil (runbook, aturan live) di depan prompt; konten berubah
(timestamp, state, log insiden) di belakang. Jangan taruh tanggal/jam di baris
pertama system prompt — satu perubahan kecil di depan menghanguskan cache.


## Live execution checks

Use the shared venue adapter and executor for entries, native stops, and exits.
Keep signals, risk milestones, sizing and exit timing in the model policy.
Before arming a new submodel or execution release, verify the pinned sources,
native account identity, ownership of the symbol, supported position mode,
margin settings, quantity and tick filters, and journal-to-broker positions
and orders. Use a separate journal and a single execution writer per account
and symbol. A feed failure must pause new entries while the executor continues
reconciling native orders and managing exits.

For Binance USD-M one-way mode, only one active close-position stop is
allowed in the same direction. To tighten it, first confirm a native
quantity-based reduce-only stop for the live position. Confirm the old stop
is canceled, recheck exposure, then install and verify the replacement
close-position stop before removing the guard. Verify response identity,
trigger price, quantity and reduce-only or close-position flags. On rejection
or lost response, retain the confirmed protector and reconcile the known
client order ID. Record a lock only after the final stop is confirmed. Block
position additions during the transition and require a verified close-position
stop that covers the added size. Keep native protection through time-exit
submission and cancel leftover orders after checking broker state.

Persist intent and a deterministic client ID before each request. Treat a
definitive venue rejection such as a STOP POST HTTP 400 with Binance -4130
as terminal and retain the structured reason in audit. Query by client ID
after a timeout, malformed response, or restart. A missing query response
alone does not prove rejection or cancellation. Check fills and signed
position before finalizing P&L, including fees and funding, and before
admitting another trade. Keep unresolved-order and definitive stop-rejection
alerts distinct.

Regression tests for order lifecycle changes must reproduce the venue's order
constraints and exercise both directions, partial exits, add races, broker
rejection, lost acknowledgements, restart at each state change, and a stop
firing while canceled. Verify the isolated image and perform read-only broker
preflight before switching live workers. Use venue testnet to verify any new
order semantics when available, and document the tested environment.

## Review performa live

Pertanyaan performa membaca journal/accounting dan laporan teragregasi yang
relevan dengan model, akun dan rentang waktu. Pisahkan P&L realized/unrealized,
fee/funding/slippage, drawdown dan loss streak. Bandingkan research/live dengan
konfigurasi dan cakupan yang cocok, tandai sampel kecil. Jangan muat seluruh
runbook deployment untuk review ekonomi. Jika ada bug teknis, serahkan bukti
ke System. Audit tidak mengizinkan order, perubahan journal atau rollout.
