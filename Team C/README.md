# Real-Time Speech Enhancement Berbasis Edge AI — MLP Mask Estimator
## Proyek Riset Mata Kuliah Digital Signal Processing (AIR24) — Kelompok C
**Program Studi S1 Rekayasa Sistem Komputer — Universitas Prasetiya Mulya**  
**Dosen Pengampu:** Syafrudi  
**Target Hardware:** Texas Instruments TMS320C6416 DSK Board (720 MHz, Fixed-Point)

---

## 📌 Ringkasan Proyek

Repositori ini berisi implementasi lengkap sistem **Real-Time Speech Enhancement berbasis Edge AI / TinyML** menggunakan **Multilayer Perceptron (MLP) Mask Estimator** pada prosesor DSP fixed-point **Texas Instruments TMS320C6416 DSK**.

Sistem memetakan spektrum logaritmis suara berderau (*Log-Power Spectrum*) menjadi gain mask spektral (*Ideal Amplitude Mask*) secara seketika (*real-time*). Proyek ini membuktikan bahwa model neural network kecil (≤ 20.000 parameter) yang dikuantisasi ke fixed-point Q15 mampu berjalan secara kontinu di DSP lawas tanpa akselerator AI dengan utilisasi CPU **kurang dari 0,6%** dan **overrunCount = 0**.

---

## 🏗️ Arsitektur Sistem

```
Audio Input (8 kHz, 16-bit)
       │
       ▼
[ STFT Analysis ]  ──> N = 256, Hop H = 128 (16 ms), Hann Window Periodik
       │
       ▼
[ Feature Frontend ] ─> Log-Power Spectrum (LPS) 129 Bins basis-2 (MSB + Mantissa LUT)
       │
       ▼
[ MLP Inference ]   ─> 129 (Input) ──> 48 (H1, ReLU) ──> 48 (H2, ReLU) ──> 129 (Output, Sigmoid LUT)
       │                 Total: 14.913 parameter (Bobot int16: ~29,1 KB)
       ▼
[ Spectral Masking ] ─> S_hat = M_hat * Y_noisy (Fase noisy dipertahankan)
       │
       ▼
[ STFT Synthesis ] ──> 256-point IFFT + Overlap-Add (OLA)
       │
       ▼
Audio Output (Stereo L&R 8 kHz)
```

---

## 📊 Hasil Kinerja & Metrik DSP

| Parameter / Metrik | Target Spesifikasi | Hasil Terukur di Board | Status |
| :--- | :--- | :--- | :---: |
| **Model Parameter** | ≤ 20.000 parameter | **14.913 parameter** | ✅ Memenuhi |
| **Bit-Exactness** | Identik vs Python | **0 bit mismatch (Max error = 0)** | ✅ 100% Bit-Exact |
| **Cycles per Hop** | < 11.520.000 cycles | **~60.000 cycles (~83,3 μs)** | ✅ 192x lebih cepat |
| **Real-Time Factor (RTF)** | < 1,00 | **0,0052 (0,52% kapasitas CPU)** | ✅ Sangat Efisien |
| **Overrun Count** | 0 (Zero frame drop) | **overrunCount = 0** | ✅ Q-LIVE Verified |
| **Total Memory Footprint** | Muat di RAM | **65,09 KB (100% on-chip L2 SRAM)** | ✅ 0 KB SDRAM |

### Rincian Penggunaan Memori (dari `MLP_C6416.map`):
- `.const` (Bobot W1-W3, Biases, Sigmoid & Log LUT): **40,64 KB**
- `.text` (Instruksi program executable): **15,69 KB**
- `.far` (State OLA, FFT Buffer, Audio I/O): **5,71 KB**
- `.stack` + `.cinit` + `.bss`: **3,05 KB**
- **Total L2 RAM Digunakan:** **65,09 KB** (hanya 6,36% dari 1.024 KB L2 RAM).

---

## 🎛️ Panduan Penggunaan Hardware Board DSK6416

### 1. Koneksi Fisik Jack Audio:
- **LINE OUT (Hijau):** Hubungkan ke Speaker / Headphone.
- **MIC IN (Pink):** Hubungkan ke Mikrofon (Clip-on / Headset).
- **LINE IN (Biru):** Hubungkan ke output audio Smartphone / Laptop jika memutar rekaman suara berisik.

### 2. Konfigurasi DIP Switch:
- **DIP Switch 0 (Input Gain):**
  - `DOWN` (ON): **MIC IN** dengan aktivasi booster analog hardware **+20 dB** via Codec AIC23.
  - `UP` (OFF): **LINE IN** (Level standar).
- **DIP Switch 1 (Mode Operasi):**
  - `UP` (OFF): **MLP ENHANCED MODE** (Neural Network aktif menjernihkan suara).
  - `DOWN` (ON): **BYPASS MODE** (Suara asli langsung diteruskan tanpa filter untuk perbandingan A/B).

### 3. Indikator LED:
- **LED 0:** Berkedip teratur (*blinking/heartbeat* setiap ~0,5 detik) menandakan streaming audio aktif berjalan.
- **LED 1:** Menyala saat mode **MLP Enhanced** aktif; Padam saat mode **Bypass**.
- **LED 2:** Menyala menandakan inisialisasi Codec AIC23 berhasil.
- **LED 3:** Padam normal (Hanya menyala jika terjadi komputasi overrun / `overrunCount > 0`).

---

## 📁 Struktur Repositori

```
├── colab/
│   └── DSP_Kelompok_C_Training_Export.ipynb  # Notebook training PyTorch, kuantisasi, & export weights.h
├── audio_codec.c                             # Konfigurasi AIC23 Audio Codec
├── audio_ola.c                               # Buffer Overlap-Add (OLA)
├── enhance_frame.c                           # Ekstraksi fitur STFT & rekonstruksi IFFT
├── feature_frontend.c                        # Log-power spectrum basis-2 (MSB + LUT)
├── fft256.c                                  # Radix-2 256-point FFT & bit-reversal table
├── mlp_inference.c                           # Inferensi 3-layer MLP murni integer Q15
├── main.c                                    # Loop streaming real-time & switch/LED handling
├── weights.h                                 # Bobot & bias terkuantisasi Q15 hasil export
├── mlp_config.h                              # Parameter dimensi jaringan saraf
├── sigmoid_lut.h                             # Tabel lookup aktivasi sigmoid Q15
├── dsp_tables.h                              # Tabel twiddle factor & window Hann Q15
├── C6416.cmd                                 # Memory linker command script TMS320C6416
├── Laporan_Lengkap_Kelompok_C_Edge_AI_MLP.docx # Dokumen laporan riset lengkap kelompok C
├── make_report.py                            # Script generator laporan otomatis
├── .project / .cproject / .ccsproject        # Project configuration files CCS v6
└── README.md                                 # Dokumentasi proyek ini
```

---

## 👥 Tim Peneliti (Kelompok C)
- Mata Kuliah: Digital Signal Processing (AIR24)
- Program Studi S1 Rekayasa Sistem Komputer, Universitas Prasetiya Mulya
- Semester Gasal 2026/2027
