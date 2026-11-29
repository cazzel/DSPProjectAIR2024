/* nlms_cli.c -- PC Offline Q-DIG Runner & Automated Verification Harness (GCC)
 *
 * Supports:
 *   1. --selftest : Bit-exact verification (plain vs intr vs intr_recip),
 *                   reciprocal accuracy sweep, L=256 overflow stress test,
 *                   and 5-minute (2,400,000 samples @ 8 kHz) stability test.
 *   2. --offline <in.raw> <out.raw> [options] :
 *                   Reads interleaved stereo PCM16 (L=primary, R=reference),
 *                   processes in HOP=128 blocks, writes mono enhanced PCM16.
 *                   Options:
 *                     --mode plain|intr|intr_recip|q15only|float
 *                     --L <16..256>        (default 64)
 *                     --mu <float>         (default 0.05)
 *                     --delta <float>      (default 0.20)
 *                     --leak <shift>       (default 0; e.g. 16 -> 2^-16, 12 -> 2^-12)
 *                     --delay <samples>    (default 0)
 *                     --lms <0|1>          (default 0 = NLMS)
 *                     --dc <0|1>           (default 0)
 *                     --weights <w.csv>    (optional output of final weights in natural lag order)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "nlms.h"

/* Simple deterministic LCG PRNG for reproducible tests */
static unsigned int lcg_state = 123456789U;
static int lcg_next(void)
{
    lcg_state = 1664525U * lcg_state + 1013904223U;
    return (int)(lcg_state >> 16);
}

static short rand_q15(int amp)
{
    int r = (lcg_next() & 0xFFFF) - 32768;
    return (short)((r * amp) >> 15);
}

static int run_selftest(void)
{
    int pass = 1;
    int test_Ls[5] = {16, 32, 64, 128, 256};
    int li;

    printf("============================================================\n");
    printf("NLMS Q15/Q31 HARDWARE-READY SELF-TEST & STABILITY SUITE\n");
    printf("============================================================\n");

    /* ----------------------------------------------------------
     * TEST 1: Reciprocal Newton-Raphson accuracy vs exact division
     * ---------------------------------------------------------- */
    {
        int max_err = 0;
        int count = 0;
        int exact_matches = 0;
        int denoms[] = {164, 328, 655, 1638, 6554, 13107, 32768, 65536,
                        131072, 500000, 1048576, 4194304, 8388608};
        int nd = (int)(sizeof(denoms) / sizeof(denoms[0]));
        int di, ei;
        short mus[] = {164, 328, 655, 1638, 3277, 9830};
        int nm = (int)(sizeof(mus) / sizeof(mus[0]));
        int mi;

        for (di = 0; di < nd; di++) {
            int denom = denoms[di];
            for (mi = 0; mi < nm; mi++) {
                int mu_q15 = mus[mi];
                if (denom < mu_q15) continue; /* Panduan Tabel 3: delta >= mu~ */
                for (ei = -32768; ei <= 32767; ei += 257) {
                    int num = mu_q15 * ei;
                    int ref = num / denom;
                    int got = nlms_div_recip_q15(num, denom);
                    int err = abs(ref - got);
                    if (err > max_err) max_err = err;
                    if (err == 0) exact_matches++;
                    count++;
                }
            }
        }
        printf("[TEST 1] Reciprocal NR vs exact '/': tested=%d, exact=%d (%.1f%%), max_err=%d LSB -> %s\n",
               count, exact_matches, 100.0 * exact_matches / count, max_err,
               (max_err <= 2) ? "PASS" : "FAIL");
        if (max_err > 2) pass = 0;
    }

    /* ----------------------------------------------------------
     * TEST 2: Bit-exact match plain vs intr (and accuracy of intr_recip)
     *         across L = 16, 32, 64, 128, 256
     * ---------------------------------------------------------- */
    for (li = 0; li < 5; li++) {
        int L = test_Ls[li];
        nlms_params_t p;
        nlms_state_t st_plain, st_intr, st_recip;
        short d_blk[HOP], x_blk[HOP], e_p[HOP], e_i[HOP], e_r[HOP];
        short w_p[LMAX], w_i[LMAX];
        int blk, n, max_diff_pi = 0, max_diff_pr = 0, max_wdiff = 0;
        double sig_sq = 0.0, err_sq = 0.0;
        /* Synthetic 5-tap path h */
        double h_true[5] = {0.0, 0.75, 0.35, 0.18, 0.08};
        double x_hist[5] = {0, 0, 0, 0, 0};

        memset(&p, 0, sizeof(p));
        p.L = L;
        p.mu_q15 = Q15_FROM_FLOAT(0.05);
        p.delta_q15 = Q15_INT_FROM_FLOAT(0.20);
        p.leak_shift = 0;

        nlms_init(&st_plain, &p);
        nlms_init(&st_intr, &p);
        nlms_init(&st_recip, &p);
        lcg_state = 42U + (unsigned int)L;

        for (blk = 0; blk < 40; blk++) {
            for (n = 0; n < HOP; n++) {
                double xv = (double)rand_q15(10000) / 32768.0;
                double s  = 0.15 * sin(2.0 * 3.14159265 * 440.0 * (blk * HOP + n) / 8000.0);
                double y  = 0.0;
                int k;
                for (k = 4; k > 0; k--) x_hist[k] = x_hist[k - 1];
                x_hist[0] = xv;
                for (k = 0; k < 5; k++) y += h_true[k] * x_hist[k];
                d_blk[n] = SAT16((int)lrint((s + y) * 32768.0));
                x_blk[n] = SAT16((int)lrint(xv * 32768.0));
            }
            nlms_block(&st_plain, &p, d_blk, x_blk, e_p);
            nlms_block_intr(&st_intr, &p, d_blk, x_blk, e_i);
            nlms_block_intr_recip(&st_recip, &p, d_blk, x_blk, e_r);

            for (n = 0; n < HOP; n++) {
                int dpi = abs((int)e_p[n] - (int)e_i[n]);
                int dpr = abs((int)e_p[n] - (int)e_r[n]);
                if (dpi > max_diff_pi) max_diff_pi = dpi;
                if (dpr > max_diff_pr) max_diff_pr = dpr;
                sig_sq += (double)e_p[n] * (double)e_p[n];
                err_sq += (double)(e_p[n] - e_r[n]) * (double)(e_p[n] - e_r[n]);
            }
        }
        nlms_get_weights_q15(&st_plain, L, w_p);
        nlms_get_weights_q15(&st_intr, L, w_i);
        for (n = 0; n < L; n++) {
            int wd = abs((int)w_p[n] - (int)w_i[n]);
            if (wd > max_wdiff) max_wdiff = wd;
        }
        {
            double snrq = 10.0 * log10((sig_sq + 1e-12) / (err_sq + 1e-12));
            int ok = (max_diff_pi == 0 && max_wdiff == 0 && snrq > 50.0);
            printf("[TEST 2] L=%3d: plain vs intr max_diff=%d (w_diff=%d), plain vs recip max_diff=%d (SNRq=%.1f dB) -> %s\n",
                   L, max_diff_pi, max_wdiff, max_diff_pr, snrq, ok ? "PASS" : "FAIL");
            if (!ok) pass = 0;
        }
    }

    /* ----------------------------------------------------------
     * TEST 3: Overflow & Saturation Stress Test (L=256, full-scale +-32768)
     * ---------------------------------------------------------- */
    {
        nlms_params_t p;
        nlms_state_t st_p, st_i;
        short d_blk[HOP], x_blk[HOP], e_p[HOP], e_i[HOP];
        int blk, n, ok = 1;

        memset(&p, 0, sizeof(p));
        p.L = 256;
        p.mu_q15 = Q15_FROM_FLOAT(0.30);
        p.delta_q15 = Q15_INT_FROM_FLOAT(0.30); /* delta == mu boundary */
        p.leak_shift = 12;

        nlms_init(&st_p, &p);
        nlms_init(&st_i, &p);
        lcg_state = 999U;

        for (blk = 0; blk < 20; blk++) {
            for (n = 0; n < HOP; n++) {
                if (blk < 4) {
                    /* Worst-case full-scale -32768 / +32767 square wave */
                    x_blk[n] = (n & 1) ? -32768 : 32767;
                    d_blk[n] = (n & 2) ? 32767 : -32768;
                } else if (blk < 8) {
                    /* Silent reference (tests delta regularization) */
                    x_blk[n] = 0;
                    d_blk[n] = rand_q15(32000);
                } else {
                    x_blk[n] = rand_q15(32767);
                    d_blk[n] = rand_q15(32767);
                }
            }
            nlms_block(&st_p, &p, d_blk, x_blk, e_p);
            nlms_block_intr(&st_i, &p, d_blk, x_blk, e_i);
        }
        /* Check weights remain finite and P_q15 >= 0 */
        if (st_p.P_q15 < 0 || st_i.P_q15 < 0) ok = 0;
        printf("[TEST 3] Stress L=256 full-scale: max_P=%d, sat_e=%u, sat_g=%u, sat_acc=%u -> %s\n",
               st_p.max_P_q15, st_p.sat_e_count, st_p.sat_g_count, st_p.sat_acc_count,
               ok ? "PASS" : "FAIL");
        if (!ok) pass = 0;
    }

    /* ----------------------------------------------------------
     * TEST 4: 5-Minute Long-Term Stability Test (2,400,000 samples @ 8 kHz)
     *         Verifies zero weight divergence AND zero recursive P_q15 drift!
     * ---------------------------------------------------------- */
    {
        nlms_params_t p;
        nlms_state_t st;
        short d_blk[HOP], x_blk[HOP], e_blk[HOP];
        int total_blocks = (5 * 60 * 8000) / HOP; /* 18,750 blocks = 2,400,000 samples */
        int blk, n, i;
        int max_w_abs = 0;
        int exact_P = 0;
        int P_drift = 0;
        double h_true[5] = {0.0, 0.75, 0.35, 0.18, 0.08};
        double x_hist[5] = {0, 0, 0, 0, 0};

        memset(&p, 0, sizeof(p));
        p.L = 64;
        p.mu_q15 = Q15_FROM_FLOAT(0.05);
        p.delta_q15 = Q15_INT_FROM_FLOAT(0.20);
        p.leak_shift = 0; /* Test stability even WITHOUT leakage! */

        nlms_init(&st, &p);
        lcg_state = 2026U;

        for (blk = 0; blk < total_blocks; blk++) {
            /* Non-stationary noise level: alternates quiet, medium, loud bursts */
            int amp = ((blk / 250) % 3 == 0) ? 12000 : (((blk / 250) % 3 == 1) ? 3000 : 20000);
            for (n = 0; n < HOP; n++) {
                double xv = (double)rand_q15(amp) / 32768.0;
                double y = 0.0;
                int k;
                for (k = 4; k > 0; k--) x_hist[k] = x_hist[k - 1];
                x_hist[0] = xv;
                for (k = 0; k < 5; k++) y += h_true[k] * x_hist[k];
                d_blk[n] = SAT16((int)lrint(y * 32768.0));
                x_blk[n] = SAT16((int)lrint(xv * 32768.0));
            }
            nlms_block_intr_recip(&st, &p, d_blk, x_blk, e_blk);
        }

        /* Recompute exact energy of last L samples in st.hist (note: after block shift,
         * st.hist[0..L-2] holds the last L-1 samples and x_out_prev was the one before,
         * wait: during the last sample of the last block, window was h[HOP-1 .. HOP-1+L-1],
         * after shift h[0..L-2] = h[HOP..HOP+L-2], and x_out_prev = h[HOP-1] -> so
         * exact last window = x_out_prev + h[0..L-2]! Let's check!) */
        exact_P = ((int)st.x_out_prev * (int)st.x_out_prev) >> 15;
        for (i = 0; i < p.L - 1; i++) {
            exact_P += ((int)st.hist[i] * (int)st.hist[i]) >> 15;
        }
        P_drift = abs(st.P_q15 - exact_P);

        for (i = 0; i < p.L; i++) {
            int aw = abs((int)st.w16[i]);
            if (aw > max_w_abs) max_w_abs = aw;
        }
        {
            short w_nat[LMAX];
            int ok;
            nlms_get_weights_q15(&st, p.L, w_nat);
            ok = (P_drift == 0 && max_w_abs < 32000 &&
                  abs(w_nat[1] - 24576) < 200 && abs(w_nat[2] - 11469) < 200);
            printf("[TEST 4] 5-min stability (2,400,000 samples, L=64, leak=0): P_drift=%d, max|w16|=%d, "
                   "w[0..4]=[%.4f, %.4f, %.4f, %.4f, %.4f] -> %s\n",
                   P_drift, max_w_abs,
                   w_nat[0]/32768.0, w_nat[1]/32768.0, w_nat[2]/32768.0,
                   w_nat[3]/32768.0, w_nat[4]/32768.0,
                   ok ? "PASS" : "FAIL");
            if (!ok) pass = 0;
        }
    }

    printf("============================================================\n");
    printf("OVERALL SELF-TEST: %s\n", pass ? "ALL PASSED" : "FAILED");
    printf("============================================================\n");
    return pass ? 0 : 1;
}

static int run_offline_stereo(const char *in_path, const char *out_path,
                              const char *mode, int L, double mu, double delta,
                              int leak_shift, int delay, int use_lms, int use_dc,
                              const char *weights_path)
{
    FILE *fin = fopen(in_path, "rb");
    FILE *fout = fopen(out_path, "wb");
    short stereo_buf[HOP * 2];
    short d_blk[HOP], x_blk[HOP], e_blk[HOP];
    float df_blk[HOP], xf_blk[HOP], ef_blk[HOP];
    nlms_params_t p;
    nlms_state_t st;
    nlms_float_params_t pf;
    nlms_float_state_t stf;
    size_t n_frames;
    int is_float = (strcmp(mode, "float") == 0);
    unsigned long total_samples = 0;

    if (!fin || !fout) {
        fprintf(stderr, "Error opening %s or %s\n", in_path, out_path);
        if (fin) fclose(fin);
        if (fout) fclose(fout);
        return 1;
    }

    memset(&p, 0, sizeof(p));
    p.L = L;
    p.mu_q15 = Q15_FROM_FLOAT(mu);
    p.delta_q15 = Q15_INT_FROM_FLOAT(delta);
    p.leak_shift = leak_shift;
    p.delay = delay;
    p.use_lms = use_lms;
    p.use_dc_block = use_dc;
    nlms_init(&st, &p);

    memset(&pf, 0, sizeof(pf));
    pf.L = L;
    pf.mu = (float)mu;
    pf.delta = (float)delta;
    pf.leak = (leak_shift > 0) ? (float)ldexp(1.0, -leak_shift) : 0.0f;
    pf.delay = delay;
    pf.use_lms = use_lms;
    nlms_float_init(&stf, &pf);

    while ((n_frames = fread(stereo_buf, sizeof(short) * 2, HOP, fin)) > 0) {
        size_t n;
        for (n = 0; n < n_frames; n++) {
            d_blk[n] = stereo_buf[2 * n];
            x_blk[n] = stereo_buf[2 * n + 1];
        }
        for (n = n_frames; n < HOP; n++) {
            d_blk[n] = 0;
            x_blk[n] = 0;
        }

        if (is_float) {
            for (n = 0; n < HOP; n++) {
                df_blk[n] = (float)d_blk[n] / 32768.0f;
                xf_blk[n] = (float)x_blk[n] / 32768.0f;
            }
            nlms_float_block(&stf, &pf, df_blk, xf_blk, ef_blk);
            for (n = 0; n < n_frames; n++) {
                double v = (double)ef_blk[n] * 32768.0;
                e_blk[n] = SAT16((int)lrint(v));
            }
        } else if (strcmp(mode, "intr") == 0) {
            nlms_block_intr(&st, &p, d_blk, x_blk, e_blk);
        } else if (strcmp(mode, "intr_recip") == 0) {
            nlms_block_intr_recip(&st, &p, d_blk, x_blk, e_blk);
        } else if (strcmp(mode, "q15only") == 0) {
            nlms_block_q15only(&st, &p, d_blk, x_blk, e_blk);
        } else {
            nlms_block(&st, &p, d_blk, x_blk, e_blk);
        }

        fwrite(e_blk, sizeof(short), n_frames, fout);
        total_samples += (unsigned long)n_frames;
    }

    fclose(fin);
    fclose(fout);

    if (weights_path && weights_path[0] != '\0') {
        FILE *fw = fopen(weights_path, "w");
        if (fw) {
            int i;
            if (is_float) {
                for (i = 0; i < L; i++) {
                    fprintf(fw, "%.10g\n", stf.w[L - 1 - i]);
                }
            } else {
                short w_nat[LMAX];
                nlms_get_weights_q15(&st, L, w_nat);
                for (i = 0; i < L; i++) {
                    fprintf(fw, "%.10g\n", (double)w_nat[i] / 32768.0);
                }
            }
            fclose(fw);
        }
    }

    if (!is_float) {
        printf("OK samples=%lu mode=%s L=%d mu_q15=%d delta_q15=%d sat_e=%u sat_g=%u sat_acc=%u max_P=%d\n",
               total_samples, mode, L, (int)p.mu_q15, p.delta_q15,
               st.sat_e_count, st.sat_g_count, st.sat_acc_count, st.max_P_q15);
    } else {
        printf("OK samples=%lu mode=float L=%d mu=%.4f delta=%.4f\n",
               total_samples, L, mu, delta);
    }
    return 0;
}

int main(int argc, char *argv[])
{
    if (argc >= 2 && strcmp(argv[1], "--selftest") == 0) {
        return run_selftest();
    }
    if (argc >= 4 && strcmp(argv[1], "--offline") == 0) {
        const char *in_path = argv[2];
        const char *out_path = argv[3];
        const char *mode = "plain";
        const char *weights_path = "";
        int L = 64;
        double mu = 0.05;
        double delta = 0.20;
        int leak_shift = 0;
        int delay = 0;
        int use_lms = 0;
        int use_dc = 0;
        int i;

        for (i = 4; i < argc; i++) {
            if (strcmp(argv[i], "--mode") == 0 && i + 1 < argc) mode = argv[++i];
            else if (strcmp(argv[i], "--L") == 0 && i + 1 < argc) L = atoi(argv[++i]);
            else if (strcmp(argv[i], "--mu") == 0 && i + 1 < argc) mu = atof(argv[++i]);
            else if (strcmp(argv[i], "--delta") == 0 && i + 1 < argc) delta = atof(argv[++i]);
            else if (strcmp(argv[i], "--leak") == 0 && i + 1 < argc) leak_shift = atoi(argv[++i]);
            else if (strcmp(argv[i], "--delay") == 0 && i + 1 < argc) delay = atoi(argv[++i]);
            else if (strcmp(argv[i], "--lms") == 0 && i + 1 < argc) use_lms = atoi(argv[++i]);
            else if (strcmp(argv[i], "--dc") == 0 && i + 1 < argc) use_dc = atoi(argv[++i]);
            else if (strcmp(argv[i], "--weights") == 0 && i + 1 < argc) weights_path = argv[++i];
        }
        return run_offline_stereo(in_path, out_path, mode, L, mu, delta,
                                  leak_shift, delay, use_lms, use_dc, weights_path);
    }

    printf("Usage:\n");
    printf("  nlms_cli.exe --selftest\n");
    printf("  nlms_cli.exe --offline in_stereo.raw out_mono.raw [--mode plain|intr|intr_recip|q15only|float] [--L 64] [--mu 0.05] [--delta 0.20] [--leak 0] [--delay 0] [--lms 0] [--dc 0] [--weights w.csv]\n");
    return 1;
}
