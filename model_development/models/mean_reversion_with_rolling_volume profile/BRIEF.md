# BRIEF — Mean Reversion with Rolling Volume Profile

- **ITER-001** memakai 200 bar 1H selesai dan memperbarui profil tiap jam. Transisi dari dalam Value Area ke VAL membuka peluang long, ke VAH membuka peluang short. Target POC, stop 0,1% di luar low/high seluruh profil.
- **ITER-002** menambah profil pendek 24/48 jam, entry touch atau reentry dengan batas 1/2 jam, satu episode per horizon 24/48 jam dan diagnosis POC/stop/pemulihan pascastop. Tersedia melalui GUI Observe dan runner bersama; config lama memilih legacy.
- **Status** aturan di [RULES.md](RULES.md). Run LTCUSDC `gui_20261205_053600_862625_84f9ae9f` adalah bukti development baseline yang sudah diperiksa. Konfigurasi dua profil belum memiliki bukti pasar. Checkpoint belum dipilih.
- **Berikutnya** bandingkan touch/reentry pada episode yang sama, hubungan fitur volume dengan outcome, dan data terpotong, melalui run yang dipilih pengguna.
