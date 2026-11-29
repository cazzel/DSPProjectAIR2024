
from pathlib import Path
import soundfile as sf

# GANTI dengan lokasi folder dataset milikmu
ROOT = Path(__file__).resolve().parent / "dataset"

folders = [
    "clean_testset_wav",
    "noisy_testset_wav",
    "clean_trainset_28spk_wav",
    "noisy_trainset_28spk_wav"
]

dataset_files = {}

print("=" * 60)
print("VOICEBANK-DEMAND DATASET INSPECTION")
print("=" * 60)

for folder in folders:
    path = ROOT / folder

    if not path.exists():
        print(f"\n[NOT FOUND] {folder}")
        continue

    files = list(path.rglob("*.wav"))
    dataset_files[folder] = files

    print(f"\nFolder: {folder}")
    print(f"Jumlah WAV: {len(files)}")

    if files:
        info = sf.info(str(files[0]))
        print(f"Contoh file: {files[0].name}")
        print(f"Sample rate: {info.samplerate} Hz")
        print(f"Channels: {info.channels}")
        print(f"Duration: {info.duration:.2f} seconds")

# Periksa pasangan clean dan noisy
pairs = [
    ("clean_testset_wav", "noisy_testset_wav"),
    ("clean_trainset_28spk_wav", "noisy_trainset_28spk_wav")
]

print("\n" + "=" * 60)
print("PAIRING CHECK")
print("=" * 60)

for clean_name, noisy_name in pairs:
    if clean_name not in dataset_files or noisy_name not in dataset_files:
        continue

    clean_map = {f.stem: f for f in dataset_files[clean_name]}
    noisy_map = {f.stem: f for f in dataset_files[noisy_name]}

    matched = set(clean_map) & set(noisy_map)
    clean_only = set(clean_map) - set(noisy_map)
    noisy_only = set(noisy_map) - set(clean_map)

    print(f"\n{clean_name} vs {noisy_name}")
    print(f"Matched: {len(matched)}")
    print(f"Clean only: {len(clean_only)}")
    print(f"Noisy only: {len(noisy_only)}")

print("\nInspection selesai.")
