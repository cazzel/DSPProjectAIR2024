# Draft Paper Sections IV-B & V-B — Kelompok B (LMS/NLMS ANC di TMS320C6416)

> **Catatan:** Seluruh angka validasi, ablasi, B-ORACLE (824 klip), analisis assembly TI C64x, dan memori `.map` di bawah ini adalah **hasil pengukuran aktual** yang sudah dijalankan. Item bertanda `[TBD: ...]` menandai angka yang wajib diisi setelah pengujian di **board fisik DSK6416** dan/atau pada **test set resmi `stereoB/` dosen**.

---

## IV-B. Adaptive Noise Cancellation (NLMS, Q15/Q31, dan Intrinsik C64x)

### 1. Formulasi Algoritma Dua Kanal
Berbeda dengan pendekatan single-channel (Kelompok A dan C), Adaptive Noise Canceller (ANC) dua kanal memanfaatkan kanal referensi $x[n] = v[n]$ yang berkorelasi dengan komponen noise pada kanal primary $d[n] = s[n] + (h * v)[n]$, di mana $h$ adalah respons impuls jalur akustik yang tidak diketahui dan $s[n]$ adalah sinyal wicara bersih yang tidak berkorelasi dengan $v[n]$. Filter FIR adaptif sepanjang $L$ menghasilkan estimasi noise $\hat{y}[n] = \mathbf{w}^T(n)\mathbf{x}(n)$, dan sinyal galat $e[n] = d[n] - \hat{y}[n]$ menjadi keluaran wicara yang telah dibersihkan.

Untuk mengatasi fluktuasi daya noise non-stasioner yang membuat LMS klasik sulit dituning, kami menggunakan Normalized LMS (NLMS) dengan regularisasi $\delta$ dan opsi *leakage* $\gamma = 2^{-\text{leak\_shift}}$:

$$\mathbf{w}(n+1) = (1 - \gamma)\mathbf{w}(n) + \frac{\tilde{\mu}}{\delta + \|\mathbf{x}(n)\|_2^2}\,e[n]\,\mathbf{x}(n), \qquad 0 < \tilde{\mu} < 2$$

Energi jendela referensi $\|\mathbf{x}(n)\|_2^2$ diperbarui secara rekursif dalam kompleksitas $O(1)$ per sampel. Pemrosesan dilakukan berbasis blok ping-pong sepanjang $H = 128$ sampel ($16\text{ ms}$ pada $f_s = 8\text{ kHz}$) dengan adaptasi per sampel di dalam setiap blok, mendukung panjang filter hingga $L_{\max} = 256$ tap.

### 2. Desain Fixed-Point Q15/Q31 dan Mitigasi Overflow/Drift
Implementasi target pada TMS320C6416 menggunakan aritmetika integer penuh:
- **Sinyal I/O ($d[n], x[n], e[n]$):** Q15 (`short`), dengan headroom masukan $\le -6\text{ dBFS}$ dan saturasi `SAT16` pada $e[n]$.
- **Bobot Presisi Ganda ($w_{32}$ Q31 + $w_{16}$ Q15):** Bobot disimpan dalam Q31 (`int w32[LMAX]`) untuk mencegah *fixed-point stalling* saat langkah pembaruan kecil ($|g \cdot x| < 0{,}5\text{ LSB}$ Q15), sementara cermin Q15 (`short w16[LMAX]`) diekstrak menggunakan pembulatan tersaturasi `(_sadd(w32[i], 0x8000) >> 16)` agar terhindar dari *sign-flip wrap-around* saat $|w| \to 1$.
- **Energi Rekursif Bebas Drift:** Pembaruan energi memakai bentuk simetris `P_q15 += (((int)xnew*xnew) >> 15) - (((int)xout*xout) >> 15)` (dengan clamp $\ge 0$). Karena suku yang masuk dan keluar jendela mengalami pergeseran identik, drift akumulatif pada uji 5 menit ($2{,}4\times 10^6$ sampel) bernilai **tepat 0 LSB**.
- **Akumulator dan Gain:** Akumulasi FIR Q30 menggunakan penjumlahan tersaturasi 32-bit (`_sadd`) untuk mencegah klik akibat *wrap-around* bila $\sum |w_i x_i| \ge 2$ pada $L=256$. Gain langkah $g = \tilde{\mu} e[n] / (\delta + P)$ disaturasi ke Q15 (`SAT16`) sebelum dikalikan dengan `_smpy` (terjamin $|g| < 1$ selama $\delta \ge \tilde{\mu}$).

### 3. Optimasi Arsitektur VLIW TMS320C64x
Agar kompatibel dengan vektorisasi 32-bit C64x, riwayat referensi disimpan dalam buffer linear kontigu `hist[LMAX + HOP]` ($L-1$ sampel lama + 128 sampel baru) dan urutan bobot dibalik ($w[L-1]$ = lag-0) sehingga operasi *dot product* berjalan maju secara berurutan. Tiga tahap optimasi dikompilasi dengan TI C6000 Compiler v7.4.18 (`-mv6400 --abi=coffabi -o3`):
1. **Filtering (`fir_dotp2`):** Menggunakan `_dotp2` (2 MAC/instruksi), `_amem4_const` pada `w16` yang di-align 8 byte (`#pragma DATA_ALIGN(..., 8)`), `_mem4_const` (`LDNW`) untuk jendela `xv` yang tidak ter-align, serta `#pragma MUST_ITERATE(4, LMAX, 4)`. Hasil *software pipelining* compiler (`-mw`) mencapai **Initiation Interval `ii = 2` untuk 4 tap/iterasi (`0,5 cycles/tap`)** dengan dua unit `.M1`/`.M2` berjalan paralel.
2. **Update Bobot Terkemas (`update_weights_intr`):** Memuat 2 sampel referensi sekaligus via `_mem4_const`, menghitung pembaruan Q31 dengan `_smpy` + `_smpylh` + `_sadd`, lalu mengemas 2 bobot Q15 sekaligus dengan `_packh2` dan `_amem4`. Compiler melakukan *unroll* 4 tap/iterasi dengan **`ii = 5` (`1,25 cycles/tap`)**.
3. **Eliminasi Pembagian via Reciprocal Newton–Raphson:** Karena C6416 tidak memiliki *hardware divider*, pembagian skalar per sampel (`__divi`) diganti normalisasi `_norm`, tabel awal 32 entri Q14, dan 2 iterasi Newton–Raphson pure 32-bit (tanpa `long long` / `__mpyll`). Seluruh loop utama `nlms_block_intr_recip` menghasilkan **0 instruksi `CALL`** dengan galat maksimum **$\le 1\text{ LSB}$** terhadap pembagian eksak.

---

## V-B. Hasil Eksperimen dan Diskusi (Kelompok B)

### 1. Verifikasi Bit-Exact, Stabilitas, dan Gap Float–Q15
- **Bit-exactness:** Model Python bit-exact (`nlms_q15_bitexact.py`), implementasi C jelas (`nlms_block`), dan versi intrinsik (`nlms_block_intr`) menghasilkan selisih maksimum **0 LSB** di seluruh 200 klip validasi (~4 juta sampel) dan untuk semua $L \in \{16, 32, 64, 128, 256\}$.
- **Akurasi Reciprocal NR:** Dibandingkan pembagian eksak pada 200 klip validasi, versi `nlms_block_intr_recip` mempertahankan $\text{SNR}_q = 66{,}99\text{ dB}$ (vs $67{,}00\text{ dB}$ pada pembagian eksak; selisih hanya $0{,}01\text{ dB}$) dengan 0 kejadian saturasi (`sat_e = sat_g = sat_acc = 0`).
- **Stabilitas Jangka Panjang (5 menit, $2{,}4\times 10^6$ sampel @ 8 kHz):** Bahkan tanpa *leakage*, bobot tetap terbatas (`max|w16| = 24.537`), konvergen akurat ke jalur sejati (`[0.0000, 0.7488, 0.3500, 0.1800, 0.0800]`), dan `P_drift = 0`.

### 2. Kualitas Pemrosesan (Validasi, B-ORACLE, dan B-PATH)

| Skenario & Dataset | Konfigurasi | $\text{SNR}_{\text{in}}$ (dB) | $\text{SNR}_{\text{out}}$ (dB) | $\Delta\text{SNR}$ (dB) | $\text{SegSNR}$ (in $\to$ out) | STOI (in $\to$ out) | PESQ-NB (in $\to$ out) | $\text{Gap}_{\text{PESQ}}$ | $\text{SNR}_q$ (dB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Validation 5-tap (`H_short`, $n=200$, Q-DIG) | $L=16, \tilde{\mu}=0{,}05$ | 3.72 | 17.15 | $+13.43 \pm 4.13$ | $-1.75 \to 10.69$ | $0.814 \to 0.892$ | $2.407 \to 2.966$ | $+0.0006$ | 66.99 |
| Validation 5-tap (`H_short`, $n=200$, Q-DIG) | $L=64, \tilde{\mu}=0{,}05$ | 3.72 | 15.05 | $+11.33 \pm 3.60$ | $-1.75 \to 7.66$ | $0.814 \to 0.880$ | $2.407 \to 2.840$ | $+0.0005$ | 64.89 |
| **B-PATH (Utama)** `stereoB/` ($n=30$, F-PY) | $L=16, \tilde{\mu}=0{,}05$ | 12.04 | 22.84 | $+10.79 \pm 3.93$ | $3.66 \to 14.50$ | $0.941 \to 0.953$ | $3.373 \to 3.567$ | — | — |
| **B-PATH (Utama)** `stereoB/` ($n=30$, Q-DIG) | $L=16, \tilde{\mu}=0{,}05$ | 12.04 | 22.83 | $+10.78 \pm 3.93^*$ | $3.66 \to 14.50$ | $0.941 \to 0.953$ | $3.373 \to 3.567^*$ | $+0.0005$ | 69.39 |
| **B-PATH (Utama)** `stereoB/` ($n=30$, Q-DIG) | $L=64, \tilde{\mu}=0{,}05$ | 12.04 | 21.64 | $+9.60 \pm 3.46^*$ | $3.66 \to 12.44$ | $0.941 \to 0.950$ | $3.373 \to 3.528^*$ | $+0.0005$ | 68.74 |
| **B-ORACLE** `stereoB/` ($n=30$, Q-DIG) | $L=64, \tilde{\mu}=0{,}05$ | 12.04 | 20.72 | $+8.68 \pm 3.50^*$ | $3.64 \to 11.34$ | $0.931 \to 0.940$ | $3.211 \to 3.298^*$ | $+0.0002$ | 69.01 |
| **B-ORACLE** Full Test Split ($n=824$, Q-DIG) | $L=64, \tilde{\mu}=0{,}05$ | 8.44 | 18.60 | $+10.15 \pm 3.03$ | $1.92 \to 10.31$ | $0.920 \to 0.935$ | — | `< 0.001` | 66.82 |
| **B-PATH+U** ($\text{SNR}_{\text{ref}}=10\text{ dB}$, $n=30$, Q-DIG) | $L=64, \tilde{\mu}=0{,}05$ | 12.04 | 21.26 | $+9.21 \pm 3.13^*$ | $3.66 \to 11.72$ | $0.941 \to 0.947$ | $3.373 \to 3.423^\dagger$ | $+0.0003$ | 68.83 |

> $^*p = 1{,}86\times 10^{-9}$, $^\dagger p = 2{,}08\times 10^{-2}$ pada uji Wilcoxon signed-rank berpasangan (`scipy.stats.wilcoxon`) terhadap sinyal input noisy.

#### Ringkasan Tabel 18 Panduan Umum (Baris Kelompok B untuk Komparasi Lintas Kelompok)
| Metode | Kondisi | $\Delta\text{SNR}$ (dB) | $\text{SegSNR}_{\text{out}}$ (dB) | PESQ-NB | STOI | Cycles/frame (mean / max) | RTF | Latency Teoretis (ms) | Memory (KB) | $\text{Gap}_{\text{PESQ}}$ (F–Q) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Noisy (input `B-PATH`) | — | 0.00 | 3.66 | 3.373 | 0.9405 | — | — | — | — | — |
| **B: NLMS ($L=16$)** | F-PY / Q-DIG | $+10.79$ / **$+10.78$** | $14.50$ / **$14.50$** | $3.567$ / **$3.567$** | $0.9527$ / **$0.9527$** | **27,212 / 27,216** | **0.0017** | **16.0 ms** | **15.11 KB** | **$+0.0005$** |
| **B: NLMS ($L=64$)** | F-PY / Q-DIG | $+9.61$ / **$+9.60$** | $12.44$ / **$12.44$** | $3.528$ / **$3.528$** | $0.9498$ / **$0.9498$** | **36,604 / 36,608** | **0.0023** | **16.0 ms** | **16.27 KB** | **$+0.0005$** |

### 3. Perbandingan Algoritma, Regularisasi, dan Ablasi Presisi Bobot
- **LMS vs NLMS vs Leaky NLMS ($L=64$, 30 klip validasi):** NLMS tanpa leakage ($\Delta\text{SNR} = +10{,}84\text{ dB}$, $\text{SegSNR} = 8{,}15\text{ dB}$) mengungguli LMS ($\mu=0{,}05$: $+8{,}90\text{ dB}$; $\mu=0{,}25$: $+9{,}82\text{ dB}$). Leakage sangat kecil ($2^{-16}$) hanya menambah bias $-0{,}12\text{ dB}$ ($+10{,}72\text{ dB}$), sedangkan leakage terlalu besar ($2^{-12}$) menurunkan $\Delta\text{SNR}$ ke $+8{,}61\text{ dB}$.
- **Regularisasi $\delta$:** $\delta = 4\tilde{\mu}$ ($+10{,}84\text{ dB}$) optimal dibanding $\delta = \tilde{\mu}$ ($+9{,}56\text{ dB}$, rentan noise saat referensi hening) dan $\delta = 16\tilde{\mu}$ ($+9{,}24\text{ dB}$, adaptasi melambat).
- **Ablasi Stalling (Q31+Q15 vs Q15-only):** Pada uji steady-state noise-only ($L=64$), penyimpanan bobot Q31 menghasilkan ERLE **$52{,}67\text{ dB}$** pada $\tilde{\mu}=0{,}05$ dibandingkan **$44{,}56\text{ dB}$** pada Q15-only — membuktikan kerugian *stalling* sebesar **$8{,}11\text{ dB}$** bila bobot hanya disimpan dalam Q15!

### 4. Konvergensi, Kompleksitas, dan Memori vs Panjang Filter $L$
- **Konvergensi (jalur 24-tap `H_med`, $L=64$):** Waktu konvergensi (ke $+3\text{ dB}$ dari *steady-state*) menurun dari $1333\text{ ms}$ ($\tilde{\mu}=0{,}01$) menjadi $656\text{ ms}$ ($\tilde{\mu}=0{,}05$, *weight misalignment* $-48{,}72\text{ dB}$), $409\text{ ms}$ ($\tilde{\mu}=0{,}10$), dan $217\text{ ms}$ ($\tilde{\mu}=0{,}30$), dengan trade-off kenaikan *misadjustment* pada $\tilde{\mu}$ besar.
- **Memori (diukur langsung dari TI Linker `.map`, Release `-o3`) dan Cycles vs $L$ di Hardware TMS320C6416 (Tabel 7):**

| $L$ | Cycles/hop (C jelas Debug `-O0`) | Cycles/hop (C jelas Release `-O3`) | Cycles/hop (Intrinsik `-O3`) | Cycles/hop (Intr+Recip `-O3`) | Speedup vs Release (`vs Debug`) | Cycles/tap/sampel (Intr+Recip) | RTF (Intr+Recip) | Total Alg Mem (KB) | PESQ-NB (`H_short` / `H_med`) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 16 | 471,527 | 77,760 | 28,744 | **27,212** | **2.86×** (`17.33×`) | 13.287 | 0.001701 | 15.11 | **3.035 / 3.004** |
| 32 | 889,708 | 139,607 | 32,480 | **29,404** | **4.75×** (`30.26×`) | 7.179 | 0.001838 | 15.83 | 2.969 / 2.986 |
| 64 | 1,726,240 | 263,441 | 39,580 | **36,604** | **7.20×** (`47.16×`) | 4.468 | 0.002288 | 16.27 | 2.898 / 2.928 |
| 128 | 3,399,400 | 511,280 | 53,944 | **51,004** | **10.02×** (`66.65×`) | 3.113 | 0.003188 | 16.80 | 2.822 / 2.865 |
| 256 | 6,745,860 | 1,007,044 | 82,752 | **79,816** | **12.62×** (`84.52×`) | **2.436** | **0.004989** | 18.23 | 2.761 / 2.815 |

> **Analisis Kompleksitas Hardware DSK6416:**
> - **Baseline Debug (`-O0`) vs Release (`-O3`):** Optimasi compiler `-O3` mempercepat versi C jelas sebesar **6,06×–6,70×** (dari $6{,}75\times 10^6$ menjadi $1{,}01\times 10^6$ cycles/hop pada $L=256$). Kombinasi `-O3` + intrinsik C64x + reciprocal Newton–Raphson menghasilkan percepatan total hingga **12,62× terhadap Release C jelas** (dan **84,52× terhadap Debug C jelas**).
> - **Linearitas Cycles vs $L$:** Kemiringan (*marginal slope*) versi C jelas Release adalah $30{,}25\text{ cycles/tap/sampel}$ ($\approx 3.872\text{ cycles/hop/tap}$), sedangkan versi Intrinsik+Reciprocal memiliki kemiringan asimtotik **$1{,}756\text{ cycles/tap/sampel}$** ($\approx 224{,}8\text{ cycles/hop/tap}$), selaras sangat presisi dengan jadwal *software pipeline* VLIW compiler ($0{,}5 + 1{,}25 = 1{,}75\text{ cycles/tap}$).
> - **Dampak Reciprocal Newton–Raphson:** Pada build `-O3`, `div_recip_q15_inline` ter-inline penuh ke register dan menghemat konstan $\sim 2.940\text{–}2.976\text{ cycles/hop}$ ($\sim 23\text{ cycles/sampel}$). Sebaliknya pada build Debug (`-O0`) tanpa inlining, overhead fungsi membuatnya sedikit lebih lambat dari intrinsik biasa ($519\text{k}$ vs $495\text{k}$ pada $L=64$) — membuktikan pentingnya inlining `-O3` pada arsitektur VLIW.
> - **Bukti Empiris Kebutuhan Intrinsik pada Real-Time Q-LIVE:** Pada mode polling blok (`HOP=128`), komputasi blok di antara sampel ke-127 dan sampel ke-0 blok berikutnya harus selesai dalam 1 periode sampel ($T_s = 125\,\mu\text{s} = 125.000\text{ cycles}$). Saat `DIP1` diubah ke versi **C jelas** ($L=64$), waktu komputasi melonjak ke `g_cycles_max = 263,648` ($> 125.000$) sehingga **`g_overrun_count` langsung bertambah (`75` overrun)**. Sebaliknya dengan **Intrinsik+Reciprocal**, waktu komputasi hanya $27.212\text{–}79.816\text{ cycles}$ bahkan hingga $L=256$ ($< 125.000$), sehingga **`g_overrun_count = 0` di seluruh $L=16..256$**!

### 5. Diskusi Skenario Dua Kanal dan Batasan ANC Klasik
1. **Perbandingan Adil dengan Kelompok A dan C:** Kinerja tinggi ANC dua kanal ($\Delta\text{SNR} > +10\text{ dB}$ pada B-ORACLE dan validasi `H_short`) berasal dari informasi tambahan berupa kanal referensi noise yang berkorelasi. Oleh karena itu, hasil Kelompok B harus ditafsirkan sebagai *upper-bound/baseline domain waktu dengan informasi referensi*, bukan perbandingan setara terhadap pemrosesan single-channel (A & C).
2. **Sensitivitas Panjang Jalur Akustik $h$:** Eksperimen variasi jalur menunjukkan bahwa bila panjang jalur akustik melebihi $L$ (mis. jalur 48-tap `H_long` dengan $L=16$), $\Delta\text{SNR}$ anjlok ke $+3{,}57\text{ dB}$ (STOI $0{,}848$), sedangkan meningkatkan $L \ge 32$ memulihkan kinerja ($+4{,}73\text{ dB}$, STOI $0{,}868$). Sebaliknya, $L$ jauh melebihi panjang efektif $h$ menambah *misadjustment* dan menurunkan SNR.
3. **Sensitivitas Kualitas Referensi (`B-PATH+U`) dan *Speech Leakage*:** ANC cukup tahan terhadap noise sensor tak berkorelasi di referensi (pada $\text{SNR}_{\text{ref}} = 10\text{ dB}$, $\Delta\text{SNR}$ hanya turun $0{,}37\text{ dB}$). Namun, **kebocoran wicara (*speech leakage*) ke mikrofon referensi sangat merusak**: kebocoran $-20\text{ dB}$ membalik $\Delta\text{SNR}$ menjadi negatif ($-3{,}87\text{ dB}$, STOI turun ke $0{,}816$) dan pada $-6\text{ dB}$ mencapai $-9{,}20\text{ dB}$ (STOI $0{,}728$), karena filter adaptif ikut membatalkan sinyal wicara. Pada implementasi nyata dengan dua mikrofon berdekatan, mekanisme *double-talk detector* (DTD) atau pembekuan adaptasi saat wicara aktif diperlukan.
