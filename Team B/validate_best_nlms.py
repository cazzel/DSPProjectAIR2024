
from pathlib import Path
import csv
import numpy as np
import soundfile as sf
import matplotlib.pyplot as plt
from scipy.signal import lfilter

ROOT = Path(__file__).resolve().parent

INPUT = ROOT / "processed/validation/stereoB"
OUTPUT = ROOT / "results/Best_NLMS"
OUTPUT.mkdir(parents=True, exist_ok=True)

L = 16
MU = 0.05
DELTA = 0.20
FS = 8000

H = np.array([0.0, 0.75, 0.35, 0.18, 0.08])


def nlms(d, x):
    w = np.zeros(L)
    history = np.zeros(L)
    e = np.zeros(len(d))
    power = 0.0

    for n in range(len(d)):
        power += x[n]**2 - history[-1]**2

        history[1:] = history[:-1]
        history[0] = x[n]

        estimate = np.dot(w, history)
        e[n] = d[n] - estimate

        gain = MU * e[n] / (DELTA + max(power, 0))
        w += gain * history

    return e


def snr(clean, signal):
    residual = signal - clean

    return 10 * np.log10(
        (np.sum(clean**2) + 1e-12) /
        (np.sum(residual**2) + 1e-12)
    )


files = sorted(INPUT.glob("*.wav"))

rows = []
curves = []

for i, file in enumerate(files, 1):

    stereo, fs = sf.read(file)
    assert fs == FS

    d = stereo[:, 0]
    x = stereo[:, 1]

    # Recover clean target from the known validation path
    clean = d - lfilter(H, [1.0], x)

    enhanced = nlms(d, x)

    input_snr = snr(clean, d)
    output_snr = snr(clean, enhanced)
    improvement = output_snr - input_snr

    sf.write(
        OUTPUT / file.name,
        np.clip(enhanced, -1, 1),
        FS,
        subtype="PCM_16"
    )

    rows.append([
        file.name,
        input_snr,
        output_snr,
        improvement
    ])

    # Moving error power for learning curve
    power = np.convolve(
        (enhanced - clean)**2,
        np.ones(400) / 400,
        mode="valid"
    )

    curves.append(10 * np.log10(power + 1e-12))

    if i % 25 == 0:
        print(f"Validated: {i}/{len(files)}")


# Save CSV
with open(OUTPUT / "validation_results.csv", "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow([
        "Filename",
        "Input_SNR_dB",
        "Output_SNR_dB",
        "Improvement_dB"
    ])
    writer.writerows(rows)


# Save average learning curve
min_length = min(map(len, curves))
average_curve = np.mean(
    [c[:min_length] for c in curves],
    axis=0
)

plt.figure(figsize=(10, 5))
plt.plot(average_curve)
plt.xlabel("Sample")
plt.ylabel("Residual Noise Power (dB)")
plt.title("Average NLMS Learning Curve - 200 Validation Files")
plt.grid()
plt.tight_layout()
plt.savefig(OUTPUT / "average_learning_curve.png")
plt.close()


results = np.array([r[1:] for r in rows])

print("\n========== FINAL VALIDATION ==========")
print("Files:", len(rows))
print(f"Mean input SNR: {np.mean(results[:, 0]):.2f} dB")
print(f"Mean output SNR: {np.mean(results[:, 1]):.2f} dB")
print(f"Mean improvement: {np.mean(results[:, 2]):.2f} dB")
print(f"Std improvement: {np.std(results[:, 2]):.2f} dB")
print("L:", L, "| MU:", MU, "| DELTA:", DELTA)
print("Output:", OUTPUT)
print("======================================")
