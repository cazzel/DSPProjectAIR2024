/* nlms_dll.c -- Fast C shared-library wrapper for Python ctypes evaluation
 * Calls the exact same nlms_block / nlms_block_intr / nlms_block_intr_recip /
 * nlms_block_q15only / nlms_float_block functions as nlms_cli.exe & DSK6416!
 */
#include <string.h>
#include <math.h>
#include "nlms.h"

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

/* mode: 0=plain, 1=intr, 2=intr_recip, 3=q15only, 4=float */
EXPORT void nlms_run_buffer(
    const short *d_in,
    const short *x_in,
    short *e_out,
    int n_samples,
    int mode,
    int L,
    double mu,
    double delta,
    int leak_shift,
    int delay,
    int use_lms,
    int use_dc,
    double *w_out_nat,       /* optional, size >= L, or NULL */
    unsigned int *stats_out  /* optional, size 4: [sat_e, sat_g, sat_acc, max_P], or NULL */
)
{
    short d_blk[HOP], x_blk[HOP], e_blk[HOP];
    float df_blk[HOP], xf_blk[HOP], ef_blk[HOP];
    nlms_params_t p;
    nlms_state_t st;
    nlms_float_params_t pf;
    nlms_float_state_t stf;
    int pos;

    if (mode == 4) {
        memset(&pf, 0, sizeof(pf));
        pf.L = L;
        pf.mu = (float)mu;
        pf.delta = (float)delta;
        pf.leak = (leak_shift > 0) ? (float)ldexp(1.0, -leak_shift) : 0.0f;
        pf.delay = delay;
        pf.use_lms = use_lms;
        nlms_float_init(&stf, &pf);

        for (pos = 0; pos < n_samples; pos += HOP) {
            int n, blk = n_samples - pos;
            if (blk > HOP) blk = HOP;
            for (n = 0; n < blk; n++) {
                df_blk[n] = (float)d_in[pos + n] / 32768.0f;
                xf_blk[n] = (float)x_in[pos + n] / 32768.0f;
            }
            for (n = blk; n < HOP; n++) {
                df_blk[n] = 0.0f;
                xf_blk[n] = 0.0f;
            }
            nlms_float_block(&stf, &pf, df_blk, xf_blk, ef_blk);
            for (n = 0; n < blk; n++) {
                e_out[pos + n] = SAT16((int)lrint((double)ef_blk[n] * 32768.0));
            }
        }
        if (w_out_nat) {
            int i;
            for (i = 0; i < L; i++) w_out_nat[i] = (double)stf.w[L - 1 - i];
        }
        if (stats_out) {
            stats_out[0] = stats_out[1] = stats_out[2] = stats_out[3] = 0;
        }
        return;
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

    for (pos = 0; pos < n_samples; pos += HOP) {
        int n, blk = n_samples - pos;
        if (blk > HOP) blk = HOP;
        for (n = 0; n < blk; n++) {
            d_blk[n] = d_in[pos + n];
            x_blk[n] = x_in[pos + n];
        }
        for (n = blk; n < HOP; n++) {
            d_blk[n] = 0;
            x_blk[n] = 0;
        }

        if (mode == 1)      nlms_block_intr(&st, &p, d_blk, x_blk, e_blk);
        else if (mode == 2) nlms_block_intr_recip(&st, &p, d_blk, x_blk, e_blk);
        else if (mode == 3) nlms_block_q15only(&st, &p, d_blk, x_blk, e_blk);
        else                nlms_block(&st, &p, d_blk, x_blk, e_blk);

        for (n = 0; n < blk; n++) {
            e_out[pos + n] = e_blk[n];
        }
    }

    if (w_out_nat) {
        short w_nat[LMAX];
        int i;
        nlms_get_weights_q15(&st, L, w_nat);
        for (i = 0; i < L; i++) w_out_nat[i] = (double)w_nat[i] / 32768.0;
    }
    if (stats_out) {
        stats_out[0] = st.sat_e_count;
        stats_out[1] = st.sat_g_count;
        stats_out[2] = st.sat_acc_count;
        stats_out[3] = (unsigned int)st.max_P_q15;
    }
}
