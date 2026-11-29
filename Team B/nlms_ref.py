
from pathlib import Path
import numpy as np
import soundfile as sf
import matplotlib.pyplot as plt

# =====================================
# CONFIGURATION
# =====================================

ROOT = Path(__file__).resolve().parent

INPUT = ROOT / "processed" / "validation" / "stereoB"
OUTPUT = ROOT / "results" / "NLMS_PY"

FS = 8000
L = 64
MU = 0.05
DELTA = 4 * MU

OUTPUT.mkdir(parents=True, exist_ok=True)


# =====================================
# NLMS ALGORITHM
# =====================================

def nlms_anc(d, x, L=64, mu=0.05, delta=0.2):

    w = np.zeros(L)
    xb = np.zeros(L)

    e = np.zeros_like(d)
    learning_curve = np.zeros(len(d))

    P = 0.0

    for n in range(len(d)):

        # Update reference energy
        P += x[n]**2 - xb[-1]**2

        # Shift reference history
        xb[1:] = xb[:-1]
        xb[0] = x[n]

        # Estimate noise
        yhat = np.dot(w, xb)

        # Enhanced output
        e[n] = d[n] - yhat

        # Normalized adaptation
        g = mu * e[n] / (delta + max(P, 0.0))

        # Update filter weights
        w += g * xb

        learning_curve[n] = e[n]**2

    return e, w, learning_curve


# =====================================
# MAIN
# =====================================

files = sorted(INPUT.glob("*.wav"))

if not files:
    raise FileNotFoundError("No validation WAV files found!")

# Process first validation file
file = files[0]

print("Processing:", file.name)

stereo, fs = sf.read(file)

assert fs == FS
assert stereo.ndim == 2 and stereo.shape[1] == 2

# L = Primary, R = Reference
d = stereo[:, 0]
x = stereo[:, 1]

# Run NLMS
enhanced, weights, curve = nlms_anc(
    d, x,
    L=L,
    mu=MU,
    delta=DELTA
)

# Save enhanced speech
sf.write(
    OUTPUT / f"{file.stem}_enhanced.wav",
    np.clip(enhanced, -1, 1),
    FS,
    subtype="PCM_16"
)

# Save learning curve
moving = np.convolve(
    curve,
    np.ones(400) / 400,
    mode="same"
)

plt.figure(figsize=(10, 5))
plt.plot(
    10 * np.log10(moving + 1e-12),
    label="NLMS Error Power"
)
plt.xlabel("Sample")
plt.ylabel("Power (dB)")
plt.title("NLMS Learning Curve")
plt.legend()
plt.grid()
plt.tight_layout()
plt.savefig(OUTPUT / "learning_curve.png")
plt.close()

# Save filter weights
np.savetxt(
    OUTPUT / "final_weights.csv",
    weights,
    delimiter=","
)

print("\n========== NLMS COMPLETED ==========")
print("Input:", file.name)
print("Filter length:", L)
print("Mu:", MU)
print("Delta:", DELTA)
print("Output:", OUTPUT)
print("Final weight norm:", np.linalg.norm(weights))
print("Enhanced audio saved!")
print("Learning curve saved!")
print("====================================")
