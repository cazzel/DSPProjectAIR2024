"""nlms_q15_bitexact.py -- Bit-Exact Python Model of Q15/Q31 Block NLMS (Kelompok B).

Matches c_src/nlms_plain.c (and c_src/nlms_intr.c) BIT-FOR-BIT (0 LSB difference):
  - HOP = 128 block processing
  - Contiguous linear history hist[LMAX + HOP]
  - Reversed weight order w32[L-1] = lag-0 tap
  - Drift-free recursive energy: ((xnew*xnew) >> 15) - ((xout*xout) >> 15)
  - 32-bit saturating accumulator (Q30)
  - C truncation-toward-zero integer division for g = (mu_q15 * e) / (delta_q15 + P_q15)
  - Q31_SMPY, Q31_ADD_SAT, Q31_TO_Q15_RND

Run directly (`python scripts/nlms_q15_bitexact.py`) to verify 0-bit difference
against compiled `c_src/nlms_cli.exe --mode plain` and `--mode intr`!
"""
from __future__ import annotations
from pathlib import Path
import subprocess
import tempfile
import numpy as np

HOP = 128
Q15_MAX = 32767
Q15_MIN = -32768
Q31_MAX = 2147483647
Q31_MIN = -2147483648


def sat16(x: int) -> int:
    if x > Q15_MAX:
        return Q15_MAX
    if x < Q15_MIN:
        return Q15_MIN
    return x


def q31_add_sat(a: int, b: int) -> int:
    s = a + b
    if s > Q31_MAX:
        return Q31_MAX
    if s < Q31_MIN:
        return Q31_MIN
    return s


def q31_smpy(a: int, b: int) -> int:
    p = (a * b) << 1
    if p > Q31_MAX:
        return Q31_MAX
    if p < Q31_MIN:
        return Q31_MIN
    return p


def q31_to_q15_rnd(w: int) -> int:
    return q31_add_sat(w, 0x8000) >> 16


def c_div_trunc(num: int, den: int) -> int:
    """Exact C signed integer division (truncation toward zero)."""
    if num >= 0:
        return num // den
    return -((-num) // den)


def q15_from_float(f: float) -> int:
    if f >= 0.999969482421875:
        return 32767
    if f <= -1.0:
        return -32768
    return int(f * 32768.0 + 0.5) if f >= 0.0 else int(f * 32768.0 - 0.5)


def q15_int_from_float(f: float) -> int:
    return int(f * 32768.0 + 0.5) if f >= 0.0 else int(f * 32768.0 - 0.5)


def nlms_q15_bitexact(
    d_q15: np.ndarray,
    x_q15: np.ndarray,
    L: int = 64,
    mu: float = 0.05,
    delta: float = 0.20,
    leak_shift: int = 0,
    use_lms: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Bit-exact Python model of c_src/nlms_plain.c.

    Args:
        d_q15: int16 array (primary)
        x_q15: int16 array (reference)
    Returns:
        e_q15: int16 array (enhanced output, same length as input)
        w_nat_q15: int16 array of length L in natural lag order (w[0] = lag-0)
    """
    n_total = min(len(d_q15), len(x_q15))
    mu_q15 = q15_from_float(mu)
    delta_q15 = q15_int_from_float(delta)

    w32 = [0] * L
    w16 = [0] * L
    hist = [0] * (L + HOP)
    P_q15 = 0
    x_out_prev = 0

    e_out = np.zeros(n_total, dtype=np.int16)

    for blk_start in range(0, n_total, HOP):
        blk_len = min(HOP, n_total - blk_start)
        d_blk = [int(d_q15[blk_start + n]) if n < blk_len else 0 for n in range(HOP)]
        x_blk = [int(x_q15[blk_start + n]) if n < blk_len else 0 for n in range(HOP)]

        for n in range(HOP):
            hist[L - 1 + n] = x_blk[n]

        e_blk = [0] * HOP
        for n in range(HOP):
            xnew = hist[n + L - 1]
            xout = hist[n - 1] if n > 0 else x_out_prev

            P_q15 += ((xnew * xnew) >> 15) - ((xout * xout) >> 15)
            if P_q15 < 0:
                P_q15 = 0

            acc = 0
            for i in range(L):
                acc = q31_add_sat(acc, w16[i] * hist[n + i])

            en = d_blk[n] - (acc >> 15)
            e_sat = sat16(en)
            e_blk[n] = e_sat

            if use_lms:
                g_raw = (mu_q15 * e_sat) >> 15
            else:
                denom = delta_q15 + P_q15
                if denom <= 0:
                    denom = 1
                g_raw = c_div_trunc(mu_q15 * e_sat, denom)
            g_sat = sat16(g_raw)

            if leak_shift > 0:
                for i in range(L):
                    w = w32[i]
                    w -= w >> leak_shift
                    w = q31_add_sat(w, q31_smpy(g_sat, hist[n + i]))
                    w32[i] = w
                    w16[i] = q31_to_q15_rnd(w)
            else:
                for i in range(L):
                    w = q31_add_sat(w32[i], q31_smpy(g_sat, hist[n + i]))
                    w32[i] = w
                    w16[i] = q31_to_q15_rnd(w)

        x_out_prev = hist[HOP - 1]
        for i in range(L - 1):
            hist[i] = hist[HOP + i]

        for n in range(blk_len):
            e_out[blk_start + n] = e_blk[n]

    w_nat = np.array([w16[L - 1 - i] for i in range(L)], dtype=np.int16)
    return e_out, w_nat


def verify_against_c() -> None:
    """Verify 0-bit difference between Python bit-exact model and compiled C binaries."""
    import soundfile as sf

    root = Path(__file__).resolve().parent.parent
    cli = root / "c_src" / "nlms_cli.exe"
    wavs = sorted((root / "processed" / "validation" / "stereoB").glob("*.wav"))
    assert cli.exists(), f"Missing {cli}"
    assert wavs, "No validation wav files found"

    data, fs = sf.read(wavs[0], dtype="int16")
    assert fs == 8000 and data.shape[1] == 2
    d_q15 = data[:, 0]
    x_q15 = data[:, 1]

    print(f"=== BIT-EXACT VERIFICATION: Python vs C ({wavs[0].name}, {len(d_q15)} samples) ===")
    with tempfile.TemporaryDirectory() as tmp:
        in_raw = Path(tmp) / "in.raw"
        out_raw = Path(tmp) / "out.raw"
        w_csv = Path(tmp) / "w.csv"
        data.astype("<i2").tofile(in_raw)

        for L, leak in [(16, 0), (64, 0), (64, 12)]:
            e_py, w_py = nlms_q15_bitexact(d_q15, x_q15, L=L, mu=0.05, delta=0.20, leak_shift=leak)
            for mode in ["plain", "intr"]:
                subprocess.run(
                    [
                        str(cli), "--offline", str(in_raw), str(out_raw),
                        "--mode", mode, "--L", str(L), "--mu", "0.05",
                        "--delta", "0.20", "--leak", str(leak), "--weights", str(w_csv),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                e_c = np.fromfile(out_raw, dtype="<i2")
                max_diff = int(np.max(np.abs(e_py.astype(np.int32) - e_c.astype(np.int32))))
                status = "BIT-EXACT PASS" if max_diff == 0 else "MISMATCH"
                print(f"  L={L:3d}, leak={leak:2d}, C-{mode:4s}: max_abs_diff = {max_diff} LSB -> {status}")
                assert max_diff == 0, f"Mismatch found: {max_diff}"


if __name__ == "__main__":
    verify_against_c()
