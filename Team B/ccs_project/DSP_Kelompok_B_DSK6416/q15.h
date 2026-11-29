/* q15.h -- Fixed-point Q15/Q31 primitives portable between PC (GCC) and TMS320C6416 (cl6x)
 *
 * Kelompok B: LMS/NLMS Adaptive Noise Cancellation
 * Compatible with TI C6000 v7.4.18 (-mv6400, COFF/EABI) and GCC C99/C11.
 */
#ifndef Q15_H
#define Q15_H

#ifdef __TI_COMPILER_VERSION__
#include <c6x.h>
#endif

#define Q15_MAX   32767
#define Q15_MIN  (-32768)
#define Q31_MAX   2147483647
#define Q31_MIN  (-2147483647 - 1)

/* Float to Q15 rounding macro (compile-time or init-time only) */
#define Q15_FROM_FLOAT(f) \
    ((short)((f) >= 0.999969482421875 ? 32767 : \
            ((f) <= -1.0 ? -32768 : \
            ((f) >= 0.0 ? (int)((f) * 32768.0 + 0.5) : (int)((f) * 32768.0 - 0.5)))))

/* Float to 32-bit Q15 (for values like delta >= 1.0, e.g., 1.2 -> 39322) */
#define Q15_INT_FROM_FLOAT(f) \
    ((int)((f) >= 0.0 ? ((f) * 32768.0 + 0.5) : ((f) * 32768.0 - 0.5)))

/* Saturate 32-bit int to signed 16-bit Q15 [-32768, 32767] */
static inline short SAT16(int x)
{
    if (x > Q15_MAX) return (short)Q15_MAX;
    if (x < Q15_MIN) return (short)Q15_MIN;
    return (short)x;
}

/* Saturating 32-bit signed addition (matches C64x _sadd bit-for-bit) */
static inline int Q31_ADD_SAT(int a, int b)
{
#ifdef _TMS320C6400
    return _sadd(a, b);
#else
    long long s = (long long)a + (long long)b;
    if (s > (long long)Q31_MAX) return Q31_MAX;
    if (s < (long long)Q31_MIN) return Q31_MIN;
    return (int)s;
#endif
}

/* Saturating 32-bit signed subtraction (matches C64x _ssub bit-for-bit) */
static inline int Q31_SUB_SAT(int a, int b)
{
#ifdef _TMS320C6400
    return _ssub(a, b);
#else
    long long d = (long long)a - (long long)b;
    if (d > (long long)Q31_MAX) return Q31_MAX;
    if (d < (long long)Q31_MIN) return Q31_MIN;
    return (int)d;
#endif
}

/* Saturating Q15 * Q15 -> Q31 multiply: sat((a * b) << 1)
 * Matches C64x _smpy(a, b) bit-for-bit, including (-32768)*(-32768) -> 0x7FFFFFFF.
 * Operands MUST already be in 16-bit range [-32768, 32767]. */
static inline int Q31_SMPY(short a, short b)
{
#ifdef _TMS320C6400
    return _smpy((int)a, (int)b);
#else
    long long p = ((long long)a * (long long)b) << 1;
    if (p > (long long)Q31_MAX) return Q31_MAX;
    if (p < (long long)Q31_MIN) return Q31_MIN;
    return (int)p;
#endif
}

/* Safe rounded extraction of top 16 bits from Q31 -> Q15.
 * Uses saturating add (+0x8000) to avoid wrap-around when w >= 0x7FFF8000. */
static inline short Q31_TO_Q15_RND(int w)
{
    return (short)(Q31_ADD_SAT(w, 0x8000) >> 16);
}

/* Count redundant sign bits of 32-bit signed integer (matches C64x _norm) */
static inline unsigned int Q31_NORM(int x)
{
#ifdef _TMS320C6400
    return _norm(x);
#else
    unsigned int n = 0;
    unsigned int ux;
    if (x == 0) return 31;
    ux = (x < 0) ? (unsigned int)(~x) : (unsigned int)x;
    /* ux now has 0 in bit 31; count leading zeros beyond sign bit */
    while ((ux & 0x40000000U) == 0U && n < 31U) {
        ux <<= 1;
        n++;
    }
    return n;
#endif
}

/* Optional 1st-order DC blocker (Panduan Section 3.1 #4):
 *   y[n] = x[n] - x[n-1] + r * y[n-1],  r = 0.995 (32604 in Q15)
 * Uses 32-bit state for y[n-1] in Q15 to prevent limit cycles. */
typedef struct {
    short x_prev;
    int   y_prev_q30; /* y[n-1] in Q15 * 2^15 for fractional precision */
} dc_blocker_t;

#define DC_BLOCKER_R_Q15 32604 /* round(0.995 * 32768) */

static inline void dc_blocker_init(dc_blocker_t *dc)
{
    dc->x_prev = 0;
    dc->y_prev_q30 = 0;
}

static inline short dc_blocker_process(dc_blocker_t *dc, short x)
{
    int diff = (int)x - (int)dc->x_prev;
    int y_prev = dc->y_prev_q30 >> 15;
    int y_q30 = (diff << 15) + DC_BLOCKER_R_Q15 * y_prev;
    int y = (y_q30 + 0x4000) >> 15;
    short y_sat = SAT16(y);
    dc->x_prev = x;
    dc->y_prev_q30 = (int)y_sat << 15;
    return y_sat;
}

#endif /* Q15_H */
