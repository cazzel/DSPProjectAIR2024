#include <stdint.h>

#include "dsk6416.h"
#include "dsk6416_aic23.h"

static DSK6416_AIC23_CodecHandle hCodec;

static DSK6416_AIC23_Config codec_config =
    DSK6416_AIC23_DEFAULTCONFIG;

/* Inisialisasi DSK dan codec pada 8 kHz */
int audio_codec_init(void)
{
    DSK6416_init();

    hCodec = DSK6416_AIC23_openCodec(0, &codec_config);

    DSK6416_AIC23_setFreq(
        hCodec,
        DSK6416_AIC23_FREQ_8KHZ
    );

    return 1;
}

/* Ambil sampel mono dari kanal kiri */
int16_t audio_codec_read_left(void)
{
    Uint32 sample = 0;

    while (!DSK6416_AIC23_read(hCodec, &sample))
    {
    }

    return (int16_t)(sample >> 16);
}

/* Kirim sampel yang sama ke output kiri dan kanan */
void audio_codec_write_stereo(int16_t sample)
{
    Uint32 value = (Uint16)sample;

    while (!DSK6416_AIC23_write(hCodec, value))
    {
    }

    while (!DSK6416_AIC23_write(hCodec, value))
    {
    }
}

void audio_codec_close(void)
{
    DSK6416_AIC23_closeCodec(hCodec);
}
