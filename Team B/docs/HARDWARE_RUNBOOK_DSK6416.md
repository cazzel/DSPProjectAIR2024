# Panduan Praktis Menjalankan Firmware di DSK TMS320C6416 (CCS v6.2)

Semua firmware Kelompok B sudah dikompilasi dan di-link dengan TI C6000 Compiler v7.4.18 (`-mv6400 --abi=coffabi -o3`) tanpa error. File `.out` siap langsung di-load ke DSK6416 via CCS v6.2, atau Anda dapat meng-import project CCS-nya secara langsung.

---

## 1. Cara Import Project ke CCS v6.2
1. Buka **Code Composer Studio 6.2**.
2. Pilih `File -> Import -> Code Composer Studio -> CCS Projects`.
3. Arahkan *Select search-directory* ke:
   `C:\Users\USER\workspace_v6_2\DSP_Kelompok_B\ccs_project\DSP_Kelompok_B_DSK6416`
4. Centang **DSP_Kelompok_B_DSK6416** lalu klik **Finish**.
5. Pastikan konfigurasi aktif adalah **Release** (`-o3`) saat mengukur cycles/memory/Q-LIVE (`Right-click project -> Build Configurations -> Set Active -> Release`).

> **Catatan cepat:** Jika tidak ingin rebuild di CCS, 4 file `.out` Release (`-o3`) sudah tersedia di `ccs_project/build_release/`:
> - `mode1_talkthrough/mode1_talkthrough.out`
> - `mode2_qlive/mode2_qlive.out`
> - `mode3_benchmark/mode3_benchmark.out`
> - `mode4_qdig/mode4_qdig.out`
> Anda bisa langsung `Load Program` salah satu `.out` tersebut setelah `Launch Selected Configuration` & `Connect Target` ke DSK6416!

---

## 2. Langkah Eksperimen di Hardware (Urut Milestone C0 -> C3)

### Langkah A — C0: Verifikasi Kanal L/R & Talkthrough Stereo (`APP_MODE = 1`)
1. Di **Laptop A** (pemutar audio):
   - Matikan *Windows Mono Audio* (`Settings -> Accessibility -> Audio -> Mono audio = Off`).
   - Matikan semua *Audio Enhancements / Spatial Sound* dan pastikan balance L/R = 50/50.
   - Hubungkan kabel stereo 3.5 mm dari **Laptop A Headphone Out -> DSK6416 LINE IN**.
   - Hubungkan **DSK6416 LINE OUT -> Headphone / Audio Interface -> Laptop B (Audacity)**.
2. Load `mode1_talkthrough.out` dan klik **Resume (F8)**.
3. Putar file uji: `results/Hardware_Test_Signals/verify_LR_500Hz_L_1kHz_R_8kHz.wav`.
   - Detik 0–4: hanya 500 Hz di kanal **L**.
   - Detik 4–8: hanya 1000 Hz di kanal **R**.
   - Detik 8–12: keduanya bersamaan.
4. Pause sebentar di CCS -> buka `Tools -> Graph -> Single Time`:
   - Buffer 1: `inPP[0][0]`, Acquisition Buffer Size = `128`, DSP Data Type = `16-bit signed integer`, Sampling Rate = `8000`.
   - Buffer 2: `inPP[0][1]`, pengaturan sama.
   - Pastikan 500 Hz muncul di `inPP[0][0]` dan 1 kHz di `inPP[0][1]`. Jika tertukar, ubah `#define CH_LEFT` dan `#define CH_RIGHT` di `main_dsk6416.c` lalu rebuild.
5. Pastikan puncak tidak clipping (target ≤ −6 dBFS, ±16384 di Q15). Catat gain Laptop A & Audacity di logbook.

---

### Langkah B — C2: Benchmark Cycles vs Panjang Filter `L = 16..256` (`APP_MODE = 3`)
1. Load `mode3_benchmark.out` (build Release `-o3`) ke DSK6416.
2. Klik **Resume (F8)** dan tunggu ~1–2 detik.
3. Baca hasil CSV yang otomatis tercetak di **CCS Console**:
   ```
   L,plain_mean,plain_max,intr_mean,intr_max,recip_mean,recip_max,recip_cyc_per_tap,recip_RTF
   16,...
   32,...
   64,...
   128,...
   256,...
   ```
4. Copy output tersebut ke `results/Hardware_Measurements/dsk6416_cycles_vs_L.csv` untuk melengkapi **Tabel 7** dan plot **Cycles vs L** di paper!
5. *(Opsional pembanding Debug)*: Build konfigurasi **Debug** (`-o0`) untuk `APP_MODE = 3` dan catat cycles Debug sebagai baseline pembanding `-O3` (Panduan Sec 4.4 #1).

---

### Langkah C — C1/C2: Verifikasi Q-DIG Offline di Board (`APP_MODE = 4`)
1. Pastikan file `qdig_in_stereo.raw` ada di working directory target CCS (sudah disediakan di `ccs_project/DSP_Kelompok_B_DSK6416/qdig_in_stereo.raw`, atau copy file `.raw` dari klip test set).
2. Load `mode4_qdig.out` dan klik **Resume (F8)**.
3. Tunggu pesan `Q-DIG DONE: blocks=..., L=..., mean_cyc=..., max_cyc=..., RTF=...` di CCS Console.
4. Bandingkan `qdig_out_mono.raw` yang dihasilkan DSK6416 dengan output PC `c_src/nlms_cli.exe --mode intr_recip` — keduanya harus **100% identik bit-for-bit**!
   - Karena identik bit-for-bit, untuk evaluasi seluruh 824 klip `stereoB/` yang memakan waktu berjam-jam via JTAG CIO, Anda dapat memverifikasi 3–5 klip di board + menjalankan seluruh set via `scripts/eval_official_stereoB.py` (sesuai praktik standar Q-DIG).

---

### Langkah D — C2/C3: Real-Time Q-LIVE Stereo & Demo Final UAS (`APP_MODE = 2`)
1. Load `mode2_qlive.out` ke DSK6416 dan klik **Resume (F8)**.
2. Kontrol langsung di board menggunakan **DIP Switch**:
   - **DIP0 DOWN**: **Bypass** (LINE OUT mengeluarkan kanal primary `d[n]` asli — suara ber-noise).
   - **DIP0 UP**: **ANC Aktif** (LINE OUT mengeluarkan `e[n]` — suara bersih!).
   - **DIP1 DOWN**: Versi C jelas (`nlms_block`).
   - **DIP1 UP**: Versi C64x Intrinsics + Reciprocal (`nlms_block_intr_recip`).
   - **DIP2 DOWN**: Aktifkan DC blocker pada kedua kanal (bila ada DC offset ADC).
3. Indikator **LED**:
   - `LED0` berkedip: sistem berjalan (heartbeat).
   - `LED1` menyala: ANC aktif.
   - `LED2` menyala: mode Bypass aktif.
   - `LED3` menyala: **OVERRUN terdeteksi** (harus MATI / `g_overrun_count == 0`).
4. **Watch di CCS Expressions**:
   - `g_overrun_count` (wajib `0`)
   - `g_cycles_avg`, `g_cycles_max`
   - `g_nlms_params.L`, `g_nlms_params.mu_q15`
5. **Tampilkan Bobot Konvergen di CCS Graph (Syarat Demo C3)**:
   - Buka `Tools -> Graph -> Single Time` -> Start Address = `g_w_view`, Acquisition Buffer Size = `64` (atau sesuai `L`), Data Type = `16-bit signed integer`.
   - Aktifkan *Continuous Refresh* untuk menunjukkan secara live bobot filter `w[k]` konvergen ke respons jalur akustik `h[k]` saat audio diputar!
6. **Pengukuran Q-LIVE & Latency**:
   - Putar audio stereo dari Laptop A (`results/Hardware_Test_Signals/demo_qlive_stereo_8kHz_m6dBFS.wav` atau file test set resmi `stereoB/`).
   - Rekam LINE OUT DSK6416 di Laptop B (Audacity, 8 kHz mono/stereo 16-bit WAV) untuk evaluasi metrik Q-LIVE.
   - Untuk mengukur latency terukur: putar impuls/klik sinkron di Laptop A (splitter ke input channel 1 Laptop B & ke DSK LINE IN; DSK LINE OUT ke input channel 2 Laptop B), ukur selisih waktu puncak impuls di Audacity (teoretis: `HOP/fs = 128/8000 = 16 ms` buffering + ~1–2 ms delay CODEC AIC23).
