# Keputusan — Project System session, 2026-11-26

## Native research repair — 2026-12-11

Extend the existing dataset_store CLI/catalog and readers. Mandatory read-only
preview binds explicit UTC replacement, supplied CSV SHA-256, typed source IDs,
parent part hashes and coverage checks. Publish new immutable parts under the
existing writer lock and one catalog transaction. Native CSV is authoritative
inside the replacement; overlapping aggregates are removed, never volume-added.
Reject ID conflicts, incomplete native continuity, and cut native ranges at seams.

Automatic bounds extension: `--auto-bounds` compares supplied native IDs against
existing source-native ranges, then closes one replacement envelope over whole
aggregate ranges and same-ms events. A time pause alone is not a gap. All detected
omissions in the supplied CSVs participate, so separated gaps can widen replacement.
Validate price/maker and exact aggregate volume where the full native range is
supplied. Conflicts, partial boundary aggregates and unproved continuity fail closed.
Recognize legacy binary64 expansions only when the incoming value is that float's
exact shortest decimal representative; no price/volume tolerance or source rewrite.
The computed UTC bounds and discovery parent hashes are bound to the same preview
token and existing atomic publication. No new runner, downloader or gap bypass.

Mixed monthly parts retain real aggregate IDs (nullable for native rows), native
IDs and source type. Existing runner APIs use a versioned, explicit event-ordinal
snapshot with original source IDs retained in additional columns and receipt
notes; unmodified legacy datasets keep their seven-field ID meaning. Ordinary
aggTrades exporter/importer rejects typed repairs. This avoids copying runners,
fabricating exchange identities, or globally weakening legacy quality gates.
The compatibility alias is a declared transport field, never a broker ID.

First delivery is synthetic capability verification only; user datasets and
historical runs are not repaired or rewritten. Native ID skips need source
review; matching OHLC/volume alone is not proof that every ID is present.

Read-only native-ID investigation (2026-12-11, implementation b701fb9): all
599,316 native rows reconstruct all 1,440 official daily 1m candles exactly in
nine fields: OHLC, count, base/quote volumes and taker-buy base/quote volumes.
Native and agg ZIPs match Binance CHECKSUMs; extracted CSVs match ZIP members.
The 1m ZIP is checksum-verified. No duplicates, backward IDs/times or quote_qty
product discrepancies were found. The repair's 84 gap pairs skip 95 integer IDs
(75 single-ID, seven two-ID, two three-ID runs). Full-day IDs skip 2,568 values
in 2,193 pairs. The in-memory mixed repair candidate matches native OHLC and all
four volume fields for all 29 enclosing minutes, including the partial-minute
seams. This is agreement with published market data, not independent proof of
every exchange event. Individual absent-ID causes are unverified.

Binance's public-data README maps USD-M native archives to /fapi/v1/trades.
The official market-data contract excludes insurance-fund and ADL transactions
from public market trades; it does not establish a dense-ID guarantee or identify
which excluded class, if any, caused each skip. Additional direct REST kline
verification was blocked by certificate hostname mismatch; TLS was not bypassed.
Sources: https://github.com/binance/binance-public-data#futures and
https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data#recent-trades-list.

The read-only audit proposed the following change, now implemented (below): retain strict default gates,
but accept exact native skip pairs only under a versioned, hash-bound source proof
in the existing repair receipt/part metadata. Pin market, CSV/archive/CHECKSUM and
kline archive identities, full enclosing-minute reconciliation including trade
counts and side volumes, skipped pairs and UTC bounds. Recompute/verify the proof
under the writer lock; new skips, changed hashes, duplicate/backward IDs, monetary
conflicts, cut aggregates and unproved seams still block publication. Keep the
native IDs, never fabricate prints; classify coverage as reconciled_to_official_1m,
not universally complete. Carry proof through typed snapshots and the shared
validate_source_event / validate_event_projection callers (publication, snapshot,
Observe/cache/Backtest); removing only the preview rejection is insufficient.
Regress dropped/changed native rows, altered source/proof, new/unlisted skips,
same-ms ordering, interval seams, legacy strict behavior and cold/warm runner reads.
No source code, active dataset, run, cache or catalog was changed by this audit.

Evidence-guard implementation (2026-12-11): existing preview/publish now accepts
--native-archive for explicit local daily native ZIPs. No external JSON verdict is
trusted: recompute official CHECKSUM/ZIP/CSV identity and complete 1m nine-field
reconciliation with exact Decimal arithmetic. Compare the in-memory mixed candidate
to eight price/volume fields on every enclosing minute. Zero-count flat bins do not
create events. Only exact internal native gap pairs are permitted under sealed
source/UTC evidence; aggregate/native seams stay consecutive. Default no-proof
behavior remains strict. Publish re-verifies evidence and local archives before
the existing catalog commit. No new tables, runner, dependency or signing service.

Existing repair metadata carries proof through publication, typed snapshots,
Observe, cache/RawPrints and the existing Phase 2 reader. Readers check receipt
integrity, archive/source bindings and allowed pairs without network access.
Evidence hashes are an integrity aid under pinned dataset provenance, not an
independent attestation. An altered source or reference, new gap, missing count
evidence or malformed proof still fails closed. No user repair is authorized here.

Read-only performance follow-up (2026-12-12): the repaired 61,791,000-row Observe
snapshot took ~21m to publish, its candle cache ~11m, and first setup preparation
~55m, finishing at 13:07 WIB. RawPrints.arrays rereads typed identity fields and
validate_event_projection converts batches to Python dictionaries and checks every
row after candle-cache validation; evicted groups are revalidated on later reads.
Three 50k-row-group reads: legacy three-column median 0.00449s versus current typed
median 0.59616s. Two cProfile samples attribute ~73-78% of reader time to projection
validation. This identifies a component regression, not an end-to-end multiplier
or proof that validation accounts for all setup time. Worker CPU sampling shows
active computation, not writer-lock waiting; free RAM was ~3.1 GiB. An ETH importer
also runs, but sampling does not establish it as the dominant cause.
Approved implementation (2026-12-12): vectorize typed checks in observation_cache;
keep nullable integers exact above 2**53, scalar checks at batch boundaries and
only loop over exceptional native gap candidates with existing bound evidence.
RawPrints keeps small first/last boundary records per validated group, tied to its
open source/proof lifetime; still check adjacent visited groups in either order.
Eviction drops arrays, not validation. Every disk reload checks path/size/mtime
before and after reading; cached arrays retain pinned values. Existing runner
final identity/hash guards remain, no persistent validation store or exemption.
Arrow arrays replace four Python identity lists, preserving tick output values.

Use existing BatchStore progress and GUI for candle/setup/replay/finalization
stages and elapsed preparation; existing worker preparing_data covers snapshot.
Progress never advances committed counts and old progress without stage is valid.
No strategy callback, formula change, new runner/dependency or cache rebuild job.
A changed builder hash can require one cold candle/prepared rebuild next run.

Nine read-only 50k-row-group samples (groups 100/450/900, three trials) compare
committed e1625d1 RawPrints against the optimized reader: median 0.5977562s versus
0.0125382s (47.7x); validated reload 0.0072131s. All arrays and three sampled ticks
per group match exactly. This bounded component result is not a full Observe
benchmark. The original user worker completed 18/18 without being restarted.

Snapshot builder follow-up (2026-12-13): the 150,504,551-row BTCUSDC snapshot
took about 70 minutes. One repair made the builder project the whole window
through per-row Python objects. Keep the existing monthly entry point and
50,000-row batches. Project and cast columns in Arrow, reuse the typed reader
validator and vectorize plain continuity with the same first-gap diagnostic.
Keep the warm-up/cutoff rows, source order, evidence, writer and checksum guards.
Log the month and rows written during a cold build. Include the imported validator
source in new cache identities; old immutable pins remain in place.

Three trials per sample, including Parquet writes and checksum: BTCUSDC mixed
native repair 480,845 rows, 11.72s to 0.97s median (12.1x); contiguous aggTrades
across June/July 652,964 rows, 4.84s to 1.01s (4.8x). Parquet SHA-256 matched in
all six comparisons. Neither window was replayed as a research strategy.

## Checkpoint publication correction — 2026-12-06

The atomic verified checkpoint JSON is the commit boundary. BatchStore must
acknowledge its jobs and advance once before cleanup/progress. Pre-commit retry
uses the same sequence; a lost ACK requires matching metadata and ledger evidence.
Cleanup of committed staging is best effort under the runner writer lock.
Final completion requires all unique planned jobs and a master matching verified
checkpoint content. Failure reporting must retain the primary traceback.

This fixes the raw Observe incident gui_20261206_103737_737982_66cc1e19: a staging
WinError 32 occurred after receipt publication, leaving a buffered job that the
error path published again. Error handling then masked the original exception.
Reject treating staging deletion or progress as commit evidence, weakening the
duplicate guard, or repairing the historical run in place. Historical attempt
and source snapshots stay intact; recovery requires a separately verified new
attempt. Applies to existing Observe, Phase 2 batch and GUI sweep callers.

Status 26 November: **diterapkan** (saat itu committed lokal, belum di-push).
Status Git terkini diatur oleh pembaruan 30 November di bawah.
Jenis sesi: `system`.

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

## Pembaruan 2026-11-30 — branch kanonik

Keputusan pengguna: GitHub `main` menjadi satu branch sumber yang dipelihara.
Branch tugas hanya sementara untuk pekerjaan paralel atau review, lalu hasilnya
harus diintegrasikan ke `main`. Chat/AI baru memulai dari `main`, HANDOFF,
AGENTS, kontrak sesi, dan entri SESSION_LOG yang relevan. Commit produksi tetap
dipin secara eksplisit dan tidak berubah otomatis saat `main` bergerak.

`main` lama tertinggal 30 commit dari jalur Futures. Jalur MVRV recovery dan
private shadow juga divergen serta sudah dipakai produksi. Keduanya
diintegrasikan tanpa menulis ulang commit atau manifest historis. Manifest v17
baru dan pin paket menandai sumber gabungan untuk pekerjaan berikutnya. Rilis
yang saat ini berjalan tetap memakai image commit masing-masing; integrasi Git
ini bukan deployment atau migrasi state.

Branch historis yang tidak diintegrasikan ke kode aktif disimpan sebagai tag
arsip sebelum branch lama dihapus. Dengan demikian riwayatnya tetap dapat
dibaca tanpa mengaburkan branch kanonik.

Verifikasi integrasi: 9 package terdaftar dan 7 konfigurasi Futures lolos
verifikasi pin v17; tes gabungan Linux untuk Futures, MVRV, dan private shadow
247 lulus, 1 skip, tanpa jaringan. Tujuh kegagalan pada suite legacy terpisah
berasal dari ekspektasi ADD lama dan pin paper v3 yang tidak berubah di
integrasi ini; tidak ada perubahan strategi untuk menutupi kegagalan itu.


## Dataset exporter — 2026-12-05

Sesuai permintaan pemilik, satu utilitas `utils/export_dataset.py` menggantikan
dua jalur exporter aggTrades lama; Excel exporter tanpa pemanggil dihapus.
Input eksplisit, tanpa sorting/gap repair, identitas desimal sumber dan waktu
presisi penuh untuk dedup tujuh nilai. Gunakan indeks SQLite sementara di disk,
bukan set seluruh arsip di RAM atau dedup per-batch yang melewatkan salinan
jauh. Indeks memakai standard library dan dihapus setelah proses; tidak ada
service/database permanen baru. Seluruh keluaran melewati satu writer sementara,
rekonsiliasi schema/jumlah baris dan atomic replace existing sebelum publikasi.
Lihat README untuk kontrak CLI dan tanggung jawab pemilihan simbol/produk.
Temuan audit gap INJUSDT tidak membuktikan RAM atau dedup sebagai penyebab;
pemulihan arsip pasar dan perubahan validasi engine berada di luar pekerjaan ini.


## Research data migration, Bagian 1 — 2026-12-05

Approved: audit/design only; the inventory, capacity model, ownership map and
pilot criteria are maintained in multi-session-workflow.md section 14. BTCUSDC
is Binance USD-M Futures per owner confirmation, not an independently verified
source proof. Source/data audit remained read-only; only context documents changed.
Do not adopt full raw PostgreSQL on the current C: measurements. First measure a
bounded 1m/10m-row pilot, including bulk ingest, conflicts/ID reuse, repair,
restart/restore, reader parity and full disk cost. SQL-managed immutable data
parts remain an alternative if raw-row storage does not meet capacity/performance.
No implementation, dependency install, DB/container start, exporter stop, market
scan/backtest, source cleanup, paper/live change or production action was performed.


## Research data migration, Bagian 2 — 2026-12-05

Approved a bounded local PostgreSQL Compose pilot. A one-off CLI imports explicit
CSV and Parquet slices using the same SQL path and produces pinned, strict snapshots
for the existing research readers. Use a named database volume and read-only sources.
The measured 1.1M BTCUSDC rows and synthetic parity/restore results are recorded in
section 14 of the migration design. Keep migration-wide storage choice open until
the 10M comparison and peak disk cost are measured. Streamlit and production remain
outside this pilot.

## Monthly catalog adoption — 2026-12-05

The owner approved manual monthly CSV/Parquet ingestion with a small SQLite
catalog and monthly Parquet files. Reuse utils/dataset_store.py and PyArrow.
Persist only imports and active partitions in SQL, with seven source trade
fields in compressed files. Explicit bounded replacement handles corrections.
The existing Burst 1H GUI and worker pin old parts and handle cross-month warm-up.
The bounded sample is 14.9 MiB active files and a 20 KiB catalog. Full asset
migration and retention cleanup remain later work. Source archives are preserved.
