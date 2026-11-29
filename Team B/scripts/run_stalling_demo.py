"""run_stalling_demo.py -- Fixed-Point Stalling Ablation (Q15-only vs Q31+Q15).

Demonstrates the classic fixed-point stalling phenomenon (Widrow & Stearns [R2],
Panduan Tabel 3 & Tabel 8):
  - During noise-only convergence (and quiet speech pauses), e[n] shrinks as the
    filter adapts. Once |g * x| < 0.5 LSB in Q15, Q15-only weights STOP updating
    completely ("stalling"), freezing steady-state residual noise 10-25 dB worse
    than Q31+Q15!
  - Storing weights in Q31 (w32) accumulates sub-LSB fractional updates across
    samples so adaptation continues down to the Q15 noise floor.
"""
from pathlib import Path
import csv
import numpy as np
from scipy.signal import lfilter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from run_experiments import run_c_cli, H_SHORT

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "Full_Experiments"
OUT.mkdir(parents=True, exist_ok=True)
FS = 8000


def main():
    rng = np.random.default_rng(77)
    N = 24000  # 3 seconds @ 8 kHz
    # White Gaussian noise reference at -18 dBFS RMS (typical -6 dBFS peak headroom)
    noise = rng.normal(0.0, 0.10, size=N)
    d = lfilter(H_SHORT, [1.0], noise)
    x = noise

    d_q15 = np.clip(np.rint(d * 32768.0), -32768, 32767).astype(np.int16)
    x_q15 = np.clip(np.rint(x * 32768.0), -32768, 32767).astype(np.int16)
    d_f = d_q15.astype(np.float64) / 32768.0
    p_in = float(np.mean(d_f[N // 2 :] ** 2))

    mus = [0.005, 0.01, 0.02, 0.05, 0.1, 0.3]
    rows = []
    print("=== STALLING ABLATION (Noise-Only Steady-State Suppression, L=64, delta=4*mu) ===")
    for mu in mus:
        delta = 4.0 * mu
        e31, _, w31 = run_c_cli(d_q15, x_q15, mode="plain", L=64, mu=mu, delta=delta, return_weights=True)
        e15, _, w15 = run_c_cli(d_q15, x_q15, mode="q15only", L=64, mu=mu, delta=delta, return_weights=True)
        e31_f = e31.astype(np.float64) / 32768.0
        e15_f = e15.astype(np.float64) / 32768.0

        # Steady-state noise suppression (last 1.5 s)
        erle_31 = float(10.0 * np.log10((p_in + 1e-15) / (np.mean(e31_f[N // 2 :] ** 2) + 1e-15)))
        erle_15 = float(10.0 * np.log10((p_in + 1e-15) / (np.mean(e15_f[N // 2 :] ** 2) + 1e-15)))

        h_pad = np.zeros(64)
        h_pad[: len(H_SHORT)] = H_SHORT
        werr_31 = float(20.0 * np.log10((np.linalg.norm(w31 - h_pad) + 1e-12) / np.linalg.norm(h_pad)))
        werr_15 = float(20.0 * np.log10((np.linalg.norm(w15 - h_pad) + 1e-12) / np.linalg.norm(h_pad)))

        rows.append({
            "mu": mu,
            "delta": delta,
            "Q31_Q15_ERLE_dB": erle_31,
            "Q15_only_ERLE_dB": erle_15,
            "Stalling_Loss_dB": erle_31 - erle_15,
            "Q31_weight_err_dB": werr_31,
            "Q15_weight_err_dB": werr_15,
        })
        print(
            f"  mu={mu:5.3f}: Q31+Q15 ERLE={erle_31:5.2f} dB (w_err={werr_31:6.2f} dB) | "
            f"Q15-only ERLE={erle_15:5.2f} dB (w_err={werr_15:6.2f} dB) | Stalling Loss={erle_31 - erle_15:+5.2f} dB"
        )

    csv_path = OUT / "exp4b_stalling_noise_only.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    plt.figure(figsize=(8, 4.5))
    xp = np.arange(len(mus))
    plt.plot(xp, [r["Q31_Q15_ERLE_dB"] for r in rows], "o-", linewidth=2, label="Q31 storage + Q15 filter")
    plt.plot(xp, [r["Q15_only_ERLE_dB"] for r in rows], "s--", linewidth=2, label="Q15-only weights (stalled)")
    plt.xticks(xp, [str(m) for m in mus])
    plt.xlabel("Step Size mu~ (delta = 4*mu~)")
    plt.ylabel("Steady-State Noise Cancellation ERLE (dB)")
    plt.title("Fixed-Point Stalling Ablation: Q31+Q15 vs Q15-Only Weights (L=64)")
    plt.grid(True, alpha=0.35)
    plt.legend()
    plt.tight_layout()
    plt.savefig(OUT / "plot_exp4b_stalling_proof.png", dpi=150)
    plt.close()
    print("Saved:", csv_path)


if __name__ == "__main__":
    main()
