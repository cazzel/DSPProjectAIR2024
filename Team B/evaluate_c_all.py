
from pathlib import Path
import subprocess
import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter
import csv

ROOT = Path(__file__).resolve().parent
INPUT_DIR = ROOT / "processed" / "validation" / "stereoB"
RESULT_DIR = ROOT / "results" / "C_Float_Validation"
RESULT_DIR.mkdir(parents=True, exist_ok=True)

H = np.array([0.0, 0.75, 0.35, 0.18, 0.08])

EXE = ROOT / "nlms.exe"
INPUT_CSV = RESULT_DIR / "temp_input.csv"
OUTPUT_CSV = RESULT_DIR / "temp_output.csv"

files = sorted(INPUT_DIR.glob("*.wav"))
if not files:
    raise FileNotFoundError(f"No WAV files found in {INPUT_DIR}")

rows = []

for idx, wav_path in enumerate(files, 1):
    sr, stereo = wavfile.read(wav_path)

    d = stereo[:, 0].astype(np.float64) / 32768.0
    x = stereo[:, 1].astype(np.float64) / 32768.0

    # Reconstruct clean speech from the known synthetic noise path
    clean = d - lfilter(H, [1.0], x)

    # Prepare input for C
    np.savetxt(
        INPUT_CSV,
        np.column_stack((d, x)),
        delimiter=",",
        fmt="%.12g"
    )

    subprocess.run(
        [str(EXE), str(INPUT_CSV), str(OUTPUT_CSV)],
        check=True,
        stdout=subprocess.DEVNULL
    )

    enhanced = np.loadtxt(OUTPUT_CSV, dtype=np.float64)

    if len(enhanced) != len(clean):
        raise RuntimeError(f"Length mismatch: {wav_path.name}")

    noise_before = d - clean
    noise_after = enhanced - clean

    input_snr = 10 * np.log10(
        (np.sum(clean ** 2) + 1e-15) /
        (np.sum(noise_before ** 2) + 1e-15)
    )

    output_snr = 10 * np.log10(
        (np.sum(clean ** 2) + 1e-15) /
        (np.sum(noise_after ** 2) + 1e-15)
    )

    improvement = output_snr - input_snr

    rows.append({
        "file": wav_path.name,
        "input_snr_db": input_snr,
        "output_snr_db": output_snr,
        "improvement_db": improvement
    })

    if idx % 25 == 0:
        print(f"Processed: {idx}/{len(files)}")

# Save per-file metrics
csv_path = RESULT_DIR / "c_validation_results.csv"

with open(csv_path, "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

improvements = np.array([r["improvement_db"] for r in rows])
input_snrs = np.array([r["input_snr_db"] for r in rows])
output_snrs = np.array([r["output_snr_db"] for r in rows])

print("\n========== C FLOAT VALIDATION ==========")
print("Files:", len(rows))
print(f"Mean input SNR:  {np.mean(input_snrs):.2f} dB")
print(f"Mean output SNR: {np.mean(output_snrs):.2f} dB")
print(f"Mean improvement: {np.mean(improvements):.2f} dB")
print(f"Std improvement:  {np.std(improvements):.2f} dB")
print("L=16 | MU=0.05 | DELTA=0.20")
print("CSV:", csv_path)
print("========================================")
