/* nlms_float.c -- Block-based (HOP=128, LMAX=256) Floating-Point C NLMS Reference
 *
 * Uses the exact same linear history buffer and reversed weight ordering as
 * nlms_plain.c / nlms_intr.c so C float structure matches board Q15 structure.
 */
#include "nlms.h"

void nlms_float_init(nlms_float_state_t *st, const nlms_float_params_t *p)
{
    int i;
    (void)p;
    for (i = 0; i < LMAX; i++) st->w[i] = 0.0f;
    for (i = 0; i < LMAX + HOP; i++) st->hist[i] = 0.0f;
    for (i = 0; i < DMAX + HOP; i++) st->d_delay[i] = 0.0f;
    st->P = 0.0f;
    st->x_out_prev = 0.0f;
    st->sq_err_acc = 0.0;
}

void nlms_float_block(nlms_float_state_t *st, const nlms_float_params_t *p,
                      const float *d, const float *x, float *e)
{
    int n, i;
    int L = p->L;
    int delay = p->delay;
    float *h = st->hist;
    const float *d_ptr = d;

    if (L > LMAX) L = LMAX;
    if (delay < 0) delay = 0;
    if (delay > DMAX) delay = DMAX;

    for (n = 0; n < HOP; n++) {
        h[L - 1 + n] = x[n];
    }
    if (delay > 0) {
        for (n = 0; n < HOP; n++) {
            st->d_delay[delay + n] = d[n];
        }
        d_ptr = st->d_delay;
    }

    for (n = 0; n < HOP; n++) {
        const float *xv = &h[n];
        float xnew = xv[L - 1];
        float xout = (n > 0) ? h[n - 1] : st->x_out_prev;
        float yhat = 0.0f;
        float en, g;

        st->P += (xnew * xnew) - (xout * xout);
        if (st->P < 0.0f) st->P = 0.0f;

        for (i = 0; i < L; i++) {
            yhat += st->w[i] * xv[i];
        }

        en = d_ptr[n] - yhat;
        e[n] = en;
        st->sq_err_acc += (double)en * (double)en;

        if (p->use_lms) {
            g = p->mu * en;
        } else {
            g = (p->mu * en) / (p->delta + st->P);
        }

        if (p->leak > 0.0f) {
            float keep = 1.0f - p->leak;
            for (i = 0; i < L; i++) {
                st->w[i] = keep * st->w[i] + g * xv[i];
            }
        } else {
            for (i = 0; i < L; i++) {
                st->w[i] += g * xv[i];
            }
        }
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
