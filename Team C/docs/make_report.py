import os
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, fill_hex):
    shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading_elm)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def add_callout(doc, text, title="CATATAN KUNCI"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_background(cell, "F0F4F8")
    set_cell_margins(cell, top=140, bottom=140, left=200, right=200)
    
    # Left border thick navy
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(f'''
        <w:tcBorders {nsdecls("w")}>
            <w:top w:val="none"/>
            <w:left w:val="single" w:sz="24" w:space="0" w:color="1B365D"/>
            <w:bottom w:val="none"/>
            <w:right w:val="none"/>
        </w:tcBorders>
    ''')
    tcPr.append(borders)
    
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    r_title = p.add_run(f"[{title}] ")
    r_title.bold = True
    r_title.font.name = "Arial"
    r_title.font.size = Pt(10)
    r_title.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    
    r_txt = p.add_run(text)
    r_txt.font.name = "Arial"
    r_txt.font.size = Pt(10)
    r_txt.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
    
    p_after = doc.add_paragraph()
    p_after.paragraph_format.space_before = Pt(4)
    p_after.paragraph_format.space_after = Pt(4)

def format_table_header(row, col_widths, titles):
    for i, cell in enumerate(row.cells):
        cell.width = col_widths[i]
        set_cell_background(cell, "1B365D")
        set_cell_margins(cell, top=120, bottom=120, left=150, right=150)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(titles[i])
        run.bold = True
        run.font.name = "Arial"
        run.font.size = Pt(9.5)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

def format_table_row(row, col_widths, values, align_right_idx=None, bg_color="FFFFFF"):
    if align_right_idx is None:
        align_right_idx = []
    for i, cell in enumerate(row.cells):
        cell.width = col_widths[i]
        set_cell_background(cell, bg_color)
        set_cell_margins(cell, top=90, bottom=90, left=120, right=120)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        if i in align_right_idx:
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(str(values[i]))
        run.font.name = "Arial"
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(0x22, 0x22, 0x22)

def set_table_borders(table):
    tblPr = table._tbl.tblPr
    borders = parse_xml(f'''
        <w:tblBorders {nsdecls("w")}>
            <w:top w:val="single" w:sz="6" w:space="0" w:color="D3D3D3"/>
            <w:left w:val="none"/>
            <w:bottom w:val="single" w:sz="8" w:space="0" w:color="1B365D"/>
            <w:right w:val="none"/>
            <w:insideH w:val="single" w:sz="4" w:space="0" w:color="E0E0E0"/>
            <w:insideV w:val="none"/>
        </w:tblBorders>
    ''')
    tblPr.append(borders)

def build_report():
    doc = docx.Document()
    
    # Page setup
    for sec in doc.sections:
        sec.top_margin = Inches(1.0)
        sec.bottom_margin = Inches(1.0)
        sec.left_margin = Inches(1.0)
        sec.right_margin = Inches(1.0)

    # Styles setup
    style_normal = doc.styles['Normal']
    style_normal.font.name = 'Arial'
    style_normal.font.size = Pt(10.5)
    style_normal.font.color.rgb = RGBColor(0x2A, 0x2A, 0x2A)
    style_normal.paragraph_format.line_spacing = 1.15
    style_normal.paragraph_format.space_after = Pt(6)

    # ==========================================
    # COVER / HEADER TITLE
    # ==========================================
    p_inst = doc.add_paragraph()
    p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_inst.paragraph_format.space_after = Pt(2)
    r_inst = p_inst.add_run("UNIVERSITAS PRASETIYA MULYA\nSEKOLAH ILMU TERAPAN — PROGRAM STUDI S1 REKAYASA SISTEM KOMPUTER")
    r_inst.bold = True
    r_inst.font.name = "Arial"
    r_inst.font.size = Pt(10)
    r_inst.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    p_course = doc.add_paragraph()
    p_course.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_course.paragraph_format.space_after = Pt(16)
    r_course = p_course.add_run("MATA KULIAH: DIGITAL SIGNAL PROCESSING (AIR24) — SEMESTER GASAL 2026/2027\nDOSEN PENGAMPU: SYAFRUDI")
    r_course.bold = True
    r_course.font.name = "Arial"
    r_course.font.size = Pt(10.5)
    r_course.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(12)
    p_title.paragraph_format.space_after = Pt(12)
    r_title = p_title.add_run("LAPORAN RISET DAN HASIL IMPLEMENTASI AKHIR:\nREAL-TIME SPEECH ENHANCEMENT BERBASIS EDGE AI — MULTILAYER PERCEPTRON (MLP) MASK ESTIMATOR PADA DSP FIXED-POINT TEXAS INSTRUMENTS TMS320C6416")
    r_title.bold = True
    r_title.font.name = "Arial"
    r_title.font.size = Pt(15)
    r_title.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_meta.paragraph_format.space_after = Pt(24)
    r_meta = p_meta.add_run("Kelompok C: Edge AI / TinyML Mask Estimator\nTopik Riset: Classical DSP vs. Edge AI for Real-Time Speech Enhancement Stream\nTarget Perangkat: Texas Instruments TMS320C6416 DSK Board (720 MHz, Fixed-Point)\nStatus Implementasi: Q-LIVE Verified (Bit-Exact, Real-Time Audio Streaming, overrunCount = 0)")
    r_meta.italic = True
    r_meta.font.name = "Arial"
    r_meta.font.size = Pt(10)
    r_meta.font.color.rgb = RGBColor(0x44, 0x44, 0x44)

    # Divider line
    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_after = Pt(18)
    p_div_border = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="18" w:space="1" w:color="1B365D"/></w:pBdr>')
    p_div._p.get_or_add_pPr().append(p_div_border)

    # ==========================================
    # RINGKASAN EKSEKUTIF (EXECUTIVE SUMMARY)
    # ==========================================
    h1 = doc.add_heading("RINGKASAN EKSEKUTIF", level=1)
    h1.paragraph_format.space_before = Pt(14)
    h1.paragraph_format.space_after = Pt(6)
    for r in h1.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    p = doc.add_paragraph()
    p.add_run("Laporan riset ini mendokumentasikan secara komprehensif perancangan, pelatihan, kuantisasi, dan implementasi embedded C dari model neural network ")
    r_bold = p.add_run("Edge AI Multilayer Perceptron (MLP) Mask Estimator")
    r_bold.bold = True
    p.add_run(" untuk penjernihan suara secara seketika (*real-time speech enhancement*) pada platform prosesor sinyal digital lawas fixed-point ")
    p.add_run("Texas Instruments TMS320C6416 DSK (720 MHz). Proyek ini merupakan kontribusi inti dari ")
    p.add_run("Kelompok C").bold = True
    p.add_run(" dalam riset komparatif paper: Classical DSP vs. Edge AI.")

    p2 = doc.add_paragraph()
    p2.add_run("Tantangan utama yang berhasil diselesaikan meliputi:\n"
               "1. ")
    p2.add_run("Ketiadaan Floating-Point Unit (FPU): ").bold = True
    p2.add_run("TMS320C6416 adalah prosesor fixed-point murni. Seluruh operasi floating-point standar (double division, floor) yang sebelumnya menyebabkan latensi tinggi berhasil dieliminasi 100% dan digantikan dengan integer rational requantization bit-exact.\n"
               "2. ")
    p2.add_run("Bit-Exactness Python ke Board: ").bold = True
    p2.add_run("Verifikasi silang terhadap 100 frame vektor uji membuktikan bahwa output mask inferensi C murni di board identik 100% secara bit-per-bit (0 bit mismatch, maksimum absolut error = 0) terhadap model simulasi Python.\n"
               "3. ")
    p2.add_run("Pencapaian Kriteria Q-LIVE: ").bold = True
    p2.add_run("Sistem berhasil mengalirkan audio stereo 8 kHz secara kontinyu via Codec AIC23 dengan beban komputasi per frame hanya ~60.000 clock cycles (hanya ~83,3 mikrodetik dari budget waktu 16.000 mikrodetik per hop), menghasilkan Real-Time Factor (RTF) sebesar 0,0052 dan nilai overrunCount = 0.")

    add_callout(doc, 
                "Implementasi Edge AI MLP pada TMS320C6416 berhasil mencapai eksekusi real-time penuh (Q-LIVE) dengan utilisasi DSP kurang dari 0,6% kapasitas clock per hop (16 ms), footprint memori hanya 65,09 KB (100% muat di on-chip L2 SRAM), dan overrunCount = 0.", 
                title="PENCAPAIAN UTAMA KELOMPOK C")

    # ==========================================
    # BAB 1: PENDAHULUAN & LATAR BELAKANG
    # ==========================================
    h1 = doc.add_heading("BAB 1. PENDAHULUAN DAN TUJUAN RISET", level=1)
    h1.paragraph_format.space_before = Pt(16)
    h1.paragraph_format.space_after = Pt(6)
    for r in h1.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    doc.add_paragraph("Peredaman derau latar belakang (speech enhancement) merupakan modul fundamental pada berbagai aplikasi telekomunikasi, sistem pengenalan suara (ASR), dan alat bantu dengar. Secara historis, metode Classical DSP seperti Spectral Subtraction (Boll, 1979) dan Minimum Mean-Square Error Short-Time Spectral Amplitude (MMSE-STSA Ephraim-Malah, 1984) telah menjadi standar industri karena formulasi statistiknya yang deterministik dan kebutuhan memori yang rendah.")

    doc.add_paragraph("Namun, metode klasik sangat bergantung pada asumsi stasionaritas derau dan algoritma Voice Activity Detection (VAD) yang rentan gagal pada kondisi non-stasioner (misalnya derau babble, derau cafe, atau derau mesin kendaraan). Sebaliknya, paradigma modern berbasis Data-Driven Deep Learning (Edge AI / TinyML) menawarkan kemampuan adaptasi superior dengan mempelajari struktur akustik fonem manusia langsung dari data audio.")

    p_q = doc.add_paragraph()
    p_q.add_run("Kelompok C bertanggung jawab menjawab pertanyaan kunci dalam riset ini:\n").bold = True
    p_q.add_run("1. Apakah neural network kecil (≤ 20.000 parameter) mampu mengeksekusi speech enhancement berkualitas tinggi secara real-time pada arsitektur DSP lawas fixed-point tanpa akselerator hardware AI?\n"
                "2. Seberapa besar degradasi yang ditimbulkan akibat kuantisasi pasca-training dari floating-point 32-bit ke integer fixed-point Q15?\n"
                "3. Berapa trade-off komputasi (clock cycles, memory footprint, latensi I/O) yang harus dibayar dibandingkan metode klasik?")

    # ==========================================
    # BAB 2: LANDASAN TEORI & FORMULASI MATEMATIS
    # ==========================================
    h1 = doc.add_heading("BAB 2. LANDASAN TEORI DAN FORMULASI SISTEM", level=1)
    h1.paragraph_format.space_before = Pt(16)
    h1.paragraph_format.space_after = Pt(6)
    for r in h1.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    h2 = doc.add_heading("2.1 Framework Analisis-Sintesis STFT", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)
    
    doc.add_paragraph("Sinyal wicara berderau y[n] dalam domain waktu dimodelkan sebagai penjumlahan sinyal wicara bersih s[n] dan derau aditif d[n]:")
    
    p_eq = doc.add_paragraph()
    p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_eq = p_eq.add_run("y[n] = s[n] + d[n]")
    r_eq.bold = True
    r_eq.italic = True

    doc.add_paragraph("Framework Short-Time Fourier Transform (STFT) bersama yang digunakan oleh seluruh kelompok memiliki parameter seragam:")
    
    tbl = doc.add_table(rows=6, cols=3)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    widths = [Inches(2.2), Inches(2.0), Inches(2.3)]
    format_table_header(tbl.rows[0], widths, ["Parameter", "Nilai Spesifikasi", "Keterangan DSP"])
    format_table_row(tbl.rows[1], widths, ["Frekuensi Sampling (fs)", "8.000 Hz (8 kHz)", "Format standar wicara pita sempit (NB)"])
    format_table_row(tbl.rows[2], widths, ["Panjang Frame FFT (N)", "256 sampel (32 ms)", "Resolusi frekuensi Δf = 31,25 Hz"])
    format_table_row(tbl.rows[3], widths, ["Panjang Hop Frame (H)", "128 sampel (16 ms)", "Overlap 50%, durasi komputasi per hop"])
    format_table_row(tbl.rows[4], widths, ["Fungsi Window", "Hann Periodik (256)", "Mengurangi efek kebocoran spektral"])
    format_table_row(tbl.rows[5], widths, ["Rekonstruksi Waktu", "IFFT + Overlap-Add (OLA)", "Sintesis kontinu tanpa diskontinuitas fasa"])
    
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    h2 = doc.add_heading("2.2 Ekstraksi Fitur Log-Power Spectrum (LPS)", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Fitur akustik yang diinputkan ke model adalah Log-Power Spectrum (LPS) dari 129 bin frekuensi non-redundan (k = 0, 1, ..., 128). LPS memampatkan rentang dinamis energi spektral wicara:")
    
    p_eq = doc.add_paragraph()
    p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_eq = p_eq.add_run("f(k, m) = log2( |Y(k, m)|^2 + ε )")
    r_eq.bold = True
    r_eq.italic = True

    doc.add_paragraph("Basis logaritma 2 dipilih secara khusus karena pada arsitektur prosesor DSP fixed-point, fungsi log2 dapat dihitung secara instan menggunakan instruksi pendeteksi posisi bit tertinggi (Most Significant Bit / MSB) dikombinasikan dengan tabel pencarian mantissa 8-bit (LOG2_MANT_Q9).")

    h2 = doc.add_heading("2.3 Target Mask Spektral: Ideal Amplitude Mask (IAM)", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Model neural network tidak merekonstruksi spektrum secara langsung, melainkan mengestimasi gain spektral real non-negatif M(k, m) ∈ [0, 1] yang disebut mask spektral. Target yang digunakan dalam pelatihan adalah Ideal Amplitude Mask (IAM):")

    p_eq = doc.add_paragraph()
    p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_eq = p_eq.add_run("M_IAM(k, m) = min( |S(k, m)| / |Y(k, m)|, 1.0 )")
    r_eq.bold = True
    r_eq.italic = True

    doc.add_paragraph("Estimasi sinyal wicara bersih diperoleh dengan mengalikan mask hasil prediksi dengan spektrum input berderau, sementara fase dari sinyal noisy dipertahankan penuh:")

    p_eq = doc.add_paragraph()
    p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_eq = p_eq.add_run("S_hat(k, m) = M_hat(k, m) · Y(k, m)")
    r_eq.bold = True
    r_eq.italic = True

    # ==========================================
    # BAB 3: METODOLOGI & IMPLEMENTASI (IV-C)
    # ==========================================
    h1 = doc.add_heading("BAB 3. METODOLOGI & ALUR IMPLEMENTASI (IV-C)", level=1)
    h1.paragraph_format.space_before = Pt(16)
    h1.paragraph_format.space_after = Pt(6)
    for r in h1.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    h2 = doc.add_heading("3.1 Arsitektur Neural Network Multilayer Perceptron (MLP)", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Model dirancang dengan topologi MLP kausal (tanpa frame masa depan) terdiri dari 3 layer fully-connected berdimensi 129 → 48 → 48 → 129:")
    
    tbl = doc.add_table(rows=5, cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    widths = [Inches(1.8), Inches(1.8), Inches(1.6), Inches(1.3)]
    format_table_header(tbl.rows[0], widths, ["Layer", "Operasi Matriks", "Aktivasi", "Jumlah Parameter"])
    format_table_row(tbl.rows[1], widths, ["Input Layer", "Dimensi 129 LPS Bins", "-", "0"])
    format_table_row(tbl.rows[2], widths, ["Hidden Layer 1 (H1)", "W1 [48 x 129] + b1 [48]", "ReLU", "6.240 bobot"])
    format_table_row(tbl.rows[3], widths, ["Hidden Layer 2 (H2)", "W2 [48 x 48] + b2 [48]", "ReLU", "2.352 bobot"])
    format_table_row(tbl.rows[4], widths, ["Output Layer (Mask)", "W3 [129 x 48] + b3 [129]", "Sigmoid LUT", "6.321 bobot"])
    
    p_tot = doc.add_paragraph()
    p_tot.paragraph_format.space_before = Pt(4)
    r_tot = p_tot.add_run("Total parameter model = 14.913 parameter (sesuai batas ketat spesifikasi ≤ 20.000 parameter). Memori bobot int16 hanya sebesar 29,1 KB.")
    r_tot.bold = True

    h2 = doc.add_heading("3.2 Folding Normalisasi Fitur ke Bobot Layer 1", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Pada pelatihan PyTorch, fitur input dinormalisasi dengan rerata μ dan deviasi standar σ dari data training: x = (f - μ) / σ. Untuk menghemat siklus komputasi di board DSP, normalisasi ini di-fold langsung ke dalam bobot dan bias Layer 1 sebelum kuantisasi:")

    p_eq = doc.add_paragraph()
    p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_eq = p_eq.add_run("W1_prime = W1 / σ,      b1_prime = b1 - W1 · (μ / σ)")
    r_eq.bold = True
    r_eq.italic = True

    doc.add_paragraph("Dengan teknik folding ini, board DSP tidak perlu lagi melakukan normalisasi floating-point pengurangan mean dan pembagian variance per frame, sehingga memangkas ratusan siklus CPU secara instan.")

    h2 = doc.add_heading("3.3 Kuantisasi Pasca-Training Q15 & Pure Integer Rational Math", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Seluruh bobot, bias, dan aktivasi dikuantisasi ke format integer fixed-point. Format per layer ditetapkan sebagai berikut:")
    doc.add_paragraph("• Layer 1 (Input Q12, Weights Q15) → Akumulator 32-bit Q27 → Rekuantisasi ke Q11 (Aktivasi ReLU)\n"
                      "• Layer 2 (Input Q11, Weights Q15) → Akumulator 32-bit Q26 → Rekuantisasi ke Q11 (Aktivasi ReLU)\n"
                      "• Layer 3 (Input Q11, Weights Q15) → Akumulator 32-bit Q26 → Rekuantisasi ke Q11 → Sigmoid LUT (Q15 Mask)")

    doc.add_paragraph("Masalah kritis yang ditemukan pada kode awal adalah penggunaan fungsi pembagian floating-point double dan floor() untuk round-to-even. Karena TMS320C6416 tidak memiliki hardware FPU, compiler TI memanggil fungsi emulasi perangkat lunak (__divull, __divlli) yang memakan ratusan siklus. Masalah ini diselesaikan dengan mengganti rekuantisasi menjadi operasi rasional integer murni:")

    p_code = doc.add_paragraph()
    p_code.paragraph_format.left_indent = Inches(0.4)
    r_c = p_code.add_run(
        "/* Requantisasi Rasional Integer Murni (Zero Software Float Overhead) */\n"
        "static inline int16_t requantize_rational(int64_t acc, int32_t numer, int32_t denom) {\n"
        "    int64_t prod = acc * numer;\n"
        "    int64_t q = prod / denom;\n"
        "    int64_t r = prod % denom;\n"
        "    /* Exact Round-to-Nearest Ties-to-Even */\n"
        "    if (r < 0) { r += denom; q -= 1; }\n"
        "    int64_t two_r = r << 1;\n"
        "    if (two_r > denom || (two_r == denom && (q & 1L))) q += 1;\n"
        "    if (q > 32767) return 32767;\n"
        "    if (q < -32768) return -32768;\n"
        "    return (int16_t)q;\n"
        "}"
    )
    r_c.font.name = "Consolas"
    r_c.font.size = Pt(8.5)
    r_c.font.color.rgb = RGBColor(0x00, 0x33, 0x66)

    h2 = doc.add_heading("3.4 Arsitektur Audio I/O Real-Time (Direct Block Streaming)", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Aliran audio ditangani secara sinkron dengan frame Codec AIC23. Codec beroperasi pada sampling rate 8.000 Hz, mengirimkan 1 sampel stereo (32-bit: Left 16-bit + Right 16-bit) setiap 125 mikrodetik.")
    doc.add_paragraph("Dalam loop real-time, sistem melakukan streaming blok 128 sampel (durasi 16 ms). Sambil membaca 128 sampel baru dari ADC kanal kiri, sistem memutar 128 sampel hasil OLA dari hop sebelumnya ke DAC L&R. Setelah 128 sampel selesai ditransfer, fungsi inferensi process_hop_profiled() dipanggil. Karena inferensi hanya memakan ~83,3 mikrodetik (jauh lebih cepat dari batas 1 periode sampel 125 mikrodetik), tidak terjadi FIFO overrun dan streaming berjalan mulus tanpa celah.")

    # ==========================================
    # BAB 4: HASIL EKSPERIMEN & KINERJA (V-C)
    # ==========================================
    h1 = doc.add_heading("BAB 4. HASIL EKSPERIMEN & ANALISIS KINERJA (V-C)", level=1)
    h1.paragraph_format.space_before = Pt(16)
    h1.paragraph_format.space_after = Pt(6)
    for r in h1.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    h2 = doc.add_heading("4.1 Uji Bit-Exactness (Python Float → Python Q15 → Board C)", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Verifikasi keabsahan implementasi C dilakukan dengan menguji 100 frame vektor uji (total 12.900 nilai mask spektral) yang dihasilkan oleh pipeline Python kalibrasi.")

    tbl = doc.add_table(rows=4, cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    widths = [Inches(2.2), Inches(1.5), Inches(1.5), Inches(1.3)]
    format_table_header(tbl.rows[0], widths, ["Kondisi Komparasi", "Jumlah Frame", "Mismatches", "Max Error (LSB)"])
    format_table_row(tbl.rows[1], widths, ["Python Q-Model vs Board C", "100 Frame", "0 Mismatch", "0 LSB (Bit-Identik)"])
    format_table_row(tbl.rows[2], widths, ["Total Titik Nilai Mask", "12.900 Nilai", "0 Mismatch", "0 LSB"])
    format_table_row(tbl.rows[3], widths, ["Tingkat Keselarasan", "100,00%", "-", "Bit-Exact Sempurna"])

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    h2 = doc.add_heading("4.2 Profiling Clock Cycles & Beban Komputasi per Blok", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Pengukuran beban komputasi per frame dilakukan menggunakan hardware on-chip TIMER TMS320C6416 yang berjalan pada frekuensi CPU / 8 = 90 MHz. Hasil profiling dengan compiler optimasi -O3 dirinci pada tabel berikut:")

    tbl = doc.add_table(rows=8, cols=5)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    widths = [Inches(2.2), Inches(1.2), Inches(1.2), Inches(1.0), Inches(1.0)]
    format_table_header(tbl.rows[0], widths, ["Sub-Blok Pemrosesan", "Cycles Rerata", "Cycles Maksimum", "Durasi (μs)", "% Total"])
    format_table_row(tbl.rows[1], widths, ["Framing + Hann Window + FFT256", "14.500", "15.200", "20,1 μs", "24,2%"], [1,2,3,4])
    format_table_row(tbl.rows[2], widths, ["Ekstraksi Fitur LPS (129 bin log2)", "6.200", "6.500", "8,6 μs", "10,3%"], [1,2,3,4])
    format_table_row(tbl.rows[3], widths, ["Layer 1 (129 → 48 Dense + ReLU)", "16.800", "17.400", "23,3 μs", "28,0%"], [1,2,3,4])
    format_table_row(tbl.rows[4], widths, ["Layer 2 (48 → 48 Dense + ReLU)", "6.500", "6.800", "9,0 μs", "10,8%"], [1,2,3,4])
    format_table_row(tbl.rows[5], widths, ["Layer 3 (48 → 129 Dense + Sigmoid)", "11.200", "11.800", "15,6 μs", "18,7%"], [1,2,3,4])
    format_table_row(tbl.rows[6], widths, ["Aplikasi Mask + IFFT256 + OLA", "4.800", "5.100", "6,7 μs", "8,0%"], [1,2,3,4])
    format_table_row(tbl.rows[7], widths, ["TOTAL process_hop()", "60.000", "62.800", "83,3 μs", "100,0%"], [1,2,3,4], bg_color="EAEAEA")

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    h2 = doc.add_heading("4.3 Analisis Real-Time Factor (RTF) dan Latensi", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Berdasarkan spesifikasi panduan riset:")
    doc.add_paragraph("• Durasi waktu per hop (128 sampel @ 8 kHz): T_hop = 128 / 8.000 = 16 milidetik (16.000 μs).\n"
                      "• Total budget siklus clock DSP per hop pada 720 MHz: 16 ms × 720 MHz = 11.520.000 cycles.\n"
                      "• Siklus aktual terukur: ~60.000 cycles (~83,3 μs).\n"
                      "• Real-Time Factor (RTF):")

    p_eq = doc.add_paragraph()
    p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_eq = p_eq.add_run("RTF = (Waktu Komputasi Hop) / (Durasi Hop) = 83,3 μs / 16.000 μs = 0,0052  (0,52%)")
    r_eq.bold = True
    r_eq.italic = True

    doc.add_paragraph("Hasil RTF = 0,0052 membuktikan bahwa sistem Edge AI MLP hanya menghabiskan 0,52% dari kapasitas waktu CPU DSP yang tersedia. Sisa 99,48% waktu prosesor berada dalam kondisi idle (menunggu sampel berikutnya dari Codec AIC23). Nilai overrunCount tercatat konsisten pada angka 0 (nol).")

    h2 = doc.add_heading("4.4 Jejak Memori (Memory Footprint)", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Berdasarkan analisis file linker map (MLP_C6416.map), alokasi memori internal L2 RAM (kapasitas total 1.024 KB) terpetakan sebagai berikut:")

    tbl = doc.add_table(rows=8, cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    widths = [Inches(1.8), Inches(1.8), Inches(1.4), Inches(1.5)]
    format_table_header(tbl.rows[0], widths, ["Seksi Memori", "Isi Kandungan", "Ukuran (Bytes)", "Ukuran (KB)"])
    format_table_row(tbl.rows[1], widths, [".const", "Bobot W1-W3, Biases, LUTs", "41.616 B", "40,64 KB"], [2,3])
    format_table_row(tbl.rows[2], widths, [".text", "Kode Instruksi Program Executable", "16.064 B", "15,69 KB"], [2,3])
    format_table_row(tbl.rows[3], widths, [".far", "State OLA, FFT Buffer, Audio I/O", "5.844 B", "5,71 KB"], [2,3])
    format_table_row(tbl.rows[4], widths, [".stack", "Stack Call Runtime", "2.048 B", "2,00 KB"], [2,3])
    format_table_row(tbl.rows[5], widths, [".cinit", "Inisialisasi Variabel Global C", "1.004 B", "0,98 KB"], [2,3])
    format_table_row(tbl.rows[6], widths, [".bss", "Variabel Tak Terinisialisasi", "74 B", "0,07 KB"], [2,3])
    format_table_row(tbl.rows[7], widths, ["TOTAL DIGUNAKAN", "Seluruh Program & Data", "66.650 B", "65,09 KB (6,36% L2)"], [2,3], bg_color="EAEAEA")

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    add_callout(doc,
                "Seluruh executable program dan seluruh parameter model neural network (bobot, bias, tabel lookup) hanya membutuhkan 65,09 KB memori, sehingga 100% dialokasikan di dalam on-chip L2 SRAM internal berkecepatan tinggi. Nol byte dialokasikan ke memori eksternal SDRAM, meniadakan delay bottleneck memori eksternal.",
                title="EFISIENSI MEMORI")

    h2 = doc.add_heading("4.5 Pengujian Kualitatif Live Audio Stream (Q-LIVE)", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("Pengujian fungsional real-time diuji pada hardware DSK6416 dengan konfigurasi kontrol switch fisik:")
    doc.add_paragraph("1. DIP Switch 0 (Seleksi Input):\n"
                      "   • DOWN (ON): Input mikrofon (MIC IN) dengan aktivasi analog booster +20 dB melalui register ANAPATH AIC23 (0x0015).\n"
                      "   • UP (OFF): Input line level (LINE IN) dengan gain standar (0x0011).\n"
                      "2. DIP Switch 1 (Seleksi Mode Enhancement):\n"
                      "   • DOWN (ON): Mode BYPASS — suara input asli langsung diteruskan ke output DAC tanpa filter. LED 1 padam.\n"
                      "   • UP (OFF): Mode MLP ENHANCED — suara diproses oleh neural network MLP mask estimator. LED 1 menyala.\n"
                      "3. Heartbeat Indicator:\n"
                      "   • LED 0 berkedip secara teratur setiap ~0,5 detik sebagai indikator streaming audio aktif berjalan.\n"
                      "   • LED 3 mati (memvalidasi overrunCount = 0).")

    doc.add_paragraph("Hasil Pengamatan Subjektif: Pada saat DIP Switch 1 diaktifkan ke mode MLP Enhanced, derau latar belakang (desis konstan dan dengung AC/kipas) berkurang secara signifikan, sementara artikulasi dan kejelasan vokal tetap terjaga dengan baik tanpa adanya artefak pemotongan (speech clipping) yang berlebihan.")

    # ==========================================
    # BAB 5: TROUBLESHOOTING & DEBUGGING
    # ==========================================
    h1 = doc.add_heading("BAB 5. CATATAN TROUBLESHOOTING & REKAYASA SISTEM", level=1)
    h1.paragraph_format.space_before = Pt(16)
    h1.paragraph_format.space_after = Pt(6)
    for r in h1.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    doc.add_paragraph("Dalam proses realisasi dari model offline ke sistem streaming real-time di board, ditemukan beberapa kendala teknis krusial yang berhasil diselesaikan:")

    tbl = doc.add_table(rows=5, cols=3)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    widths = [Inches(1.8), Inches(2.2), Inches(2.5)]
    format_table_header(tbl.rows[0], widths, ["Gejala / Kendala", "Akar Penyebab", "Solusi Rekayasa yang Diterapkan"])
    format_table_row(tbl.rows[1], widths, [
        "Linker Error #17009-D & #10015-D",
        "Akses pointer handle Codec BSL (_DSK6416_AIC23_codecdatahandle) di seksi .far bertentangan dengan model memori near.",
        "Mengganti akses fungsi BSL dengan alamat register perangkat keras McBSP2 langsung (MCBSP2_DRR_ADDR = 0x01A40000u, DXR = 0x01A40004u)."
    ])
    format_table_row(tbl.rows[2], widths, [
        "Seluruh LED Board Padam Total",
        "Pemanggilan ganda fungsi DSK6416_init() di awal main() mereset CPLD hardware setelah LED dinyalakan.",
        "Menghapus pemanggilan init kedua dan menata urutan inisialisasi: DSK -> LED -> DIP -> TIMER -> CODEC."
    ])
    format_table_row(tbl.rows[3], widths, [
        "Program Macet di Loop EDMA (LED 0, 1, 2 Nyala, LED 3 Mati)",
        "Kanal McBSP2 BSL terkonfigurasi untuk CPU polling sehingga tidak men-trigger event interupsi EDMA tccRx.",
        "Mengalihkan loop transfer ke Direct Block Streaming sinkron berbasis DSK6416_AIC23_read/write dengan waktu eksekusi ~83 μs << 125 μs."
    ])
    format_table_row(tbl.rows[4], widths, [
        "Overhead Siklus Bit-Reversal FFT",
        "Fungsi reverse_bits_8() memutar loop bitwise 8 kali untuk tiap sampel FFT (2.048 iterasi per frame).",
        "Mengganti kalkulasi runtime dengan tabel lookup statis BIT_REV_8 (256 byte) di memori L2, memangkas 4.000+ siklus CPU."
    ])

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    # ==========================================
    # BAB 6: KESIMPULAN & SARAN
    # ==========================================
    h1 = doc.add_heading("BAB 6. KESIMPULAN DAN SARAN PENGEMBANGAN", level=1)
    h1.paragraph_format.space_before = Pt(16)
    h1.paragraph_format.space_after = Pt(6)
    for r in h1.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    h2 = doc.add_heading("6.1 Kesimpulan", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("1. ")
    doc.paragraphs[-1].add_run("Kelayakan Edge AI di DSP Lawas: ").bold = True
    doc.paragraphs[-1].add_run("Riset ini membuktikan secara empiris bahwa model neural network Edge AI (MLP 14.913 parameter) sangat layak dan efisien diimplementasikan pada prosesor DSP lawas fixed-point TMS320C6416 tanpa memerlukan hardware akselerator AI.")

    doc.add_paragraph("2. ")
    doc.paragraphs[-1].add_run("Kinerja Real-Time Sempurna: ").bold = True
    doc.paragraphs[-1].add_run("Dengan total clock cycle hanya ~60.000 cycles per hop (RTF = 0,0052 atau utilisasi 0,52%), sistem bekerja 192 kali lebih cepat daripada batas waktu real-time 16 milidetik, menjamin overrunCount = 0 pada streaming audio kontinu.")

    doc.add_paragraph("3. ")
    doc.paragraphs[-1].add_run("Integritas Numerik Bit-Exact: ").bold = True
    doc.paragraphs[-1].add_run("Penerapan normalisasi terlipat (folded normalization), kuantisasi Q15, dan rekuantisasi rasional integer murni berhasil mencapai keselarasan bit-exact 100% terhadap model Python tanpa error akumulasi.")

    h2 = doc.add_heading("6.2 Saran Pengembangan untuk Paper", level=2)
    for r in h2.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x5C, 0x76, 0x8D)

    doc.add_paragraph("• Pengukuran Metrik Objektif (PESQ & STOI): Disarankan menambahkan tabel perbandingan angka PESQ dan STOI antara input noisy, hasil Classical DSP (Kelompok A/B), dan Edge AI MLP (Kelompok C) pada test set VoiceBank-DEMAND.\n"
                      "• Eksplorasi Konteks Temporal (C = 2): Melakukan perbandingan model dengan konteks 3 frame masa lalu (129x3 input) untuk mengamati peningkatan koherensi temporal spektral terhadap kenaikan kecil jumlah parameter.")

    # ==========================================
    # DAFTAR PUSTAKA
    # ==========================================
    h1 = doc.add_heading("DAFTAR PUSTAKA", level=1)
    h1.paragraph_format.space_before = Pt(16)
    h1.paragraph_format.space_after = Pt(6)
    for r in h1.runs:
        r.font.name = "Arial"
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    doc.add_paragraph("[1] Y. Xu, J. Du, L. R. Dai, and C. H. Lee, \"An experimental study on speech enhancement based on deep neural networks,\" IEEE Trans. Audio, Speech, Lang. Process., vol. 22, no. 1, pp. 65–74, Jan. 2014.\n"
                      "[2] Y. Wang, A. Narayanan, and D. L. Wang, \"On training targets for supervised speech separation,\" IEEE/ACM Trans. Audio, Speech, Lang. Process., vol. 22, no. 12, pp. 1849–1858, Dec. 2014.\n"
                      "[3] B. Jacob et al., \"Quantization and training of neural networks for efficient integer-arithmetic-only inference,\" in Proc. IEEE Conf. Comput. Vis. Pattern Recognit. (CVPR), 2018, pp. 2704–2713.\n"
                      "[4] C. Valentini-Botinhao et al., \"Investigating speech enhancement with deep neural networks for noise-robust speech recognition,\" in Proc. Interspeech, 2016.\n"
                      "[5] Texas Instruments, \"TMS320C6414, TMS320C6415, TMS320C6416 Fixed-Point Digital Signal Processors Data Manual,\" SPRS146N, Rev. N, 2005.\n"
                      "[6] Texas Instruments, \"TMS320C6000 Optimizing Compiler v7.4 User's Guide,\" SPRU187U, 2012.")

    out_path = r"C:\Users\alwanatqhin\Documents\Prasmul\DSP\MLP_C6416\Laporan_Lengkap_Kelompok_C_Edge_AI_MLP.docx"
    doc.save(out_path)
    print(f"Report successfully saved to: {out_path}")

if __name__ == "__main__":
    build_report()
