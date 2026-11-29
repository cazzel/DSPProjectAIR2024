
from pathlib import Path
import subprocess
import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter

ROOT = Path(__file__).resolve().parent
INPUT_DIR = ROOT / "processed" / "validation" / "stereoB"
RESULT_DIR = ROOT / "results" / "Q15_Test"
RESULT_DIR.mkdir(parents=True, exist_ok=True)

H = np.array([0.0, 0.75, 0.35, 0.18, 0.08])

wav_path = sorted(INPUT_DIR.glob("*.wav"))[0]
sr, stereo = wavfile.read(wav_path)

d_int = stereo[:, 0].astype(np.int16)
x_int = stereo[:, 1].astype(np.int16)

# Input CSV: raw signed PCM16 integer samples
input_csv = RESULT_DIR / "input_q15.csv"
output_csv = RESULT_DIR / "q15_output.csv"

np.savetxt(
    input_csv,
    np.column_stack((d_int, x_int)),
    delimiter=",",
    fmt="%d"
)

# Compile Q15 implementation
exe = ROOT / "nlms_q15.exe"
subprocess.run(
    ["gcc", "-O2", "-Wall", "-o", str(exe),
     str(ROOT / "nlms_q15.c")],
    check=True
)

# Run Q15
subprocess.run([str(exe), str(input_csv), str(output_csv)], check=True)

# Convert Q15 output to normalized float
e_q15 = np.loadtxt(output_csv, dtype=np.float64) / 32768.0

# Load C floating-point output from previous test
float_csv = ROOT / "results" / "C_vs_Python" / "c_output.csv"
e_float = np.loadtxt(float_csv, dtype=np.float64)

if len(e_q15) != len(e_float):
    raise RuntimeError("Q15 and float output lengths do not match.")

# Compare Q15 against floating-point implementation
difference = e_float - e_q15
max_error = np.max(np.abs(difference))
rmse = np.sqrt(np.mean(difference ** 2))

# Evaluate SNR using known synthetic path
d = d_int.astype(np.float64) / 32768.0
x = x_int.astype(np.float64) / 32768.0
clean = d - lfilter(H, [1.0], x)

input_noise = d - clean
output_noise = e_q15 - clean

input_snr = 10 * np.log10(
    (np.sum(clean ** 2) + 1e-15) /
    (np.sum(input_noise ** 2) + 1e-15)
)

output_snr = 10 * np.log10(
    (np.sum(clean ** 2) + 1e-15) /
    (np.sum(output_noise ** 2) + 1e-15)
)

np.savetxt(RESULT_DIR / "q15_enhanced.csv", e_q15, fmt="%.10g")

print("\n========== Q15 TEST ==========")
print("File:", wav_path.name)
print("Sample rate:", sr)
print(f"Float vs Q15 max error: {max_error:.8e}")
print(f"Float vs Q15 RMSE:      {rmse:.8e}")
print(f"Input SNR:              {input_snr:.2f} dB")
print(f"Q15 output SNR:         {output_snr:.2f} dB")
print(f"Q15 improvement:        {output_snr - input_snr:.2f} dB")
print("==============================")
print("Results saved in:", RESULT_DIR)
