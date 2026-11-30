#include <stdint.h>

#define NFFT 256
#define HOP 128

void enhance_frame_q15(
    const int16_t input_frame[NFFT],
    int16_t output_frame[NFFT]
);

/* Buffer internal */
static int16_t previous_input[HOP];
static int16_t frame_input[NFFT];
static int16_t frame_output[NFFT];
static int32_t overlap[HOP];

static int first_frame = 1;

static int16_t saturate_q15(int32_t value)
{
    if (value > 32767)
        return 32767;

    if (value < -32768)
        return -32768;

    return (int16_t)value;
}

/* Reset sebelum memproses file atau rekaman baru */
void audio_ola_reset(void)
{
    int i;

    for (i = 0; i < HOP; i++)
    {
        previous_input[i] = 0;
        overlap[i] = 0;
    }

    first_frame = 1;
}

/*
 * Memproses 128 sampel mono.
 * Output memiliki delay satu hop.
 */
void audio_ola_process_hop(
    const int16_t input_hop[HOP],
    int16_t output_hop[HOP]
)
{
    int i;
    int32_t sum;

    /* Bentuk frame dari 128 sampel sebelumnya
       dan 128 sampel baru. */
    for (i = 0; i < HOP; i++)
    {
        frame_input[i] = previous_input[i];
        frame_input[HOP + i] = input_hop[i];
    }

    /* Enhancement satu frame */
    enhance_frame_q15(frame_input, frame_output);

    /* Gabungkan bagian pertama frame dengan overlap sebelumnya */
    for (i = 0; i < HOP; i++)
    {
        if (first_frame)
        {
            output_hop[i] = 0;
        }
        else
        {
            sum = overlap[i] + frame_output[i];
            output_hop[i] = saturate_q15(sum);
        }
    }

    /* Simpan setengah frame untuk hop berikutnya */
    for (i = 0; i < HOP; i++)
    {
        overlap[i] = frame_output[HOP + i];
        previous_input[i] = input_hop[i];
    }

    first_frame = 0;
}
