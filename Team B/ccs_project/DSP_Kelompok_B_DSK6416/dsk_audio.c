#ifndef CHIP_6416
#define CHIP_6416 1
#endif

#include "dsk6416.h"
#include "dsk6416_aic23.h"
#include "dsk6416_led.h"
#include "dsk6416_dip.h"
#include "dsk_audio.h"

/* Konfigurasi AIC23 untuk DSK6416: 16-bit stereo line-in/line-out, codec master. */
static DSK6416_AIC23_Config config = {
    0x0017, 0x0017, 0x00d8, 0x00d8, 0x0011,
    0x0000, 0x0000, 0x0043, 0x0001, 0x0001
};

static DSK6416_AIC23_CodecHandle codec;

static void fail_blink(void)
{
    unsigned n = 0;
    for (;;) {
        led_show(1 << (n & 3));
        n++;
        {
            volatile unsigned d;
            for (d = 0; d < 2000000u; d++) { }
        }
    }
}

void audio_init(int rate_hz)
{
    volatile unsigned d;
    DSK6416_init();
    DSK6416_LED_init();
    DSK6416_DIP_init();
    codec = DSK6416_AIC23_openCodec(0, &config);
    if (codec < 0) {
        fail_blink();
    }
    if (rate_hz == 8000) {
        DSK6416_AIC23_setFreq(codec, DSK6416_AIC23_FREQ_8KHZ);
    }

    /* Switch McBSP data port from 2x16-bit (0x0140) to atomic 1x32-bit (0x00A0)
     * per Panduan Umum Sec 4.6 Listing 3 so Left (bits 31..16) and Right (bits 15..0)
     * can NEVER swap or slip even when CCS JTAG Continuous Refresh is active. */
    {
        extern far MCBSP_Handle DSK6416_AIC23_codecdatahandle;
        MCBSP_Handle hMcbsp = DSK6416_AIC23_codecdatahandle;
        MCBSP_FSETSH(hMcbsp, SPCR, RRST, 0);
        MCBSP_FSETSH(hMcbsp, SPCR, XRST, 0);
        MCBSP_RSETH(hMcbsp, RCR, 0x000000A0u);
        MCBSP_RSETH(hMcbsp, XCR, 0x000000A0u);
        for (d = 0; d < 200u; d++) { }
        MCBSP_FSETSH(hMcbsp, SPCR, RRST, 1);
        MCBSP_FSETSH(hMcbsp, SPCR, XRST, 1);
    }
}

int audio_read(void)
{
    Uint32 v = 0;
    while (!DSK6416_AIC23_read(codec, &v)) { }
    return (int)(short)(v >> 16);
}

void audio_write(int sample)
{
    Uint32 s16 = (Uint32)((Uint16)sample);
    Uint32 v = (s16 << 16) | s16;
    while (!DSK6416_AIC23_write(codec, v)) { }
}

void audio_read_stereo(short *left, short *right)
{
    Uint32 v = 0;
    while (!DSK6416_AIC23_read(codec, &v)) { }
    *left  = (short)(v >> 16);
    *right = (short)(v & 0xFFFFu);
}

void audio_write_stereo(short left, short right)
{
    Uint32 v = (((Uint32)(Uint16)left) << 16) | ((Uint32)(Uint16)right);
    while (!DSK6416_AIC23_write(codec, v)) { }
}

void led_show(int mask)
{
    unsigned i;
    for (i = 0; i < 4; i++) {
        if (mask & (1 << i)) {
            DSK6416_LED_on(i);
        } else {
            DSK6416_LED_off(i);
        }
    }
}

int dip_down(int n)
{
    return DSK6416_DIP_get((Uint32)n) == 0;
}
