# Golden Goose — aturan aktif lintas AI

Checkout kanonik `C:/Users/adjop/Projects/golden-goose-project`, GitHub `main`.
Baca sekali di awal chat, lalu satu kontrak sesuai tugas. HANDOFF dan log hanya
bagian terkait bila melanjutkan pekerjaan atau ada dependency lintas domain.

| Tugas | Baca berikutnya |
| --- | --- |
| Export / audit dataset | [Dataset](docs/sessions/dataset.md), bagian import atau audit |
| Desain / iterasi strategi | [Model Development](docs/sessions/model-dev.md), BRIEF model |
| Analisis hasil Observe / Backtest | [Analysis](docs/sessions/analysis.md), analysis run terkait |
| Streamlit GUI | [UI](docs/sessions/ui.md), field katalog terkait |
| Setup live | [Skill live](.agents/skills/golden-goose-live-model/SKILL.md), checkpoint dan bagian runbook terkait |
| Review performa live | [Audit](docs/sessions/audit.md), bagian performa |
| Sistem / bug lintas model | [System](docs/sessions/system.md), komponen dan bukti terkait |

## Konteks dan serah-terima

Satu chat mengerjakan satu tujuan. Model boleh berlanjut di chat baru. BRIEF
menunjuk iterasi, run, pertanyaan dan langkah berikutnya, tanpa menyalin hasil.
Hanya pilihan pengguna menjadi checkpoint; live setup memakai checkpoint itu.
GUI boleh dikerjakan bersama model. Isu shared runner/engine diserahkan ke
System dengan path bukti, perilaku harapan dan batas tugas. Chat lain membaca
repo, bukan riwayat chat. Checkout lain memerlukan sync revisi dan akses bukti.

Target dokumentasi awal rutin 1.500–3.000 token, perluas untuk bukti/keselamatan.
Cari path/heading/simbol dan batasi output. Kecualikan archive/legacy, runs,
storage, tmp, cache, .venv dan .git dari pencarian rutin. Buka bukti spesifik.
Gunakan hasil statistik existing lewat research_results --read-analysis
--summary --compact atau --columns, filter/limit sebelum output. Ledger hanya
untuk pertanyaan trade atau verifikasi tertentu. Jangan replay untuk analisis.
Semua Observe/Backtest memublikasikan analisis bersama lewat entry point existing.

SESSION_LOG hanya serah-terima yang belum selesai dan perlu dilanjutkan chat lain,
maksimal beberapa baris per pekerjaan. Update entri yang sama. Saat selesai,
hapus entri terkait setelah verifikasi sesuai scope. Pertanyaan biasa dan tugas
selesai tidak perlu log. Git menyimpan versi; bukti riset/operasional tetap pada
lokasinya. Tidak perlu status workflow, scheduler atau arsip per tugas selesai.
BRIEF menyimpan perkembangan model, HANDOFF hanya blocker/global pointer.
Jangan menduplikasi status. Muat backlog lama hanya saat domain terkait dibuka.

## Implementasi dan riset

Reuse script existing sebelum menambah file. Satu script keputusan per strategi/
submodel, variasi lewat konfigurasi. Premis dibahas di chat, buat model hanya
atas perintah eksplisit. Satu dokumen aturan/ITER, BRIEF ringkas dan katalog GUI.
Source, .venv, storage fisik memakai checkout ini. Dependency lewat .venv dan
requirements existing. Detail metodologi di [protokol](docs/research_protocol/README.md).

Phase 1 observe.py, Phase 2 backtest.py, Phase 3 evaluate.py terpisah; pengguna
menentukan transisi. Model menentukan keputusan, indikator perhitungan, engine
eksekusi/accounting. Setting dan provenance eksplisit, formula frozen tetap.
Observe fixed-risk fee-only, Backtest geometric; selection bukan final OOS.
Rolling default 8 bulan train/2 validation maju 2 bulan. Final OOS memerlukan
kandidat frozen dan periode belum diinspeksi. Causal closed candles, readiness,
ID/provenance, fees, akun independen dan posisi akhir censored wajib dijaga.
Kekurangan warm-up menunda entry melalui runner, bukan error run. Data invalid
atau tanggal di luar cakupan tetap ditolak. [Kontrak readiness](docs/sessions/system.md#research-warm-up-dan-readiness).

Semua hasil/cache/grid/status/lock/staging run berada di models/<model>/runs/,
termasuk CLI/GUI/resume/evaluate; sumber pasar boleh dibaca dari katalog.
Jangan memindahkan run historis atau mengubah ledger/snapshot/pin sebagai cleanup.
Research copy selalu ada; paket operasional di paper ATAU live. Promosi memakai
akun fresh, frozen strategi dan shared engine dipin. Shared service utils/engine.
GUI tiga strategi mengikuti judul/tab/urutan bersama di kontrak UI.

## Git dan produksi

Periksa branch/commit/working tree dan diff terkait. Satu penulis per domain.
Main kanonik, staged allowlist dan tes relevan per unit yang selesai. Jangan
menimpa perubahan sesi lain, git add -A atau force-push. Branch hanya bila perlu
isolasi lalu integrasikan hasil. Verifikasi remote sebelum mengklaim push.
Jangan commit env, secrets, account settings, DB, storage, cache atau hasil run.

Laptop sole upstream. Production hanya audit/diagnosis, administrasi diminta,
deploy/rollback exact published commit disetujui. Bug di server menjadi diagnosis
untuk implementasi laptop. [Host boundary](docs/operations/PRODUCTION_HOST_BOUNDARY.md).
Ikuti [release runbook](live_trading/deploy/README.md#efficient-release-default),
pin, conformance, receipt dan rollback compatibility. Reuse tes/build PASS bila
input identik. Dokumentasi saja tidak memerlukan restart. Jaga state/journal,
secrets dan mixed-image fleet. FAIL/UNVERIFIED keselamatan menghentikan replacement.
Deploy live selain MVRV wajib mengikuti [kontrak notifikasi](live_trading/deploy/README.md#live-deployment-notification-contract):
P99 drawdown saat ini dan streak aktif, satu pesan/model/aset, reminder 24 jam
selama melanggar dan recovery setelah keduanya pulih; tanpa alert net kumulatif.
Satu execution writer per account/symbol, identitas dan journal independen.
Intent/client ID persisted sebelum request, reconcile lost ACK/restart sebelum
retry, jaga protection dan fill/fee/funding. Diagnostik aman; external closure
idempotent external/unclassified. Health tidak membuktikan lifecycle trading.
ETH target tetap 1% basis equity existing; ADD disabled mencegah ADD baru sambil
mempertahankan recovery/accounting/protection lama. Jangan ubah risk model lain.
