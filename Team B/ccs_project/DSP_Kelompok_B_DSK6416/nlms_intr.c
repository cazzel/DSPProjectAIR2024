/* nlms_intr.c -- C64x Intrinsics Optimized Q15/Q31 NLMS ANC (Kelompok B)
 *
 * Implements Panduan Kelompok B Section 4.4:
 *   1. fir_dotp2(): _dotp2 (2 MAC/instr), _amem4_const (aligned w16),
 *      _mem4_const (unaligned xv), _nassert 8-byte alignment, #pragma MUST_ITERATE.
 *   2. Weight update: _smpy + _sadd + _mem4_const + _packh2 + _amem4 (packed 2-tap).
 *   3. Reciprocal Newton-Raphson (nlms_div_recip_q15): pure 32-bit _norm + LUT +
 *      2 Newton-Raphson iterations with ZERO division and ZERO 64-bit helper calls!
 *
 * Portable: compiles natively on TI C64x (cl6x -mv6400 -o3) using real C64x
 * hardware intrinsics AND on PC (GCC) using bit-exact C equivalents.
 */
#include "nlms.h"

#ifdef __TI_COMPILER_VERSION__
#pragma CODE_SECTION(nlms_div_recip_q15,    ".algtext")
#pragma CODE_SECTION(nlms_block_intr,       ".algtext")
#pragma CODE_SECTION(nlms_block_intr_recip, ".algtext")
#pragma DATA_SECTION(k_recip_lut_q14,       ".algdata")
#endif

/* 32-entry LUT for initial reciprocal approximation of D in [0.5, 1.0).
 * Index idx = (d_q31 >> 25) & 0x1F, midpoint D_mid = 0.5 + (idx + 0.5) / 64.
 * Value = round(16384 / D_mid) in Q14 (range 16399..32264). */
static const unsigned short k_recip_lut_q14[32] = {
    32264, 31287, 30368, 29502, 28683, 27909, 27175, 26480,
    25818, 25189, 24590, 24019, 23474, 22952, 22454, 21976,
    21519, 21080, 20659, 20254, 19865, 19490, 19129, 18782,
    18447, 18124, 17811, 17510, 17218, 16936, 16663, 16399
};

/* Pure 32-bit Reciprocal Newton-Raphson division (ZERO __divi, ZERO __mpyll):
 *   computes num_q30 / denom_q15 in Q15.
 *   denom_q15 > 0, |num_q30| <= 2^30. */
static inline int div_recip_q15_inline(int num_q30, int denom_q15)
{
    unsigned int s, d_q31, d16, idx, y, t, err, y_q15;
    unsigned int abs_num, hi, lo, scaled;
    int res;

    if (denom_q15 <= 0) denom_q15 = 1;
    if (num_q30 == 0) return 0;

    s = Q31_NORM(denom_q15);
    d_q31 = (unsigned int)denom_q15 << s;     /* [2^30, 2^31 - 1] = [0.5, 1.0) in Q31 */
    d16 = (d_q31 + 0x4000U) >> 15;            /* Q16 in [32768, 65536] (clamped below) */
    if (d16 > 65535U) d16 = 65535U;
    idx = (d_q31 >> 25) & 0x1FU;

    /* Initial Q14 estimate (~6-bit accuracy) */
    y = (unsigned int)k_recip_lut_q14[idx];

    /* Newton-Raphson iter 1: Q14 -> ~12-bit accuracy (max d16*y < 2.12e9 < 2^31) */
    t = (d16 * y + 32768U) >> 16;             /* D * y in Q14 (rounded) */
    err = 32768U - t;                         /* 2 - D * y in Q14 */
    y = (y * err + 8192U) >> 14;              /* y1 in Q14 (<= 32768) */

    /* Newton-Raphson iter 2: Q15 residual -> full 16-bit accuracy in Q15 */
    t = (d16 * y + 16384U) >> 15;             /* D * y1 in Q15 (rounded) */
    err = 65536U - t;                         /* 2 - D * y1 in Q15 */
    y_q15 = (y * err + 8192U) >> 14;          /* 1/D in Q15 (range [32768..65536]) */

    /* Split 30-bit |num| into 15-bit hi + 15-bit lo to avoid 64-bit multiply:
     * (abs_num * y_q15) >> (46 - s) = ((hi * y_q15) + ((lo * y_q15) >> 15)) >> (31 - s) */
    abs_num = (num_q30 >= 0) ? (unsigned int)num_q30 : (unsigned int)(-num_q30);
    hi = abs_num >> 15;
    lo = abs_num & 0x7FFFU;
    scaled = (hi * y_q15) + ((lo * y_q15) >> 15);
    res = (int)(scaled >> (31U - s));
    return (num_q30 >= 0) ? res : -res;
}

int nlms_div_recip_q15(int num_q30, int denom_q15)
{
    return div_recip_q15_inline(num_q30, denom_q15);
}

#ifdef _TMS320C6400

/* C64x Hardware Intrinsics Filtering (Listing B3 + saturating accumulation) */
static inline int fir_dotp2(const short * restrict w, const short * restrict xv, int L)
{
    int i, acc0 = 0, acc1 = 0;
    _nassert(((unsigned int)w & 7U) == 0U);
    _nassert((L & 3) == 0);
    #pragma MUST_ITERATE(4, LMAX, 4)
    for (i = 0; i < L; i += 4) {
        acc0 = _sadd(acc0, _dotp2(_amem4_const(&w[i]),     _mem4_const(&xv[i])));
        acc1 = _sadd(acc1, _dotp2(_amem4_const(&w[i + 2]), _mem4_const(&xv[i + 2])));
    }
    return _sadd(acc0, acc1);
}

/* C64x Hardware Intrinsics Weight Update:
 * Packed 2-tap load (_mem4_const on xv), _smpy/_smpylh, _sadd,
 * and packed 2-tap store (_packh2 + _amem4 on w16).
 * Little-endian C6416: xv_pair = (xv[i+1] << 16) | (xv[i] & 0xFFFF). */
static inline void update_weights_intr(int * restrict w32, short * restrict w16,
                                       const short * restrict xv, int L,
                                       short g_sat, int leak_shift)
{
    int i;
    int g_int = (int)g_sat;
    _nassert(((unsigned int)w32 & 7U) == 0U);
    _nassert(((unsigned int)w16 & 7U) == 0U);
    _nassert((L & 3) == 0);

    if (leak_shift > 0) {
        #pragma MUST_ITERATE(4, LMAX, 4)
        for (i = 0; i < L; i += 2) {
            int xpair = (int)_mem4_const(&xv[i]);
            int w0 = w32[i];
            int w1 = w32[i + 1];
            w0 -= w0 >> leak_shift;
            w1 -= w1 >> leak_shift;
            w0 = _sadd(w0, _smpy(g_int, xpair));       /* g.lo * xv[i]   */
            w1 = _sadd(w1, _smpylh(g_int, xpair));     /* g.lo * xv[i+1] */
            w32[i]     = w0;
            w32[i + 1] = w1;
            _amem4(&w16[i]) = _packh2((unsigned)_sadd(w1, 0x8000),
                                      (unsigned)_sadd(w0, 0x8000));
        }
    } else {
        #pragma MUST_ITERATE(4, LMAX, 4)
        for (i = 0; i < L; i += 2) {
            int xpair = (int)_mem4_const(&xv[i]);
            int w0 = _sadd(w32[i],     _smpy(g_int, xpair));
            int w1 = _sadd(w32[i + 1], _smpylh(g_int, xpair));
            w32[i]     = w0;
            w32[i + 1] = w1;
            _amem4(&w16[i]) = _packh2((unsigned)_sadd(w1, 0x8000),
                                      (unsigned)_sadd(w0, 0x8000));
        }
    }
}

#else

/* PC Bit-Exact Simulation of C64x _dotp2, _smpy, _sadd for unit verification */
static inline int sim_dotp2(short a0, short a1, short b0, short b1)
{
    long long sum = (long long)a0 * (long long)b0
                  + (long long)a1 * (long long)b1;
    if (sum > (long long)Q31_MAX) return Q31_MAX;
    if (sum < (long long)Q31_MIN) return Q31_MIN;
    return (int)sum;
}

static inline int fir_dotp2(const short *w, const short *xv, int L)
{
    int i, acc0 = 0, acc1 = 0;
    for (i = 0; i < L; i += 4) {
        acc0 = Q31_ADD_SAT(acc0, sim_dotp2(w[i],     w[i + 1], xv[i],     xv[i + 1]));
        acc1 = Q31_ADD_SAT(acc1, sim_dotp2(w[i + 2], w[i + 3], xv[i + 2], xv[i + 3]));
    }
    return Q31_ADD_SAT(acc0, acc1);
}

static inline void update_weights_intr(int *w32, short *w16,
                                       const short *xv, int L,
                                       short g_sat, int leak_shift)
{
    int i;
    if (leak_shift > 0) {
        for (i = 0; i < L; i += 2) {
            int w0 = w32[i];
            int w1 = w32[i + 1];
            w0 -= w0 >> leak_shift;
            w1 -= w1 >> leak_shift;
            w0 = Q31_ADD_SAT(w0, Q31_SMPY(g_sat, xv[i]));
            w1 = Q31_ADD_SAT(w1, Q31_SMPY(g_sat, xv[i + 1]));
            w32[i]     = w0;
            w32[i + 1] = w1;
            w16[i]     = Q31_TO_Q15_RND(w0);
            w16[i + 1] = Q31_TO_Q15_RND(w1);
        }
    } else {
        for (i = 0; i < L; i += 2) {
            int w0 = Q31_ADD_SAT(w32[i],     Q31_SMPY(g_sat, xv[i]));
            int w1 = Q31_ADD_SAT(w32[i + 1], Q31_SMPY(g_sat, xv[i + 1]));
            w32[i]     = w0;
            w32[i + 1] = w1;
            w16[i]     = Q31_TO_Q15_RND(w0);
            w16[i + 1] = Q31_TO_Q15_RND(w1);
        }
    }
}

#endif /* _TMS320C6400 */

void nlms_block_intr(nlms_state_t *st, const nlms_params_t *p,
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
        int acc, en, g_raw;
        short e_sat, g_sat;

        st->P_q15 += (((int)xnew * (int)xnew) >> 15)
                   - (((int)xout * (int)xout) >> 15);
        if (st->P_q15 < 0) st->P_q15 = 0;
        if (st->P_q15 > st->max_P_q15) st->max_P_q15 = st->P_q15;

        acc = fir_dotp2(st->w16, xv, L);

        en = (int)d_ptr[n] - (acc >> 15);
        e_sat = SAT16(en);
        if (en != (int)e_sat) st->sat_e_count++;
        e[n] = e_sat;
        st->sq_err_acc += (int)e_sat * (int)e_sat;

        if (use_lms) {
            g_raw = ((int)p->mu_q15 * (int)e_sat) >> 15;
        } else {
            int denom = p->delta_q15 + st->P_q15;
            if (denom <= 0) denom = 1;
            g_raw = ((int)p->mu_q15 * (int)e_sat) / denom;
        }
        g_sat = SAT16(g_raw);
        if (g_raw != (int)g_sat) st->sat_g_count++;

        update_weights_intr(st->w32, st->w16, xv, L, g_sat, leak_shift);
    }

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

void nlms_block_intr_recip(nlms_state_t *st, const nlms_params_t *p,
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
        int acc, en, g_raw;
        short e_sat, g_sat;

        st->P_q15 += (((int)xnew * (int)xnew) >> 15)
                   - (((int)xout * (int)xout) >> 15);
        if (st->P_q15 < 0) st->P_q15 = 0;
        if (st->P_q15 > st->max_P_q15) st->max_P_q15 = st->P_q15;

        acc = fir_dotp2(st->w16, xv, L);

        en = (int)d_ptr[n] - (acc >> 15);
        e_sat = SAT16(en);
        if (en != (int)e_sat) st->sat_e_count++;
        e[n] = e_sat;
        st->sq_err_acc += (int)e_sat * (int)e_sat;

        if (use_lms) {
            g_raw = ((int)p->mu_q15 * (int)e_sat) >> 15;
        } else {
            int denom = p->delta_q15 + st->P_q15;
            g_raw = div_recip_q15_inline((int)p->mu_q15 * (int)e_sat, denom);
        }
        g_sat = SAT16(g_raw);
        if (g_raw != (int)g_sat) st->sat_g_count++;

        update_weights_intr(st->w32, st->w16, xv, L, g_sat, leak_shift);
    }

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
