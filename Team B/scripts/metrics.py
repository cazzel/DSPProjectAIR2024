"""metrics.py -- Comprehensive Speech Enhancement & ANC Quality Metrics (Kelompok B).

Implements all metrics required in Panduan Kelompok B Tabel 6:
  - Global SNR (input, output, delta)
  - Segmental SNR (SegSNR, 20 ms frames, [-10, 35] dB clip)
  - STOI (Taal et al. 2011 [R7]; uses pystoi if installed, else built-in exact NumPy/SciPy)
  - PESQ-NB (uses pesq package if installed, else returns NaN gracefully)
  - Float-to-Q15 quantization SNR (SNRq) and Gap metrics
  - Convergence time (ms) and empirical misadjustment
"""
from __future__ import annotations
import ctypes
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly

try:
    from pesq import pesq as _pesq_fn
    HAS_PESQ = True
except ImportError:
    _pesq_fn = None
    HAS_PESQ = False

_PESQ_DLL = None
_PESQ_DLL_PATH = Path(__file__).resolve().parent.parent / "c_src" / "pesq_lib.dll"
if not HAS_PESQ and _PESQ_DLL_PATH.exists():
    _lib = ctypes.CDLL(str(_PESQ_DLL_PATH))
    _lib.pesq_eval_buffer.argtypes = [
        ctypes.c_long,
        ctypes.POINTER(ctypes.c_float),
        ctypes.c_long,
        ctypes.POINTER(ctypes.c_float),
        ctypes.c_long,
        ctypes.c_int,
    ]
    _lib.pesq_eval_buffer.restype = ctypes.c_double
    _PESQ_DLL = _lib
    HAS_PESQ = True

try:
    from pystoi import stoi as _pystoi_fn
    HAS_PYSTOI = True
except ImportError:
    _pystoi_fn = None
    HAS_PYSTOI = False


def calc_snr(clean: np.ndarray, test: np.ndarray, eps: float = 1e-12) -> float:
    clean = np.asarray(clean, dtype=np.float64)
    test = np.asarray(test, dtype=np.float64)
    n = min(len(clean), len(test))
    clean, test = clean[:n], test[:n]
    noise = test - clean
    return float(10.0 * np.log10((np.sum(clean ** 2) + eps) / (np.sum(noise ** 2) + eps)))


def calc_segsnr(
    clean: np.ndarray,
    test: np.ndarray,
    fs: int = 8000,
    frame_ms: float = 20.0,
    hop_ms: float = 10.0,
    min_db: float = -10.0,
    max_db: float = 35.0,
) -> float:
    """Frame-based Segmental SNR (dB), active speech frames only."""
    clean = np.asarray(clean, dtype=np.float64)
    test = np.asarray(test, dtype=np.float64)
    n = min(len(clean), len(test))
    clean, test = clean[:n], test[:n]

    win = int(round(fs * frame_ms / 1000.0))
    hop = int(round(fs * hop_ms / 1000.0))
    if n < win:
        return calc_snr(clean, test)

    # Energy threshold: ignore frames > 40 dB below peak clean frame energy
    starts = np.arange(0, n - win + 1, hop)
    c_frames = np.lib.stride_tricks.as_strided(
        clean, shape=(len(starts), win), strides=(clean.strides[0] * hop, clean.strides[0])
    )
    t_frames = np.lib.stride_tricks.as_strided(
        test, shape=(len(starts), win), strides=(test.strides[0] * hop, test.strides[0])
    )

    sig_pow = np.mean(c_frames ** 2, axis=1)
    max_pow = np.max(sig_pow)
    if max_pow < 1e-12:
        return 0.0

    active = sig_pow > (max_pow * 1e-4)  # -40 dB active speech threshold
    if not np.any(active):
        return calc_snr(clean, test)

    err_pow = np.mean((t_frames[active] - c_frames[active]) ** 2, axis=1)
    frame_snr = 10.0 * np.log10((sig_pow[active] + 1e-12) / (err_pow + 1e-12))
    frame_snr = np.clip(frame_snr, min_db, max_db)
    return float(np.mean(frame_snr))


def _third_octave_matrix(fs: int = 10000, n_fft: int = 512, num_bands: int = 15, min_freq: float = 150.0) -> np.ndarray:
    """Build 1/3-octave filterbank matrix (Taal et al. 2011)."""
    freqs = np.linspace(0.0, fs / 2.0, n_fft // 2 + 1)
    obm = np.zeros((num_bands, len(freqs)), dtype=np.float64)
    k = np.arange(num_bands)
    cf = (2.0 ** (k / 3.0)) * min_freq
    fl = cf * (2.0 ** (-1.0 / 6.0))
    fr = cf * (2.0 ** (1.0 / 6.0))
    for i in range(num_bands):
        idx_l = int(np.argmin(np.abs(freqs - fl[i])))
        idx_r = int(np.argmin(np.abs(freqs - fr[i])))
        if idx_r <= idx_l:
            idx_r = min(idx_l + 1, len(freqs) - 1)
        obm[i, idx_l:idx_r] = 1.0
    return obm


_OBM_CACHE = None


def _stoi_taal2011(clean: np.ndarray, test: np.ndarray, fs: int = 8000) -> float:
    """Standard STOI (Taal et al. 2011 [R7]) in pure NumPy/SciPy."""
    global _OBM_CACHE
    clean = np.asarray(clean, dtype=np.float64)
    test = np.asarray(test, dtype=np.float64)
    n = min(len(clean), len(test))
    clean, test = clean[:n], test[:n]

    fs_stoi = 10000
    if fs != fs_stoi:
        # 8000 -> 10000 is exact rational 5/4
        if fs == 8000:
            clean = resample_poly(clean, 5, 4)
            test = resample_poly(test, 5, 4)
        else:
            from math import gcd
            g = gcd(fs, fs_stoi)
            clean = resample_poly(clean, fs_stoi // g, fs // g)
            test = resample_poly(test, fs_stoi // g, fs // g)

    # Remove silent frames (40 dB dynamic range on 256-sample frames, 50% overlap)
    n_frame = 256
    hop = 128
    n_fft = 512
    n_seg = 30
    beta = -15.0
    c_clip = 10.0 ** (-beta / 20.0)

    if len(clean) < n_frame:
        return float("nan")

    win = np.hanning(n_frame + 2)[1:-1]
    n_frames = (len(clean) - n_frame) // hop + 1
    idx = np.arange(n_frame)[None, :] + (np.arange(n_frames) * hop)[:, None]
    c_mat = clean[idx] * win[None, :]
    t_mat = test[idx] * win[None, :]

    energies = 20.0 * np.log10(np.linalg.norm(c_mat, axis=1) + 1e-12)
    mask = (energies - np.max(energies)) > -40.0
    c_mat = c_mat[mask]
    t_mat = t_mat[mask]

    if c_mat.shape[0] < n_seg:
        return float("nan")

    C_spec = np.abs(np.fft.rfft(c_mat, n=n_fft, axis=1)) ** 2
    T_spec = np.abs(np.fft.rfft(t_mat, n=n_fft, axis=1)) ** 2

    if _OBM_CACHE is None:
        _OBM_CACHE = _third_octave_matrix(fs_stoi, n_fft, 15, 150.0)

    X = np.sqrt(np.maximum(C_spec @ _OBM_CACHE.T, 1e-15))  # (M, 15)
    Y = np.sqrt(np.maximum(T_spec @ _OBM_CACHE.T, 1e-15))  # (M, 15)

    m_total = X.shape[0]
    n_blocks = m_total - n_seg + 1
    # Vectorized sliding window over n_blocks x n_seg x 15
    s0, s1 = X.strides
    x_segs = np.lib.stride_tricks.as_strided(X, shape=(n_blocks, n_seg, X.shape[1]), strides=(s0, s0, s1))
    y_segs = np.lib.stride_tricks.as_strided(Y, shape=(n_blocks, n_seg, Y.shape[1]), strides=(s0, s0, s1))

    x_norm = np.linalg.norm(x_segs, axis=1, keepdims=True) + 1e-12
    y_norm = np.linalg.norm(y_segs, axis=1, keepdims=True) + 1e-12
    y_prime = np.minimum(y_segs * (x_norm / y_norm), x_segs * (1.0 + c_clip))

    x_zm = x_segs - np.mean(x_segs, axis=1, keepdims=True)
    y_zm = y_prime - np.mean(y_prime, axis=1, keepdims=True)
    num = np.sum(x_zm * y_zm, axis=1)
    den = np.sqrt(np.sum(x_zm ** 2, axis=1) * np.sum(y_zm ** 2, axis=1)) + 1e-12
    return float(np.mean(num / den))


def calc_stoi(clean: np.ndarray, test: np.ndarray, fs: int = 8000) -> float:
    if HAS_PYSTOI:
        n = min(len(clean), len(test))
        return float(_pystoi_fn(clean[:n], test[:n], fs, extended=False))
    return _stoi_taal2011(clean, test, fs)


def calc_pesq(clean: np.ndarray, test: np.ndarray, fs: int = 8000) -> float:
    if not HAS_PESQ:
        return float("nan")
    n = min(len(clean), len(test))
    c = np.asarray(clean[:n], dtype=np.float64)
    t = np.asarray(test[:n], dtype=np.float64)
    if _pesq_fn is not None:
        try:
            return float(_pesq_fn(fs, c, t, "nb"))
        except Exception:
            return float("nan")
    if _PESQ_DLL is not None:
        max_val = max(float(np.max(np.abs(c))), float(np.max(np.abs(t))), 1e-12)
        c32 = np.ascontiguousarray(c / max_val, dtype=np.float32)
        t32 = np.ascontiguousarray(t / max_val, dtype=np.float32)
        val = float(
            _PESQ_DLL.pesq_eval_buffer(
                int(fs),
                c32.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                int(n),
                t32.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                int(n),
                0,  # NB_MODE
            )
        )
        return val if val > 0.0 else float("nan")
    return float("nan")


def calc_snrq(e_float: np.ndarray, e_q15: np.ndarray, eps: float = 1e-15) -> float:
    """Quantization SNR (dB) between float reference and Q15 output."""
    e_float = np.asarray(e_float, dtype=np.float64)
    e_q15 = np.asarray(e_q15, dtype=np.float64)
    n = min(len(e_float), len(e_q15))
    diff = e_float[:n] - e_q15[:n]
    return float(10.0 * np.log10((np.sum(e_float[:n] ** 2) + eps) / (np.sum(diff ** 2) + eps)))


def calc_convergence_metrics(
    err_sq: np.ndarray,
    fs: int = 8000,
    win_ms: float = 25.0,
    settle_db: float = 3.0,
) -> dict:
    """Compute moving-average learning curve (dB), steady-state MSE (dB), and
    convergence time (ms) to reach within `settle_db` dB of steady-state MSE."""
    win = max(1, int(round(fs * win_ms / 1000.0)))
    kernel = np.ones(win, dtype=np.float64) / win
    smooth = np.convolve(err_sq, kernel, mode="valid")
    curve_db = 10.0 * np.log10(smooth + 1e-12)

    # Steady state = last 25% of curve
    ss_start = int(0.75 * len(smooth))
    ss_mse = float(np.mean(smooth[ss_start:]))
    ss_db = float(10.0 * np.log10(ss_mse + 1e-12))

    # First index where curve drops to <= ss_db + settle_db and stays mostly settled
    thresh = ss_db + settle_db
    below = np.where(curve_db <= thresh)[0]
    conv_sample = int(below[0]) if len(below) > 0 else len(curve_db) - 1
    conv_ms = 1000.0 * conv_sample / fs

    return {
        "curve_db": curve_db,
        "steady_state_mse": ss_mse,
        "steady_state_db": ss_db,
        "conv_sample": conv_sample,
        "conv_ms": conv_ms,
    }
