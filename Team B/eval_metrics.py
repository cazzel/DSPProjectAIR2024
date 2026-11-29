"""eval_metrics.py -- Skrip Evaluasi Bersama sesuai Panduan Umum Listing 13 (Bagian 6.10).

Dapat dijalankan persis seperti contoh di Panduan Umum:
    python eval_metrics.py processed/test/clean results/Q-DIG/B_PATH_noisy results/Q-DIG/B_PATH Q-DIG results/metrics_QDIG.csv
"""
import sys
import glob
import os
import numpy as np
import pandas as pd
import soundfile as sf
from scipy.signal import correlate

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))
from metrics import calc_pesq, calc_stoi

FS = 8000


def load(p):
    x, fs = sf.read(p, dtype="float64")
    assert fs == FS, p
    return x if x.ndim == 1 else x[:, 0]


def align(ref, x, max_lag=4000):
    """Geser x agar sejajar dengan ref (puncak cross-correlation)."""
    c = correlate(x, ref, mode="full", method="fft")
    mid = len(ref) - 1
    lo_idx = max(0, mid - max_lag)
    hi_idx = min(len(c), mid + max_lag + 1)
    lag = int(np.argmax(c[lo_idx:hi_idx])) - (mid - lo_idx)
    x = x[lag:] if lag > 0 else np.concatenate([np.zeros(-lag), x])
    return x, lag


def snr(s, x):
    return float(10.0 * np.log10(np.sum(s ** 2) / (np.sum((s - x) ** 2) + 1e-12)))


def segsnr(s, x, N=256, H=128, lo=-10.0, hi=35.0):
    """Exact Panduan Umum Listing 13 Eq. (6.3) SegSNR (N=256, H=128)."""
    v = []
    for i in range(0, len(s) - N + 1, H):
        a, e = s[i : i + N], s[i : i + N] - x[i : i + N]
        v.append(np.clip(10.0 * np.log10((np.sum(a ** 2) + 1e-12) / (np.sum(e ** 2) + 1e-12)), lo, hi))
    return float(np.mean(v)) if v else snr(s, x)


def evaluate(clean_dir, noisy_dir, out_dir, tag):
    rows = []
    for cp in sorted(glob.glob(os.path.join(clean_dir, "*.wav"))):
        cid = os.path.splitext(os.path.basename(cp))[0]
        np_path = os.path.join(noisy_dir, cid + ".wav")
        op_path = os.path.join(out_dir, cid + ".wav")
        if not (os.path.exists(np_path) and os.path.exists(op_path)):
            continue
        s, y = load(cp), load(np_path)
        sh, lag = align(y, load(op_path))
        L = min(len(s), len(y), len(sh))
        s, y, sh = s[:L], y[:L], sh[:L]
        rows.append(
            dict(
                clip_id=cid,
                cond=tag,
                lag=lag,
                snr_in=snr(s, y),
                snr_out=snr(s, sh),
                dsnr=snr(s, sh) - snr(s, y),
                segsnr_in=segsnr(s, y),
                segsnr_out=segsnr(s, sh),
                pesq_in=calc_pesq(s, y, FS),
                pesq=calc_pesq(s, sh, FS),
                stoi_in=calc_stoi(s, y, FS),
                stoi=calc_stoi(s, sh, FS),
            )
        )
    df = pd.DataFrame(rows)
    print(df.drop(columns=["clip_id", "cond"]).agg(["mean", "std"]).T)
    return df


if __name__ == "__main__":
    if len(sys.argv) < 6:
        print("Usage: python eval_metrics.py <clean_dir> <noisy_dir> <out_dir> <tag> <out_csv>")
        sys.exit(1)
    clean_d, noisy_d, out_d, tag_s, csv_p = sys.argv[1:6]
    evaluate(clean_d, noisy_d, out_d, tag_s).to_csv(csv_p, index=False)
