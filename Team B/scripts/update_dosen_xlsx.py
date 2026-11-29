"""Update Template_Pengukuran_Hasil.xlsx (Kelompok B & Komparasi) with harmonized 30-clip results."""
import csv
import math
import os
import shutil
import statistics
import zipfile
import xml.etree.ElementTree as ET

XLSX_PATH = "Template_Pengukuran_Hasil.xlsx"
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
ET.register_namespace("", NS)
ET.register_namespace("r", "http://schemas.openxmlformats.org/officeDocument/2006/relationships")

ORIG_FILES = [
    "p232_080.wav", "p232_291.wav", "p232_357.wav", "p232_394.wav", "p232_125.wav",
    "p232_079.wav", "p232_253.wav", "p232_022.wav", "p232_102.wav", "p232_042.wav",
    "p232_227.wav", "p232_370.wav", "p232_171.wav", "p232_118.wav", "p232_015.wav",
    "p257_199.wav", "p257_415.wav", "p257_311.wav", "p257_191.wav", "p257_174.wav",
    "p257_390.wav", "p257_101.wav", "p257_194.wav", "p257_369.wav", "p257_185.wav",
    "p257_345.wav", "p257_176.wav", "p257_348.wav", "p257_079.wav", "p257_364.wav",
]


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def qtag(name):
    return f"{{{NS}}}{name}"


def set_inline_str(cell, text):
    cell.attrib["t"] = "inlineStr"
    for child in list(cell):
        cell.remove(child)
    is_el = ET.SubElement(cell, qtag("is"))
    t_el = ET.SubElement(is_el, qtag("t"))
    t_el.text = str(text)


def set_num(cell, val):
    if "t" in cell.attrib:
        cell.attrib["t"] = "n"
    v_el = cell.find(qtag("v"))
    if v_el is None:
        v_el = ET.SubElement(cell, qtag("v"))
    v_el.text = f"{val:.8f}".rstrip("0").rstrip(".") if isinstance(val, float) else str(val)


def set_formula_cached(cell, val):
    v_el = cell.find(qtag("v"))
    if v_el is None:
        v_el = ET.SubElement(cell, qtag("v"))
    v_el.text = f"{val:.8f}".rstrip("0").rstrip(".") if isinstance(val, float) else str(val)


def get_cell_map(root):
    cmap = {}
    for c in root.findall(f".//{qtag('c')}"):
        cmap[c.attrib["r"]] = c
    return cmap


def main():
    qdig = read_csv("results/metrics_Q-DIG_B_PATH_L64.csv")
    fpy = read_csv("results/metrics_F-PY_B_PATH_L64.csv")
    qdig_l16 = read_csv("results/metrics_Q-DIG_B_PATH_L16.csv")
    fpy_l16 = read_csv("results/metrics_F-PY_B_PATH_L16.csv")
    qdig_ora = read_csv("results/metrics_Q-DIG_B_ORACLE_L64.csv")
    assert len(qdig) == 30 and len(fpy) == 30

    def stats(rows):
        b = [float(r["snr_in"]) for r in rows]
        c = [float(r["snr_out"]) for r in rows]
        d = [float(r["dsnr"]) for r in rows]
        e = [float(r["pesq_out"]) for r in rows]
        f = [float(r["stoi_out"]) for r in rows]
        return {
            "mean": {
                "B": statistics.mean(b),
                "C": statistics.mean(c),
                "D": statistics.mean(d),
                "E": statistics.mean(e),
                "F": statistics.mean(f),
            },
            "stdev": {
                "B": statistics.stdev(b),
                "C": statistics.stdev(c),
                "D": statistics.stdev(d),
                "E": statistics.stdev(e),
                "F": statistics.stdev(f),
            },
        }

    sq = stats(qdig)
    sf = stats(fpy)
    mean_snrq = statistics.mean(float(r["SNRq_dB"]) for r in qdig)
    gap_dsnr = sf["mean"]["D"] - sq["mean"]["D"]
    gap_pesq = sf["mean"]["E"] - sq["mean"]["E"]
    gap_stoi = sf["mean"]["F"] - sq["mean"]["F"]

    l16_q_dsnr = statistics.mean(float(r["dsnr"]) for r in qdig_l16)
    l16_q_pesq = statistics.mean(float(r["pesq_out"]) for r in qdig_l16)
    l16_q_stoi = statistics.mean(float(r["stoi_out"]) for r in qdig_l16)
    l16_f_dsnr = statistics.mean(float(r["dsnr"]) for r in fpy_l16)
    l16_f_pesq = statistics.mean(float(r["pesq_out"]) for r in fpy_l16)
    l16_f_stoi = statistics.mean(float(r["stoi_out"]) for r in fpy_l16)
    ora_q_dsnr = statistics.mean(float(r["dsnr"]) for r in qdig_ora)

    tmp_path = XLSX_PATH + ".tmp"
    with zipfile.ZipFile(XLSX_PATH, "r") as zin, zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet3.xml":
                root = ET.fromstring(data)
                cmap = get_cell_map(root)

                # Q-DIG rows 13..42
                for i, r in enumerate(qdig):
                    rn = 13 + i
                    set_inline_str(cmap[f"A{rn}"], r["clip_id"])
                    set_num(cmap[f"B{rn}"], float(r["snr_in"]))
                    set_num(cmap[f"C{rn}"], float(r["snr_out"]))
                    set_formula_cached(cmap[f"D{rn}"], float(r["dsnr"]))
                    set_num(cmap[f"E{rn}"], float(r["pesq_out"]))
                    set_num(cmap[f"F{rn}"], float(r["stoi_out"]))
                    set_num(cmap[f"G{rn}"], 36604)
                    set_formula_cached(cmap[f"H{rn}"], 36604.0 / 16000000.0)
                    set_num(cmap[f"I{rn}"], 16.27)
                    set_inline_str(
                        cmap[f"J{rn}"],
                        f"{ORIG_FILES[i]}; B-PATH (L=64, mu=0.05); cycles_max=36608; SNRq={float(r['SNRq_dB']):.2f} dB; 0 LSB diff DSK6416",
                    )

                for col in ("B", "C", "D", "E", "F"):
                    set_formula_cached(cmap[f"{col}43"], sq["mean"][col])
                    set_formula_cached(cmap[f"{col}44"], sq["stdev"][col])
                    set_formula_cached(cmap[f"{col}45"], 30)
                set_formula_cached(cmap["G43"], 36604.0)
                set_formula_cached(cmap["H43"], 36604.0 / 16000000.0)
                set_formula_cached(cmap["I43"], 16.27)

                # F-PY rows 49..78
                for i, r in enumerate(fpy):
                    rn = 49 + i
                    set_inline_str(cmap[f"A{rn}"], r["clip_id"])
                    set_num(cmap[f"B{rn}"], float(r["snr_in"]))
                    set_num(cmap[f"C{rn}"], float(r["snr_out"]))
                    set_formula_cached(cmap[f"D{rn}"], float(r["dsnr"]))
                    set_num(cmap[f"E{rn}"], float(r["pesq_out"]))
                    set_num(cmap[f"F{rn}"], float(r["stoi_out"]))
                    set_inline_str(
                        cmap[f"J{rn}"],
                        f"{ORIG_FILES[i]}; B-PATH F-PY float64 (L=64, mu=0.05)",
                    )

                for col in ("B", "C", "D", "E", "F"):
                    set_formula_cached(cmap[f"{col}79"], sf["mean"][col])
                    set_formula_cached(cmap[f"{col}80"], sf["stdev"][col])
                    set_formula_cached(cmap[f"{col}81"], 30)

                # Gap rows 121..124
                set_formula_cached(cmap["B121"], sf["mean"]["D"])
                set_formula_cached(cmap["C121"], sq["mean"]["D"])
                set_formula_cached(cmap["D121"], gap_dsnr)
                set_formula_cached(cmap["B122"], sf["mean"]["E"])
                set_formula_cached(cmap["C122"], sq["mean"]["E"])
                set_formula_cached(cmap["D122"], gap_pesq)
                set_formula_cached(cmap["B123"], sf["mean"]["F"])
                set_formula_cached(cmap["C123"], sq["mean"]["F"])
                set_formula_cached(cmap["D123"], gap_stoi)
                set_num(cmap["D124"], round(mean_snrq, 2))

                data = ET.tostring(root, encoding="utf-8", xml_declaration=True)

            elif item.filename == "xl/worksheets/sheet5.xml":
                root = ET.fromstring(data)
                cmap = get_cell_map(root)

                # Row 8: Kelompok B Q-DIG
                set_formula_cached(cmap["C8"], 30)
                set_formula_cached(cmap["D8"], sq["mean"]["B"])
                set_formula_cached(cmap["E8"], sq["mean"]["C"])
                set_formula_cached(cmap["F8"], sq["mean"]["D"])
                set_formula_cached(cmap["G8"], sq["mean"]["E"])
                set_formula_cached(cmap["H8"], sq["mean"]["F"])
                set_formula_cached(cmap["I8"], 36604.0)
                set_formula_cached(cmap["J8"], 36604.0 / 16000000.0)
                set_formula_cached(cmap["K8"], 16.27)
                set_formula_cached(cmap["L8"], gap_pesq)
                set_formula_cached(cmap["M8"], gap_stoi)
                set_inline_str(
                    cmap["O8"],
                    f"30 klip selaras Kelompok A (SNR_in={sq['mean']['B']:.2f} dB); 2-kanal B-PATH (L=64, mu=0.05, latensi 16.0 ms); "
                    f"L=16: dSNR=+{l16_q_dsnr:.2f} dB, PESQ={l16_q_pesq:.3f}, STOI={l16_q_stoi:.4f}, 27212 cyc, 15.11 KB; "
                    f"B-ORACLE L=64: dSNR=+{ora_q_dsnr:.2f} dB",
                )

                # Row 9: Kelompok B F-PY
                set_formula_cached(cmap["C9"], 30)
                set_formula_cached(cmap["D9"], sf["mean"]["B"])
                set_formula_cached(cmap["E9"], sf["mean"]["C"])
                set_formula_cached(cmap["F9"], sf["mean"]["D"])
                set_formula_cached(cmap["G9"], sf["mean"]["E"])
                set_formula_cached(cmap["H9"], sf["mean"]["F"])
                set_inline_str(
                    cmap["O9"],
                    f"Referensi Python float64 B-PATH 30 klip selaras Kelompok A (L=64, mu=0.05); "
                    f"L=16 F-PY: dSNR=+{l16_f_dsnr:.2f} dB, PESQ={l16_f_pesq:.3f}, STOI={l16_f_stoi:.4f}",
                )

                data = ET.tostring(root, encoding="utf-8", xml_declaration=True)

            zout.writestr(item, data)

    shutil.move(tmp_path, XLSX_PATH)
    print(f"Updated {XLSX_PATH} successfully.")
    print(f"Q-DIG B-PATH L=64: SNR_in={sq['mean']['B']:.2f}+/-{sq['stdev']['B']:.2f}, SNR_out={sq['mean']['C']:.2f}, dSNR=+{sq['mean']['D']:.2f}+/-{sq['stdev']['D']:.2f}, PESQ={sq['mean']['E']:.3f}, STOI={sq['mean']['F']:.4f}, SNRq={mean_snrq:.2f} dB")
    print(f"F-PY  B-PATH L=64: SNR_in={sf['mean']['B']:.2f}, SNR_out={sf['mean']['C']:.2f}, dSNR=+{sf['mean']['D']:.2f}, PESQ={sf['mean']['E']:.3f}, STOI={sf['mean']['F']:.4f}")
    print(f"Gaps (F-Q): dSNR={gap_dsnr:+.5f}, PESQ={gap_pesq:+.5f}, STOI={gap_stoi:+.6f}")


if __name__ == "__main__":
    main()
