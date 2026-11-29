
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly, lfilter

# ==============================
# CONFIGURATION
# ==============================

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "dataset"
OUTPUT = ROOT / "processed"

FS_IN = 48000
FS_OUT = 8000
VAL_COUNT = 200

# Simulated acoustic path for validation only
H = np.array([0.0, 0.75, 0.35, 0.18, 0.08], dtype=np.float64)

# ==============================
# FUNCTIONS
# ==============================

def load_audio(path):
    audio, fs = sf.read(str(path), dtype="float64")

    if fs != FS_IN:
        raise ValueError(f"Unexpected sample rate: {fs}")

    # Resample 48 kHz -> 8 kHz
    audio = resample_poly(audio, 1, 6)

    return audio


def save_audio(path, audio):
    path.parent.mkdir(parents=True, exist_ok=True)

    audio = np.clip(audio, -1.0, 1.0)

    sf.write(
        str(path),
        audio,
        FS_OUT,
        subtype="PCM_16"
    )


def process_pair(clean_path, noisy_path):
    clean = load_audio(clean_path)
    noisy = load_audio(noisy_path)

    # Ensure equal lengths
    length = min(len(clean), len(noisy))
    clean = clean[:length]
    noisy = noisy[:length]

    # Recover noise reference
    noise = noisy - clean

    return clean, noisy, noise


def make_stereo_bpath(clean, noise):
    # Simulate acoustic path from noise to primary
    filtered_noise = lfilter(H, [1.0], noise)

    primary = clean + filtered_noise
    reference = noise.copy()

    # Shared gain to prevent clipping
    peak = max(
        np.max(np.abs(primary)),
        np.max(np.abs(reference)),
        1e-12
    )

    gain = min(1.0, 0.95 / peak)

    primary *= gain
    reference *= gain

    return np.column_stack((primary, reference))


# ==============================
# MAIN
# ==============================

print("Starting preprocessing...")

# Create output folders
for folder in [
    "test/clean",
    "test/noisy",
    "test/noise",
    "validation/stereoB"
]:
    (OUTPUT / folder).mkdir(parents=True, exist_ok=True)

# ------------------------------
# 1. TEST SET
# ------------------------------

clean_test = DATA / "clean_testset_wav"
noisy_test = DATA / "noisy_testset_wav"

test_files = sorted(clean_test.glob("*.wav"))

print(f"\nProcessing test set: {len(test_files)} files")

for i, clean_file in enumerate(test_files, 1):
    noisy_file = noisy_test / clean_file.name

    clean, noisy, noise = process_pair(
        clean_file, noisy_file
    )

    save_audio(OUTPUT / "test/clean" / clean_file.name, clean)
    save_audio(OUTPUT / "test/noisy" / clean_file.name, noisy)
    save_audio(OUTPUT / "test/noise" / clean_file.name, noise)

    if i % 100 == 0:
        print(f"Test: {i}/{len(test_files)}")

# ------------------------------
# 2. VALIDATION SET
# ------------------------------

clean_train = DATA / "clean_trainset_28spk_wav"
noisy_train = DATA / "noisy_trainset_28spk_wav"

train_files = sorted(clean_train.glob("*.wav"))[:VAL_COUNT]

print(f"\nCreating validation set: {len(train_files)} files")

for i, clean_file in enumerate(train_files, 1):
    noisy_file = noisy_train / clean_file.name

    clean, noisy, noise = process_pair(
        clean_file, noisy_file
    )

    stereo = make_stereo_bpath(clean, noise)

    save_audio(
        OUTPUT / "validation/stereoB" / clean_file.name,
        stereo
    )

    if i % 50 == 0:
        print(f"Validation: {i}/{len(train_files)}")

print("\n================================")
print("PREPROCESSING COMPLETED!")
print(f"Test files: {len(test_files)}")
print(f"Validation files: {len(train_files)}")
print(f"Output: {OUTPUT}")
print("Sample rate: 8000 Hz")
print("Format: PCM 16-bit")
print("Stereo: L=Primary, R=Reference")
print("================================")
