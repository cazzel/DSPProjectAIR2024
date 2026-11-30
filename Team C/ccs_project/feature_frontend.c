#include <stdint.h>

#include "log2_mant.h"
#include "feature_norm_q.h"

#define NBIN 129
#define LOG2_OFFSET_Q9 (30 * 512)

/* Menghitung log2(power + 1) dalam format Q9,
   lalu mengurangi offset 30 sesuai skala FFT Q15. */
static int16_t log2_feature_q9(uint64_t power)
{
    uint64_t p;
    unsigned int exponent;
    unsigned int mantissa;

    p = power + 1ULL;
    exponent = 0;

    while (p >>= 1)
        exponent++;

    if (exponent >= 8)
        mantissa = (unsigned int)((p = power + 1ULL) >>
                    (exponent - 8)) & 0xFF;
    else
        mantissa = (unsigned int)(((power + 1ULL) <<
                    (8 - exponent)) & 0xFF);

    return (int16_t)(
        ((int32_t)exponent * 512)
        + LOG2_MANT_Q9[mantissa]
        - LOG2_OFFSET_Q9
    );
}

/* Pembulatan signed ke bilangan bulat terdekat,
   dengan aturan ties-to-even. */
static int32_t round_shift_even_12(int64_t value)
{
    uint64_t magnitude;
    uint64_t quotient;
    uint64_t remainder;
    int negative;

    negative = (value < 0);

    if (negative)
        magnitude = (uint64_t)(-(value + 1)) + 1ULL;
    else
        magnitude = (uint64_t)value;

    quotient = magnitude >> 12;
    remainder = magnitude & 4095ULL;

    if (remainder > 2048ULL ||
        (remainder == 2048ULL && (quotient & 1ULL)))
        quotient++;

    if (negative)
        return -(int32_t)quotient;

    return (int32_t)quotient;
}

/* Spektrum FFT -> fitur ternormalisasi Q12 untuk MLP. */
void feature_to_mlp_input(
    const int32_t re[NBIN],
    const int32_t im[NBIN],
    int16_t input[NBIN]
)
{
    int k;
    int64_t re_value;
    int64_t im_value;
    uint64_t power;
    int16_t feature_q9;
    int64_t accumulator;
    int32_t normalized;

    for (k = 0; k < NBIN; k++)
    {
        re_value = (int64_t)re[k];
        im_value = (int64_t)im[k];

        power = (uint64_t)(re_value * re_value)
              + (uint64_t)(im_value * im_value);

        feature_q9 = log2_feature_q9(power);

        accumulator =
            (int64_t)feature_q9 * FEATURE_GAIN_Q12[k]
            + FEATURE_BIAS_Q12[k];

        normalized = round_shift_even_12(accumulator);

        if (normalized > 32767)
            normalized = 32767;

        if (normalized < -32768)
            normalized = -32768;

        input[k] = (int16_t)normalized;
    }
}
