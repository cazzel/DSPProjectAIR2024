#include <stdint.h>
#include "dsp_tables.h"

#define FFT_SIZE 256
#define FFT_LOG2 8

static const uint8_t BIT_REV_8[256] = {
    0,128,64,192,32,160,96,224,16,144,80,208,48,176,112,240,
    8,136,72,200,40,168,104,232,24,152,88,216,56,184,120,248,
    4,132,68,196,36,164,100,228,20,148,84,212,52,180,116,244,
    12,140,76,204,44,172,108,236,28,156,92,220,60,188,124,252,
    2,130,66,194,34,162,98,226,18,146,82,210,50,178,114,242,
    10,138,74,202,42,170,106,234,26,154,90,218,58,186,122,250,
    6,134,70,198,38,166,102,230,22,150,86,214,54,182,118,246,
    14,142,78,206,46,174,110,238,30,158,94,222,62,190,126,254,
    1,129,65,193,33,161,97,225,17,145,81,209,49,177,113,241,
    9,137,73,201,41,169,105,233,25,153,89,217,57,185,121,249,
    5,133,69,197,37,165,101,229,21,149,85,213,53,181,117,245,
    13,141,77,205,45,173,109,237,29,157,93,221,61,189,125,253,
    3,131,67,195,35,163,99,227,19,147,83,211,51,179,115,243,
    11,139,75,203,43,171,107,235,27,155,91,219,59,187,123,251,
    7,135,71,199,39,167,103,231,23,151,87,215,55,183,119,247,
    15,143,79,207,47,175,111,239,31,159,95,223,63,191,127,255
};

static int32_t saturate_32(int64_t x)
{
    if (x > 2147483647LL)
        return 2147483647;

    if (x < -2147483647LL - 1LL)
        return (-2147483647 - 1);

    return (int32_t)x;
}

static int32_t divide_by_256(int32_t x)
{
    int64_t value = x;

    if (value >= 0)
        return (int32_t)((value + 128) >> 8);

    return (int32_t)(-(((-value) + 128) >> 8));
}

static void fft_core(
    int32_t re[FFT_SIZE],
    int32_t im[FFT_SIZE],
    int inverse
)
{
    unsigned int i, j;
    unsigned int len, half, step;
    unsigned int tw;
    int32_t temp;
    int32_t ar, ai, br, bi;
    int32_t tr, ti;
    int64_t product;

    /* Bit reversal via lookup table */
    for (i = 0; i < FFT_SIZE; i++)
    {
        j = BIT_REV_8[i];

        if (j > i)
        {
            temp = re[i];
            re[i] = re[j];
            re[j] = temp;

            temp = im[i];
            im[i] = im[j];
            im[j] = temp;
        }
    }

    /* Radix-2 Decimation in Time */
    for (len = 2; len <= FFT_SIZE; len <<= 1)
    {
        half = len >> 1;
        step = FFT_SIZE / len;

        for (j = 0; j < half; j++)
        {
            tw = j * step;

            for (i = j; i < FFT_SIZE; i += len)
            {
                ar = re[i];
                ai = im[i];

                br = re[i + half];
                bi = im[i + half];

                if (inverse)
                {
                    /* Twiddle untuk inverse FFT */
                    product = (int64_t)br * TWIDDLE_COS_Q15[tw]
                            - (int64_t)bi * TWIDDLE_SIN_Q15[tw];
                    tr = (int32_t)(product >> 15);

                    product = (int64_t)br * TWIDDLE_SIN_Q15[tw]
                            + (int64_t)bi * TWIDDLE_COS_Q15[tw];
                    ti = (int32_t)(product >> 15);
                }
                else
                {
                    /* Twiddle untuk forward FFT */
                    product = (int64_t)br * TWIDDLE_COS_Q15[tw]
                            + (int64_t)bi * TWIDDLE_SIN_Q15[tw];
                    tr = (int32_t)(product >> 15);

                    product = (int64_t)bi * TWIDDLE_COS_Q15[tw]
                            - (int64_t)br * TWIDDLE_SIN_Q15[tw];
                    ti = (int32_t)(product >> 15);
                }

                re[i] = saturate_32((int64_t)ar + tr);
                im[i] = saturate_32((int64_t)ai + ti);

                re[i + half] = saturate_32((int64_t)ar - tr);
                im[i + half] = saturate_32((int64_t)ai - ti);
            }
        }
    }
}

void fft256_forward(
    int32_t re[FFT_SIZE],
    int32_t im[FFT_SIZE]
)
{
    fft_core(re, im, 0);
}

void fft256_inverse(
    int32_t re[FFT_SIZE],
    int32_t im[FFT_SIZE]
)
{
    unsigned int i;

    fft_core(re, im, 1);

    /* Normalisasi inverse FFT: hasil dibagi 256 */
    for (i = 0; i < FFT_SIZE; i++)
    {
        re[i] = divide_by_256(re[i]);
        im[i] = divide_by_256(im[i]);
    }
}
