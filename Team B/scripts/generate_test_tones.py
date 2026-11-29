"""generate_test_tones.py -- Generate Hardware Verification & Demo Signals (Panduan Sec 3.1).

Creates in results/Hardware_Test_Signals/:
  1. verify_LR_500Hz_L_1kHz_R_8kHz.wav
     - Stereo 8 kHz PCM_16, 10 seconds, -6 dBFS peak (0.5)
     - Left channel  (0): 500 Hz sine ONLY (first 5 s) + both (last 5 s)
     - Right channel (1): 1000 Hz sine ONLY (seconds 5..10) + alternating check
     - Specifically structured:
       0-4 s : 500 Hz on Left ONLY, Right = 0   (verify inPP[..][0] = 500 Hz)
       4-8 s : Left = 0, 1000 Hz on Right ONLY  (verify inPP[..][1] = 1 kHz)
       8-12 s: 500 Hz on Left AND 1000 Hz on Right (stereo balance check)
  2. qdig_sample_stereo.raw
     - Interleaved stereo PCM16 raw file (L,R,L,R,...) for CCS MODE_Q_DIG_OFFLINE
  3. demo_qlive_stereo_8kHz_m6dBFS.wav
     - Concatenated stereo validation clips scaled to -6 dBFS headroom (~30 s)
       ready to loop from Laptop A -> DSK6416 LINE IN during Q-LIVE & UAS demo!
"""
from pathlib import Path
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "Hardware_Test_Signals"
OUT.mkdir(parents=True, exist_ok=True)

FS = 8000
AMP = 0.5  # -6 dBFS headroom (Panduan Tabel 3)


def make_lr_tone():
    dur_seg = 4.0
    n_seg = int(FS * dur_seg)
    t = np.arange(n_seg) / FS
    s500 = AMP * np.sin(2.0 * np.pi * 500.0 * t)
    s1000 = AMP * np.sin(2.0 * np.pi * 1000.0 * t)
    zeros = np.zeros(n_seg)

    left = np.concatenate([s500, zeros, s500])
    right = np.concatenate([zeros, s1000, s1000])
    stereo = np.column_stack([left, right])

    out_wav = OUT / "verify_LR_500Hz_L_1kHz_R_8kHz.wav"
    sf.write(out_wav, stereo, FS, subtype="PCM_16")
    print("Saved:", out_wav)


def make_qdig_and_demo():
    val_dir = ROOT / "processed" / "validation" / "stereoB"
    wavs = sorted(val_dir.glob("*.wav"))
    if not wavs:
        print("Warning: no validation wavs found, skipping Q-DIG/demo generation.")
        return

    # 1. Single-clip interleaved stereo .raw for CCS MODE_Q_DIG_OFFLINE
    st0, fs = sf.read(wavs[0], dtype="int16")
    assert fs == FS and st0.shape[1] == 2
    # Scale to -6 dBFS headroom (shift right by 1 if peak > 16384)
    st0_raw = (st0.astype(np.int32) // 2).astype("<i2")
    raw_path = OUT / "qdig_sample_stereo.raw"
    st0_raw.tofile(raw_path)
    # Also copy into CCS project Debug/Release convenience path
    ccs_raw = ROOT / "ccs_project" / "DSP_Kelompok_B_DSK6416" / "qdig_in_stereo.raw"
    st0_raw.tofile(ccs_raw)
    print(f"Saved: {raw_path} ({len(st0_raw)} frames) & {ccs_raw}")

    # 2. ~30-second concatenated stereo clip at -6 dBFS for live DSK6416 demo
    chunks = []
    total = 0
    for w in wavs:
        st, _ = sf.read(w, dtype="float64")
        chunks.append(st)
        chunks.append(np.zeros((int(0.3 * FS), 2)))  # 0.3 s gap between utterances
        total += len(st) + int(0.3 * FS)
        if total >= 30 * FS:
            break
    demo = np.vstack(chunks)
    peak = max(np.max(np.abs(demo)), 1e-12)
    demo = demo * (0.5 / peak)  # exact -6 dBFS headroom
    demo_path = OUT / "demo_qlive_stereo_8kHz_m6dBFS.wav"
    sf.write(demo_path, demo, FS, subtype="PCM_16")
    print(f"Saved: {demo_path} ({len(demo)/FS:.1f} s, -6 dBFS)")


if __name__ == "__main__":
    make_lr_tone()
    make_qdig_and_demo()
