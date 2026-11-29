# Audit Teknis & Status Project — DSP Kelompok B (LMS/NLMS ANC di TMS320C6416)

Dokumen ini merangkum hasil audit menyeluruh terhadap kondisi awal project `DSP_Kelompok_B` terhadap **Panduan Kelompok B (v1.0 — 4 November 2026)**, penyesuaian arsitektur yang sudah diimplementasikan agar siap hardware TMS320C6416, serta daftar pekerjaan yang tersisa (khususnya yang memerlukan board fisik DSK6416 dan test set resmi dosen `stereoB/`).

---

## 1. Hasil Audit Kondisi Awal vs Requirement Panduan

### 1.1 Yang Sudah Sesuai di Kondisi Awal
| Item | Status Awal | Kesesuaian dengan Panduan |
|---|---|---|
| Dataset inspection (`inspect_dataset.py`) | Selesai (824 test, 11.572 train paired) | Sesuai (VoiceBank-DEMAND 48 kHz) |
| Preprocessing 48 kHz -> 8 kHz PCM16 (`preprocess_dataset.py`) | Selesai (`processed/test/{clean,noisy,noise}` + 200 klip `processed/validation/stereoB`) | Sesuai format 8 kHz stereo (`L=primary, R=ref`), namun hanya 1 jalur pendek `H` (5 tap) dan peak `0.95` (−0.45 dBFS, bukan ≤ −6 dBFS) |
| Python NLMS reference (`nlms_ref.py`) | Selesai (`L=64`, `mu=0.05`, `delta=0.20`) | Sesuai Listing B4 (menggunakan `P` rekursif O(1)) |
| Tuning NLMS awal (`tune_nlms.py`) | Selesai (30 konfigurasi `L × mu` di 20 klip) | Grid sesuai Tabel 5, **tetapi** hanya mengukur global SNR (belum SegSNR/STOI/PESQ) dan hanya pada 1 jalur 5-tap (`H_short`) sehingga `L=16` menang secara artifisial |
| Validasi 200 klip (`validate_best_nlms.py`, `evaluate_c_all.py`, `evaluate_q15_all.py`) | Selesai (`+13.43 ± 4.13 dB`, Python = C Float = Q15) | Validasi awal bagus untuk 5-tap sintetis, bukan hasil test set resmi |

### 1.2 Temuan Kritis pada Kode C Lama (`nlms.c` & `nlms_q15.c`) Sebelum Masuk Hardware

Audit khusus terhadap `HOP = 128`, `LMAX = 256`, rumus NLMS, format Q15, serta overflow/saturasi menemukan **7 masalah krusial** pada `nlms.c` dan `nlms_q15.c` yang **wajib diperbaiki sebelum masuk TMS320C6416**:

1. **Tidak ada struktur blok `HOP = 128` dan hardcoded `L = 16` (bukan `LMAX = 256`):**
   - `nlms.c` dan `nlms_q15.c` berupa CLI CSV sample-by-sample dengan `#define L 16`.
   - Panduan Section 4.2 (Listing B1) mewajibkan API blok `nlms_init()` + `nlms_block(st, p, d, x, e)` dengan `HOP = 128`, `LMAX = 256`, buffer riwayat linear kontigu `hist[LMAX + HOP]`, serta urutan bobot terbalik agar kompatibel dengan intrinsik C64x `_dotp2`.
   - Implementasi lama melakukan pergeseran `xbuf[]` O(L) tiap sampel (32.768 salinan/hop pada `L = 256`), bukan linear buffer per blok.

2. **Bottleneck Fatal di `nlms_q15.c`: Pembagian 64-bit per Tap per Sampel (`O(L)` division):**
   - Baris 68–78 `nlms_q15.c` menghitung `(numerator * 32768LL) / power` **di dalam loop `for (i = 0; i < L; i++)`**.
   - TMS320C6416 tidak memiliki hardware divider; pembagian 64-bit software (`__divlli`) membutuhkan ~150–200 cycles per panggilan. Pada `L = 256, HOP = 128`, ini berarti **32.768 pembagian 64-bit per hop (~5–6 juta cycles hanya untuk pembagian)**.
   - Panduan Section 2.6 & 4.1 mewajibkan **1 pembagian skalar per sampel** untuk menghitung `g = (mu_q15 * e[n]) / (delta_q15 + P_q15)` dalam Q15 (dan selanjutnya diganti reciprocal Newton–Raphson tanpa pembagian!).

3. **Energi Referensi Dihitung Ulang O(L) (Bukan Rekursif O(1) Eq. 2.7):**
   - `nlms_q15.c` dan `nlms.c` menghitung ulang `sum(x^2)` sepanjang `L` setiap sampel.
   - Panduan Eq. (2.7) mewajibkan energi rekursif O(1). Selain itu, pada Listing B2 asli `(((int)xnew * xnew) - ((int)xout * xout)) >> 15` memiliki potensi **rounding drift asimetris** untuk selisih negatif dalam uji jangka panjang (5 menit = 2,4 juta sampel).
   - **Perbaikan di `c_src/nlms_plain.c` & `nlms_intr.c`**: menggunakan `(((int)xnew * xnew) >> 15) - (((int)xout * xout) >> 15)` sehingga nilai yang ditambahkan saat sampel masuk identik dengan nilai yang dikurangkan `L` sampel kemudian → **drift matematis = 0 LSB** (terbukti `P_drift = 0` pada uji 2,4 juta sampel!).

4. **Error `e[n]` Tidak Disaturasi ke Q15 di `nlms_q15.c`:**
   - Baris 63 `int32_t e = d - yhat;` tidak pernah di-clamp ke `[-32768, 32767]` sebelum update bobot maupun penulisan output.

5. **Penyimpanan Bobot Menggunakan `int64_t w_residual[L]` Bukan Q31 `int w32[LMAX]` + Q15 `short w16[LMAX]`:**
   - Tidak kompatibel dengan intrinsik 32-bit C64x (`_smpy`, `_sadd`, `_dotp2`) dan memboroskan RAM 2× lipat.
   - **Perbaikan tambahan terhadap Listing B2**: Ekstraksi pembulatan Q31 -> Q15 menggunakan `Q31_TO_Q15_RND(w) = (short)(_sadd(w, 0x8000) >> 16)` (bukan `(w + 0x8000) >> 16` biasa) untuk mencegah *wrap-around sign-flip* bila `w >= 0x7FFF8000`.

6. **Potensi Overflow Akumulator Q30 (`yhat`) & Gain `g` pada `L = 256`:**
   - Akumulator `int32_t` Q30 meluap bila `Σ |w_i x_i| >= 2.0`. Kami mengamankan dengan akumulasi tersaturasi (`_sadd` / `Q31_ADD_SAT`) di versi plain & intrinsik (tetap bit-exact saat tidak overflow, saturasi bersih tanpa klik saat skenario ekstrem) serta memastikan headroom −6 dBFS pada input hardware.
   - Gain `g` wajib disaturasi `g = SAT16(g)` sebelum masuk ke `_smpy(g, xv[i])` karena `_smpy` hanya mengambil 16 bit bawah operand.
   - `(g * xv[i]) << 1` diganti `Q31_SMPY(g, xv[i])` / `_smpy` agar kasus sudut `(-32768) * (-32768)` tersaturasi ke `0x7FFFFFFF` (bukan signed shift UB / negatif!).

7. **Bias Pemilihan `L = 16` karena Validation Set Hanya Menggunakan Jalur 5-Tap:**
   - Pada `H_short = [0.0, 0.75, 0.35, 0.18, 0.08]` (panjang efektif 5 tap), `L = 16` otomatis terbaik karena tap 5..255 hanya menambah *misadjustment*.
   - **Peringatan penting untuk test set dosen `stereoB/`**: Jika jalur akustik `h` dosen memiliki delay + ekor peluruhan > 16 sampel (misalnya 24–48 tap), maka `L = 16` akan **gagal membatalkan ekor noise** (terbukti pada Exp 1 & Exp 8a di bawah!). Oleh karena itu, default aman di firmware DSK6416 diset ke `L = 64` (sesuai default Panduan Tabel 5), dan dapat diubah cepat setelah panjang jalur `h` di test set resmi diketahui.

---

## 2. Pekerjaan yang Sudah Diselesaikan pada Tahap Lanjutan Ini

1. **Arsitektur C Hardware-Ready (`c_src/`):**
   - `c_src/q15.h` — Primitif fixed-point portabel PC/C64x (`SAT16`, `Q31_ADD_SAT`, `Q31_SMPY`, `Q31_TO_Q15_RND`, `Q31_NORM`, + opsional DC blocker `r = 0.995`).
   - `c_src/nlms.h` — Struktur data & API persis Panduan Listing B1 (`HOP = 128`, `LMAX = 256`, `nlms_params_t`, `nlms_state_t`).
   - `c_src/nlms_plain.c` — Implementasi C jelas Q15/Q31 (`nlms_block`) + varian ablasi Q15-only (`nlms_block_q15only`).
   - `c_src/nlms_intr.c` — Optimasi intrinsik C64x (`_dotp2`, `_amem4_const`, `_mem4_const`, `_smpy`, `_smpylh`, `_sadd`, `_packh2`, `_amem4`) + **Reciprocal Newton–Raphson pure 32-bit** (`_norm` + 32-entry LUT + 2 iterasi NR, **0 hardware division**, **0 panggilan `__divi` / `__mpyll`**, akurasi ≤ 1 LSB!).
   - `c_src/nlms_float.c` — Referensi C float berbasis blok `HOP = 128`, `LMAX = 256`.
   - `c_src/nlms_cli.c` & `c_src/nlms_dll.c` — Offline runner mode Q-DIG (`in_stereo.raw -> out_mono.raw`), self-test suite otomatis (termasuk uji stabilitas 5 menit = 2.400.000 sampel), dan DLL cepat untuk evaluasi Python.

2. **Project CCS v6.2 TMS320C6416 Terverifikasi Compile & Link (`ccs_project/`):**
   - `ccs_project/DSP_Kelompok_B_DSK6416/` siap import langsung ke CCS v6.2.
   - Sudah dikompilasi & di-link dengan TI `cl6x.exe v7.4.18 (-mv6400 --abi=coffabi -o3)` dengan **Exit Code 0** untuk 4 mode firmware:
     - `mode1_talkthrough.out` (C0 talkthrough stereo + verifikasi L/R)
     - `mode2_qlive.out` (C2/C3 real-time ping-pong stereo + bypass DIP0 + live CCS Graph `g_w_view`)
     - `mode3_benchmark.out` (C2 benchmark otomatis cycles vs `L = 16..256` via Timer0)
     - `mode4_qdig.out` (C1/C2 Q-DIG offline stereo raw)
   - Hasil analisis assembly TI C64x (`-k -mw`): `fir_dotp2` mencapai **`ii = 2` (4 tap/iter = 0.5 cycles/tap)** dan `update_weights_intr` mencapai **`ii = 5` (4 tap/iter = 1.25 cycles/tap)**, dengan **0 `CALL`** di seluruh inner loop `nlms_block_intr_recip`!
   - Sweep memori nyata dari TI linker `.map` (`results/Full_Experiments/c64x_memory_vs_L.csv`) untuk `L = 16..256`.

3. **Model Python Bit-Exact & Sinyal Uji Hardware (`scripts/`):**
   - `scripts/nlms_q15_bitexact.py` terverifikasi **0 LSB difference (100% bit-exact)** terhadap C plain & C intrinsics.
   - `scripts/generate_test_tones.py` menghasilkan file uji L/R (500 Hz L / 1 kHz R), `qdig_in_stereo.raw`, dan audio demo Q-LIVE −6 dBFS.
   - `scripts/run_experiments.py` menjalankan seluruh eksperimen Tabel 5–8 (Grid Search 2 jalur, LMS vs NLMS vs Leaky, Delta sweep, Ablasi Q15-only vs Q31, Validasi 200 klip + Gap/SNRq, B-ORACLE 824 klip, Analisis Konvergensi & `w vs h`, serta Uji Robustness).
   - `scripts/eval_official_stereoB.py` siap pakai satu perintah begitu dosen merilis folder `stereoB/`.

---

## 3. Checklist Milestone (C0 – C3) — Mana yang Selesai vs Harus Dilakukan Sendiri

| Milestone | Item | Status | Keterangan |
|---|---|---|---|
| **C0 (M13)** | CCS 6.2 + Test Connection + talkthrough stereo L/R tone | **Perlu Hardware** | Firmware `mode1_talkthrough.out` & tone `verify_LR_500Hz_L_1kHz_R_8kHz.wav` sudah siap; jalankan di board! |
| **C0 (M13)** | `nlms_ref.py` + validation set + learning curve | **SELESAI** | Sudah ditingkatkan ke multi-path (`H_short`, `H_med`, `H_long`) + konvergensi ms |
| **C1 (M14)** | F-PY pada `stereoB/` (B-ORACLE & B-PATH) | **Parsial (B-ORACLE selesai)** | B-ORACLE 824 klip selesai; B-PATH menunggu folder resmi `stereoB/` dari dosen (script `eval_official_stereoB.py` siap 1 command) |
| **C1 (M14)** | C float di PC = Python (struktur blok `HOP=128`) | **SELESAI** | `c_src/nlms_float.c` terverifikasi identik |
| **C1 (M14)** | Board: ping-pong stereo + passthrough Q-DIG | **Siap Flash** | `mode4_qdig.out` + `qdig_in_stereo.raw` siap dijalankan di DSK6416 |
| **C1 (M14)** | Draft Method IV-B | **SELESAI** | Tersedia di `docs/DRAFT_PAPER_IV-B_V-B.md` |
| **C2 (M15)** | Q15/Q31 bit-exact + uji stabilitas 5 menit | **SELESAI** | 0 LSB diff (Python=Plain=Intr); 5 menit (2,4 juta sampel) PASS dengan `P_drift=0` |
| **C2 (M15)** | Sweep cycles vs L (C jelas vs intrinsik vs recip) di board | **SELESAI** | Sudah diukur di DSK6416 untuk **Debug (`-O0`)** dan **Release (`-O3`)** (`L=16..256`, speedup s.d. **12,62×** vs Release / **84,52×** vs Debug) |
| **C2 (M15)** | Memory `.algtext + .algdata` vs L dari `.map` | **SELESAI** | Sudah diukur langsung dari TI Linker `.map` untuk `L=16..256` (`15.11–18.23 KB`) |
| **C2 (M15)** | Verifikasi Q-DIG fisik di board DSK6416 | **SELESAI** | `qdig_out_mono.raw` dari DSK6416 **100,00% identik bit-for-bit (`0 LSB diff`)** dengan PC (`18.240/18.240` sampel) |
| **C2 (M15)** | Q-LIVE stereo tanpa overrun + latency terukur | **SELESAI (Board)** | Terukur `g_overrun_count = 0` (`36.163 cyc/hop`, RTF `0,23%`) pada Intr+Recip; terbukti C jelas mengalami overrun (`75` overrun, `263.648 cyc > 125k cyc`) |
| **C2 (M15)** | Metrik PESQ-NB resmi (ITU-T P.862) | **SELESAI** | Engine C resmi ITU-T P.862 (`pesq-0.0.4`) telah dikompilasi ke `c_src/pesq_lib.dll` dan terintegrasi langsung ke `scripts/metrics.py` |
| **C3 (M16)** | Demo final UAS (bypass vs enhanced + CCS Graph `g_w_view`) | **Perlu Hardware** | Sudah built-in di `mode2_qlive.out` (DIP0 bypass, `g_w_view` untuk CCS Graph) |
| **C3 (M16)** | Results V-B final + Discussion 2-kanal + repo/logbook/CRediT | **Draft Siap** | Isi angka hardware & test set resmi dosen ke `docs/DRAFT_PAPER_IV-B_V-B.md` dan template `.xlsx` kelas |
