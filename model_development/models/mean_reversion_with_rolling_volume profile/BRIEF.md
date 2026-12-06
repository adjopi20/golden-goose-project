# BRIEF — Mean Reversion with Rolling Volume Profile

- **ITER-001** memakai 200 bar 1H selesai dan memperbarui profil tiap jam. Transisi dari dalam Value Area ke VAL membuka peluang long, ke VAH membuka peluang short. Target POC, stop 0,1% di luar low/high seluruh profil.
- **ITER-002** menambah profil pendek 24/48 jam, entry touch atau reentry dengan batas 1/2 jam, satu episode per horizon 24/48 jam dan diagnosis POC/stop/pemulihan pascastop. Tersedia melalui GUI Observe dan runner bersama; config lama memilih legacy.
- **ITER-003** menawarkan TP POC/1R, maksimum jarak POC 3%/5% atau Off, dan 1×/2×/4×/Unlimited per 24 jam dari setup valid pertama. Mode 4× berhenti membuka trade setelah dua rugi net berturut-turut. Horizon diagnosis terpisah.
- **ITER-004 aktif** mengoreksi TP selalu POC. Stop memilih ekstrem profil tanpa buffer/0,1% atau Reward:Risk 1:1/1.5:1/1:1.5. Lima varian stop dapat disweep bersamaan. GUI memakai enam tab standar.
- **Status** aturan di [RULES.md](RULES.md). Observe LTCUSDC dan BTCUSDC sebelumnya adalah bukti development. Konfigurasi baru belum dijalankan pada pasar. Checkpoint belum dipilih.
- **Berikutnya** bandingkan metode stop dengan TP POC, kuota dan periode yang sama; uji filter jarak dan kuota secara terpisah.
