# BRIEF — Mean Reversion with Rolling Volume Profile

- **Checkpoint aktif BTCUSDC: CHECKPOINT-002**, dipilih pengguna 2026-12-14. Lima varian beku dengan hasil historis 75, 206, 118, 53, dan 104 trade. [Kontrak dan pin bukti](RULES.md#checkpoint-002--2026-12-14--lima-kandidat-btcusdc-extreme--poc) · [Grid Observe](observe_btcusdc_checkpoint_002.json).
- **Basis beku** 24 × 1H, 50 bin, VA 70%, Extreme → POC, SL ekstrem percobaan, kuota 4×, holding 48 jam, EMA slope Off, minimum SL/TP 1,2×, maksimum fee/R 0,20R, maksimum fee/TP 20%. Lima varian berbeda pada filter TP/ATR, SL/ATR dan maksimum SL/TP.
- **Bukti development** BTCUSDC 1 Feb 2024–29 Nov 2026 UTC, risiko tetap 1 USDC, fee 4 bps per sisi. Kelima varian terpilih setelah inspeksi hasil. Status selection. FINAL OOS belum ditetapkan.
- **Implementasi terakhir ITER-017** mendukung EMA 200 slope Off/On di interval setup. Sweep EMA On memiliki 128 kombinasi dengan nol hasil positif di ketiga tahun. [Riwayat iterasi](RULES.md#riwayat-iterasi).
- **Berikutnya** riset aset lain pada keluarga yang sama. Pencarian konfigurasi BTCUSDC ditutup. [CHECKPOINT-001](RULES.md#checkpoint-001--2026-12-06--btcusdc-poc--rewardrisk-151) tersedia sebagai pembanding historis.
