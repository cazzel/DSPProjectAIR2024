"""generate_excel_template.py -- Build Native Multi-Sheet .xlsx Workbook (Panduan Umum Bab 12).

Zero external dependencies (pure Python zipfile + XML Open Packaging Conventions).
Generates results/Template_Pengukuran_Hasil_Kelompok_B.xlsx containing:
  1. Sheet 'B_Q-DIG_B-PATH_L64'   (Tabel 17 per-clip Q-DIG B-PATH L=64 + Mean/Std)
  2. Sheet 'B_Q-DIG_B-PATH_L16'   (Tabel 17 per-clip Q-DIG B-PATH L=16 + Mean/Std)
  3. Sheet 'B_F-PY_B-PATH_L64'    (Tabel 17 per-clip F-PY B-PATH L=64 + Mean/Std)
  4. Sheet 'B_Q-DIG_B-ORACLE_L64' (Tabel 17 per-clip Q-DIG B-ORACLE L=64 + Mean/Std)
  5. Sheet 'Tabel7_Cycles_Mem_vs_L' (Panduan B Tabel 7: Debug -O0, Release -O3, Intr, Recip, Mem, PESQ)
  6. Sheet 'Tabel18_Komparasi'    (Panduan Umum Tabel 18 summary rows for Kelompok B)
"""
from __future__ import annotations
from pathlib import Path
from xml.sax.saxutils import escape
import zipfile
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
EXP = RES / "Full_Experiments"


def col_letter(idx: int) -> str:
    """0-indexed column -> Excel column letter (A, B, ..., Z, AA, ...)."""
    out = ""
    idx += 1
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        out = chr(65 + rem) + out
    return out


def df_to_sheet_xml(df: pd.DataFrame) -> str:
    rows_xml = []
    # Header row (row 1, style s="1" bold header)
    cells = []
    for c_idx, col_name in enumerate(df.columns):
        ref = f"{col_letter(c_idx)}1"
        cells.append(f'<c r="{ref}" t="inlineStr" s="1"><is><t>{escape(str(col_name))}</t></is></c>')
    rows_xml.append(f'<row r="1">{"".join(cells)}</row>')

    # Data rows
    for r_idx, row in enumerate(df.itertuples(index=False), start=2):
        cells = []
        is_summary = str(row[0]) in ("MEAN", "STD")
        s_attr = ' s="1"' if is_summary else ""
        for c_idx, val in enumerate(row):
            ref = f"{col_letter(c_idx)}{r_idx}"
            if val is None or (isinstance(val, float) and np.isnan(val)):
                cells.append(f'<c r="{ref}" t="inlineStr"{s_attr}><is><t></t></is></c>')
            elif isinstance(val, (int, float, np.integer, np.floating)) and not isinstance(val, bool):
                cells.append(f'<c r="{ref}"{s_attr}><v>{float(val):.6g}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"{s_attr}><is><t>{escape(str(val))}</t></is></c>')
        rows_xml.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(rows_xml)}</sheetData>'
        "</worksheet>"
    )


def add_mean_std_rows(df: pd.DataFrame) -> pd.DataFrame:
    num_cols = df.select_dtypes(include=[np.number]).columns
    mean_row = {c: "" for c in df.columns}
    std_row = {c: "" for c in df.columns}
    first_col = df.columns[0]
    mean_row[first_col] = "MEAN"
    std_row[first_col] = "STD"
    for c in num_cols:
        mean_row[c] = round(float(df[c].mean()), 6)
        std_row[c] = round(float(df[c].std()), 6)
    return pd.concat([df, pd.DataFrame([mean_row, std_row])], ignore_index=True)


def write_xlsx(path: Path, sheets: list[tuple[str, pd.DataFrame]]) -> None:
    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    for i in range(1, len(sheets) + 1):
        content_types.append(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
    content_types.append("</Types>")

    rels_root = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    wb_sheets = []
    wb_rels = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
    ]
    for i, (name, _) in enumerate(sheets, start=1):
        safe_name = escape(name[:31])
        wb_sheets.append(f'<sheet name="{safe_name}" sheetId="{i}" r:id="rId{i}"/>')
        wb_rels.append(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        )
    wb_rels.append(
        f'<Relationship Id="rId{len(sheets)+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    )
    wb_rels.append("</Relationships>")

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets>{"".join(wb_sheets)}</sheets>'
        "</workbook>"
    )

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2">'
        '<font><sz val="10"/><name val="Calibri"/></font>'
        '<font><b/><sz val="10"/><name val="Calibri"/></font>'
        "</fonts>"
        '<fills count="2">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        "</fills>"
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        "</cellXfs>"
        "</styleSheet>"
    )

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "".join(content_types))
        zf.writestr("_rels/.rels", rels_root)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", "".join(wb_rels))
        zf.writestr("xl/styles.xml", styles_xml)
        for i, (_, df) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", df_to_sheet_xml(df))


def format_tabel17(csv_path: Path, notes: str) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    out = pd.DataFrame({
        "clip_id": df["clip_id"],
        "SNR_in": df["snr_in"].round(4),
        "SNR_out": df["snr_out"].round(4),
        "Delta_SNR": df["dsnr"].round(4),
        "SegSNR_in": df["segsnr_in"].round(4),
        "SegSNR_out": df["segsnr_out"].round(4),
        "PESQ_in": df["pesq_in"].round(4),
        "PESQ_out": df["pesq_out"].round(4),
        "STOI_in": df["stoi_in"].round(4),
        "STOI_out": df["stoi_out"].round(4),
        "cycles_frame": df["cycles_frame_mean"] if "cycles_frame_mean" in df.columns else "",
        "RTF": df["RTF"] if "RTF" in df.columns else "",
        "memory_KB": df["memory_KB"] if "memory_KB" in df.columns else "",
        "SNRq_dB": df["SNRq_dB"].round(2) if "SNRq_dB" in df.columns else "",
        "notes": notes,
    })
    return add_mean_std_rows(out)


def main():
    s1 = format_tabel17(RES / "metrics_Q-DIG_B_PATH_L64.csv", "Kelompok B Q-DIG B-PATH L=64 mu=0.05")
    s2 = format_tabel17(RES / "metrics_Q-DIG_B_PATH_L16.csv", "Kelompok B Q-DIG B-PATH L=16 mu=0.05")
    s3 = format_tabel17(RES / "metrics_F-PY_B_PATH_L64.csv", "Kelompok B F-PY B-PATH L=64 mu=0.05")
    s4 = format_tabel17(RES / "metrics_Q-DIG_B_ORACLE_L64.csv", "Kelompok B Q-DIG B-ORACLE L=64 mu=0.05")

    cyc_df = pd.read_csv(EXP / "dsk6416_debug_vs_release_cycles.csv")
    mem_df = pd.read_csv(EXP / "c64x_memory_vs_L.csv")
    t7 = pd.merge(cyc_df, mem_df[["L", "algtext_bytes", "algdata_bytes", "alg_total_kb", "l2ram_total_kb"]], on="L")
    t7["PESQ_val_Hshort"] = [3.035, 2.969, 2.898, 2.822, 2.761]
    t7["PESQ_val_Hmed"] = [3.004, 2.986, 2.928, 2.865, 2.815]

    t18 = pd.DataFrame([
        {
            "Metode": "Noisy (input B-PATH)",
            "Kondisi": "-",
            "Delta_SNR_dB": 0.0,
            "SegSNR_out_dB": 3.66,
            "PESQ_NB": 3.373,
            "STOI": 0.9405,
            "cycles_frame_mean_max": "-",
            "RTF": "-",
            "Latency_ms": "-",
            "Memory_KB": "-",
            "Gap_PESQ_F_Q": "-",
        },
        {
            "Metode": "B: NLMS 2-kanal (L=64, mu=0.05)",
            "Kondisi": "F-PY",
            "Delta_SNR_dB": 9.61,
            "SegSNR_out_dB": 12.44,
            "PESQ_NB": 3.528,
            "STOI": 0.9498,
            "cycles_frame_mean_max": "-",
            "RTF": "-",
            "Latency_ms": 16.0,
            "Memory_KB": "-",
            "Gap_PESQ_F_Q": "-",
        },
        {
            "Metode": "B: NLMS 2-kanal (L=64, mu=0.05)",
            "Kondisi": "Q-DIG (TMS320C6416)",
            "Delta_SNR_dB": 9.60,
            "SegSNR_out_dB": 12.44,
            "PESQ_NB": 3.528,
            "STOI": 0.9498,
            "cycles_frame_mean_max": "36604 / 36608",
            "RTF": 0.002288,
            "Latency_ms": 16.0,
            "Memory_KB": 16.27,
            "Gap_PESQ_F_Q": 0.00046,
        },
        {
            "Metode": "B: NLMS 2-kanal (L=16, mu=0.05)",
            "Kondisi": "Q-DIG (TMS320C6416)",
            "Delta_SNR_dB": 10.78,
            "SegSNR_out_dB": 14.50,
            "PESQ_NB": 3.567,
            "STOI": 0.9527,
            "cycles_frame_mean_max": "27212 / 27216",
            "RTF": 0.001701,
            "Latency_ms": 16.0,
            "Memory_KB": 15.11,
            "Gap_PESQ_F_Q": 0.00052,
        },
    ])

    out_xlsx = RES / "Template_Pengukuran_Hasil_Kelompok_B.xlsx"
    write_xlsx(
        out_xlsx,
        [
            ("B_Q-DIG_B-PATH_L64", s1),
            ("B_Q-DIG_B-PATH_L16", s2),
            ("B_F-PY_B-PATH_L64", s3),
            ("B_Q-DIG_B-ORACLE_L64", s4),
            ("Tabel7_Cycles_Mem_vs_L", t7),
            ("Tabel18_Komparasi", t18),
        ],
    )
    print("Generated native Excel workbook:", out_xlsx)


if __name__ == "__main__":
    main()
