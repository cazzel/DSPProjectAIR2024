/* main_dsk6416.c -- TMS320C6416 DSK Firmware for Kelompok B (NLMS ANC Q15/Q31)
 *
 * Select operating mode via APP_MODE:
 *   1 = MODE_TALKTHROUGH_VERIFY : C0 stereo 8 kHz talkthrough + L/R tone verification
 *   2 = MODE_Q_LIVE             : C2/C3 real-time stereo 8 kHz ping-pong ANC
 *                                 - DIP0 DOWN: bypass (output primary d[n])
 *                                 - DIP0 UP  : enhanced NLMS output e[n]
 *                                 - DIP1 DOWN: plain C (nlms_block)
 *                                 - DIP1 UP  : C64x intrinsics + reciprocal (nlms_block_intr_recip)
 *                                 - DIP2 DOWN: enable DC blocker on both channels
 *                                 - LED0: heartbeat, LED1: ANC active, LED2: bypass, LED3: overrun
 *   3 = MODE_BENCHMARK_SWEEP    : C2 automated cycles vs L (16..256) benchmark via Timer0
 *                                 Outputs CSV table to CCS Console for Tabel 7!
 *   4 = MODE_Q_DIG_OFFLINE      : C1/C2 offline stereo interleaved raw PCM16 processor
 *                                 (Panduan Section 3.1 #5 run_offline)
 *
 * Channel swap macro (Panduan Section 3.1 #1):
 *   If 500 Hz tone on L appears in inPP[..][1], swap CH_LEFT and CH_RIGHT.
 */
#ifndef CHIP_6416
#define CHIP_6416 1
#endif

#include <stdio.h>
#include <string.h>
#include <csl.h>
#include <csl_timer.h>
#include "dsk_audio.h"
#include "nlms.h"

/* =========================================================================
 * BUILD CONFIGURATION -- Change APP_MODE depending on milestone/test!
 * ========================================================================= */
#define MODE_TALKTHROUGH_VERIFY  1
#define MODE_Q_LIVE              2
#define MODE_BENCHMARK_SWEEP     3
#define MODE_Q_DIG_OFFLINE       4

#ifndef APP_MODE
#define APP_MODE MODE_Q_LIVE
#endif

/* Channel mapping (swap 0 and 1 if L/R are reversed on your cable/codec) */
#define CH_LEFT   0   /* Primary: speech + noise d[n] */
#define CH_RIGHT  1   /* Reference: noise x[n]        */

/* Default runtime NLMS parameters (adjustable in CCS Expressions window) */
#ifndef DEFAULT_L
#define DEFAULT_L        64       /* Use 64 for general B-PATH, or final tuned L */
#endif
#define DEFAULT_MU_Q15   1638     /* 0.05 in Q15 */
#define DEFAULT_DLT_Q15  6554     /* 0.20 in Q15 (4 * mu) */
#define DEFAULT_LEAK     0        /* 0 = off, 16 = 2^-16, 12 = 2^-12 */

/* Real-time budget for 1 GHz TMS320C6416 @ 8 kHz, HOP=128 (16 ms) */
#define CPU_HZ           1000000000UL
#define CYCLES_PER_HOP   16000000UL   /* 16e6 cycles per 128-sample hop */
#define CYCLES_PER_SAMP  125000UL     /* 125,000 cycles per sample */

/* =========================================================================
 * STATIC ALIGNED BUFFERS IN .algdata (visible in .map and CCS Graph!)
 * ========================================================================= */
#pragma DATA_ALIGN(g_nlms_state, 8)
#pragma DATA_SECTION(g_nlms_state, ".algdata")
nlms_state_t g_nlms_state;

#pragma DATA_SECTION(g_nlms_params, ".algdata")
nlms_params_t g_nlms_params;

/* Ping-pong I/O buffers: inPP[buf][ch][HOP], outPP[buf][HOP] */
#pragma DATA_ALIGN(inPP, 8)
#pragma DATA_SECTION(inPP, ".algdata")
short inPP[2][2][HOP];

#pragma DATA_ALIGN(outPP, 8)
#pragma DATA_SECTION(outPP, ".algdata")
short outPP[2][HOP];

/* Un-reversed weights mirror for CCS Graph live convergence demo (C3) */
#pragma DATA_SECTION(g_w_view, ".algdata")
short g_w_view[LMAX];

/* Real-time telemetry (watch in CCS Expressions window) */
volatile unsigned int g_overrun_count = 0;
volatile unsigned int g_block_count = 0;
volatile unsigned int g_cycles_last = 0;
volatile unsigned int g_cycles_max = 0;
volatile unsigned int g_cycles_avg = 0;
volatile int g_peak_left = 0;
volatile int g_peak_right = 0;
volatile int g_peak_out = 0;
static unsigned long long g_cycles_sum = 0;

/* Hardware Timer0 helper (C6416 Timer0 ticks at CPUCLK / 8) */
static TIMER_Handle g_hTimer = INV;

static void timer_init_cpu8(void)
{
    CSL_init();
    g_hTimer = TIMER_open(TIMER_DEV0, TIMER_OPEN_RESET);
    if (g_hTimer != INV) {
        TIMER_setPeriod(g_hTimer, 0xFFFFFFFFu);
        TIMER_setCount(g_hTimer, 0u);
        TIMER_FSETH(g_hTimer, CTL, CLKSRC, TIMER_CTL_CLKSRC_CPUOVR8);
        TIMER_start(g_hTimer);
    }
}

static unsigned int timer_cycles_now(void)
{
    if (g_hTimer == INV) return 0u;
    return TIMER_getCount(g_hTimer) * 8u;
}

static void init_default_params(void)
{
    memset(&g_nlms_params, 0, sizeof(g_nlms_params));
    g_nlms_params.L = DEFAULT_L;
    g_nlms_params.mu_q15 = DEFAULT_MU_Q15;
    g_nlms_params.delta_q15 = DEFAULT_DLT_Q15;
    g_nlms_params.leak_shift = DEFAULT_LEAK;
    g_nlms_params.delay = 0;
    g_nlms_params.use_lms = 0;
    g_nlms_params.use_dc_block = 0;
    nlms_init(&g_nlms_state, &g_nlms_params);
}

/* =========================================================================
 * MODE 1: Stereo Talkthrough & L/R Channel Verification (Milestone C0)
 * ========================================================================= */
#if (APP_MODE == MODE_TALKTHROUGH_VERIFY)
static void run_talkthrough_verify(void)
{
    int b = 0, n;
    audio_init(8000);
    for (;;) {
        for (n = 0; n < HOP; n++) {
            short s0, s1;
            audio_read_stereo(&s0, &s1);
            inPP[b][CH_LEFT][n]  = s0;
            inPP[b][CH_RIGHT][n] = s1;
            /* Echo stereo directly to verify L/R levels and balance */
            audio_write_stereo(s0, s1);
        }
        g_block_count++;
        led_show((g_block_count >> 4) & 0x0F);
        b ^= 1;
    }
}
#endif

/* =========================================================================
 * MODE 2: Real-Time Q-LIVE Stereo Ping-Pong NLMS ANC (Milestones C2 & C3)
 * ========================================================================= */
#if (APP_MODE == MODE_Q_LIVE)
static void run_q_live(void)
{
    int cur = 0, prev = 1;
    int n;

    timer_init_cpu8();
    init_default_params();
    memset(inPP, 0, sizeof(inPP));
    memset(outPP, 0, sizeof(outPP));

    audio_init(8000);

    for (;;) {
        unsigned int t0, cyc;
        int pkL = 0, pkR = 0, pkO = 0;
        int bypass = dip_down(0);
        int use_plain = dip_down(1);
        int swap_lr = dip_down(3);
        g_nlms_params.use_dc_block = dip_down(2);

        /* Collect 1 block (HOP=128) atomically (32-bit L+R) while playing previous block */
        for (n = 0; n < HOP; n++) {
            short sL, sR;
            short y = outPP[prev][n];
            int aL, aR, aO;
            audio_read_stereo(&sL, &sR);
            if (swap_lr) {
                short tmp = sL; sL = sR; sR = tmp;
            }
            inPP[cur][CH_LEFT][n]  = sL;
            inPP[cur][CH_RIGHT][n] = sR;
            audio_write_stereo(y, y);

            aL = (sL < 0) ? -(int)sL : (int)sL;
            aR = (sR < 0) ? -(int)sR : (int)sR;
            aO = (y  < 0) ? -(int)y  : (int)y;
            if (aL > pkL) pkL = aL;
            if (aR > pkR) pkR = aR;
            if (aO > pkO) pkO = aO;
        }
        g_peak_left  = pkL;
        g_peak_right = pkR;
        g_peak_out   = pkO;

        /* Process block cur -> outPP[cur] and time with Timer0 */
        t0 = timer_cycles_now();
        if (bypass) {
            for (n = 0; n < HOP; n++) {
                outPP[cur][n] = inPP[cur][CH_LEFT][n];
            }
        } else if (use_plain) {
            nlms_block(&g_nlms_state, &g_nlms_params,
                       inPP[cur][CH_LEFT], inPP[cur][CH_RIGHT], outPP[cur]);
        } else {
            nlms_block_intr_recip(&g_nlms_state, &g_nlms_params,
                                  inPP[cur][CH_LEFT], inPP[cur][CH_RIGHT], outPP[cur]);
        }
        cyc = timer_cycles_now() - t0;

        /* Update telemetry & check real-time deadline */
        g_cycles_last = cyc;
        if (cyc > g_cycles_max) g_cycles_max = cyc;
        g_cycles_sum += cyc;
        g_block_count++;
        g_cycles_avg = (unsigned int)(g_cycles_sum / g_block_count);

        /* Note: in polling mode, block compute must finish within 1 sample (125k cyc)
         * to avoid missing the next codec sample; full hop budget is 16M cyc. */
        if (cyc > CYCLES_PER_SAMP) {
            g_overrun_count++;
        }

        /* Periodically mirror un-reversed weights for CCS Graph live display */
        if ((g_block_count & 0x07u) == 0u) {
            nlms_get_weights_q15(&g_nlms_state, g_nlms_params.L, g_w_view);
        }

        /* LED status: LED0 heartbeat, LED1 ANC active, LED2 bypass, LED3 overrun */
        {
            int mask = ((g_block_count >> 4) & 1);
            if (!bypass) mask |= 2;
            if (bypass)  mask |= 4;
            if (g_overrun_count > 0) mask |= 8;
            led_show(mask);
        }

        prev = cur;
        cur ^= 1;
    }
}
#endif

/* =========================================================================
 * MODE 3: Automated Cycles vs L Benchmark Sweep (Milestone C2, Tabel 7)
 * ========================================================================= */
#if (APP_MODE == MODE_BENCHMARK_SWEEP)
static void run_benchmark_sweep(void)
{
    static const int Ls[5] = {16, 32, 64, 128, 256};
    const int N_WARMUP = 4;
    const int N_RUNS   = 64;
    int li, r, n;
    unsigned int lcg = 123456789u;

    timer_init_cpu8();

    /* Fill synthetic test block in inPP[0] */
    for (n = 0; n < HOP; n++) {
        lcg = 1664525u * lcg + 1013904223u;
        inPP[0][CH_RIGHT][n] = (short)((int)(lcg >> 17) - 16384);
        lcg = 1664525u * lcg + 1013904223u;
        inPP[0][CH_LEFT][n]  = (short)((int)(lcg >> 17) - 16384);
    }

    printf("\n=== TMS320C6416 NLMS BENCHMARK SWEEP (HOP=%d, Timer0 CPU/8) ===\n", HOP);
    printf("L,plain_mean,plain_max,intr_mean,intr_max,recip_mean,recip_max,recip_cyc_per_tap,recip_RTF\n");

    for (li = 0; li < 5; li++) {
        int L = Ls[li];
        unsigned int plain_sum = 0, plain_max = 0;
        unsigned int intr_sum  = 0, intr_max  = 0;
        unsigned int recip_sum = 0, recip_max = 0;

        memset(&g_nlms_params, 0, sizeof(g_nlms_params));
        g_nlms_params.L = L;
        g_nlms_params.mu_q15 = DEFAULT_MU_Q15;
        g_nlms_params.delta_q15 = DEFAULT_DLT_Q15;

        /* 1. Plain C */
        nlms_init(&g_nlms_state, &g_nlms_params);
        for (r = 0; r < N_WARMUP + N_RUNS; r++) {
            unsigned int t0 = timer_cycles_now();
            nlms_block(&g_nlms_state, &g_nlms_params,
                       inPP[0][CH_LEFT], inPP[0][CH_RIGHT], outPP[0]);
            {
                unsigned int cyc = timer_cycles_now() - t0;
                if (r >= N_WARMUP) {
                    plain_sum += cyc;
                    if (cyc > plain_max) plain_max = cyc;
                }
            }
        }

        /* 2. C64x Intrinsics (with integer div) */
        nlms_init(&g_nlms_state, &g_nlms_params);
        for (r = 0; r < N_WARMUP + N_RUNS; r++) {
            unsigned int t0 = timer_cycles_now();
            nlms_block_intr(&g_nlms_state, &g_nlms_params,
                            inPP[0][CH_LEFT], inPP[0][CH_RIGHT], outPP[0]);
            {
                unsigned int cyc = timer_cycles_now() - t0;
                if (r >= N_WARMUP) {
                    intr_sum += cyc;
                    if (cyc > intr_max) intr_max = cyc;
                }
            }
        }

        /* 3. C64x Intrinsics + Reciprocal NR */
        nlms_init(&g_nlms_state, &g_nlms_params);
        for (r = 0; r < N_WARMUP + N_RUNS; r++) {
            unsigned int t0 = timer_cycles_now();
            nlms_block_intr_recip(&g_nlms_state, &g_nlms_params,
                                  inPP[0][CH_LEFT], inPP[0][CH_RIGHT], outPP[0]);
            {
                unsigned int cyc = timer_cycles_now() - t0;
                if (r >= N_WARMUP) {
                    recip_sum += cyc;
                    if (cyc > recip_max) recip_max = cyc;
                }
            }
        }

        {
            unsigned int p_mean = plain_sum / (unsigned int)N_RUNS;
            unsigned int i_mean = intr_sum  / (unsigned int)N_RUNS;
            unsigned int r_mean = recip_sum / (unsigned int)N_RUNS;
            double cyc_per_tap = (double)r_mean / ((double)HOP * (double)L);
            double rtf = (double)r_mean / (double)CYCLES_PER_HOP;
            printf("%d,%u,%u,%u,%u,%u,%u,%.3f,%.6f\n",
                   L, p_mean, plain_max, i_mean, intr_max, r_mean, recip_max,
                   cyc_per_tap, rtf);
        }
    }
    printf("=== BENCHMARK COMPLETE ===\n");
    for (;;) { }
}
#endif

/* =========================================================================
 * MODE 4: Offline Q-DIG Stereo Interleaved File I/O (Milestones C1 & C2)
 * ========================================================================= */
#if (APP_MODE == MODE_Q_DIG_OFFLINE)
#ifndef QDIG_IN_PATH
#define QDIG_IN_PATH  "qdig_in_stereo.raw"
#endif
#ifndef QDIG_OUT_PATH
#define QDIG_OUT_PATH "qdig_out_mono.raw"
#endif

static void run_q_dig_offline(void)
{
    FILE *fin, *fout;
    short raw_pair[HOP * 2];
    size_t n_frames, n;
    unsigned int total_blocks = 0;

    timer_init_cpu8();
    init_default_params();

    fin  = fopen(QDIG_IN_PATH, "rb");
    fout = fopen(QDIG_OUT_PATH, "wb");
    if (!fin || !fout) {
        printf("ERROR: cannot open %s or %s\n", QDIG_IN_PATH, QDIG_OUT_PATH);
        if (fin) fclose(fin);
        if (fout) fclose(fout);
        for (;;) { }
    }

    while ((n_frames = fread(raw_pair, sizeof(short) * 2, HOP, fin)) > 0) {
        unsigned int t0, cyc;
        for (n = 0; n < n_frames; n++) {
            inPP[0][CH_LEFT][n]  = raw_pair[2 * n + CH_LEFT];
            inPP[0][CH_RIGHT][n] = raw_pair[2 * n + CH_RIGHT];
        }
        for (n = n_frames; n < HOP; n++) {
            inPP[0][CH_LEFT][n]  = 0;
            inPP[0][CH_RIGHT][n] = 0;
        }
        t0 = timer_cycles_now();
        nlms_block_intr_recip(&g_nlms_state, &g_nlms_params,
                              inPP[0][CH_LEFT], inPP[0][CH_RIGHT], outPP[0]);
        cyc = timer_cycles_now() - t0;

        g_cycles_last = cyc;
        if (cyc > g_cycles_max) g_cycles_max = cyc;
        g_cycles_sum += cyc;
        total_blocks++;

        fwrite(outPP[0], sizeof(short), n_frames, fout);
    }

    fclose(fin);
    fclose(fout);
    g_block_count = total_blocks;
    g_cycles_avg = (total_blocks > 0) ? (unsigned int)(g_cycles_sum / total_blocks) : 0u;
    nlms_get_weights_q15(&g_nlms_state, g_nlms_params.L, g_w_view);

    printf("Q-DIG DONE: blocks=%u, L=%d, mean_cyc=%u, max_cyc=%u, RTF=%.6f\n",
           total_blocks, g_nlms_params.L, g_cycles_avg, g_cycles_max,
           (double)g_cycles_avg / (double)CYCLES_PER_HOP);
    for (;;) { }
}
#endif

void main(void)
{
#if (APP_MODE == MODE_TALKTHROUGH_VERIFY)
    run_talkthrough_verify();
#elif (APP_MODE == MODE_Q_LIVE)
    run_q_live();
#elif (APP_MODE == MODE_BENCHMARK_SWEEP)
    run_benchmark_sweep();
#elif (APP_MODE == MODE_Q_DIG_OFFLINE)
    run_q_dig_offline();
#else
    #error "Invalid APP_MODE"
#endif
}
