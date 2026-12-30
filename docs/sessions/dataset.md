# Dataset — export dan audit

Mulai dari AGENTS, lalu hanya bagian yang diminta di sini dan dataset README.
Satu aset/tugas per chat boleh independen dari riset model.

## Export

Gunakan utils/dataset_store.py dan katalog existing. Identifikasi venue, product,
symbol, unit waktu, sumber CSV/Parquet dan bulan. Jangan menebak identitas pasar.
local-list menunjukkan cakupan aktif; local-import mengimpor bulan dengan writer
lock. README root memegang command. Untuk permintaan command, cukup berikan
command sesuai path nyata; jangan menjalankan import tanpa diminta.
Writer busy berarti tunggu writer lain, jangan hapus lock atau kill proses lain.

## Audit

Gunakan utils/audit_dataset.py dan validasi reader/importer existing. Periksa
urutan waktu/ID, duplicate persis/konflik, gap intra/bulanan, identitas sumber,
batas native repair dan provenance. Baca metadata dahulu, scan hanya cakupan
pertanyaan. Bedakan gap native/aggregate, reset terverifikasi dan periode kosong.
Laporkan aset/bulan/interval, temuan dan sumber yang dibutuhkan. Read-only sampai
repair diminta. Repair melalui preview dan evidence guards existing; publish
memerlukan preview valid dan parent yang cocok. Jaga pin run/partisi historis.

Catatan serah-terima hanya bila belum selesai dan perlu chat lain. Hasil audit
terperinci tetap pada bukti aset; jangan salin raw data ke log global.
