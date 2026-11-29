"""eval_official_stereoB.py -- Ready-to-Run Official Test Set Evaluator (B-PATH / B-PATH+U).

Use this script as soon as the lecturer releases the official stereoB/ test set folder!
Evaluates BOTH F-PY (Python float reference) and Q-DIG (compiled C Q15/Q31 intrinsics+recip),
computes SNR, dSNR, SegSNR, STOI, PESQ-NB (if installed), SNRq, and Float-Q15 Gaps,
and saves per-clip CSVs + enhanced WAVs in results/Official_Test/.

Example:
    python scripts/eval_official_stereoB.py --stereo-dir path/to/stereoB --clean-dir processed/test/clean --L 64 --mu 0.05
"""
from __future__ import annotations
import argparse
import csv
import ctypes
from pathlib import Path
import subprocess
import tempfile
import numpy as np
import soundfile as sf

from metrics import HAS_PESQ, calc_snr, calc_segsnr, calc_stoi, calc_pesq, calc_snrq

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "c_src" / "nlms_cli.exe"
DLL_PATH = ROOT / "c_src" / "nlms_lib.dll"
FS = 8000


def run_qdig_c(d_q15: np.ndarray, x_q15: np.ndarray, L: int, mu: float, delta: float, leak_shift: int) -> np.ndarray:
    """Run C Q15/Q31 intrinsics+reciprocal (identical to DSK6416 firmware)."""
    if DLL_PATH.exists():
        lib = ctypes.CDLL(str(DLL_PATH))
        lib.nlms_run_buffer.argtypes = [
            ctypes.POINTER(ctypes.c_int16), ctypes.POINTER(ctypes.c_int16),
            ctypes.POINTER(ctypes.c_int16), ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_double, ctypes.c_double,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.nlms_run_buffer.restype = None
        d_arr = np.ascontiguousarray(d_q15, dtype=np.int16)
        x_arr = np.ascontiguousarray(x_q15, dtype=np.int16)
        n = min(len(d_arr), len(x_arr))
        e_arr = np.empty(n, dtype=np.int16)
        lib.nlms_run_buffer(
            d_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            x_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            e_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            int(n), 2, int(L), float(mu), float(delta), int(leak_shift),
            0, 0, 0, None, None,
        )
        return e_arr.astype(np.float64) / 32768.0
    with tempfile.TemporaryDirectory() as tmp:
        tpath = Path(tmp)
        in_raw = tpath / "in.raw"
        out_raw = tpath / "out.raw"
        np.column_stack((d_q15, x_q15)).astype("<i2").tofile(in_raw)
        subprocess.run(
            [
                str(CLI), "--offline", str(in_raw), str(out_raw),
                "--mode", "intr_recip", "--L", str(L),
                "--mu", f"{mu:.8f}", "--delta", f"{delta:.8f}",
                "--leak", str(leak_shift),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        return np.fromfile(out_raw, dtype="<i2").astype(np.float64) / 32768.0


def nlms_fpy(d: np.ndarray, x: np.ndarray, L: int, mu: float, delta: float, leak: float = 0.0):
    w = np.zeros(L, dtype=np.float64)
    xb = np.zeros(L, dtype=np.float64)
    e = np.zeros(len(d), dtype=np.float64)
    P = 0.0
    keep = 1.0 - leak
    for n in range(len(d)):
        P += x[n] * x[n] - xb[-1] * xb[-1]
        xb[1:] = xb[:-1]
        xb[0] = x[n]
        yhat = float(np.dot(w, xb))
        e[n] = d[n] - yhat
        g = mu * e[n] / (delta + max(P, 0.0))
        if leak > 0.0:
            w = keep * w + g * xb
        else:
            w += g * xb
    return e, w


def main():
    ap = argparse.ArgumentParser(description="Evaluate official stereoB/ test set (F-PY and Q-DIG)")
    ap.add_argument("--stereo-dir", required=True, help="Folder containing official stereoB/*.wav (L=primary, R=ref)")
    ap.add_argument("--clean-dir", default=str(ROOT / "processed" / "test" / "clean"), help="Folder containing clean/*.wav")
    ap.add_argument("--out-dir", default=str(ROOT / "results" / "Official_Test"), help="Output directory")
    ap.add_argument("--L", type=int, default=64, help="Filter length (multiple of 4, <= 256)")
    ap.add_argument("--mu", type=float, default=0.05, help="Normalized step size mu~")
    ap.add_argument("--delta", type=float, default=None, help="Regularization delta (default 4*mu)")
    ap.add_argument("--leak-shift", type=int, default=0, help="Leakage shift (0=off, 16=2^-16, 12=2^-12)")
    ap.add_argument("--save-wav", action="store_true", help="Save enhanced WAV files for F-PY and Q-DIG")
    args = ap.parse_args()

    delta = (4.0 * args.mu) if args.delta is None else args.delta
    leak_f = (2.0 ** (-args.leak_shift)) if args.leak_shift > 0 else 0.0

    stereo_dir = Path(args.stereo_dir)
    clean_dir = Path(args.clean_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.save_wav:
        (out_dir / "F-PY").mkdir(parents=True, exist_ok=True)
        (out_dir / "Q-DIG").mkdir(parents=True, exist_ok=True)

    wavs = sorted(stereo_dir.glob("*.wav"))
    assert wavs, f"No WAV files found in {stereo_dir}"
    assert CLI.exists(), f"Missing compiled C CLI: {CLI}"

    rows_fpy = []
    rows_qdig = []

    with tempfile.TemporaryDirectory() as tmp:
        tpath = Path(tmp)
        in_raw = tpath / "in.raw"
        out_raw = tpath / "out.raw"

        for idx, wf in enumerate(wavs, 1):
            cf = clean_dir / wf.name
            if not cf.exists():
                print(f"Warning: clean file missing for {wf.name}, skipping.")
                continue

            st_i16, fs = sf.read(wf, dtype="int16")
            clean, fs_c = sf.read(cf, dtype="float64")
            assert fs == FS and fs_c == FS and st_i16.shape[1] == 2

            n = min(len(clean), len(st_i16))
            clean = clean[:n]
            st_i16 = st_i16[:n]
            d_f = st_i16[:, 0].astype(np.float64) / 32768.0
            x_f = st_i16[:, 1].astype(np.float64) / 32768.0

            # 1. F-PY
            e_fpy, _ = nlms_fpy(d_f, x_f, args.L, args.mu, delta, leak_f)

            # 2. Q-DIG (C Q15/Q31 intrinsics + reciprocal, bit-identical to DSK6416)
            e_qdig = run_qdig_c(st_i16[:, 0], st_i16[:, 1], args.L, args.mu, delta, args.leak_shift)

            if args.save_wav:
                sf.write(out_dir / "F-PY" / wf.name, np.clip(e_fpy, -1, 1), FS, subtype="PCM_16")
                sf.write(out_dir / "Q-DIG" / wf.name, np.clip(e_qdig, -1, 1), FS, subtype="PCM_16")

            s_in = calc_snr(clean, d_f)
            seg_in = calc_segsnr(clean, d_f, FS)
            stoi_in = calc_stoi(clean, d_f, FS)
            pesq_in = calc_pesq(clean, d_f, FS)

            s_f = calc_snr(clean, e_fpy)
            s_q = calc_snr(clean, e_qdig)
            seg_f = calc_segsnr(clean, e_fpy, FS)
            seg_q = calc_segsnr(clean, e_qdig, FS)
            stoi_f = calc_stoi(clean, e_fpy, FS)
            stoi_q = calc_stoi(clean, e_qdig, FS)
            pesq_f = calc_pesq(clean, e_fpy, FS)
            pesq_q = calc_pesq(clean, e_qdig, FS)
            snrq = calc_snrq(e_fpy, e_qdig)

            rows_fpy.append({
                "file": wf.name,
                "SNR_in": s_in, "SNR_out": s_f, "Delta_SNR": s_f - s_in,
                "SegSNR_in": seg_in, "SegSNR_out": seg_f,
                "STOI_in": stoi_in, "STOI_out": stoi_f,
                "PESQ_in": pesq_in, "PESQ_out": pesq_f,
            })
            rows_qdig.append({
                "file": wf.name,
                "SNR_in": s_in, "SNR_out": s_q, "Delta_SNR": s_q - s_in,
                "SegSNR_in": seg_in, "SegSNR_out": seg_q,
                "STOI_in": stoi_in, "STOI_out": stoi_q,
                "PESQ_in": pesq_in, "PESQ_out": pesq_q,
                "SNRq_dB": snrq,
                "Gap_SNR_dB": s_f - s_q,
                "Gap_STOI": stoi_f - stoi_q,
                "Gap_PESQ": pesq_f - pesq_q if HAS_PESQ else float("nan"),
            })

            if idx % 50 == 0:
                print(f"Processed {idx}/{len(wavs)}")

    for fname, rows in [("metrics_F-PY.csv", rows_fpy), ("metrics_Q-DIG.csv", rows_qdig)]:
        with open(out_dir / fname, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    def ms(rows, key):
        a = np.array([r[key] for r in rows], dtype=np.float64)
        return float(np.nanmean(a)), float(np.nanstd(a))

    print("\n=== OFFICIAL TEST SET SUMMARY ===")
    print(f"Clips: {len(rows_fpy)} | L={args.L}, mu={args.mu}, delta={delta}, leak_shift={args.leak_shift}")
    for tag, rows in [("F-PY", rows_fpy), ("Q-DIG", rows_qdig)]:
        print(
            f"  {tag:5s}: SNR_in={ms(rows,'SNR_in')[0]:.2f} -> SNR_out={ms(rows,'SNR_out')[0]:.2f} "
            f"(dSNR={ms(rows,'Delta_SNR')[0]:+.2f} +/- {ms(rows,'Delta_SNR')[1]:.2f} dB) | "
            f"SegSNR={ms(rows,'SegSNR_out')[0]:.2f} dB | STOI={ms(rows,'STOI_out')[0]:.4f} | "
            f"PESQ={ms(rows,'PESQ_out')[0]:.3f}"
        )
    print(
        f"  GAP  : SNRq={ms(rows_qdig,'SNRq_dB')[0]:.2f} dB, "
        f"Gap_SNR={ms(rows_qdig,'Gap_SNR_dB')[0]:+.4f} dB, "
        f"Gap_STOI={ms(rows_qdig,'Gap_STOI')[0]:+.5f}"
    )
    print("Saved CSVs in:", out_dir)


if __name__ == "__main__":
    main()
