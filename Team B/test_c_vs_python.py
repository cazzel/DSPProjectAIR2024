
from pathlib import Path
import subprocess
import numpy as np
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parent
INPUT_DIR = ROOT / "processed" / "validation" / "stereoB"
RESULT_DIR = ROOT / "results" / "C_vs_Python"
RESULT_DIR.mkdir(parents=True, exist_ok=True)

L = 16
MU = 0.05
DELTA = 0.20

# Select one validation file
wav_path = sorted(INPUT_DIR.glob("*.wav"))[0]
sr, stereo = wavfile.read(wav_path)

if stereo.ndim != 2 or stereo.shape[1] < 2:
    raise ValueError("Input must be a stereo WAV file.")

# Convert PCM16 to normalized floating-point samples
d = stereo[:, 0].astype(np.float64) / 32768.0
x = stereo[:, 1].astype(np.float64) / 32768.0

# Prepare CSV input for C
input_csv = RESULT_DIR / "input.csv"
output_csv = RESULT_DIR / "c_output.csv"

np.savetxt(input_csv, np.column_stack((d, x)), delimiter=",", fmt="%.12g")

# Compile C implementation
exe = ROOT / "nlms.exe"
subprocess.run(
    ["gcc", "-O2", "-Wall", "-o", str(exe), str(ROOT / "nlms.c")],
    check=True
)

# Run C implementation
subprocess.run([str(exe), str(input_csv), str(output_csv)], check=True)

# Run equivalent Python NLMS
w = np.zeros(L, dtype=np.float64)
xbuf = np.zeros(L, dtype=np.float64)
e_python = np.zeros(len(d), dtype=np.float64)

for n in range(len(d)):
    xbuf[1:] = xbuf[:-1]
    xbuf[0] = x[n]

    yhat = np.dot(w, xbuf)
    power = DELTA + np.dot(xbuf, xbuf)
    e = d[n] - yhat

    w += (MU * e / power) * xbuf
    e_python[n] = e

# Load C output and compare
e_c = np.loadtxt(output_csv, dtype=np.float64)

if len(e_c) != len(e_python):
    raise RuntimeError("Output lengths do not match.")

difference = e_python - e_c
max_error = np.max(np.abs(difference))
rmse = np.sqrt(np.mean(difference ** 2))

np.savetxt(
    RESULT_DIR / "python_output.csv",
    e_python,
    fmt="%.12g"
)

print("\n========== C vs PYTHON ==========")
print("File:", wav_path.name)
print("Sample rate:", sr)
print("Samples:", len(d))
print(f"Maximum absolute error: {max_error:.10e}")
print(f"RMSE:                  {rmse:.10e}")
print("=================================")
print("Results saved in:", RESULT_DIR)
