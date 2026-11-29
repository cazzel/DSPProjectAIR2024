# Bagian Paper Final Kelompok B (Sesuai Struktur Google Docs Bersama)

**Anggota Kelompok B:** Jazzel Chandra (23402410006), Yohanes Erikson Meo (23402410002)
**Dokumen Bersama:** https://docs.google.com/document/d/1zkhO7qhQWqBteGwpicJTyv1mpYwpUp1-G8L76dAiOVE/edit?tab=t.0

---

## 1. Blok Penulis (Tambahan Kelompok B)
**Penulis:** [Nama 1], [Nama 2], [Nama 3], [Nama anggota kelompok A], Jazzel Chandra (23402410006), Yohanes Erikson Meo (23402410002)

---

## 2. Bagian II. Tinjauan Pustaka (Paragraf ANC Kelompok B)
**Adaptive Noise Cancellation (ANC) dua kanal.** Berbeda dari metode kanal tunggal yang mengestimasi statistik derau dari jeda ucapan, pendekatan ANC klasik yang diperkenalkan Widrow et al. [R16] dan dikembangkan lebih lanjut oleh Widrow & Stearns [R2] serta Haykin [R3] memanfaatkan kanal referensi kedua yang merekam sumber derau secara berkorelasi. Filter FIR adaptif mengidentifikasi jalur akustik dari sumber derau menuju mikrofon utama sehingga komponen derau dapat dikurangkan langsung di domain waktu tanpa menimbulkan *musical noise*. Karena algoritma Least Mean Squares (LMS) sensitif terhadap fluktuasi daya sinyal referensi pada derau tak stasioner, varian Normalized LMS (NLMS) [B2], [B1] menormalisasi ukuran langkah adaptasi terhadap energi sesaat jendela referensi. Pada prosesor DSP *fixed-point*, skema penyimpanan bobot presisi ganda (Q31 untuk akumulasi pembaruan dan Q15 untuk operasi penyaringan) diperlukan untuk mencegah fenomena *stalling* ketika pembaruan bobot jatuh di bawah 1 LSB [R2], [R3].

---

## 3. Bagian IV-B. Metode Kelompok B

### **B. Adaptive Noise Cancellation Dua Kanal Berbasis LMS/NLMS (Kelompok B)**

**1) Model sinyal dan solusi Wiener.** Berbeda secara mendasar dari Kelompok A dan C yang bekerja pada satu kanal di domain STFT, Kelompok B membangun *adaptive noise canceller* (ANC) dua kanal di domain waktu [R16]. Kanal *primary* (kiri) merekam ucapan bersih $s[n]$ yang tercemar derau sumber $v[n]$ melalui jalur akustik tak diketahui $h$, sedangkan kanal *reference* (kanan) merekam derau berkorelasi secara langsung:

$$d[n] = s[n] + (h * v)[n], \qquad x[n] = v[n] (+ u[n])$$

dengan $u[n]$ melambangkan derau sensor tak berkorelasi. Filter FIR adaptif $\mathbf{w}(n)$ sepanjang $L$ menghasilkan estimasi derau $\hat{y}[n] = \mathbf{w}^T(n)\mathbf{x}(n)$ dari vektor riwayat $\mathbf{x}(n) = [x[n], x[n-1], \dots, x[n-L+1]]^T$, sehingga sinyal galat $e[n] = d[n] - \hat{y}[n]$ menjadi keluaran ucapan yang telah dibersihkan. Karena $s[n]$ tidak berkorelasi dengan $\mathbf{x}(n)$, meminimalkan $\mathbb{E}[e^2[n]] = \mathbb{E}[s^2[n]] + \mathbb{E}[((h*v)[n] - \hat{y}[n])^2]$ setara dengan meminimalkan sisa derau menuju solusi Wiener $\mathbf{w}_o = \mathbf{R}^{-1}\mathbf{p} \approx h$ tanpa merusak ucapan secara ideal, selama $L$ mencakup panjang efektif $h$ [R3]. Pemrosesan I/O tetap menggunakan kerangka ping-pong bersama per blok $H = 128$ sampel ($16\text{ ms}$ pada $f_s = 8\text{ kHz}$, latensi *buffering* teoretis $H/f_s = 16\text{ ms}$), tetapi penyaringan dan pembaruan bobot dieksekusi sampel demi sampel di dalam blok.

**2) Algoritma LMS dan Normalized LMS (NLMS).** Pada LMS standar, $\mathbf{w}(n+1) = \mathbf{w}(n) + \mu\,e[n]\,\mathbf{x}(n)$, batas kestabilan bergantung pada daya masukan $P_x$ ($0 < \mu < 2/(L P_x)$), sehingga sulit dituning pada derau non-stasioner. Oleh karena itu digunakan NLMS dengan regularisasi $\delta > 0$ dan opsi *leakage* $\gamma = 2^{-\text{leak\_shift}}$ [B1], [B2]:

$$\mathbf{w}(n+1) = (1 - \gamma)\mathbf{w}(n) + \frac{\tilde{\mu}}{\delta + \|\mathbf{x}(n)\|_2^2}\,e[n]\,\mathbf{x}(n), \qquad 0 < \tilde{\mu} < 2$$

Energi referensi diperbarui secara rekursif dalam kompleksitas $O(1)$ per sampel melalui $\|\mathbf{x}(n)\|_2^2 = \|\mathbf{x}(n-1)\|_2^2 + x^2[n] - x^2[n-L]$. Selama ucapan keras hadir di kanal *primary*, $s[n]$ bertindak sebagai gangguan terhadap adaptasi sehingga nilai $\tilde{\mu}$ dipilih moderat ($\tilde{\mu} = 0{,}05$, $\delta = 4\tilde{\mu} = 0{,}20$) untuk menyeimbangkan laju konvergensi dan *misadjustment*.

**3) Desain *fixed-point* Q15/Q31 dan mitigasi *overflow/drift*.** Seluruh perhitungan di TMS320C6416 dirancang bebas *floating-point* hingga panjang filter maksimum $L_{\max} = 256$:
* **Presisi ganda bobot (`w32` Q31 + `w16` Q15):** Bobot disimpan dalam Q31 (`int w32[LMAX]`) agar pembaruan fraksional kecil tidak hilang akibat pembulatan (*stalling*), lalu dicerminkan ke Q15 (`short w16[LMAX]`) melalui pembulatan tersaturasi `(_sadd(w32[i], 0x8000) >> 16)` guna mencegah *sign-flip wrap-around* saat $w \to +1$.
* **Energi rekursif bebas *drift*:** Pembaruan energi ditulis secara simetris `P_q15 += (((int)xnew*xnew) >> 15) - (((int)xout*xout) >> 15)` (di-*clamp* $\ge 0$). Karena nilai integer yang ditambahkan saat sampel masuk identik persis dengan nilai yang dikurangkan $L$ sampel kemudian, *drift* akumulatif jangka panjang bernilai **tepat 0 LSB**.
* **Saturasi akumulator dan *gain*:** Akumulator Q30 memakai penjumlahan 32-bit tersaturasi (`_sadd`) agar terhindar dari letupan klik bila $\sum |w_i x_i| \ge 2$ pada $L=256$. Faktor langkah $g = (\mu_{q15}\cdot e[n])/(\delta_{q15} + P_{q15})$ dijamin $|g| < 1$ dengan memilih $\delta \ge \tilde{\mu}$, serta tetap di-`SAT16` sebelum masuk ke instruksi perkalian 16-bit.

**4) Optimasi intrinsik VLIW TMS320C64x dan *reciprocal* Newton–Raphson.** Riwayat referensi disusun kontigu dalam `hist[LMAX + HOP]` ($L-1$ sampel lama + 128 sampel baru) dan bobot disimpan terbalik ($w[L-1]$ = tap *lag*-0) agar *dot product* berjalan maju. Tiga optimasi diterapkan pada compiler TI C6000 v7.4.18 (`-mv6400 --abi=coffabi -O3`) [R9], [R10]:
1. **Penyaringan (`fir_dotp2`):** Memakai `_dotp2` (2 MAC/instruksi), `_amem4_const` pada `w16` ber-*align* 8 byte, dan `_mem4_const` (`LDNW`) pada jendela `xv` tak ter-*align*, menghasilkan jadwal *software pipeline* **`ii = 2` untuk 4 tap/iterasi ($0{,}5\text{ cycles/tap}$)**.
2. **Pembaruan bobot terkemas (`update_weights_intr`):** Memuat sepasang sampel via `_mem4_const`, memperbarui `w32` dengan `_smpy` + `_smpylh` + `_sadd`, lalu menyimpan sepasang `w16` via `_packh2` + `_amem4`, menghasilkan **`ii = 5` untuk 4 tap/iterasi ($1{,}25\text{ cycles/tap}$)**.
3. **Eliminasi pembagian (*Reciprocal* Newton–Raphson 32-bit):** Karena C6416 tidak memiliki *hardware divider*, pembagian skalar per sampel diganti normalisasi `_norm`, tabel awal 32 entri Q14, dan 2 iterasi Newton–Raphson *pure* 32-bit tanpa tipe 64-bit (`long long`), menghilangkan seluruh instruksi `CALL` (`__divi`/`__mpyll`) dengan galat maksimum $\le 1\text{ LSB}$.

```c
static inline int fir_dotp2(const short * restrict w, const short * restrict xv, int L)
{
    int i, acc0 = 0, acc1 = 0;
    _nassert(((unsigned int)w & 7U) == 0U);
    #pragma MUST_ITERATE(4, LMAX, 4)
    for (i = 0; i < L; i += 4) {
        acc0 = _sadd(acc0, _dotp2(_amem4_const(&w[i]),     _mem4_const(&xv[i])));
        acc1 = _sadd(acc1, _dotp2(_amem4_const(&w[i + 2]), _mem4_const(&xv[i + 2])));
    }
    return _sadd(acc0, acc1);
}
```

---

## 4. Bagian V-B. Hasil Kelompok B

### **B. Hasil Adaptive Noise Cancellation NLMS (Kelompok B)**

**1) Eksplorasi parameter, konvergensi, dan variasi algoritma.** *Grid search* 30 konfigurasi ($L \in \{16, 32, 64, 128, 256\} \times \tilde{\mu} \in \{0{,}005\dots0{,}3\}$) dilakukan pada data validasi (200 klip dari *split training* VoiceBank-DEMAND). Pada jalur pendek 5-tap (`H_short`), $L = 16, \tilde{\mu} = 0{,}05, \delta = 0{,}20$ memberi peningkatan terbaik ($\Delta\text{SNR} = +13{,}43\text{ dB}$, PESQ-NB $3{,}035$), karena tap berlebih di atas panjang jalur hanya menambah *misadjustment*. Namun, pada uji jalur lebih panjang (24-tap `H_med` dan 48-tap `H_long`), $L = 16$ mengalami penurunan drastis ($\Delta\text{SNR}$ turun ke $+3{,}57\text{ dB}$ pada 48-tap akibat pemotongan ekor impuls), sedangkan $L = 32\text{–}64$ menjaga kualitas ($\text{STOI} = 0{,}868$). Oleh sebab itu, kami melaporkan baik $L = 64$ (konfigurasi umum *default*) maupun $L = 16$ (optimal jalur pendek).

Pada perbandingan algoritma ($L = 64$, 30 klip validasi), NLMS ($\Delta\text{SNR} = +10{,}84 \pm 3{,}43\text{ dB}$, $\text{SegSNR} = 8{,}15\text{ dB}$) mengungguli LMS standar ($\mu = 0{,}05$: $+8{,}90\text{ dB}$; $\mu = 0{,}25$: $+9{,}82\text{ dB}$). *Leaky* NLMS dengan $\gamma = 2^{-16}$ hanya menimbulkan bias $-0{,}12\text{ dB}$ ($+10{,}72\text{ dB}$), sedangkan $\gamma = 2^{-12}$ menurunkan $\Delta\text{SNR}$ ke $+8{,}61\text{ dB}$. Regularisasi $\delta = 4\tilde{\mu}$ terbukti optimal dibanding $1\tilde{\mu}$ ($+9{,}56\text{ dB}$) dan $16\tilde{\mu}$ ($+9{,}24\text{ dB}$). Pada analisis konvergensi jalur 24-tap (Gambar B1), waktu konvergensi menuju $+3\text{ dB}$ dari *steady-state* memendek dari $1.333\text{ ms}$ ($\tilde{\mu}=0{,}01$) menjadi $656\text{ ms}$ ($\tilde{\mu}=0{,}05$, *weight misalignment* $-48{,}72\text{ dB}$) dan $217\text{ ms}$ ($\tilde{\mu}=0{,}30$), dengan konsekuensi kenaikan *misadjustment* pada $\tilde{\mu}$ besar. Uji stabilitas jangka panjang selama 5 menit ($2{,}4\times 10^6$ sampel @ 8 kHz) mengonfirmasi bobot tidak divergen dan *drift* energi rekursif bernilai tepat `P_drift = 0`.

**2) Kualitas *enhancement* dan analisis *gap* Float–Q15.** Tabel B1 menyajikan hasil evaluasi lengkap pada *test set* `stereoB/` ($n = 30$ klip representatif speaker `p232` dan `p257` yang diselaraskan 100% dengan daftar 30 klip uji Kelompok A, `clip_01 = p232_080.wav` hingga `clip_30 = p257_364.wav`, $\text{SNR}_{\text{in}} = 8{,}24 \pm 6{,}16\text{ dB}$) serta *validation set* ($n = 200$). Seluruh keluaran Q-DIG yang diproses fisik di board TMS320C6416 terbukti **100,00% identik *bit-exact* (selisih maksimum 0 LSB pada seluruh 18.240 sampel uji)** terhadap model Q15 di PC dan model *bit-exact* Python, dengan nol kejadian saturasi (`sat_e = sat_g = sat_acc = 0`).

**Tabel B1.** Kualitas *enhancement* Kelompok B (rata-rata ± simpangan baku) dan *gap* Float–Q15 pada 30 klip uji selaras Kelompok A.

| Skenario & Dataset | Konfigurasi | Kondisi | SNR_in (dB) | ΔSNR (dB) | SegSNR in → out (dB) | PESQ-NB in → out | STOI in → out | Gap_PESQ | SNR_q (dB) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B-PATH (Test, n=30) | L=16, μ̃=0,05 | F-PY | 8,24 | +14,11 ± 3,97 | 1,48 → 14,40 | 3,299 → 3,569 | 0,940 → 0,955 | — | — |
| B-PATH (Test, n=30) | L=16, μ̃=0,05 | Q-DIG | 8,24 | +14,11 ± 3,97* | 1,48 → 14,40 | 3,299 → 3,569* | 0,940 → 0,955 | +0,0004 | 68,68 |
| B-PATH (Test, n=30) | L=64, μ̃=0,05 | Q-DIG | 8,24 | +12,29 ± 3,03* | 1,48 → 11,76 | 3,299 → 3,518* | 0,940 → 0,951 | +0,0002 | 66,94 |
| B-ORACLE (Test, n=30) | L=64, μ̃=0,05 | Q-DIG | 8,24 | +11,34 ± 2,99* | 1,46 → 10,48 | 3,112 → 3,230* | 0,928 → 0,939 | +0,0001 | 67,24 |
| B-PATH+U (SNR_ref=10 dB) | L=64, μ̃=0,05 | Q-DIG | 8,24 | +11,56 ± 2,58* | 1,48 → 10,38 | 3,299 → 3,302 | 0,940 → 0,945 | +0,0002 | 67,18 |
| Validasi 5-tap (n=200) | L=16, μ̃=0,05 | Q-DIG | 3,72 | +13,43 ± 4,13 | −1,75 → 10,69 | 2,407 → 2,966 | 0,814 → 0,892 | +0,0006 | 66,99 |

*\*p = 1,86×10⁻⁹ pada uji Wilcoxon signed-rank berpasangan terhadap sinyal masukan berderau.*

Degradasi akibat konversi *floating-point* ke Q15/Q31 beserta aproksimasi *reciprocal* Newton–Raphson sangat kecil: $\text{Gap}_{\text{PESQ}} \le 0{,}0006$ poin MOS, $\text{Gap}_{\text{STOI}} \le 0{,}00002$, dan $\text{SNR}_q$ mencapai $66{,}94\text{–}68{,}68\text{ dB}$ (penggantian pembagian eksak dengan Newton–Raphson hanya menurunkan $\text{SNR}_q$ sebesar $0{,}01\text{ dB}$, dari $67{,}00$ ke $66{,}99\text{ dB}$). Spektrogram pada Gambar B4 (`clip_01` / `p232_080.wav`) memperlihatkan peredaman derau pita lebar yang bersih di seluruh rentang frekuensi tanpa artefak *musical noise*.

**3) Ablasi presisi bobot dan uji *robustness* kanal referensi.** Ablasi penyimpanan bobot Q31+Q15 terhadap Q15-saja pada kondisi *noise-only* ($L = 64$, Gambar B3) membuktikan bahwa tanpa akumulator Q31, pembaruan bobot berhenti belajar (*stalling*) ketika residu mengecil: pada $\tilde{\mu} = 0{,}05$, Q31+Q15 mencapai peredaman ERLE **$52{,}67\text{ dB}$** sedangkan Q15-saja tertahan di **$44{,}56\text{ dB}$** (rugi *stalling* $8{,}11\text{ dB}$). Pada uji ketahanan kanal referensi (`H_med`, $L=64$), penambahan derau sensor tak berkorelasi (`B-PATH+U`) bersifat *graceful* ($\Delta\text{SNR}$ turun moderat dari $+5{,}04\text{ dB}$ ke $+4{,}67\text{ dB}$ pada $\text{SNR}_{\text{ref}} = 10\text{ dB}$). Sebaliknya, kebocoran ucapan (*speech leakage*) ke kanal referensi sangat merusak: kebocoran $-20\text{ dB}$ membalik $\Delta\text{SNR}$ menjadi negatif ($-3{,}87\text{ dB}$, STOI turun ke $0{,}816$) dan pada $-6\text{ dB}$ anjlok ke $-9{,}20\text{ dB}$ (STOI $0{,}728$) karena filter adaptif ikut membatalkan sinyal ucapan.

**4) Biaya komputasi dan memori pada TMS320C6416.** Tabel B2 dan Gambar B2 merangkum hasil pengukuran *cycles per hop* langsung pada hardware TMS320C6416 menggunakan Timer0 on-chip (`CPU/8`) serta ukuran memori dari berkas `.map`.

**Tabel B2.** Pengukuran *cycles per hop* (`HOP = 128`), percepatan, RTF, dan memori pada TMS320C6416 terhadap panjang filter $L$.

| L | C Jelas Debug (-O0) | C Jelas Release (-O3) | Intrinsik (-O3) | Intr+Recip (-O3) | Speedup vs -O3 (vs -O0) | Cyc/tap/sampel | RTF | Memori .alg (KB) | PESQ Validasi (H_short / H_med) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 16 | 471.527 | 77.760 | 28.744 | 27.212 | 2,86× (17,33×) | 13,287 | 0,0017 | 15,11 | 3,035 / 3,004 |
| 32 | 889.708 | 139.607 | 32.480 | 29.404 | 4,75× (30,26×) | 7,179 | 0,0018 | 15,83 | 2,969 / 2,986 |
| 64 | 1.726.240 | 263.441 | 39.580 | 36.604 | 7,20× (47,16×) | 4,468 | 0,0023 | 16,27 | 2,898 / 2,928 |
| 128 | 3.399.400 | 511.280 | 53.944 | 51.004 | 10,02× (66,65×) | 3,113 | 0,0032 | 16,80 | 2,822 / 2,865 |
| 256 | 6.745.860 | 1.007.044 | 82.752 | 79.816 | 12,62× (84,52×) | 2,436 | 0,0050 | 18,23 | 2,761 / 2,815 |

Hubungan *cycles* terhadap $L$ sangat linear: kemiringan marginal turun dari $30{,}25\text{ cycles/tap/sampel}$ pada C jelas Release menjadi **$1{,}756\text{ cycles/tap/sampel}$** pada Intrinsik+Reciprocal, cocok hampir sempurna dengan jadwal VLIW teoretis ($0{,}5 + 1{,}25 = 1{,}75\text{ cycles/tap}$). Eliminasi pembagian dengan Newton–Raphson menghemat konstan $\sim 2.950\text{ cycles/hop}$ pada `-O3`, mencapai percepatan **12,62× terhadap C jelas Release** (**84,52× terhadap Debug**) dengan pemakaian CPU hanya **0,50% budget** ($\text{RTF} = 0{,}0050$) bahkan pada $L = 256$. Total memori algoritma (`.algtext` + `.algdata`) hanya $15{,}11\text{–}18{,}23\text{ KB}$ (total L2 SRAM terpakai $\le 34{,}95\text{ KB}$ atau $3{,}4\%$ dari 1 MB). Pada uji *real-time* Q-LIVE ($L=64$), versi Intrinsik+Reciprocal berjalan stabil dengan `overrunCount = 0` (`mean = 36.163 cycles`), sedangkan saat `DIP1` dialihkan ke C jelas (`263.648 cycles > 125.000 cycles` batas 1 sampel *polling*) langsung terjadi *overrun*, membuktikan krusialnya optimasi intrinsik C64x.

---

## 5. Baris Kelompok B pada Tabel 5 (Bagian V-D. Perbandingan Antarmetode)
| Metode | ΔSNR (dB) | PESQ-NB | STOI | Cycles/hop (mean) | % budget | Memori (KB) |
| --- | --- | --- | --- | --- | --- | --- |
| Kelompok B: NLMS 2-kanal Q15/Q31 (B-PATH, L=64 / L=16) | +12,29 (+14,11) | 3,518 (3,569) | 0,951 (0,955) | 36.604 (27.212) | 0,23% (0,17%) | 16,27 (15,11) |

---

## 6. Paragraf Diskusi Kelompok B (Bagian VI. Pembahasan)
**Konteks skenario dua kanal dan keterbatasan ANC klasik (Kelompok B).** Tingginya capaian $\Delta\text{SNR}$ ($+12{,}29\text{–}14{,}11\text{ dB}$), bebasnya keluaran dari *musical noise*, serta sangat rendahnya biaya komputasi ($0{,}17\text{–}0{,}23\%$ *budget* dengan latensi hanya $16\text{ ms}$) pada metode NLMS Kelompok B tidak dapat diartikan secara naif sebagai keunggulan mutlak atas Kelompok A maupun C, karena Kelompok B memanfaatkan informasi fisis tambahan berupa mikrofon referensi derau yang berkorelasi. Dalam praktik nyata, ANC dua kanal menghadapi dua batasan utama yang terbukti secara eksperimental pada penelitian ini: (1) panjang filter $L$ wajib melampaui panjang respons impuls akustik ruangan $h$, dan (2) kehadiran *speech leakage* sekecil $-20\text{ dB}$ pada kanal referensi menyebabkan pembatalan diri sinyal ucapan ($\Delta\text{SNR} = -3{,}87\text{ dB}$), sehingga implementasi lapangan memerlukan isolasi akustik mikrofon referensi atau mekanisme *double-talk detector* (DTD) untuk membekukan pembaruan bobot saat pembicara aktif.

---

## 7. Pernyataan Kontribusi Penulis (CRediT) — Kelompok B
* **Jazzel Chandra (23402410006):** Conceptualization, Methodology (desain skenario ANC & tuning NLMS), Software (referensi Python, model bit-exact, skrip evaluasi), Validation, Investigation (pengujian & profiling TMS320C6416 DSK), Formal analysis, Visualization, Writing – original draft & review (Bagian II, IV-B, V-B, VI).
* **Yohanes Erikson Meo (23402410002):** Conceptualization, Methodology (arsitektur fixed-point Q15/Q31, intrinsik C64x, reciprocal Newton–Raphson), Software (implementasi C modular & firmware CCS DSK6416), Validation, Investigation (setup dua kanal & eksperimen Q-DIG/Q-LIVE), Data curation, Writing – original draft & review (Bagian IV-B, V-B).

---

## 8. Tambahan Daftar Pustaka (Kelompok B)
* [R2] B. Widrow and S. D. Stearns, *Adaptive Signal Processing*. Englewood Cliffs, NJ: Prentice Hall, 1985.
* [R3] S. Haykin, *Adaptive Filter Theory*, 4th ed. Upper Saddle River, NJ: Prentice Hall, 2002.
* [R6] ITU-T Recommendation P.862, “Perceptual evaluation of speech quality (PESQ),” 2001.
* [R9] Texas Instruments, *TMS320C6000 Optimizing Compiler User’s Guide* (SPRU187).
* [R10] Texas Instruments, *TMS320C6000 Programmer’s Guide* (SPRU198) dan *CPU and Instruction Set Reference Guide* (SPRU189).
* [R16] B. Widrow et al., “Adaptive noise cancelling: Principles and applications,” *Proceedings of the IEEE*, vol. 63, no. 12, pp. 1692–1716, 1975.
* [B1] A. H. Sayed, *Fundamentals of Adaptive Filtering*. Hoboken, NJ: Wiley-IEEE Press, 2003.
* [B2] J. Nagumo and A. Noda, “A learning method for system identification,” *IEEE Trans. Automatic Control*, vol. 12, no. 3, pp. 282–287, 1967.
