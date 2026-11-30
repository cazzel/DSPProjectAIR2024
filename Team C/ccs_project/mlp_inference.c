#include <stdint.h>

#include "weights.h"
#include "mlp_config.h"
#include "sigmoid_lut.h"

static int16_t h1[HIDDEN_SIZE];
static int16_t h2[HIDDEN_SIZE];
static int16_t logits[OUTPUT_SIZE];

/* Requantization murni integer dengan pembagian rasional & pembulatan ties-to-even */
static int16_t requantize_rational(int64_t acc, int32_t num_mul, int32_t den_div)
{
    int neg;
    int64_t a;
    int64_t prod;
    int64_t quot;
    int64_t rem;
    int64_t two_rem;

    neg = (acc < 0);
    a = neg ? -acc : acc;

    prod = a * (int64_t)num_mul;
    quot = prod / den_div;
    rem = prod % den_div;
    two_rem = rem << 1;

    if (two_rem > den_div) {
        quot++;
    } else if (two_rem == den_div) {
        if (quot & 1) {
            quot++;
        }
    }

    if (neg) {
        quot = -quot;
    }

    if (quot > 32767) quot = 32767;
    if (quot < -32767) quot = -32767;

    return (int16_t)quot;
}

/* Sigmoid LUT murni integer (100% bit-exact dengan versi float) */
static int16_t sigmoid_lookup_int(int16_t logit_q)
{
    int num;
    int quot;
    int rem;
    int index;

    num = (int)logit_q + 32768;
    quot = num >> 4;
    rem = num & 15;

    if (rem < 8) {
        index = quot;
    } else if (rem > 8) {
        index = quot + 1;
    } else {
        index = (quot & 1) ? (quot + 1) : quot;
    }

    if (index < 0) index = 0;
    if (index >= SIGMOID_LUT_SIZE)
        index = SIGMOID_LUT_SIZE - 1;

    return sigmoid_lut[index];
}

/* Inferensi satu frame: 129 fitur menjadi 129 mask */
void mlp_inference(
    const int16_t input[INPUT_SIZE],
    int16_t output[OUTPUT_SIZE]
) {
    int i, j;
    int64_t acc;

    /* Layer 1: 129 -> 48, ReLU
       Multiplier rasional: 1024 / (4096 * 14824.935546875) = 128 / 7590367 */
    for (i = 0; i < HIDDEN_SIZE; i++) {
        acc = b1[i];

        for (j = 0; j < INPUT_SIZE; j++) {
            acc += (int64_t)input[j]
                   * W1[i * INPUT_SIZE + j];
        }

        h1[i] = requantize_rational(acc, 128, 7590367);

        if (h1[i] < 0) h1[i] = 0;
    }

    /* Layer 2: 48 -> 48, ReLU
       Multiplier rasional: 1024 / (1024 * 18472.236328125) = 512 / 9457785 */
    for (i = 0; i < HIDDEN_SIZE; i++) {
        acc = b2[i];

        for (j = 0; j < HIDDEN_SIZE; j++) {
            acc += (int64_t)h1[j]
                   * W2[i * HIDDEN_SIZE + j];
        }

        h2[i] = requantize_rational(acc, 512, 9457785);

        if (h2[i] < 0) h2[i] = 0;
    }

    /* Layer 3: 48 -> 129, sigmoid LUT
       Multiplier rasional: 4096 / (1024 * 27464.935546875) = 2048 / 14062047 */
    for (i = 0; i < OUTPUT_SIZE; i++) {
        acc = b3[i];

        for (j = 0; j < HIDDEN_SIZE; j++) {
            acc += (int64_t)h2[j]
                   * W3[i * HIDDEN_SIZE + j];
        }

        logits[i] = requantize_rational(acc, 2048, 14062047);

        output[i] = sigmoid_lookup_int(logits[i]);
    }
}
