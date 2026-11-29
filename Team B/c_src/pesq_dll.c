/* pesq_dll.c -- Pure-C shared library wrapper around official ITU-T P.862 PESQ (pesq 0.0.4)
 * Identical to cypesq.pyx in the Python `pesq` package, callable via Python ctypes!
 */
#include <string.h>
#include "pesq.h"
#include "dsp.h"
#include "pesqio.h"
#include "pesqmain.h"

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

/* mode: 0 = NB_MODE (8000 Hz), 1 = WB_MODE (16000 Hz).
 * Expects ref_data and deg_data scaled to [-32768.0f, 32767.0f] (same as pesq Python pkg). */
EXPORT double pesq_eval_buffer(
    long sample_rate,
    const float *ref_data,
    long length_ref,
    const float *deg_data,
    long length_deg,
    int mode
)
{
    long error_flag = 0;
    char *error_type = "unknown";
    SIGNAL_INFO ref_info, deg_info;
    ERROR_INFO err_info;

    select_rate(sample_rate, &error_flag, &error_type);
    if (error_flag != 0) return -2.0;

    memset(&ref_info, 0, sizeof(ref_info));
    memset(&deg_info, 0, sizeof(deg_info));
    memset(&err_info, 0, sizeof(err_info));

    strcpy(ref_info.path_name, "reference-signal");
    strcpy(ref_info.file_name, "reference-signal");
    ref_info.Nsamples = length_ref;
    ref_info.apply_swap = 0;
    ref_info.input_filter = (mode == 1) ? 2 : 1;
    ref_info.data = (float *)ref_data;

    strcpy(deg_info.path_name, "degrade-signal");
    strcpy(deg_info.file_name, "degrade-signal");
    deg_info.Nsamples = length_deg;
    deg_info.apply_swap = 0;
    deg_info.input_filter = (mode == 1) ? 2 : 1;
    deg_info.data = (float *)deg_data;

    err_info.mode = (mode == 1) ? WB_MODE : NB_MODE;

    pesq_measure(&ref_info, &deg_info, &err_info, &error_flag, &error_type);
    if (error_flag != 0) return (double)error_flag;

    return (double)err_info.mapped_mos;
}
