
from pathlib import Path
import csv
import time
import numpy as np
import soundfile as sf
from scipy.signal import lfilter

ROOT = Path(__file__).resolve().parent

INPUT = ROOT / "processed" / "validation" / "stereoB"
OUTPUT = ROOT / "results" / "NLMS_Tuning"
OUTPUT.mkdir(parents=True, exist_ok=True)

# Experimental grid from project guide
FILTER_LENGTHS = [16, 32, 64, 128, 256]
MUS = [0.005, 0.01, 0.02, 0.05, 0.1, 0.3]

DELTA_FACTOR = 4.0
MAX_TUNING_FILES = 20

# Same acoustic path used to generate validation data
H = np.array([0.0, 0.75, 0.35, 0.18, 0.08])


def run_nlms(d, x, L, mu):
    w = np.zeros(L)
    history = np.zeros(L)
    output = np.zeros(len(d))
    power = 0.0
    delta = DELTA_FACTOR * mu

    for n in range(len(d)):
        power += x[n]**2 - history[-1]**2

        history[1:] = history[:-1]
        history[0] = x[n]

        estimate = np.dot(w, history)
        error = d[n] - estimate
        output[n] = error

        gain = mu * error / (delta + max(power, 0.0))
        w += gain * history

    return output


def calculate_snr(clean, signal):
    residual = signal - clean

    signal_power = np.mean(clean**2)
    noise_power = np.mean(residual**2)

    return 10 * np.log10(
        (signal_power + 1e-12) /
        (noise_power + 1e-12)
    )


files = sorted(INPUT.glob("*.wav"))

if not files:
    raise FileNotFoundError("Validation dataset not found!")

# Deterministic selection spread across available files
if len(files) > MAX_TUNING_FILES:
    indices = np.linspace(
        0, len(files) - 1,
        MAX_TUNING_FILES,
        dtype=int
    )
    files = [files[i] for i in indices]

print("=" * 55)
print("NLMS HYPERPARAMETER TUNING")
print("=" * 55)
print("Files:", len(files))
print("Configurations:", len(FILTER_LENGTHS) * len(MUS))

# Load validation audio once
clips = []

for file in files:
    stereo, fs = sf.read(file)

    assert fs == 8000 and stereo.shape[1] == 2

    d = stereo[:, 0]
    x = stereo[:, 1]

    # Exact clean target using the known simulated path
    clean = d - lfilter(H, [1.0], x)

    clips.append((d, x, clean))

results = []
total = len(FILTER_LENGTHS) * len(MUS)
counter = 0

start = time.time()

for L in FILTER_LENGTHS:
    for mu in MUS:
        counter += 1
        improvements = []

        for d, x, clean in clips:
            enhanced = run_nlms(d, x, L, mu)

            input_snr = calculate_snr(clean, d)
            output_snr = calculate_snr(clean, enhanced)

            improvements.append(output_snr - input_snr)

        mean_improvement = float(np.mean(improvements))

        results.append({
            "L": L,
            "mu": mu,
            "delta": DELTA_FACTOR * mu,
            "mean_improvement_db": mean_improvement
        })

        print(
            f"[{counter}/{total}] "
            f"L={L:3d}, mu={mu:.3f}, "
            f"Improvement={mean_improvement:.2f} dB"
        )

# Rank configurations
results.sort(
    key=lambda r: r["mean_improvement_db"],
    reverse=True
)

with open(OUTPUT / "tuning_results.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=results[0].keys())
    writer.writeheader()
    writer.writerows(results)

best = results[0]

with open(OUTPUT / "best_parameters.txt", "w") as f:
    f.write(f"L = {best['L']}\n")
    f.write(f"mu = {best['mu']}\n")
    f.write(f"delta = {best['delta']}\n")
    f.write(
        f"Improvement = "
        f"{best['mean_improvement_db']:.4f} dB\n"
    )

elapsed = time.time() - start

print("\n" + "=" * 55)
print("TUNING COMPLETED")
print("=" * 55)

print("\nTOP 5 CONFIGURATIONS:")

for i, result in enumerate(results[:5], 1):
    print(
        f"{i}. L={result['L']}, "
        f"mu={result['mu']:.3f}, "
        f"Improvement={result['mean_improvement_db']:.2f} dB"
    )

print("\nBEST CONFIGURATION:")
print(best)

print(f"\nElapsed time: {elapsed:.1f} seconds")
print("Saved:", OUTPUT)
