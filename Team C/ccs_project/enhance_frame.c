#include <stdint.h>

#include "dsp_tables.h"

#define NFFT 256
#define NBIN 129

/* Fungsi dari modul lain */
void fft256_forward(int32_t re[NFFT], int32_t im[NFFT]);

void fft256_inverse(int32_t re[NFFT], int32_t im[NFFT]);

void feature_to_mlp_input(
    const int32_t re[NBIN],
    const int32_t im[NBIN],
    int16_t input[NBIN]
);

void mlp_inference(
    const int16_t input[NBIN],
    int16_t output[NBIN]
);

/* Buffer kerja */
static int32_t fft_re[NFFT];
static int32_t fft_im[NFFT];

static int16_t mlp_input[NBIN];
static int16_t mask[NBIN];

/* Saturasi hasil ke signed 16-bit */
static int16_t saturate_q15(int32_t value)
{
    if (value > 32767)
        return 32767;

    if (value < -32768)
        return -32768;

    return (int16_t)value;
}

/*
 * Pemrosesan satu frame audio:
 * Hann -> FFT -> fitur -> MLP -> mask -> IFFT
 *
 * Input dan output berupa sampel signed 16-bit.
 */
void enhance_frame_q15(
    const int16_t input_frame[NFFT],
    int16_t output_frame[NFFT]
)
{
    int i;

    /* 1. Hann window */
    for (i = 0; i < NFFT; i++)
    {
        fft_re[i] =
            (int32_t)(((int64_t)input_frame[i] *
                       HANN_Q15[i]) >> 15);

        fft_im[i] = 0;
    }

    /* 2. Forward FFT */
    fft256_forward(fft_re, fft_im);

    /* Ekstraksi fitur */
    feature_to_mlp_input(
        fft_re,
        fft_im,
        mlp_input
    );

    /* Inferensi MLP */
    mlp_inference(
        mlp_input,
        mask
    );

    /* 5. Terapkan mask pada 129 bin */
    for (i = 0; i < NBIN; i++)
    {
        fft_re[i] =
            (int32_t)(((int64_t)fft_re[i] * mask[i]) >> 15);

        fft_im[i] =
            (int32_t)(((int64_t)fft_im[i] * mask[i]) >> 15);
    }

    /* 6. Bentuk kembali spektrum konjugat */
    fft_im[0] = 0;
    fft_im[NFFT / 2] = 0;

    for (i = 1; i < NFFT / 2; i++)
    {
        fft_re[NFFT - i] = fft_re[i];
        fft_im[NFFT - i] = -fft_im[i];
    }

    /* 7. Inverse FFT */
    fft256_inverse(fft_re, fft_im);

    /* 8. Kembalikan ke sampel audio Q15 */
    for (i = 0; i < NFFT; i++)
    {
        output_frame[i] = saturate_q15(fft_re[i]);
    }
}
