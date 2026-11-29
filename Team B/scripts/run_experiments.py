"""run_experiments.py -- Complete Experimental Suite for Kelompok B (Panduan Tabel 5, 6, 7, 8).

Uses the compiled hardware-ready C binary (c_src/nlms_cli.exe, HOP=128, LMAX=256)
for fast, exact Q15/Q31 & Float block evaluations, plus Python float reference.

Produces all CSV tables and publication-quality PNG plots in results/Full_Experiments/.
"""
from __future__ import annotations
from pathlib import Path
import csv
import ctypes
import re
import subprocess
import tempfile
import time
import numpy as np
import soundfile as sf
from scipy.signal import lfilter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from metrics import (
    HAS_PESQ,
    HAS_PYSTOI,
    calc_snr,
    calc_segsnr,
    calc_stoi,
    calc_pesq,
    calc_snrq,
    calc_convergence_metrics,
)

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "c_src" / "nlms_cli.exe"
DLL_PATH = ROOT / "c_src" / "nlms_lib.dll"

_MODE_MAP = {"plain": 0, "intr": 1, "intr_recip": 2, "q15only": 3, "float": 4}
_NLMS_DLL = None

def _get_dll():
    global _NLMS_DLL
    if _NLMS_DLL is None and DLL_PATH.exists():
        lib = ctypes.CDLL(str(DLL_PATH))
        lib.nlms_run_buffer.argtypes = [
            ctypes.POINTER(ctypes.c_int16),
            ctypes.POINTER(ctypes.c_int16),
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.nlms_run_buffer.restype = None
        _NLMS_DLL = lib
    return _NLMS_DLL
VAL_DIR = ROOT / "processed" / "validation" / "stereoB"
TEST_CLEAN_DIR = ROOT / "processed" / "test" / "clean"
TEST_NOISY_DIR = ROOT / "processed" / "test" / "noisy"
TEST_NOISE_DIR = ROOT / "processed" / "test" / "noise"
OUT = ROOT / "results" / "Full_Experiments"
OUT.mkdir(parents=True, exist_ok=True)

FS = 8000
H_SHORT = np.array([0.0, 0.75, 0.35, 0.18, 0.08], dtype=np.float64)

# Realistic longer acoustic paths for multi-path validation & robustness (Panduan Sec 3.2)
def make_decaying_path(delay: int, length: int, decay: float = 0.86, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    h = np.zeros(length, dtype=np.float64)
    n_active = length - delay
    if n_active > 0:
        env = decay ** np.arange(n_active)
        signs = rng.choice([-1.0, 1.0], size=n_active)
        signs[0] = 1.0
        raw = signs * env
        # Normalize L2 norm to 1.0 so input SNR stays comparable to original noisy speech
        raw /= np.linalg.norm(raw) + 1e-12
        # Also ensure max|h_i| < 0.85 so Q15 weights never saturate
        if np.max(np.abs(raw)) > 0.85:
            raw *= 0.85 / np.max(np.abs(raw))
        h[delay:] = raw
    return h


H_MED = make_decaying_path(delay=3, length=24, decay=0.84, seed=11)
H_LONG = make_decaying_path(delay=5, length=48, decay=0.90, seed=23)


def run_c_cli(
    d_q15: np.ndarray,
    x_q15: np.ndarray,
    mode: str = "plain",
    L: int = 64,
    mu: float = 0.05,
    delta: float = 0.20,
    leak: int = 0,
    delay: int = 0,
    lms: int = 0,
    dc: int = 0,
    tmpdir: Path | None = None,
    return_weights: bool = False,
):
    """Run compiled C NLMS via fast ctypes DLL (exact same code as nlms_cli.exe & DSK6416)."""
    lib = _get_dll()
    if lib is not None:
        d_arr = np.ascontiguousarray(d_q15, dtype=np.int16)
        x_arr = np.ascontiguousarray(x_q15, dtype=np.int16)
        n = min(len(d_arr), len(x_arr))
        e_arr = np.empty(n, dtype=np.int16)
        w_arr = np.empty(L, dtype=np.float64) if return_weights else None
        st_arr = np.zeros(4, dtype=np.uint32)

        lib.nlms_run_buffer(
            d_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            x_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            e_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            int(n),
            int(_MODE_MAP[mode]),
            int(L),
            float(mu),
            float(delta),
            int(leak),
            int(delay),
            int(lms),
            int(dc),
            w_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double)) if return_weights else None,
            st_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
        )
        stats = {
            "sat_e": int(st_arr[0]),
            "sat_g": int(st_arr[1]),
            "sat_acc": int(st_arr[2]),
            "max_P": int(st_arr[3]),
        }
        if return_weights:
            return e_arr, stats, w_arr
        return e_arr, stats

    own_tmp = tmpdir is None
    if own_tmp:
        _td = tempfile.TemporaryDirectory()
        tpath = Path(_td.name)
    else:
        tpath = tmpdir

    in_raw = tpath / "in.raw"
    out_raw = tpath / "out.raw"
    w_csv = tpath / "w.csv"
    stereo = np.column_stack((d_q15, x_q15)).astype("<i2")
    stereo.tofile(in_raw)

    cmd = [
        str(CLI), "--offline", str(in_raw), str(out_raw),
        "--mode", mode,
        "--L", str(L),
        "--mu", f"{mu:.8f}",
        "--delta", f"{delta:.8f}",
        "--leak", str(leak),
        "--delay", str(delay),
        "--lms", str(lms),
        "--dc", str(dc),
    ]
    if return_weights:
        cmd.extend(["--weights", str(w_csv)])

    res = subprocess.run(cmd, check=True, capture_output=True, text=True)
    e_q15 = np.fromfile(out_raw, dtype="<i2")

    stats = {}
    for k in ("sat_e", "sat_g", "sat_acc", "max_P"):
        m = re.search(rf"{k}=(\d+)", res.stdout)
        if m:
            stats[k] = int(m.group(1))

    weights = None
    if return_weights and w_csv.exists():
        weights = np.loadtxt(w_csv, dtype=np.float64)

    if own_tmp:
        _td.cleanup()

    if return_weights:
        return e_q15, stats, weights
    return e_q15, stats


def nlms_python_float(d: np.ndarray, x: np.ndarray, L: int = 64, mu: float = 0.05,
                      delta: float = 0.20, leak: float = 0.0, use_lms: bool = False):
    """Panduan Listing B4 Python float reference."""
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
        en = d[n] - yhat
        e[n] = en
        g = (mu * en) if use_lms else (mu * en / (delta + max(P, 0.0)))
        if leak > 0.0:
            w = keep * w + g * xb
        else:
            w += g * xb
    return e, w


def load_val_clips(max_clips: int | None = None):
    files = sorted(VAL_DIR.glob("*.wav"))
    assert files, f"No validation wav files in {VAL_DIR}"
    if max_clips is not None and len(files) > max_clips:
        idx = np.linspace(0, len(files) - 1, max_clips, dtype=int)
        files = [files[i] for i in idx]
    clips = []
    for f in files:
        st_i16, fs = sf.read(f, dtype="int16")
        assert fs == FS and st_i16.shape[1] == 2
        d_f = st_i16[:, 0].astype(np.float64) / 32768.0
        x_f = st_i16[:, 1].astype(np.float64) / 32768.0
        clean = d_f - lfilter(H_SHORT, [1.0], x_f)
        clips.append((f.name, st_i16[:, 0], st_i16[:, 1], d_f, x_f, clean))
    return clips


def synth_pair_from_clean_noise(clean: np.ndarray, noise: np.ndarray, h: np.ndarray,
                                target_peak: float = 0.5,
                                ref_snr_db: float | None = None,
                                leak_db: float | None = None,
                                rng: np.random.Generator | None = None):
    """Build stereo (d, x) Q15 pair + scaled clean target for robustness/path tests."""
    if rng is None:
        rng = np.random.default_rng(0)
    filt_noise = lfilter(h, [1.0], noise)
    d = clean + filt_noise
    x = noise.copy()

    if ref_snr_db is not None:
        p_x = np.mean(x ** 2) + 1e-12
        p_u = p_x / (10.0 ** (ref_snr_db / 10.0))
        u = rng.normal(0.0, np.sqrt(p_u), size=len(x))
        x = x + u

    if leak_db is not None:
        # Speech leakage into reference channel at leak_db relative to clean speech
        alpha = 10.0 ** (leak_db / 20.0)
        x = x + alpha * clean

    peak = max(np.max(np.abs(d)), np.max(np.abs(x)), 1e-12)
    gain = min(1.0, target_peak / peak)
    d_sc = d * gain
    x_sc = x * gain
    c_sc = clean * gain
    d_q15 = np.clip(np.rint(d_sc * 32768.0), -32768, 32767).astype(np.int16)
    x_q15 = np.clip(np.rint(x_sc * 32768.0), -32768, 32767).astype(np.int16)
    return d_q15, x_q15, c_sc


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def exp1_grid_search(clips_20, tmpdir: Path):
    """Exp 1: 30-config grid search (L x mu) on H_short (5-tap) & H_med (24-tap)."""
    print("\n[EXP 1] 30-config NLMS Grid Search (SNR, SegSNR, STOI) on H_short & H_med...")
    Ls = [16, 32, 64, 128, 256]
    mus = [0.005, 0.01, 0.02, 0.05, 0.1, 0.3]

    # Prepare H_med versions of the same 20 clips
    med_clips = []
    for name, _, _, _, x_f, clean in clips_20:
        d_q, x_q, c_sc = synth_pair_from_clean_noise(clean, x_f, H_MED, target_peak=0.5)
        med_clips.append((name, d_q, x_q, d_q.astype(np.float64) / 32768.0, c_sc))

    for tag, dataset in [
        ("H_short_5tap", [(c[0], c[1], c[2], c[3], c[5]) for c in clips_20]),
        ("H_med_24tap", med_clips),
    ]:
        rows = []
        for L in Ls:
            for mu in mus:
                delta = 4.0 * mu
                in_snrs, out_snrs, d_snrs = [], [], []
                in_segs, out_segs = [], []
                in_stois, out_stois = [], []
                pesqs = []
                for _, d_q, x_q, d_f, clean in dataset:
                    e_q, _ = run_c_cli(d_q, x_q, mode="plain", L=L, mu=mu, delta=delta, tmpdir=tmpdir)
                    e_f = e_q.astype(np.float64) / 32768.0
                    s_in = calc_snr(clean, d_f)
                    s_out = calc_snr(clean, e_f)
                    in_snrs.append(s_in)
                    out_snrs.append(s_out)
                    d_snrs.append(s_out - s_in)
                    in_segs.append(calc_segsnr(clean, d_f, FS))
                    out_segs.append(calc_segsnr(clean, e_f, FS))
                    in_stois.append(calc_stoi(clean, d_f, FS))
                    out_stois.append(calc_stoi(clean, e_f, FS))
                    if HAS_PESQ:
                        pesqs.append(calc_pesq(clean, e_f, FS))

                rows.append({
                    "path": tag,
                    "L": L,
                    "mu": mu,
                    "delta": delta,
                    "SNR_in_dB": float(np.mean(in_snrs)),
                    "SNR_out_dB": float(np.mean(out_snrs)),
                    "Delta_SNR_dB": float(np.mean(d_snrs)),
                    "SegSNR_in_dB": float(np.mean(in_segs)),
                    "SegSNR_out_dB": float(np.mean(out_segs)),
                    "Delta_SegSNR_dB": float(np.mean(out_segs) - np.mean(in_segs)),
                    "STOI_in": float(np.nanmean(in_stois)),
                    "STOI_out": float(np.nanmean(out_stois)),
                    "Delta_STOI": float(np.nanmean(out_stois) - np.nanmean(in_stois)),
                    "PESQ_out": float(np.nanmean(pesqs)) if pesqs else float("nan"),
                })

        rows_sorted = sorted(rows, key=lambda r: r["Delta_SNR_dB"], reverse=True)
        write_csv(OUT / f"exp1_grid_{tag}.csv", rows_sorted)
        best = rows_sorted[0]
        print(
            f"  {tag}: Best -> L={best['L']}, mu={best['mu']}, "
            f"dSNR={best['Delta_SNR_dB']:+.2f} dB, SegSNR={best['SegSNR_out_dB']:.2f} dB, "
            f"STOI={best['STOI_out']:.4f} (in={best['STOI_in']:.4f})"
        )

        # Plot heatmap of Delta SNR & STOI for this path
        grid_snr = np.zeros((len(Ls), len(mus)))
        grid_stoi = np.zeros((len(Ls), len(mus)))
        for r in rows:
            i = Ls.index(r["L"])
            j = mus.index(r["mu"])
            grid_snr[i, j] = r["Delta_SNR_dB"]
            grid_stoi[i, j] = r["STOI_out"]

        fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
        for ax, mat, title, fmt in [
            (axes[0], grid_snr, f"{tag}: Delta SNR (dB)", ".2f"),
            (axes[1], grid_stoi, f"{tag}: Output STOI", ".3f"),
        ]:
            im = ax.imshow(mat, aspect="auto", cmap="viridis")
            ax.set_xticks(range(len(mus)))
            ax.set_xticklabels([str(m) for m in mus])
            ax.set_yticks(range(len(Ls)))
            ax.set_yticklabels([str(l) for l in Ls])
            ax.set_xlabel("Step size mu~")
            ax.set_ylabel("Filter length L")
            ax.set_title(title)
            for i in range(len(Ls)):
                for j in range(len(mus)):
                    ax.text(j, i, format(mat[i, j], fmt), ha="center", va="center",
                            color="white" if mat[i, j] < np.mean(mat) else "black", fontsize=8)
            fig.colorbar(im, ax=ax)
        plt.tight_layout()
        plt.savefig(OUT / f"plot_exp1_grid_{tag}.png", dpi=150)
        plt.close()


def exp2_3_4_ablations(clips_30, tmpdir: Path):
    """Exp 2 (LMS vs NLMS vs Leaky), Exp 3 (Delta sweep), Exp 4 (Q15-only vs Q31 stalling)."""
    print("\n[EXP 2] Algorithm Comparison: LMS vs NLMS vs Leaky NLMS (30 clips, L=64)...")
    # Estimate validation Px for LMS stability bound (Eq. 2.5: 0 < mu < 2 / (L * Px))
    Px_vals = [float(np.mean(c[4] ** 2)) for c in clips_30]
    Px_mean = float(np.mean(Px_vals))
    L_cmp = 64
    mu_lms_max = 2.0 / (L_cmp * Px_mean + 1e-12)
    # Choose safe LMS mu (well below 2/(L*Px) and fits Q15 < 1.0)
    mu_lms_safe = min(0.25, 0.1 * mu_lms_max)
    print(f"  Validation mean Px = {Px_mean:.5f}, Eq(2.5) bound 2/(L*Px) = {mu_lms_max:.3f}, chosen LMS mu = {mu_lms_safe:.4f}")

    configs = [
        ("LMS (mu=0.05)",        dict(mode="plain", L=L_cmp, mu=0.05, delta=0.20, leak=0,  lms=1)),
        (f"LMS (mu={mu_lms_safe:.2f})", dict(mode="plain", L=L_cmp, mu=mu_lms_safe, delta=0.20, leak=0, lms=1)),
        ("NLMS (leak=off)",      dict(mode="plain", L=L_cmp, mu=0.05, delta=0.20, leak=0,  lms=0)),
        ("Leaky NLMS (2^-16)",   dict(mode="plain", L=L_cmp, mu=0.05, delta=0.20, leak=16, lms=0)),
        ("Leaky NLMS (2^-12)",   dict(mode="plain", L=L_cmp, mu=0.05, delta=0.20, leak=12, lms=0)),
    ]
    rows_alg = []
    for label, cfg in configs:
        d_snrs, segs, stois = [], [], []
        for _, d_q, x_q, d_f, _, clean in clips_30:
            e_q, _ = run_c_cli(d_q, x_q, tmpdir=tmpdir, **cfg)
            e_f = e_q.astype(np.float64) / 32768.0
            d_snrs.append(calc_snr(clean, e_f) - calc_snr(clean, d_f))
            segs.append(calc_segsnr(clean, e_f, FS))
            stois.append(calc_stoi(clean, e_f, FS))
        row = {
            "Algorithm": label,
            "L": cfg["L"],
            "mu": cfg["mu"],
            "leak_shift": cfg["leak"],
            "Delta_SNR_mean_dB": float(np.mean(d_snrs)),
            "Delta_SNR_std_dB": float(np.std(d_snrs)),
            "SegSNR_out_dB": float(np.mean(segs)),
            "STOI_out": float(np.nanmean(stois)),
        }
        rows_alg.append(row)
        print(f"  {label:22s}: dSNR={row['Delta_SNR_mean_dB']:+6.2f} +/- {row['Delta_SNR_std_dB']:.2f} dB, SegSNR={row['SegSNR_out_dB']:.2f} dB, STOI={row['STOI_out']:.4f}")
    write_csv(OUT / "exp2_algorithm_comparison.csv", rows_alg)

    print("\n[EXP 3] Regularization Delta Sweep (delta = 1*mu, 4*mu, 16*mu)...")
    rows_dlt = []
    for mult in [1.0, 4.0, 16.0]:
        mu = 0.05
        delta = mult * mu
        d_snrs, segs, stois, sat_gs = [], [], [], []
        for _, d_q, x_q, d_f, _, clean in clips_30:
            e_q, stats = run_c_cli(d_q, x_q, mode="plain", L=L_cmp, mu=mu, delta=delta, tmpdir=tmpdir)
            e_f = e_q.astype(np.float64) / 32768.0
            d_snrs.append(calc_snr(clean, e_f) - calc_snr(clean, d_f))
            segs.append(calc_segsnr(clean, e_f, FS))
            stois.append(calc_stoi(clean, e_f, FS))
            sat_gs.append(stats.get("sat_g", 0))
        row = {
            "delta_mult": f"{int(mult)}*mu",
            "mu": mu,
            "delta": delta,
            "Delta_SNR_mean_dB": float(np.mean(d_snrs)),
            "SegSNR_out_dB": float(np.mean(segs)),
            "STOI_out": float(np.nanmean(stois)),
            "sat_g_total": int(sum(sat_gs)),
        }
        rows_dlt.append(row)
        print(f"  delta={row['delta_mult']:5s} ({delta:.2f}): dSNR={row['Delta_SNR_mean_dB']:+6.2f} dB, SegSNR={row['SegSNR_out_dB']:.2f} dB, STOI={row['STOI_out']:.4f}")
    write_csv(OUT / "exp3_delta_sweep.csv", rows_dlt)

    print("\n[EXP 4] Weight Precision Ablation: Q15-only vs Q31+Q15 (Stalling Proof)...")
    mus = [0.005, 0.01, 0.02, 0.05, 0.1, 0.3]
    rows_abl = []
    for mu in mus:
        delta = 4.0 * mu
        ds_q31, ds_q15, st_q31, st_q15 = [], [], [], []
        for _, d_q, x_q, d_f, _, clean in clips_30:
            e31, _ = run_c_cli(d_q, x_q, mode="plain", L=64, mu=mu, delta=delta, tmpdir=tmpdir)
            e15, _ = run_c_cli(d_q, x_q, mode="q15only", L=64, mu=mu, delta=delta, tmpdir=tmpdir)
            e31_f = e31.astype(np.float64) / 32768.0
            e15_f = e15.astype(np.float64) / 32768.0
            s_in = calc_snr(clean, d_f)
            ds_q31.append(calc_snr(clean, e31_f) - s_in)
            ds_q15.append(calc_snr(clean, e15_f) - s_in)
            st_q31.append(calc_stoi(clean, e31_f, FS))
            st_q15.append(calc_stoi(clean, e15_f, FS))
        row = {
            "mu": mu,
            "Q31_Q15_Delta_SNR_dB": float(np.mean(ds_q31)),
            "Q15_only_Delta_SNR_dB": float(np.mean(ds_q15)),
            "Stalling_Loss_dB": float(np.mean(ds_q31) - np.mean(ds_q15)),
            "Q31_Q15_STOI": float(np.nanmean(st_q31)),
            "Q15_only_STOI": float(np.nanmean(st_q15)),
        }
        rows_abl.append(row)
        print(
            f"  mu={mu:5.3f}: Q31+Q15 dSNR={row['Q31_Q15_Delta_SNR_dB']:+6.2f} dB vs "
            f"Q15-only={row['Q15_only_Delta_SNR_dB']:+6.2f} dB (loss={row['Stalling_Loss_dB']:+.2f} dB)"
        )
    write_csv(OUT / "exp4_ablation_q15only_vs_q31.csv", rows_abl)

    # Plot ablation
    plt.figure(figsize=(8, 4.5))
    x_pos = np.arange(len(mus))
    plt.plot(x_pos, [r["Q31_Q15_Delta_SNR_dB"] for r in rows_abl], "o-", linewidth=2, label="Q31 storage + Q15 filter")
    plt.plot(x_pos, [r["Q15_only_Delta_SNR_dB"] for r in rows_abl], "s--", linewidth=2, label="Q15-only weights (stalling)")
    plt.xticks(x_pos, [str(m) for m in mus])
    plt.xlabel("Normalized Step Size mu~")
    plt.ylabel("Mean Delta SNR (dB)")
    plt.title("Fixed-Point Weight Precision Ablation (L=64, 30 Validation Clips)")
    plt.grid(True, alpha=0.35)
    plt.legend()
    plt.tight_layout()
    plt.savefig(OUT / "plot_exp4_stalling_ablation.png", dpi=150)
    plt.close()


def exp5_full_200_validation(clips_200, tmpdir: Path):
    """Exp 5: Full 200-clip validation comparing Float vs C-Plain vs C-Intr vs C-Intr-Recip."""
    print("\n[EXP 5] Full 200-clip Validation & Float-Q15 Gap Analysis (L=16 & L=64)...")
    summary_rows = []
    for L in [16, 64]:
        mu, delta = 0.05, 0.20
        per_clip_rows = []
        tot_sat_e = tot_sat_g = tot_sat_acc = 0
        max_plain_intr_diff = 0

        for name, d_q, x_q, d_f, x_f, clean in clips_200:
            e_flt_q, _ = run_c_cli(d_q, x_q, mode="float", L=L, mu=mu, delta=delta, tmpdir=tmpdir)
            e_pln_q, st_p = run_c_cli(d_q, x_q, mode="plain", L=L, mu=mu, delta=delta, tmpdir=tmpdir)
            e_int_q, _ = run_c_cli(d_q, x_q, mode="intr", L=L, mu=mu, delta=delta, tmpdir=tmpdir)
            e_rcp_q, _ = run_c_cli(d_q, x_q, mode="intr_recip", L=L, mu=mu, delta=delta, tmpdir=tmpdir)

            diff_pi = int(np.max(np.abs(e_pln_q.astype(np.int32) - e_int_q.astype(np.int32))))
            if diff_pi > max_plain_intr_diff:
                max_plain_intr_diff = diff_pi

            tot_sat_e += st_p.get("sat_e", 0)
            tot_sat_g += st_p.get("sat_g", 0)
            tot_sat_acc += st_p.get("sat_acc", 0)

            e_flt = e_flt_q.astype(np.float64) / 32768.0
            e_pln = e_pln_q.astype(np.float64) / 32768.0
            e_rcp = e_rcp_q.astype(np.float64) / 32768.0

            s_in = calc_snr(clean, d_f)
            s_flt = calc_snr(clean, e_flt)
            s_pln = calc_snr(clean, e_pln)
            s_rcp = calc_snr(clean, e_rcp)

            seg_in = calc_segsnr(clean, d_f, FS)
            seg_flt = calc_segsnr(clean, e_flt, FS)
            seg_pln = calc_segsnr(clean, e_pln, FS)
            seg_rcp = calc_segsnr(clean, e_rcp, FS)

            stoi_in = calc_stoi(clean, d_f, FS)
            stoi_flt = calc_stoi(clean, e_flt, FS)
            stoi_pln = calc_stoi(clean, e_pln, FS)
            stoi_rcp = calc_stoi(clean, e_rcp, FS)

            snrq_pln = calc_snrq(e_flt, e_pln)
            snrq_rcp = calc_snrq(e_flt, e_rcp)

            per_clip_rows.append({
                "file": name,
                "SNR_in": s_in,
                "SNR_float": s_flt,
                "SNR_q15_plain": s_pln,
                "SNR_q15_recip": s_rcp,
                "dSNR_float": s_flt - s_in,
                "dSNR_q15_plain": s_pln - s_in,
                "dSNR_q15_recip": s_rcp - s_in,
                "SegSNR_in": seg_in,
                "SegSNR_float": seg_flt,
                "SegSNR_q15_plain": seg_pln,
                "SegSNR_q15_recip": seg_rcp,
                "STOI_in": stoi_in,
                "STOI_float": stoi_flt,
                "STOI_q15_plain": stoi_pln,
                "STOI_q15_recip": stoi_rcp,
                "SNRq_plain_dB": snrq_pln,
                "SNRq_recip_dB": snrq_rcp,
                "plain_vs_intr_maxdiff_lsb": diff_pi,
            })

        write_csv(OUT / f"exp5_val200_L{L}.csv", per_clip_rows)

        def mean_std(key):
            arr = np.array([r[key] for r in per_clip_rows], dtype=np.float64)
            return float(np.nanmean(arr)), float(np.nanstd(arr))

        s_in_m, _ = mean_std("SNR_in")
        ds_f_m, ds_f_s = mean_std("dSNR_float")
        ds_p_m, ds_p_s = mean_std("dSNR_q15_plain")
        ds_r_m, ds_r_s = mean_std("dSNR_q15_recip")
        seg_in_m, _ = mean_std("SegSNR_in")
        seg_f_m, _ = mean_std("SegSNR_float")
        seg_p_m, _ = mean_std("SegSNR_q15_plain")
        seg_r_m, _ = mean_std("SegSNR_q15_recip")
        st_in_m, _ = mean_std("STOI_in")
        st_f_m, _ = mean_std("STOI_float")
        st_p_m, _ = mean_std("STOI_q15_plain")
        st_r_m, _ = mean_std("STOI_q15_recip")
        snrq_p_m, _ = mean_std("SNRq_plain_dB")
        snrq_r_m, _ = mean_std("SNRq_recip_dB")

        summary_rows.append({
            "L": L,
            "SNR_in_dB": s_in_m,
            "dSNR_float_dB": ds_f_m,
            "dSNR_q15_plain_dB": ds_p_m,
            "dSNR_q15_recip_dB": ds_r_m,
            "Gap_dSNR_plain_dB": ds_f_m - ds_p_m,
            "Gap_dSNR_recip_dB": ds_f_m - ds_r_m,
            "SegSNR_in_dB": seg_in_m,
            "SegSNR_float_dB": seg_f_m,
            "SegSNR_q15_plain_dB": seg_p_m,
            "SegSNR_q15_recip_dB": seg_r_m,
            "STOI_in": st_in_m,
            "STOI_float": st_f_m,
            "STOI_q15_plain": st_p_m,
            "STOI_q15_recip": st_r_m,
            "Gap_STOI_recip": st_f_m - st_r_m,
            "SNRq_plain_dB": snrq_p_m,
            "SNRq_recip_dB": snrq_r_m,
            "max_plain_intr_diff_lsb": max_plain_intr_diff,
            "tot_sat_e": tot_sat_e,
            "tot_sat_g": tot_sat_g,
            "tot_sat_acc": tot_sat_acc,
        })
        print(
            f"  L={L:2d} (200 clips): SNR_in={s_in_m:.2f} | "
            f"dSNR Float={ds_f_m:+.2f}+/-{ds_f_s:.2f}, Plain={ds_p_m:+.2f}, Recip={ds_r_m:+.2f} dB | "
            f"SegSNR {seg_in_m:.2f}->{seg_r_m:.2f} dB | STOI {st_in_m:.4f}->{st_r_m:.4f} | "
            f"SNRq(plain)={snrq_p_m:.2f} dB, SNRq(recip)={snrq_r_m:.2f} dB | "
            f"plain-vs-intr maxdiff={max_plain_intr_diff} LSB | sat(e,g,acc)=({tot_sat_e},{tot_sat_g},{tot_sat_acc})"
        )
    write_csv(OUT / "exp5_val200_summary.csv", summary_rows)


def exp6_b_oracle_testset(tmpdir: Path):
    """Exp 6: Official VoiceBank-DEMAND 824-clip B-ORACLE sanity check (Panduan Tabel 2)."""
    print("\n[EXP 6] B-ORACLE Sanity Check on ALL 824 VoiceBank-DEMAND test clips (L=64, mu=0.05)...")
    clean_files = sorted(TEST_CLEAN_DIR.glob("*.wav"))
    if not clean_files:
        print("  Skipped: processed/test/clean not found.")
        return

    rows = []
    for i, cf in enumerate(clean_files, 1):
        nf = TEST_NOISY_DIR / cf.name
        vf = TEST_NOISE_DIR / cf.name
        c_f, fs = sf.read(cf, dtype="float64")
        d_i16, _ = sf.read(nf, dtype="int16")
        x_i16, _ = sf.read(vf, dtype="int16")
        assert fs == FS
        n = min(len(c_f), len(d_i16), len(x_i16))
        c_f, d_i16, x_i16 = c_f[:n], d_i16[:n], x_i16[:n]
        d_f = d_i16.astype(np.float64) / 32768.0

        e_flt_q, _ = run_c_cli(d_i16, x_i16, mode="float", L=64, mu=0.05, delta=0.20, tmpdir=tmpdir)
        e_q15_q, _ = run_c_cli(d_i16, x_i16, mode="intr_recip", L=64, mu=0.05, delta=0.20, tmpdir=tmpdir)
        e_flt = e_flt_q.astype(np.float64) / 32768.0
        e_q15 = e_q15_q.astype(np.float64) / 32768.0

        s_in = calc_snr(c_f, d_f)
        s_flt = calc_snr(c_f, e_flt)
        s_q15 = calc_snr(c_f, e_q15)
        seg_in = calc_segsnr(c_f, d_f, FS)
        seg_q15 = calc_segsnr(c_f, e_q15, FS)
        stoi_in = calc_stoi(c_f, d_f, FS)
        stoi_q15 = calc_stoi(c_f, e_q15, FS)
        snrq = calc_snrq(e_flt, e_q15)

        rows.append({
            "file": cf.name,
            "SNR_in_dB": s_in,
            "SNR_out_float_dB": s_flt,
            "SNR_out_q15_dB": s_q15,
            "Delta_SNR_q15_dB": s_q15 - s_in,
            "SegSNR_in_dB": seg_in,
            "SegSNR_out_q15_dB": seg_q15,
            "STOI_in": stoi_in,
            "STOI_out_q15": stoi_q15,
            "SNRq_dB": snrq,
        })
        if i % 200 == 0:
            print(f"  B-ORACLE progress: {i}/{len(clean_files)}")

    write_csv(OUT / "exp6_B_ORACLE_824clips.csv", rows)
    arr = lambda k: np.array([r[k] for r in rows], dtype=np.float64)
    print(
        f"  B-ORACLE (n={len(rows)}): SNR_in={np.mean(arr('SNR_in_dB')):.2f} -> "
        f"Float={np.mean(arr('SNR_out_float_dB')):.2f}, Q15={np.mean(arr('SNR_out_q15_dB')):.2f} dB "
        f"(dSNR={np.mean(arr('Delta_SNR_q15_dB')):+.2f} +/- {np.std(arr('Delta_SNR_q15_dB')):.2f} dB) | "
        f"SegSNR {np.mean(arr('SegSNR_in_dB')):.2f}->{np.mean(arr('SegSNR_out_q15_dB')):.2f} dB | "
        f"STOI {np.nanmean(arr('STOI_in')):.4f}->{np.nanmean(arr('STOI_out_q15')):.4f} | "
        f"SNRq={np.mean(arr('SNRq_dB')):.2f} dB"
    )


def exp7_convergence_and_weights(tmpdir: Path):
    """Exp 7: Learning curves, convergence time (ms), empirical misadjustment, and w vs h."""
    print("\n[EXP 7] Convergence Analysis (noise-only learning curves, conv time ms, w vs h)...")
    rng = np.random.default_rng(2026)
    N = 16000  # 2.0 seconds @ 8 kHz
    # White Gaussian noise reference at -14 dBFS RMS (~0.20)
    x = rng.normal(0.0, 0.18, size=N)
    # Add small uncorrelated background floor (-40 dB) so steady-state MSE & misadjustment are measurable
    v_floor = rng.normal(0.0, 0.005, size=N)
    d = lfilter(H_MED, [1.0], x) + v_floor
    peak = max(np.max(np.abs(d)), np.max(np.abs(x)), 1e-12)
    scale = min(1.0, 0.5 / peak)
    d_q = np.clip(np.rint(d * scale * 32768.0), -32768, 32767).astype(np.int16)
    x_q = np.clip(np.rint(x * scale * 32768.0), -32768, 32767).astype(np.int16)
    j_min = float(np.mean((v_floor * scale) ** 2))  # Wiener minimum MSE

    mus = [0.01, 0.02, 0.05, 0.1, 0.3]
    rows = []
    plt.figure(figsize=(10, 5))
    best_w = None

    for mu in mus:
        e_q, _, w_est = run_c_cli(
            d_q, x_q, mode="intr_recip", L=64, mu=mu, delta=4.0 * mu,
            tmpdir=tmpdir, return_weights=True,
        )
        e_f = e_q.astype(np.float64) / 32768.0
        cm = calc_convergence_metrics(e_f ** 2, fs=FS, win_ms=20.0, settle_db=3.0)
        misadj = (cm["steady_state_mse"] - j_min) / (j_min + 1e-15)
        h_pad = np.zeros(64)
        h_pad[: len(H_MED)] = H_MED
        w_err_db = float(20.0 * np.log10((np.linalg.norm(w_est - h_pad) + 1e-12) / (np.linalg.norm(h_pad) + 1e-12)))

        rows.append({
            "L": 64,
            "mu": mu,
            "delta": 4.0 * mu,
            "conv_time_ms_to_3dB": cm["conv_ms"],
            "steady_state_MSE_dB": cm["steady_state_db"],
            "wiener_Jmin_dB": float(10.0 * np.log10(j_min + 1e-12)),
            "empirical_misadjustment": misadj,
            "weight_misalignment_dB": w_err_db,
        })
        t_ms = np.arange(len(cm["curve_db"])) * (1000.0 / FS)
        plt.plot(t_ms, cm["curve_db"], label=f"mu={mu} (t_conv={cm['conv_ms']:.0f} ms)")
        print(
            f"  mu={mu:5.3f}: conv_time={cm['conv_ms']:6.1f} ms, SS_MSE={cm['steady_state_db']:.2f} dB, "
            f"misadj={misadj:.3f}, weight_err={w_err_db:.2f} dB"
        )
        if mu == 0.05:
            best_w = w_est

    plt.axhline(10.0 * np.log10(j_min + 1e-12), color="k", linestyle=":", label="Wiener floor J_min")
    plt.xlabel("Time (ms)")
    plt.ylabel("Moving-Average Error Power (dB)")
    plt.title("NLMS Q15/Q31 Learning Curves (L=64, 24-tap Acoustic Path H_med)")
    plt.grid(True, alpha=0.35)
    plt.legend()
    plt.tight_layout()
    plt.savefig(OUT / "plot_exp7_learning_curves.png", dpi=150)
    plt.close()

    # Plot weight identification w vs true h
    h_pad = np.zeros(64)
    h_pad[: len(H_MED)] = H_MED
    plt.figure(figsize=(10, 4.5))
    taps = np.arange(64)
    plt.stem(taps, h_pad, linefmt="C0-", markerfmt="C0o", basefmt="k-", label="True acoustic path h[k]")
    plt.plot(taps, best_w, "rx", markersize=7, label="Converged Q15/Q31 weights w[k] (mu=0.05)")
    plt.xlabel("Filter Tap Index k")
    plt.ylabel("Amplitude")
    plt.title("Acoustic Path Identification: Converged Q15/Q31 Weights vs True h[k] (L=64)")
    plt.grid(True, alpha=0.35)
    plt.legend()
    plt.tight_layout()
    plt.savefig(OUT / "plot_exp7_weights_vs_h.png", dpi=150)
    plt.close()

    write_csv(OUT / "exp7_convergence_metrics.csv", rows)


def exp8_robustness(clips_20, tmpdir: Path):
    """Exp 8: Robustness experiments on validation set (Panduan Sec 3.2)."""
    print("\n[EXP 8] Robustness Experiments (Path Length, Noisy Ref B-PATH+U, Speech Leakage, Headroom)...")
    rng = np.random.default_rng(123)

    # 8a. Acoustic path length vs L
    rows_path = []
    for pname, h in [("H_short_5tap", H_SHORT), ("H_med_24tap", H_MED), ("H_long_48tap", H_LONG)]:
        for L in [16, 32, 64, 128]:
            d_snrs, stois = [], []
            for _, _, _, _, x_f, clean in clips_20:
                d_q, x_q, c_sc = synth_pair_from_clean_noise(clean, x_f, h, target_peak=0.5)
                d_f = d_q.astype(np.float64) / 32768.0
                e_q, _ = run_c_cli(d_q, x_q, mode="intr_recip", L=L, mu=0.05, delta=0.20, tmpdir=tmpdir)
                e_f = e_q.astype(np.float64) / 32768.0
                d_snrs.append(calc_snr(c_sc, e_f) - calc_snr(c_sc, d_f))
                stois.append(calc_stoi(c_sc, e_f, FS))
            rows_path.append({
                "path": pname,
                "path_len": len(h),
                "L": L,
                "Delta_SNR_dB": float(np.mean(d_snrs)),
                "STOI_out": float(np.nanmean(stois)),
            })
    write_csv(OUT / "exp8a_robustness_path_length.csv", rows_path)
    print("  8a (Path length vs L):")
    for r in rows_path:
        print(f"    {r['path']:14s} (len={r['path_len']:2d}) | L={r['L']:3d} -> dSNR={r['Delta_SNR_dB']:+6.2f} dB, STOI={r['STOI_out']:.4f}")

    # 8b. Noisy reference (B-PATH+U)
    rows_ref = []
    for rsnr in [None, 20.0, 10.0, 5.0, 0.0]:
        d_snrs, stois = [], []
        for _, _, _, _, x_f, clean in clips_20:
            d_q, x_q, c_sc = synth_pair_from_clean_noise(clean, x_f, H_MED, target_peak=0.5, ref_snr_db=rsnr, rng=rng)
            d_f = d_q.astype(np.float64) / 32768.0
            e_q, _ = run_c_cli(d_q, x_q, mode="intr_recip", L=64, mu=0.05, delta=0.20, tmpdir=tmpdir)
            e_f = e_q.astype(np.float64) / 32768.0
            d_snrs.append(calc_snr(c_sc, e_f) - calc_snr(c_sc, d_f))
            stois.append(calc_stoi(c_sc, e_f, FS))
        rows_ref.append({
            "ref_SNR_dB": "inf" if rsnr is None else f"{rsnr:.0f}",
            "Delta_SNR_dB": float(np.mean(d_snrs)),
            "STOI_out": float(np.nanmean(stois)),
        })
    write_csv(OUT / "exp8b_robustness_noisy_ref.csv", rows_ref)
    print("  8b (Noisy reference B-PATH+U, H_med, L=64):")
    for r in rows_ref:
        print(f"    ref_SNR={r['ref_SNR_dB']:>4s} dB -> dSNR={r['Delta_SNR_dB']:+6.2f} dB, STOI={r['STOI_out']:.4f}")

    # 8c. Speech leakage into reference channel
    rows_leak = []
    for ldb in [None, -30.0, -20.0, -10.0, -6.0]:
        d_snrs, stois = [], []
        for _, _, _, _, x_f, clean in clips_20:
            d_q, x_q, c_sc = synth_pair_from_clean_noise(clean, x_f, H_MED, target_peak=0.5, leak_db=ldb, rng=rng)
            d_f = d_q.astype(np.float64) / 32768.0
            e_q, _ = run_c_cli(d_q, x_q, mode="intr_recip", L=64, mu=0.05, delta=0.20, tmpdir=tmpdir)
            e_f = e_q.astype(np.float64) / 32768.0
            d_snrs.append(calc_snr(c_sc, e_f) - calc_snr(c_sc, d_f))
            stois.append(calc_stoi(c_sc, e_f, FS))
        rows_leak.append({
            "speech_leakage_dB": "-inf" if ldb is None else f"{ldb:.0f}",
            "Delta_SNR_dB": float(np.mean(d_snrs)),
            "STOI_out": float(np.nanmean(stois)),
        })
    write_csv(OUT / "exp8c_robustness_speech_leakage.csv", rows_leak)
    print("  8c (Speech leakage to reference, H_med, L=64):")
    for r in rows_leak:
        print(f"    leak={r['speech_leakage_dB']:>5s} dB -> dSNR={r['Delta_SNR_dB']:+6.2f} dB, STOI={r['STOI_out']:.4f}")

    # 8d. Input headroom sensitivity (-0.5, -6, -12 dBFS)
    rows_hr = []
    for label, peak in [("-0.5 dBFS (0.95)", 0.95), ("-6 dBFS (0.50)", 0.50), ("-12 dBFS (0.25)", 0.25)]:
        d_snrs, snrqs, sat_es = [], [], []
        for _, _, _, _, x_f, clean in clips_20:
            d_q, x_q, c_sc = synth_pair_from_clean_noise(clean, x_f, H_MED, target_peak=peak)
            d_f = d_q.astype(np.float64) / 32768.0
            e_flt_q, _ = run_c_cli(d_q, x_q, mode="float", L=64, mu=0.05, delta=0.20, tmpdir=tmpdir)
            e_q15_q, st = run_c_cli(d_q, x_q, mode="intr_recip", L=64, mu=0.05, delta=0.20, tmpdir=tmpdir)
            e_flt = e_flt_q.astype(np.float64) / 32768.0
            e_q15 = e_q15_q.astype(np.float64) / 32768.0
            d_snrs.append(calc_snr(c_sc, e_q15) - calc_snr(c_sc, d_f))
            snrqs.append(calc_snrq(e_flt, e_q15))
            sat_es.append(st.get("sat_e", 0))
        rows_hr.append({
            "headroom": label,
            "Delta_SNR_dB": float(np.mean(d_snrs)),
            "SNRq_dB": float(np.mean(snrqs)),
            "sat_e_total": int(sum(sat_es)),
        })
    write_csv(OUT / "exp8d_robustness_headroom.csv", rows_hr)
    print("  8d (Input headroom sensitivity, H_med, L=64):")
    for r in rows_hr:
        print(f"    {r['headroom']:18s} -> dSNR={r['Delta_SNR_dB']:+6.2f} dB, SNRq={r['SNRq_dB']:.2f} dB, sat_e={r['sat_e_total']}")

    # Combined robustness plot
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.2))
    # Panel 1: Path length vs L
    for pname in ["H_short_5tap", "H_med_24tap", "H_long_48tap"]:
        sub = [r for r in rows_path if r["path"] == pname]
        axes[0].plot([r["L"] for r in sub], [r["Delta_SNR_dB"] for r in sub], "o-", linewidth=2, label=pname)
    axes[0].set_xlabel("Filter Length L")
    axes[0].set_ylabel("Mean Delta SNR (dB)")
    axes[0].set_title("(a) Acoustic Path Length vs L")
    axes[0].grid(True, alpha=0.35)
    axes[0].legend(fontsize=8)

    # Panel 2: Noisy reference
    axes[1].bar(range(len(rows_ref)), [r["Delta_SNR_dB"] for r in rows_ref], color="steelblue")
    axes[1].set_xticks(range(len(rows_ref)))
    axes[1].set_xticklabels([r["ref_SNR_dB"] for r in rows_ref])
    axes[1].set_xlabel("Reference Channel SNR (dB)")
    axes[1].set_ylabel("Mean Delta SNR (dB)")
    axes[1].set_title("(b) Noisy Reference (B-PATH+U)")
    axes[1].grid(True, axis="y", alpha=0.35)

    # Panel 3: Speech leakage
    axes[2].bar(range(len(rows_leak)), [r["Delta_SNR_dB"] for r in rows_leak], color="indianred")
    axes[2].set_xticks(range(len(rows_leak)))
    axes[2].set_xticklabels([r["speech_leakage_dB"] for r in rows_leak])
    axes[2].set_xlabel("Speech Leakage into Reference (dB)")
    axes[2].set_ylabel("Mean Delta SNR (dB)")
    axes[2].set_title("(c) Speech Leakage Degradation")
    axes[2].grid(True, axis="y", alpha=0.35)

    plt.tight_layout()
    plt.savefig(OUT / "plot_exp8_robustness.png", dpi=150)
    plt.close()


def main():
    assert CLI.exists(), f"Compile c_src/nlms_cli.exe first! Missing: {CLI}"
    t0 = time.time()
    print("=" * 65)
    print("KELOMPOK B -- FULL EXPERIMENTAL SUITE")
    print(f"Metrics available: SNR, SegSNR, STOI ({'pystoi' if HAS_PYSTOI else 'Taal-2011 built-in'}), "
          f"PESQ ({'OK' if HAS_PESQ else 'NOT INSTALLED -> NaN'})")
    print("=" * 65)

    clips_200 = load_val_clips(None)
    idx_20 = np.linspace(0, len(clips_200) - 1, 20, dtype=int)
    idx_30 = np.linspace(0, len(clips_200) - 1, 30, dtype=int)
    clips_20 = [clips_200[i] for i in idx_20]
    clips_30 = [clips_200[i] for i in idx_30]

    with tempfile.TemporaryDirectory() as tmp:
        tpath = Path(tmp)
        exp1_grid_search(clips_20, tpath)
        exp2_3_4_ablations(clips_30, tpath)
        exp5_full_200_validation(clips_200, tpath)
        exp6_b_oracle_testset(tpath)
        exp7_convergence_and_weights(tpath)
        exp8_robustness(clips_20, tpath)

    print(f"\nALL EXPERIMENTS COMPLETED in {time.time() - t0:.1f} s! Output: {OUT}")


if __name__ == "__main__":
    main()
