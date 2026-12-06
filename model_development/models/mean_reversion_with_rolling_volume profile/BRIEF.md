# BRIEF — Mean Reversion with Rolling Volume Profile

- **Checkpoint aktif: CHECKPOINT-001**, dipilih pengguna 2026-12-06. Konfigurasi lengkap dan pin bukti ada di [RULES.md](RULES.md#checkpoint-yang-dipilih-pengguna).
- **Kandidat beku** BTCUSDC Binance USD-M Futures, profil 200h / 50 bin / VA 70%; entry langsung; TP POC; stop Reward:Risk 1.5:1; filter jarak Off; maksimal 1 fill per 24h dari setup valid pertama. Profil pendek 24h dan horizon 24h untuk diagnosis, tanpa time exit.
- **Implementasi terakhir ITER-005**, Extreme dua jalur, interval 1H/15m, TP POC/VA seberang dan stop ekstrem percobaan/Reward:Risk. Pilihan keluarga tetap mencakup stop ekstrem profil atau rasio; checkpoint hanya memilih satu konfigurasi. Riwayat ITER-001 s.d. ITER-004 dipertahankan di RULES.
- **Bukti development** run `gui_20261206_095559_876747_46c0fc89`, job `aa985131e56a36f084c89f7fdf20871c73d785ed227526b9b566c093b17521df`, periode 1–29 Nov 2026 UTC. 14 trade, 7 menang / 7 kalah, gross +3.5013R, net +2.7166R, risiko tetap 1 dan fee 4 bps per sisi. Nol posisi terbuka. Seleksi setelah inspeksi hasil; belum FINAL OOS.
- **Berikutnya** coba konfigurasi Extreme / 24 bar / 1H melalui Observe setelah memilih TP dan SL. Implementasi diuji sintetis; belum ada market replay varian baru. CHECKPOINT-001 tetap pembanding.
