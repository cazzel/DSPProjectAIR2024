
from pathlib import Path
import csv
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly, lfilter

ROOT = Path(__file__).resolve().parent

STEREO_DIR = ROOT / "processed/validation/stereoB"
CLEAN_DIR = ROOT / "dataset/clean_trainset_28spk_wav"
OUTPUT_DIR = ROOT / "results/NLMS_Evaluation"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FS = 8000
L = 64
MU = 0.05
DELTA = 4 * MU

H = np.array([0.0, 0.75, 0.35, 0.18, 0.08])


def nlms(d, x):
    w = np.zeros(L)
    xb = np.zeros(L)
    e = np.zeros(len(d))
    P = 0.0

    for n in range(len(d)):
        P += x[n]**2 - xb[-1]**2

        xb[1:] = xb[:-1]
        xb[0] = x[n]

        yhat = np.dot(w, xb)
        e[n] = d[n] - yhat

        g = MU * e[n] / (DELTA + max(P, 0.0))
        w += g * xb

    return e


def snr_db(clean, signal):
    noise = signal - clean

    return 10 * np.log10(
        (np.sum(clean**2) + 1e-12) /
        (np.sum(noise**2) + 1e-12)
    )


rows = []

files = sorted(STEREO_DIR.glob("*.wav"))

for i, stereo_file in enumerate(files, 1):

    # Read stereo validation
    stereo, fs = sf.read(stereo_file)
    assert fs == FS

    d = stereo[:, 0]
    x = stereo[:, 1]

    # Reconstruct corresponding clean target
    clean_path = CLEAN_DIR / stereo_file.name
    clean, original_fs = sf.read(clean_path)

    clean = resample_poly(clean, 1, 6)

    length = min(len(clean), len(d))
    clean = clean[:length]
    d = d[:length]
    x = x[:length]

    # Apply the same gain used in preprocessing
    noise = x
    filtered_noise = lfilter(H, [1.0], noise)

    # Recover shared gain from the generated primary
    raw_clean = clean
    raw_primary = raw_clean + filtered_noise

    peak = max(
        np.max(np.abs(raw_primary)),
        np.max(np.abs(noise)),
        1e-12
    )
    gain = min(1.0, 0.95 / peak)

    clean_target = clean * gain

    # Run NLMS
    enhanced = nlms(d, x)

    # Calculate quality
    input_snr = snr_db(clean_target, d)
    output_snr = snr_db(clean_target, enhanced)

    improvement = output_snr - input_snr

    sf.write(
        OUTPUT_DIR / stereo_file.name,
        np.clip(enhanced, -1, 1),
        FS,
        subtype="PCM_16"
    )

    rows.append([
        stereo_file.name,
        input_snr,
        output_snr,
        improvement
    ])

    if i % 25 == 0:
        print(f"Processed: {i}/{len(files)}")


# Save CSV
with open(OUTPUT_DIR / "snr_results.csv", "w", newline="") as f:
    writer = csv.writer(f)

    writer.writerow([
        "Filename",
        "Input_SNR_dB",
        "Output_SNR_dB",
        "Improvement_dB"
    ])

    writer.writerows(rows)


# Summary
results = np.array([r[1:] for r in rows])

print("\n========== EVALUATION RESULTS ==========")
print("Files evaluated:", len(rows))
print(f"Mean input SNR:  {np.mean(results[:, 0]):.2f} dB")
print(f"Mean output SNR: {np.mean(results[:, 1]):.2f} dB")
print(f"Mean improvement: {np.mean(results[:, 2]):.2f} dB")
print("Results:", OUTPUT_DIR)
print("========================================")
