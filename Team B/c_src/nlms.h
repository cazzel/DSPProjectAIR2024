/* nlms.h -- NLMS Adaptive Noise Cancellation Q15/Q31 (Kelompok B)
 *
 * Follows Panduan Kelompok B Listing B1/B2/B3 specifications:
 *   - Block size HOP = 128 samples (16 ms @ 8 kHz)
 *   - Maximum filter length LMAX = 256 taps (must be multiple of 4)
 *   - Q31 high-precision weight storage w32[LMAX] + Q15 filtering mirror w16[LMAX]
 *   - Contiguous linear reference history hist[LMAX + HOP] for C64x _dotp2
 *   - Reversed weight order: w[L-1] corresponds to lag-0 tap x(n)
 */
#ifndef NLMS_H
#define NLMS_H

#include "q15.h"

#ifndef HOP
#define HOP   128
#endif
#ifndef LMAX
#define LMAX  256                   /* panjang filter maksimum (kelipatan 4) */
#endif
#ifndef DMAX
#define DMAX  64                    /* delay maksimum kanal primary (sampel) */
#endif

typedef struct {
    int   L;                        /* panjang filter (genap, kelipatan 4, <= LMAX) */
    short mu_q15;                   /* step size ternormalisasi mu~ (Q15)    */
    int   delta_q15;                /* regularisasi delta (Q15, >= mu_q15)   */
    int   leak_shift;               /* leakage: w -= w >> leak_shift (0=off) */
    int   delay;                    /* delay primary (sampel, 0..DMAX), default 0 */
    int   use_lms;                  /* 0 = NLMS (default), 1 = plain LMS     */
    int   use_dc_block;             /* 0 = off (default), 1 = DC blocker on  */
} nlms_params_t;

typedef struct {
    /* Place w32 and w16 first so 8-byte struct alignment guarantees 8-byte array alignment */
    int   w32[LMAX];                /* bobot presisi tinggi Q31 (terbalik)   */
    short w16[LMAX];                /* bobot Q15 untuk filtering (_dotp2)    */
    short hist[LMAX + HOP];         /* L-1 sampel ref lama + 1 blok baru     */
    short d_delay[DMAX + HOP];      /* buffer delay primary bila delay > 0   */
    int   P_q15;                    /* ||x(n)||^2 dalam Q15 (rekursif)       */
    short x_out_prev;               /* x(n-L) untuk sampel pertama blok      */
    short _pad0;                    /* alignment padding                     */
    long long sq_err_acc;           /* akumulasi e^2 untuk learning curve/debug */
    dc_blocker_t dc_d;              /* DC blocker opsional kanal primary     */
    dc_blocker_t dc_x;              /* DC blocker opsional kanal reference   */
    /* Diagnostics (overflow/saturation counters) */
    unsigned int sat_e_count;       /* jumlah sampel error tersaturasi       */
    unsigned int sat_g_count;       /* jumlah sampel gain g tersaturasi      */
    unsigned int sat_acc_count;     /* jumlah saturasi akumulator yhat       */
    int          max_P_q15;         /* nilai maksimum P_q15 teramati         */
} nlms_state_t;

/* Floating-point block state with identical structure (for PC float verification) */
typedef struct {
    int    L;
    float  mu;
    float  delta;
    float  leak;
    int    delay;
    int    use_lms;
} nlms_float_params_t;

typedef struct {
    float  w[LMAX];                 /* bobot float (terbalik)                */
    float  hist[LMAX + HOP];        /* L-1 sampel ref lama + 1 blok baru     */
    float  d_delay[DMAX + HOP];
    float  P;                       /* ||x(n)||^2 rekursif                   */
    float  x_out_prev;
    double sq_err_acc;
} nlms_float_state_t;

/* Initialization */
void nlms_init(nlms_state_t *st, const nlms_params_t *p);

/* 1. Plain C Q15/Q31 block processing (Listing B2 reference + overflow/drift fixes) */
void nlms_block(nlms_state_t *st, const nlms_params_t *p,
                const short *d, const short *x, short *e);

/* 2. C64x Intrinsics Q15/Q31 block processing (_dotp2 + _smpy/_sadd) */
void nlms_block_intr(nlms_state_t *st, const nlms_params_t *p,
                     const short *d, const short *x, short *e);

/* 3. C64x Intrinsics + Reciprocal Newton-Raphson (_norm + LUT + NR, no division) */
void nlms_block_intr_recip(nlms_state_t *st, const nlms_params_t *p,
                           const short *d, const short *x, short *e);

/* 4. Ablation: Q15-only weight storage (demonstrates stalling at small mu) */
void nlms_block_q15only(nlms_state_t *st, const nlms_params_t *p,
                        const short *d, const short *x, short *e);

/* Helper: copy weights in natural lag order w_nat[0] = lag-0 .. w_nat[L-1] = lag-(L-1) */
void nlms_get_weights_q15(const nlms_state_t *st, int L, short *w_nat);

/* Floating-point block API (identical HOP=128 structure) */
void nlms_float_init(nlms_float_state_t *st, const nlms_float_params_t *p);
void nlms_float_block(nlms_float_state_t *st, const nlms_float_params_t *p,
                      const float *d, const float *x, float *e);

/* Fast Q15 reciprocal division helper exposed for unit testing:
 * computes (mu_q15 * e_q15) / denom in Q15 without hardware division */
int nlms_div_recip_q15(int num_q30, int denom_q15);

#endif /* NLMS_H */
