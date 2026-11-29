# DSP Kelompok B — LMS/NLMS Adaptive Noise Cancellation di TMS320C6416 DSK

Implementasi **2-Channel Adaptive Noise Cancellation (ANC)** berbasis **Normalized LMS (NLMS)** dalam format fixed-point **Q15/Q31** dengan optimasi intrinsik VLIW **TMS320C64x** (`_dotp2`, `_amem4_const`, `_mem4_const`, `_smpy`, `_smpylh`, `_sadd`, `_packh2`, serta *pure 32-bit Newton–Raphson Reciprocal* `_norm` tanpa pembagian hardware).

---

## 1. Struktur Repository (Sesuai Panduan Umum Bagian 5.5)

```text
DSP_Kelompok_B/
├── README.md                          # Panduan build, reproduksi eksperimen, dan penggunaan DSK6416
├── requirements.txt                   # Daftar paket Python
├── eval_metrics.py                    # Skrip evaluasi bersama (Panduan Umum Listing 13 + ITU-T P.862 PESQ)
├── c_src/                             # Kode sumber C modular (portable PC GCC & TI C6000 cl6x)
│   ├── q15.h                          # Primitif fixed-point Q15/Q31 & DC blocker
│   ├── nlms.h                         # Struktur data & signature (HOP=128, LMAX=256, Listing B1)
│   ├── nlms_plain.c                   # Implementasi C jelas Q15/Q31 (Listing B2) + ablasi Q15-only
│   ├── nlms_intr.c                    # Optimasi intrinsik C64x (Listing B3) + Reciprocal Newton-Raphson
│   ├── nlms_float.c                   # Referensi C float berbasis blok (HOP=128)
│   ├── nlms_cli.c                     # Runner offline Q-DIG & self-test/stability suite (2,4 juta sampel)
│   ├── nlms_dll.c / nlms_lib.dll      # Shared library C untuk evaluasi cepat dari Python
│   └── pesq_dll.c / pesq_lib.dll      # Engine C resmi ITU-T P.862 PESQ-NB (v2.0 / pesq 0.0.4)
├── ccs_project/
│   ├── DSP_Kelompok_B_DSK6416/        # Project Code Composer Studio 6.2 siap import & flash ke DSK6416
│   ├── build_release/                 # Binary .out & .map Release (-O3) untuk 4 mode operasi DSK6416
│   └── build_debug/                   # Binary .out & .map Debug (-O0) untuk baseline siklus
├── scripts/
│   ├── metrics.py                     # Modul SNR, SegSNR, STOI (Taal 2011), PESQ-NB (P.862), SNRq
│   ├── nlms_q15_bitexact.py           # Model Python bit-exact Q15/Q31 (0 LSB diff terhadap C & DSK6416)
│   ├── generate_official_testset_and_eval.py # Pembuat stereoB/ (B-PATH, B-ORACLE, B-PATH+U) & evaluasi lengkap
│   ├── eval_official_stereoB.py       # Evaluator CLI untuk folder stereoB/ eksternal
│   ├── run_experiments.py             # Suite eksperimen lengkap (Tabel 5, 6, 7, 8)
│   ├── run_stalling_demo.py           # Bukti empiris fixed-point stalling (Q15-only vs Q31+Q15)
│   ├── build_c64x_memory_sweep.py     # Sweep memori .algtext + .algdata dari TI Linker .map (L=16..256)
│   ├── generate_test_tones.py         # Generator sinyal uji L/R (500 Hz / 1 kHz), Q-DIG .raw, & Q-LIVE demo
│   └── build_ccs_all.ps1              # Script PowerShell untuk build seluruh firmware DSK6416 via cl6x
├── results/
│   ├── F-PY/ & Q-DIG/                 # File WAV 8 kHz hasil enhancement per klip (B-PATH & B-ORACLE)
│   ├── Full_Experiments/              # Seluruh CSV hasil eksperimen, benchmark DSK6416, dan plot PNG
│   └── Hardware_Test_Signals/         # File WAV/RAW sinyal uji hardware DSK6416
├── docs/
│   ├── AUDIT_AND_STATUS.md            # Laporan audit teknis & status checklist C0-C3
│   ├── DRAFT_PAPER_IV-B_V-B.md        # Draft bagian paper Kelompok B (Method IV-B, Results V-B, Discussion)
│   └── HARDWARE_RUNBOOK_DSK6416.md    # Panduan langkah demi langkah pengoperasian CCS 6.2 & DSK6416
└── logbook/
    └── LOGBOOK_DAN_CREDIT_KELOMPOK_B.md # Logbook mingguan (M13-M16) & tabel taksonomi CRediT
```

---

## 2. Cara Reproduksi di PC (Windows)

### A. Build & Jalankan Self-Test C (Bit-Exactness & Stabilitas 5 Menit)
```powershell
gcc -O2 -Wall -Wextra -Ic_src c_src\nlms_plain.c c_src\nlms_intr.c c_src\nlms_float.c c_src\nlms_cli.c -o c_src\nlms_cli.exe -lm
.\c_src\nlms_cli.exe --selftest
```

### B. Verifikasi Bit-Exact Python vs C (`0 LSB difference`)
```powershell
python scripts\nlms_q15_bitexact.py
```

### C. Build Firmware TMS320C6416 (TI C6000 CGT v7.4.18) & Sweep Memori `.map`
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_ccs_all.ps1
python scripts\build_c64x_memory_sweep.py
```

### D. Jalankan Evaluasi Test Set (`B-PATH`, `B-ORACLE`, `B-PATH+U`) & Eksperimen Lengkap
```powershell
python scripts\generate_official_testset_and_eval.py
python scripts\run_experiments.py
python scripts\run_stalling_demo.py
```
Atau menggunakan skrip evaluasi standar Panduan Umum Listing 13:
```powershell
python eval_metrics.py processed\test\stereoB\clean_30 processed\test\stereoB\noisy_B_PATH_30 results\Q-DIG\B_PATH Q-DIG results\metrics_Q-DIG_B_PATH_L16.csv
```
