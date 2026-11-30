# Logbook & CRediT — Kelompok A (Spectral Subtraction Fixed-Point Q15)

**Anggota:**
- Aldy Alfaisal Pasaribu (`23402410004`, GitHub: `Aldy-create`)
- Vincent Junio Ibrahim (`23402410008`, GitHub: `VozzyJun`)

## Rekap Logbook (Minggu 13–16)
- **Tanggal, Jam, Lokasi:** Minggu 13–16 (Rekap Sesi M13–M16; commit kerja 19–20 Nov & finalisasi 28–29 Nov 2026) — Lab STEM Universitas Prasetiya Mulya / Daring.
- **Anggota Hadir & Peran:**
  - **Aldy Alfaisal Pasaribu (`23402410004`):** Firmware C/ASM Q15 TMS320C6416T, Fast SQRT LUT, build CCS 6.2 Release `-O3`, pengujian board `Q-DIG`, profiling Timer1 & `.map`, demo live `Q-LIVE`, arsip CCS (`ccs/archive.zip`), dan studi ablasi (`results/ablation_kelompok_a.csv`).
  - **Vincent Junio Ibrahim (`23402410008`):** Dataset VoiceBank-DEMAND 8 kHz, referensi Python `F-PY`, grid tuning 32 konfigurasi validasi, evaluasi metrik & uji Wilcoxon, spektrogram, Sheet/Excel, logbook, dan naskah paper.
- **Tujuan:** Membangun dan memvalidasi baseline klasik Spectral Subtraction Q15 real-time pada TMS320C6416T DSK di atas kerangka STFT bersama (`8 kHz`, `N=256`, `H=128`), bebas overflow/overrun, dengan kualitas setara referensi float Python.
- **Langkah & Parameter:**
  - Platform: TMS320C6416T DSK (1 GHz, 1 MB L2RAM, AIC23 8 kHz), CCS 6.2 (`-O3`, `.algtext`/`.algdata` di L2RAM).
  - STFT: `N = 256` (32 ms), `H = 128` (16 ms), jendela Hann periodik Q15.
  - Spectral Subtraction (Berouti): `alpha = 2,0`, `beta = 0,02`, `pow_shift = 8`, Fast SQRT LUT 257-entri (514 B).
  - Estimator Derau: VAD rekursif (`Q-DIG`) & Minimum Statistics (`Q-LIVE`).
  - Dataset: VoiceBank-DEMAND 8 kHz (10 klip validasi terpisah & 30 klip uji `p232`, `p257`).
- **Hasil Pengukuran:**
  - Identity Test (30 klip): SNR `59,25 ± 1,81 dB` (min `55,33 dB`).
  - Kualitas `Q-DIG` (30 klip): `ΔSNR +3,06 ± 1,63 dB`, `SegSNR 1,46 → 4,62 dB`, `PESQ 3,193`, `STOI 0,9209` (Wilcoxon `p < 0,05`).
  - Gap `F-PY` vs `Q-DIG`: `ΔSNR +0,014 dB`, `PESQ +0,041`, `SNR_q 42,57 dB`.
  - Kecepatan (`-O3`): `360.980` cycles mean (`2,26%` budget) / `414.424` max; FFT+IFFT `88,25%`, SS `8,86%`.
  - Memori & Live: `15,54 KB` algoritma (`82,62 KB` L2RAM); `Q-LIVE overrunCount = 0`.
  - Commit repo kerja (`Aldy-create/Spectral-Substraction`): `598fb90`, `112ccd1`, `f04496d`.
- **Kendala & Solusi:**
  1. Overflow 32-bit daya spektrum → `pow_shift = 8`.
  2. Musical noise saat `alpha` tinggi → jaga `beta = 0,02`.
  3. VAD terkunci hening awal di `Q-LIVE` → Minimum Statistics + reset `SW1`.
  4. Tidak ada interface USB stereo/Y-splitter → metrik utama dari `Q-DIG`, pembuktian real-time lewat demo live headphone.
- **Keputusan Desain:** Memilih `alpha = 2,0` & `beta = 0,02` dari grid search 32 kombinasi (10 klip validasi); memakai Fast SQRT LUT 257-entri (514 B); memisahkan VAD (`Q-DIG`) dan Minimum Statistics (`Q-LIVE`).
- **Penggunaan Alat AI:** Membantu penyusunan skrip utilitas Python (resampling, grid search, plotting, pengisi Excel) dan perapian tata bahasa laporan; seluruh implementasi board, pengujian, dan pengukuran dilakukan langsung oleh tim.

## Pernyataan Kontribusi Penulis (CRediT)
- **Aldy Alfaisal Pasaribu (`23402410004`):** Conceptualization, Methodology (formulasi fixed-point Q15, Fast SQRT LUT, Minimum Statistics Q-LIVE), Software (implementasi C/ASM TMS320C6416T & firmware CCS 6.2), Investigation (pengujian board Q-DIG, profiling cycles Release `-O3`, verifikasi demo Q-LIVE), Writing – review & editing.
- **Vincent Junio Ibrahim (`23402410008`):** Conceptualization, Methodology (grid tuning 32 konfigurasi validasi & protokol evaluasi), Software (referensi float Python F-PY, skrip metrik & visualisasi), Validation, Formal analysis (uji Wilcoxon, gap Float–Q15), Visualization, Writing – original draft & review (Bagian II klasik, IV-A, V-A, VI).
