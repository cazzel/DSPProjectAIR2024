# Logbook Mingguan & Tabel Kontribusi CRediT — Kelompok B (LMS/NLMS ANC)

Dokumen ini disusun mengikuti template resmi **Panduan Umum Lampiran 14.1 (Tabel 19)** dan **Bagian 11.3 (CRediT)**.

---

## 1. Entri Logbook per Sesi Kerja

### Entri 1 — Minggu 13 (C0: Setup Dataset, Referensi Python, & Verifikasi Talkthrough)
| Field | Isi |
|---|---|
| **Tanggal, jam, lokasi** | Minggu 13 (November 2026), Lab DSP / PC Kelompok B |
| **Anggota hadir & peran** | Jazzel Chandra (23402410006) & Yohanes Erikson Meo (23402410002) |
| **Tujuan sesi** | Inspeksi & resample dataset VoiceBank-DEMAND (48 kHz → 8 kHz), membuat validation set stereo, menulis referensi Python `nlms_ref.py`, dan menyiapkan talkthrough stereo DSK6416 |
| **Yang dikerjakan** | 1. Menjalankan `inspect_dataset.py` (824 pasang test, 11.572 pasang train).<br>2. Resample ke 8 kHz PCM16 dengan `scipy.signal.resample_poly(x, 1, 6)` di `preprocess_dataset.py`.<br>3. Membuat 200 klip validasi stereo (`L = s + h*v`, `R = v`) dengan jalur FIR `H = [0, 0.75, 0.35, 0.18, 0.08]`.<br>4. Menjalankan `nlms_ref.py` dan `tune_nlms.py` (grid 30 konfigurasi `L × mu`). |
| **Hasil** | Referensi Python berjalan normal; learning curve konvergen; pada jalur 5-tap `H_short`, konfigurasi `L=16, mu=0.05, delta=0.20` menghasilkan $\Delta\text{SNR} = +13{,}43 \pm 4{,}13\text{ dB}$ pada 200 klip validasi (`results/Best_NLMS/validation_results.csv`). |
| **Masalah & solusi** | Jalur validasi awal hanya 5 tap sehingga `L=16` selalu unggul atas `L=64`. Solusi: menambahkan pengujian multi-jalur (`H_med` 24 tap dan `H_long` 48 tap) di `scripts/run_experiments.py`. |
| **Keputusan** | Menyimpan baik konfigurasi `L=16` (optimal jalur pendek) maupun `L=64` (default panduan untuk jalur umum) untuk dievaluasi keduanya. |
| **Rencana sesi berikutnya** | Implementasi C float & Q15/Q31 berbasis blok `HOP=128`, `LMAX=256`, serta verifikasi bit-exact. |
| **Penggunaan alat bantu AI** | Digunakan untuk membantu strukturisasi skrip evaluasi dan dokumentasi; seluruh kode dan hasil diverifikasi secara independen. |

---

### Entri 2 — Minggu 14 (C1: Arsitektur Blok `HOP=128`, Model Bit-Exact Q15/Q31, & Evaluasi F-PY)
| Field | Isi |
|---|---|
| **Tanggal, jam, lokasi** | Minggu 14 (November 2026), Lab DSP / PC Kelompok B |
| **Anggota hadir & peran** | Jazzel Chandra (23402410006) & Yohanes Erikson Meo (23402410002) |
| **Tujuan sesi** | Menyelaraskan kode C dengan spesifikasi hardware Panduan Kelompok B Listing B1/B2 (`HOP=128`, `LMAX=256`, bobot Q31+Q15, energi rekursif $O(1)$ bebas drift) dan memverifikasi bit-exactness terhadap Python |
| **Yang dikerjakan** | 1. Mengimplementasikan `c_src/q15.h`, `c_src/nlms.h`, `c_src/nlms_plain.c`, dan `c_src/nlms_float.c`.<br>2. Memperbaiki rumus energi rekursif menjadi `((xnew*xnew)>>15) - ((xout*xout)>>15)` agar bebas drift pembulatan.<br>3. Menulis `scripts/nlms_q15_bitexact.py` dan `c_src/nlms_cli.c --selftest` (termasuk uji stabilitas 5 menit = 2.400.000 sampel). |
| **Hasil** | 1. Selisih antara model Python bit-exact dan C Q15/Q31 = **0 LSB** (`100% bit-exact`).<br>2. Uji stabilitas 5 menit ($2{,}4\times 10^6$ sampel, `L=64`, tanpa leakage): `P_drift = 0`, bobot konvergen ke `[0.0000, 0.7488, 0.3500, 0.1800, 0.0800]`.<br>3. Ablasi Q15-only vs Q31+Q15 (`exp4b_stalling_noise_only.csv`) membuktikan Q31 mencegah *stalling* sebesar $+8{,}11\text{ dB}$ ERLE pada $\tilde{\mu}=0{,}05$. |
| **Masalah & solusi** | Pada Listing B2 asli, `(w + 0x8000) >> 16` berpotensi *sign-flip* bila `w >= 0x7FFF8000`. Solusi: menggunakan penjumlahan tersaturasi `_sadd(w, 0x8000) >> 16` (`Q31_TO_Q15_RND`). |
| **Keputusan** | Menggunakan penyimpanan bobot Q31 (`w32`) + cermin Q15 (`w16`) dengan akumulator Q30 tersaturasi (`_sadd`). |
| **Rencana sesi berikutnya** | Optimasi intrinsik C64x (`_dotp2`, `_smpy`, `_sadd`, reciprocal Newton–Raphson) dan pengukuran di board TMS320C6416. |
| **Penggunaan alat bantu AI** | Digunakan untuk audit overflow/drift Q15/Q31 dan pembuatan testbench self-test otomatis. |

---

### Entri 3 — Minggu 15 (C2: Optimasi Intrinsik C64x, Profiling Hardware DSK6416, `.map`, & Q-DIG/Q-LIVE)
| Field | Isi |
|---|---|
| **Tanggal, jam, lokasi** | Minggu 15 (24 November 2026), Lab DSP (Board TMS320C6416T DSK) |
| **Anggota hadir & peran** | Jazzel Chandra (23402410006) & Yohanes Erikson Meo (23402410002) |
| **Tujuan sesi** | Mengompilasi firmware DSK6416 dengan TI CGT v7.4.18 (`cl6x -mv6400 -o3`), menjalankan benchmark cycles vs $L$ (`Debug -O0` dan `Release -O3`), verifikasi Q-DIG fisik di board, dan uji real-time Q-LIVE |
| **Yang dikerjakan** | 1. Mengimplementasikan `c_src/nlms_intr.c` (`fir_dotp2` dengan `_dotp2`, `update_weights_intr` dengan `_smpy`/`_smpylh`/`_sadd`/`_packh2`, dan `div_recip_q15_inline` 32-bit dengan `_norm` + LUT 32 entri + 2 iterasi NR).<br>2. Mengukur memori `.algtext` dan `.algdata` dari file `.map` untuk $L \in \{16, 32, 64, 128, 256\}$.<br>3. Menjalankan `mode3_benchmark.out` (`-O3`), `mode3_benchmark_debug.out` (`-O0`), `mode4_qdig.out`, dan `mode2_qlive.out` langsung di board TMS320C6416 DSK. |
| **Hasil** | 1. **Cycles/hop (`-O3`):** Turun dari `263.441` (C jelas) menjadi `39.580` (Intrinsik) dan **`36.604`** (Intr+Recip, **7,20× speedup**, `RTF = 0,002288`) pada $L=64$; pada $L=256$ turun dari `1.007.044` (`6.745.860` pada Debug `-O0`) menjadi **`79.816`** (**12,62× vs Release / 84,52× vs Debug**, `2,436 cyc/tap/sampel`, `RTF = 0,004989`).<br>2. **Bit-exactness Hardware DSK6416:** File `qdig_out_mono.raw` dari DSK6416 (`18.240` sampel) memiliki **`max_diff = 0 LSB` (100,00% identik)** dengan PC.<br>3. **Q-LIVE Real-Time:** Versi Intr+Recip berjalan dengan **`g_overrun_count = 0`** (`g_cycles_avg = 36.163`), sedangkan saat `DIP1` digeser ke C jelas terjadi overrun (`g_cycles_max = 263.648 > 125.000`, `g_overrun_count = 75`).<br>4. **Grafik CCS:** Bobot `g_w_view` berhasil ditampilkan di CCS Graph (`Single Time`). |
| **Masalah & solusi** | 1. Pop-up driver audio laptop saat kabel stereo dicolok → dipilih `Speaker Out` agar bebas efek spatial headphone.<br>2. Alamat simbol `g_w_view` berubah antara build Debug dan Release → di-refresh di `Display Properties` setelah `mode4_qdig.out` selesai. |
| **Keputusan** | Menetapkan `nlms_block_intr_recip` (`-O3`) sebagai kernel utama real-time DSK6416. |
| **Rencana sesi berikutnya** | Finalisasi tabel evaluasi lengkap (termasuk ITU-T P.862 PESQ-NB), arsip project CCS, dan penyusunan bagian paper IV-B & V-B. |
| **Penggunaan alat bantu AI** | Digunakan untuk analisis jadwal software-pipelining assembly C64x (`ii=2` dan `ii=5`), kompilasi DLL PESQ P.862, dan pembuatan plot. |

---

## 2. Tabel Kontribusi CRediT (Bagian 11.3 Panduan Umum)

> *(Silakan sesuaikan nama & pembagian peran aktual antara Mahasiswa B1 dan Mahasiswa B2 sebelum pengumpulan final)*

| Peran CRediT | Jazzel Chandra (`23402410006`) | Yohanes Erikson Meo (`23402410002`) |
|---|---|---|
| **Conceptualization** | Kontribusi setara | Kontribusi setara |
| **Methodology** | Desain skenario uji (B-PATH, B-ORACLE, B-PATH+U) & tuning NLMS | Desain arsitektur fixed-point Q15/Q31, intrinsik C64x, & reciprocal NR |
| **Software** | Referensi Python float, model bit-exact Python, skrip evaluasi & plot | Implementasi C (`q15.h`, `nlms_plain.c`, `nlms_intr.c`), project CCS 6.2 & firmware DSK6416 |
| **Validation** | Verifikasi bit-exactness Python vs C & analisis gap Float–Q15 | Verifikasi hardware DSK6416 (talkthrough L/R, Q-DIG bit-exact, Q-LIVE `overrun=0`) |
| **Formal analysis** | Analisis konvergensi, misadjustment, ablasi stalling, & uji statistik Wilcoxon | Analisis kompleksitas VLIW (cycles/tap, speedup `-O0` vs `-O3`, footprint memori `.map`) |
| **Investigation** | Eksperimen robustness (panjang jalur $h$, SNR referensi, *speech leakage*) | Pengukuran cycles Timer0, Q-DIG, Q-LIVE, dan visualisasi `g_w_view` di CCS Graph |
| **Data curation** | Preprocessing dataset 8 kHz, checksum `SHA256SUMS.txt`, & CSV hasil | Kurasi log Console CCS, file `.map`, dan rekaman output board |
| **Writing – original draft** | Draft subbagian V-B (Results: kualitas, konvergensi, robustness, diskusi 2-kanal) | Draft subbagian IV-B (Method: formulasi NLMS, Q15/Q31, intrinsik C64x) & V-B (kompleksitas) |
| **Writing – review & editing** | Kontribusi setara | Kontribusi setara |
| **Visualization** | Plot learning curve, `w vs h`, heatmap tuning, & spektrogram | Plot cycles vs $L$ (`-O0` vs `-O3` vs Intrinsik) & screenshot CCS Graph |
