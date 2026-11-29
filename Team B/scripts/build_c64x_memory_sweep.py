"""build_c64x_memory_sweep.py -- Measure Exact TI C6416 Linker .map Memory vs L (16..256).

Compiles & links the real TMS320C6416 Release (-o3) binary using TI cl6x.exe v7.4.18
for LMAX in [16, 32, 64, 128, 256] and parses .algtext, .algdata, and total L2RAM
usage directly from the TI linker .map files (Panduan Tabel 6 & Tabel 7).
"""
from __future__ import annotations
from pathlib import Path
import csv
import re
import subprocess

ROOT = Path(__file__).resolve().parent.parent
CL6X = Path(r"C:\ti\ccsv6\tools\compiler\c6000_7.4.18\bin\cl6x.exe")
CG_INC = Path(r"C:\ti\ccsv6\tools\compiler\c6000_7.4.18\include")
CG_LIB = Path(r"C:\ti\ccsv6\tools\compiler\c6000_7.4.18\lib")
BRD_INC = Path(r"C:\Users\USER\workspace_v6_2\workspace_v6_2\board\include")
BRD_LIB = Path(r"C:\Users\USER\workspace_v6_2\workspace_v6_2\board\lib")
PROJ = ROOT / "ccs_project" / "DSP_Kelompok_B_DSK6416"
SWEEP_DIR = ROOT / "ccs_project" / "build_mem_sweep"
OUT_DIR = ROOT / "results" / "Full_Experiments"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def parse_map(map_path: Path) -> dict:
    txt = map_path.read_text(encoding="utf-8", errors="ignore")
    algtext = 0
    algdata = 0
    plain_text = 0
    intr_text = 0
    l2_used = 0

    m = re.search(r"L2RAM\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)", txt)
    if m:
        l2_used = int(m.group(1), 16)

    m = re.search(r"^\.algtext\s+\d+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)", txt, re.M)
    if m:
        algtext = int(m.group(1), 16)

    m = re.search(r"^\.algdata\s+\d+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)", txt, re.M)
    if m:
        algdata = int(m.group(1), 16)

    m = re.search(r"[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s+nlms_plain\.obj\s+\(\.algtext\)", txt)
    if m:
        plain_text = int(m.group(1), 16)

    m = re.search(r"[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s+nlms_intr\.obj\s+\(\.algtext\)", txt)
    if m:
        intr_text = int(m.group(1), 16)

    return {
        "algtext_bytes": algtext,
        "algtext_plain_bytes": plain_text,
        "algtext_intr_bytes": intr_text,
        "algdata_bytes": algdata,
        "alg_total_bytes": algtext + algdata,
        "alg_total_kb": (algtext + algdata) / 1024.0,
        "algdata_kb": algdata / 1024.0,
        "l2ram_total_bytes": l2_used,
        "l2ram_total_kb": l2_used / 1024.0,
    }


def main() -> None:
    assert CL6X.exists(), f"TI compiler not found at {CL6X}"
    rows = []

    print("=== TI C6416 (-mv6400 -o3) MEMORY SWEEP vs L (from .map) ===")
    for L in [16, 32, 64, 128, 256]:
        bdir = SWEEP_DIR / f"L{L}"
        bdir.mkdir(parents=True, exist_ok=True)
        map_file = bdir / f"nlms_L{L}.map"
        out_file = bdir / f"nlms_L{L}.out"

        cmd = [
            str(CL6X),
            "-mv6400",
            "--abi=coffabi",
            "-o3",
            "-Dc6416",
            "-DCHIP_6416",
            "-DAPP_MODE=2",
            f"-DLMAX={L}",
            f"-DDEFAULT_L={L}",
            f"--include_path={CG_INC}",
            f"--include_path={BRD_INC}",
            f"--include_path={PROJ}",
            f"--obj_directory={bdir}",
            str(PROJ / "nlms_plain.c"),
            str(PROJ / "nlms_intr.c"),
            str(PROJ / "dsk_audio.c"),
            str(PROJ / "main_dsk6416.c"),
            "-z",
            "--reread_libs",
            "--stack_size=0x1000",
            "--heap_size=0x1000",
            f"-i{CG_LIB}",
            f"-i{BRD_LIB}",
            "-ldsk6416bsl.lib",
            "-lcsl6416.lib",
            "-llibc.a",
            str(PROJ / "C6416_nlms.cmd"),
            f"-m{map_file}",
            f"-o{out_file}",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(res.stdout)
            print(res.stderr)
            raise RuntimeError(f"cl6x build failed for L={L}")

        info = parse_map(map_file)
        # Analytical core state bytes: w32[L] (4L) + w16[L] (2L) + hist[L+128] (2(L+128))
        core_state_bytes = 4 * L + 2 * L + 2 * (L + 128)
        row = {
            "L": L,
            "core_w_hist_bytes": core_state_bytes,
            **info,
        }
        rows.append(row)
        print(
            f"  L={L:3d}: .algtext={info['algtext_bytes']:5d} B "
            f"(plain={info['algtext_plain_bytes']} B, intr={info['algtext_intr_bytes']} B), "
            f".algdata={info['algdata_bytes']:5d} B (core w32+w16+hist={core_state_bytes:4d} B), "
            f"alg_total={info['alg_total_kb']:.2f} KB, L2RAM={info['l2ram_total_kb']:.2f} KB"
        )

    csv_path = OUT_DIR / "c64x_memory_vs_L.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print("Saved:", csv_path)


if __name__ == "__main__":
    main()
