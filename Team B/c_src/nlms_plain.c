/* nlms_plain.c -- Plain C reference implementation of Q15/Q31 block NLMS ANC
 *
 * Follows Panduan Kelompok B Listing B2 with critical hardware-safety fixes:
 *   1. Drift-free O(1) recursive energy: ((xnew*xnew)>>15) - ((xout*xout)>>15)
 *   2. Saturating 32-bit accumulator prevents Q30 wrap-around clicks at large L (up to 256)
 *   3. Saturation on both error e[n] and step gain g = SAT16(g)
 *   4. Safe Q31->Q15 rounding Q31_TO_Q15_RND(w) prevents sign-flip at w >= 0x7FFF8000
 *   5. Uses Q31_SMPY(g, xv[i]) to prevent signed shift UB and match C64x _smpy bit-for-bit
 *   6. Optional primary delay line (p->delay) and optional DC blocker (p->use_dc_block)
 *
 * Also provides nlms_block_q15only() for the Q15-only weight precision ablation (Tabel 5/6).
 */
#include <string.h>
#include "nlms.h"

#ifdef __TI_COMPILER_VERSION__
#pragma CODE_SECTION(nlms_init,          ".algtext")
#pragma CODE_SECTION(nlms_block,         ".algtext")
#pragma CODE_SECTION(nlms_block_q15only, ".algtext")
#pragma CODE_SECTION(nlms_get_weights_q15, ".algtext")
#endif

void nlms_init(nlms_state_t *st, const nlms_params_t *p)
{
    int i;
    (void)p;
    for (i = 0; i < LMAX; i++) {
        st->w32[i] = 0;
        st->w16[i] = 0;
    }
    for (i = 0; i < LMAX + HOP; i++) {
        st->hist[i] = 0;
    }
    for (i = 0; i < DMAX + HOP; i++) {
        st->d_delay[i] = 0;
    }
    st->P_q15 = 0;
    st->x_out_prev = 0;
    st->_pad0 = 0;
    st->sq_err_acc = 0;
    dc_blocker_init(&st->dc_d);
    dc_blocker_init(&st->dc_x);
    st->sat_e_count = 0;
    st->sat_g_count = 0;
    st->sat_acc_count = 0;
    st->max_P_q15 = 0;
}

void nlms_get_weights_q15(const nlms_state_t *st, int L, short *w_nat)
{
    int i;
    if (L > LMAX) L = LMAX;
    for (i = 0; i < L; i++) {
        w_nat[i] = st->w16[L - 1 - i];
    }
}

void nlms_block(nlms_state_t *st, const nlms_params_t *p,
                const short *d, const short *x, short *e)
{
    int n, i;
    int L = p->L;
    int delay = p->delay;
    int leak_shift = p->leak_shift;
    int use_lms = p->use_lms;
    int use_dc = p->use_dc_block;
    short *h = st->hist;
    const short *d_ptr = d;

    if (L > LMAX) L = LMAX;
    if (delay < 0) delay = 0;
    if (delay > DMAX) delay = DMAX;

    /* Append new reference block (with optional DC blocker) */
    if (use_dc) {
        for (n = 0; n < HOP; n++) {
            h[L - 1 + n] = dc_blocker_process(&st->dc_x, x[n]);
            st->d_delay[delay + n] = dc_blocker_process(&st->dc_d, d[n]);
        }
        d_ptr = st->d_delay;
    } else {
        for (n = 0; n < HOP; n++) {
            h[L - 1 + n] = x[n];
        }
        if (delay > 0) {
            for (n = 0; n < HOP; n++) {
                st->d_delay[delay + n] = d[n];
            }
            d_ptr = st->d_delay;
        }
    }

    for (n = 0; n < HOP; n++) {
        const short *xv = &h[n];
        short xnew = xv[L - 1];
        short xout = (n > 0) ? h[n - 1] : st->x_out_prev;
        int acc = 0;
        int en, g_raw;
        short e_sat, g_sat;

        /* 1. Drift-free O(1) recursive reference energy ||x(n)||^2 in Q15 */
        st->P_q15 += (((int)xnew * (int)xnew) >> 15)
                   - (((int)xout * (int)xout) >> 15);
        if (st->P_q15 < 0) st->P_q15 = 0;
        if (st->P_q15 > st->max_P_q15) st->max_P_q15 = st->P_q15;

        /* 2. FIR filtering: yhat = sum(w16[i] * xv[i]) in Q30 (saturating 32-bit) */
        for (i = 0; i < L; i++) {
            int prod = (int)st->w16[i] * (int)xv[i];
            int next_acc = Q31_ADD_SAT(acc, prod);
            if ((long long)acc + (long long)prod != (long long)next_acc) {
                st->sat_acc_count++;
            }
            acc = next_acc;
        }

        /* 3. Error output e(n) = d(n) - yhat */
        en = (int)d_ptr[n] - (acc >> 15);
        e_sat = SAT16(en);
        if (en != (int)e_sat) st->sat_e_count++;
        e[n] = e_sat;
        st->sq_err_acc += (int)e_sat * (int)e_sat;

        /* 4. Step gain g in Q15 */
        if (use_lms) {
            /* Plain LMS: g = (mu_q15 * e_sat) >> 15 */
            g_raw = ((int)p->mu_q15 * (int)e_sat) >> 15;
        } else {
            /* NLMS: g = (mu_q15 * e_sat) / (delta_q15 + P_q15) */
            int denom = p->delta_q15 + st->P_q15;
            if (denom <= 0) denom = 1;
            g_raw = ((int)p->mu_q15 * (int)e_sat) / denom;
        }
        g_sat = SAT16(g_raw);
        if (g_raw != (int)g_sat) st->sat_g_count++;

        /* 5. Weight update in Q31 (+ optional leakage), round to Q15 mirror */
        if (leak_shift > 0) {
            for (i = 0; i < L; i++) {
                int w = st->w32[i];
                w -= w >> leak_shift;
                w = Q31_ADD_SAT(w, Q31_SMPY(g_sat, xv[i]));
                st->w32[i] = w;
                st->w16[i] = Q31_TO_Q15_RND(w);
            }
        } else {
            for (i = 0; i < L; i++) {
                int w = Q31_ADD_SAT(st->w32[i], Q31_SMPY(g_sat, xv[i]));
                st->w32[i] = w;
                st->w16[i] = Q31_TO_Q15_RND(w);
            }
        }
    }

    /* Save boundary sample x(n-L) and shift L-1 history samples for next block */
    st->x_out_prev = h[HOP - 1];
    for (i = 0; i < L - 1; i++) {
        h[i] = h[HOP + i];
    }
    if (delay > 0) {
        for (i = 0; i < delay; i++) {
            st->d_delay[i] = st->d_delay[HOP + i];
        }
    }
}

/* Ablation: Q15-only weight storage (no Q31 fractional accumulator).
 * Demonstrates fixed-point stalling when |g * x| < 0.5 LSB (small mu). */
void nlms_block_q15only(nlms_state_t *st, const nlms_params_t *p,
                        const short *d, const short *x, short *e)
{
    int n, i;
    int L = p->L;
    int leak_shift = p->leak_shift;
    short *h = st->hist;

    if (L > LMAX) L = LMAX;

    for (n = 0; n < HOP; n++) {
        h[L - 1 + n] = x[n];
    }

    for (n = 0; n < HOP; n++) {
        const short *xv = &h[n];
        short xnew = xv[L - 1];
        short xout = (n > 0) ? h[n - 1] : st->x_out_prev;
        int acc = 0;
        int en, g_raw, denom;
        short e_sat, g_sat;

        st->P_q15 += (((int)xnew * (int)xnew) >> 15)
                   - (((int)xout * (int)xout) >> 15);
        if (st->P_q15 < 0) st->P_q15 = 0;

        for (i = 0; i < L; i++) {
            acc = Q31_ADD_SAT(acc, (int)st->w16[i] * (int)xv[i]);
        }

        en = (int)d[n] - (acc >> 15);
        e_sat = SAT16(en);
        e[n] = e_sat;
        st->sq_err_acc += (int)e_sat * (int)e_sat;

        denom = p->delta_q15 + st->P_q15;
        if (denom <= 0) denom = 1;
        g_raw = ((int)p->mu_q15 * (int)e_sat) / denom;
        g_sat = SAT16(g_raw);

        /* Direct Q15 update without Q31 storage -> rounding kills small updates! */
        for (i = 0; i < L; i++) {
            int w16 = (int)st->w16[i];
            int dw15;
            if (leak_shift > 0) {
                w16 -= w16 >> leak_shift;
            }
            dw15 = (((int)g_sat * (int)xv[i]) + 16384) >> 15;
            st->w16[i] = SAT16(w16 + dw15);
        }
    }

    st->x_out_prev = h[HOP - 1];
    for (i = 0; i < L - 1; i++) {
        h[i] = h[HOP + i];
    }
}
