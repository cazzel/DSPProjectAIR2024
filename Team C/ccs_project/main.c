
#include <stdint.h>
#include "dsk6416.h"
#include "dsk6416_aic23.h"
#include "dsk6416_led.h"
#include "dsk6416_dip.h"
#include <csl_timer.h>

/* ==============================
   KONFIGURASI AUDIO
   ============================== */

#define NFFT            256
#define HOP             128
#define AUDIO_SAMPLES   8192
#define TOTAL_HOPS      (AUDIO_SAMPLES / HOP)

DSK6416_AIC23_Config config =
    DSK6416_AIC23_DEFAULTCONFIG;

/* ==============================
   BUFFER AUDIO MLP
   ============================== */

static int16_t input_hop[HOP];
static int16_t output_hop[HOP];

/* ==============================
   TIMER DAN PROFILING
   ============================== */

static TIMER_Handle hTimer;

static Uint32 timer_overhead = 0;
static Uint32 rt_cycles_sum = 0;
static Uint32 rt_hop_count = 0;

volatile Uint32 rt_cycles_last = 0;
volatile Uint32 rt_cycles_max = 0;
volatile Uint32 rt_cycles_avg = 0;
volatile Uint32 overrunCount = 0;

volatile Uint32 debug_process_blocks = 0;

/* ==============================
   DEBUG DAN STATUS
   ============================== */

volatile int record_done = 0;
volatile int process_done = 0;
volatile int playback_done = 0;

volatile Uint32 debug_output_sample = 0;

volatile Uint32 debug_input_abs_sum = 0;
volatile Uint32 debug_output_abs_sum = 0;

volatile Uint16 debug_input_peak = 0;
volatile Uint16 debug_output_peak = 0;
volatile int debug_tcc_tx_value = -1;
/* ==============================
   FUNGSI MLP DAN OLA
   ============================== */

void audio_ola_reset(void);

void audio_ola_process_hop(
    const int16_t input_hop[HOP],
    int16_t output_hop[HOP]
);

static void process_hop_profiled(
    const int16_t input[HOP],
    int16_t output[HOP]
);

/* ==============================
   PROFILING PER HOP
   ============================== */

static void process_hop_profiled(
    const int16_t input[HOP],
    int16_t output[HOP]
)
{
    Uint32 t_start;
    Uint32 t_stop;
    Uint32 ticks;
    Uint32 cycles;

    t_start = TIMER_getCount(hTimer);

    audio_ola_process_hop(input, output);

    t_stop = TIMER_getCount(hTimer);

    ticks = t_stop - t_start;

    if (ticks > timer_overhead)
        ticks -= timer_overhead;

    cycles = ticks * 8u;

    rt_cycles_last = cycles;

    if (cycles > rt_cycles_max)
        rt_cycles_max = cycles;

    rt_cycles_sum += cycles;
    rt_hop_count++;

    if (cycles > 16000000u)
        overrunCount++;
}

/* ==============================
   MAIN PROGRAM
   ============================== */

int main(void)
{
    DSK6416_AIC23_CodecHandle hCodec;

    Uint32 t_start;
    Uint32 t_stop;

    int i;
    int last_dip0 = -1;

    /* --------------------------
       1. Inisialisasi DSK, LED, DIP
       -------------------------- */

    DSK6416_init();
    DSK6416_LED_init();
    DSK6416_DIP_init();
    DSK6416_LED_on(0); /* LED 0 ON: DSK init sukses */

    /* --------------------------
       2. Inisialisasi TIMER
       -------------------------- */

    hTimer = TIMER_open(TIMER_DEVANY, 0);

    TIMER_configArgs(
        hTimer,
        0x000002C0,
        0xFFFFFFFF,
        0x00000000
    );

    TIMER_start(hTimer);

    t_start = TIMER_getCount(hTimer);
    t_stop = TIMER_getCount(hTimer);

    timer_overhead = t_stop - t_start;

    /* --------------------------
       3. Inisialisasi CODEC
       -------------------------- */
    hCodec = DSK6416_AIC23_openCodec(0, &config);

    DSK6416_AIC23_setFreq(
        hCodec,
        DSK6416_AIC23_FREQ_8KHZ
    );

    /* Cek DIP 0:
       DIP 0 DOWN = MIC IN (dengan 20 dB boost)
       DIP 0 UP   = LINE IN (default) */
    last_dip0 = DSK6416_DIP_get(0);
    if (last_dip0 == 0)
    {
        DSK6416_AIC23_rset(hCodec, DSK6416_AIC23_ANAPATH, 0x0015);
    }
    else
    {
        DSK6416_AIC23_rset(hCodec, DSK6416_AIC23_ANAPATH, 0x0011);
    }

    DSK6416_LED_on(1); /* LED 1 ON: Codec init sukses */

    /* ==============================
       MULAI REAL-TIME STREAMING
       ============================== */

    /* Reset OLA state */
    audio_ola_reset();

    /* Inisialisasi hop awal */
    for (i = 0; i < HOP; i++)
    {
        output_hop[i] = 0;
    }

    DSK6416_LED_on(2); /* LED 2 ON: Audio Streaming ready */
    record_done = 1;

    while (1)
    {
        int dip0 = DSK6416_DIP_get(0);
        int bypass = (DSK6416_DIP_get(1) == 0); /* DIP 1 DOWN = BYPASS */

        /* Update konfigurasi input jika switch DIP 0 diubah */
        if (dip0 != last_dip0)
        {
            last_dip0 = dip0;
            if (dip0 == 0)
            {
                DSK6416_AIC23_rset(hCodec, DSK6416_AIC23_ANAPATH, 0x0015); /* MIC IN (+20dB) */
            }
            else
            {
                DSK6416_AIC23_rset(hCodec, DSK6416_AIC23_ANAPATH, 0x0011); /* LINE IN */
            }
        }

        /* 1. Stream 128 sampel audio (16 ms) secara sinkron */
        for (i = 0; i < HOP; i++)
        {
            Uint32 sample_in = 0;
            Uint32 sample_out;
            Uint16 s;

            /* Ambil 1 sampel stereo (16-bit L & R): kita ambil kanal kiri */
            while (!DSK6416_AIC23_read(hCodec, &sample_in))
            {
            }
            input_hop[i] = (int16_t)(sample_in & 0xFFFF);

            /* Kirim 1 sampel output sebelumnya ke DAC (duplikasi L & R) */
            s = (Uint16)output_hop[i];
            sample_out = ((Uint32)s << 16) | (Uint32)s;
            while (!DSK6416_AIC23_write(hCodec, sample_out))
            {
            }
        }

        /* 2. Proses hop saat ini dengan STFT -> MLP Mask -> IFFT -> OLA */
        if (bypass)
        {
            /* Mode BYPASS: langsung copy input ke output */
            for (i = 0; i < HOP; i++)
            {
                output_hop[i] = input_hop[i];
            }
            DSK6416_LED_off(1);
        }
        else
        {
            /* Mode ENHANCED: inferensi MLP Mask aktif */
            process_hop_profiled(input_hop, output_hop);
            DSK6416_LED_on(1);
        }

        process_done = 1;
        playback_done = 1;

        /* LED 3 menyala jika overrun terjadi (normalnya OFF karena komputasi ~55 us << 16 ms) */
        if (overrunCount > 0)
        {
            DSK6416_LED_on(3);
        }
        else
        {
            DSK6416_LED_off(3);
        }

        debug_process_blocks++;

        /* LED 0 blink setiap 32 hop (~0.5 detik) menandakan streaming aktif */
        if ((debug_process_blocks & 0x1F) == 0)
        {
            DSK6416_LED_toggle(0);
        }
    }
}
