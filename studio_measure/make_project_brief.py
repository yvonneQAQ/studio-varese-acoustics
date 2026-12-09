"""Build the one-page English handout from the saved studio measurement results."""

from pathlib import Path
import json

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer
from pypdf import PdfReader


ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
PDF = OUT / "pdf/studio_varese_project_brief_2026-12-08.pdf"
TEXT = OUT / "studio_varese_project_brief_2026-12-08.txt"
NOISE = json.loads((OUT / "studio_noise_four_rounds_2026-12-07/all_rounds.json").read_text())
RIR = json.loads((OUT / "studio_rir_six_positions_2026-12-07/analysis_data.json").read_text())

FONT_DIR = Path("/System/Library/Fonts/Supplemental")
pdfmetrics.registerFont(TTFont("BriefArial", str(FONT_DIR / "Arial.ttf")))
pdfmetrics.registerFont(TTFont("BriefArialBold", str(FONT_DIR / "Arial Bold.ttf")))
pdfmetrics.registerFontFamily("BriefArial", normal="BriefArial", bold="BriefArialBold")

INK = colors.HexColor("#173648")
ACCENT = colors.HexColor("#087e8b")
MUTED = colors.HexColor("#526570")
WIDTH = letter[0] - 84
STYLES = {
    "eyebrow": ParagraphStyle("eyebrow", fontName="BriefArialBold", fontSize=8,
                               leading=10, textColor=ACCENT, spaceAfter=6),
    "title": ParagraphStyle("title", fontName="BriefArialBold", fontSize=23,
                             leading=27, textColor=INK, spaceAfter=4),
    "subtitle": ParagraphStyle("subtitle", fontName="BriefArial", fontSize=10.6,
                                leading=14, textColor=INK, spaceAfter=5),
    "meta": ParagraphStyle("meta", fontName="BriefArial", fontSize=8.2,
                            leading=11, textColor=MUTED, spaceAfter=6),
    "heading": ParagraphStyle("heading", fontName="BriefArialBold", fontSize=10,
                               leading=13, textColor=ACCENT, spaceBefore=7, spaceAfter=4,
                               keepWithNext=True),
    "body": ParagraphStyle("body", fontName="BriefArial", fontSize=9.6,
                            leading=12.8, textColor=INK, spaceAfter=4),
    "cell": ParagraphStyle("cell", fontName="BriefArial", fontSize=8.9,
                            leading=11.6, textColor=INK),
    "cellhead": ParagraphStyle("cellhead", fontName="BriefArialBold", fontSize=8.5,
                                leading=11, textColor=colors.white),
    "note": ParagraphStyle("note", fontName="BriefArial", fontSize=8,
                            leading=10.5, textColor=MUTED, spaceAfter=3),
}

STORY = []
PLAIN = []


def add(text, style="body"):
    STORY.append(Paragraph(text, STYLES[style]))
    import re
    PLAIN.append(re.sub("<[^>]+>", "", text).replace("&amp;", "&"))


def section(title, body):
    add(title, "heading")
    add(body)


add("PROJECT BRIEF / DECEMBER 2026", "eyebrow")
add("Measuring Studio Varèse", "title")
add("Noise, room impulse responses, and a semi-automated REW workflow", "subtitle")
add("Yvonne Yuan | UCSB | Measurements: December 7, 2026 | Summary: December 8, 2026", "meta")

add((
    "I built a Python workflow around Room EQ Wizard (REW), its local API, and rew-iqc "
    "to measure noise and room impulse responses (RIRs), generate reports, and establish "
    "a baseline for placement, treatment, and speaker-EQ experiments."
))

section("Setup and measurement procedure", (
    "<b>Room:</b> 200 × 240 × 100 in (78.7 m³). "
    "<b>Input:</b> AKG C414 XLS → DM3 USB input 9 → REW. "
    "S1: Dynaudio LYD 7. Source outputs: USB 1 and 4. "
    "Mic orientation: front wall throughout the IR survey."
))
add(
    "<b>Noise:</b> four 60 s captures at one fixed point; automated averaging, timing, retrieval, "
    "and plotting. Provisional level reference: a 1 kHz tone measured at 64.2 dBA with "
    "iPhone/NIOSH SLM."
)
add(
    "<b>RIR:</b> two fixed sources × six receivers; 34 sweeps saved (20 Hz-20 kHz, 48 kHz, 256k). "
    "Manual sweep starts (automatic control required REW Pro); automated output switching, export, "
    "repeat checks, and analysis. Primary set: latest two captures per path (24); 10 extras retained."
)

add("Measured results", "heading")
figure = OUT / "studio_varese_project_brief_figures_2026-12-08.png"
assert figure.is_file(), "Run plot_project_brief.py before building the PDF"
STORY.extend([Image(str(figure), width=WIDTH, height=WIDTH * 2.40 / 7.33), Spacer(1, 2)])
add(
    "<b>A:</b> R1: speakers on (count unrecorded); R2: all speakers off; R3/R4: only S1 powered, idle. "
    "Dashed: legacy NC15/20. dBA: synthesized octave-band estimates. "
    "<b>B:</b> each curve referenced to its 300-1000 Hz median; 1/12-octave smoothing. "
    "*P5 awaits repeatability review.", "note"
)
PLAIN.append("Figure: background-noise spectra with legacy NC15/20 curves, and S1 relative frequency response at six receiver positions.")
add(
    "<b>Noise:</b> provisional NC18 (R1), at or below NC15 (R2), and NC19 (R3/R4). "
    "Absolute accuracy and measurement-chain self-noise remain unverified."
)
add(
    "<b>Decay:</b> screened T20: 0.18-0.24 s at 500 Hz; 0.12-0.15 s at "
    "1-4 kHz. Only 28/48 path-band combinations passed paired-fit checks. T20 extrapolates "
    "a 20 dB decay segment to a 60 dB decay time."
)
add(
    "<b>Response:</b> S1: recurring 75 Hz dip; spatial mean peak near 192 Hz (approximately +7 dB). "
    "Median same-frequency spread across six positions over 60-300 Hz: about 9 dB per source. "
    "S2→P1: strong peak about 7 ms after the main IR peak."
)

section("AI contribution and deliverables", (
    "AI assisted with planning, coding, API operation, analysis, and writing. "
    "I handled hardware, microphone moves, phone readings, and sweep starts. "
    "Outputs: IR WAVs, frequency-response data, metadata, scripts, plots, and reports."
))

section("Limits and next step", (
    "Responses include speaker, room, and mic coloration. No timing reference or mic frequency-response "
    "calibration; omni intended, not independently verified. NC compliance and whole-room RT60 remain "
    "unvalidated. Next: recheck S1→P5, investigate placement/reflections, and test a small EQ trial "
    "with matched remeasurement. EQ has not been applied."
))


def decorate(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(ACCENT)
    canvas.setLineWidth(1.2)
    canvas.line(42, letter[1] - 31, letter[0] - 42, letter[1] - 31)
    canvas.setStrokeColor(colors.HexColor("#d7e3e8"))
    canvas.setLineWidth(0.5)
    canvas.line(42, 32, letter[0] - 42, 32)
    canvas.setFont("BriefArial", 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawString(42, 20, "Source: saved December 7 noise and RIR datasets; provisional engineering survey.")
    canvas.drawRightString(letter[0] - 42, 20, str(doc.page))
    canvas.restoreState()


PDF.parent.mkdir(parents=True, exist_ok=True)
doc = SimpleDocTemplate(str(PDF), pagesize=letter, rightMargin=42, leftMargin=42,
                        topMargin=41, bottomMargin=42, title="Measuring Studio Varèse",
                        author="Yvonne Yuan", subject="One-page project brief: noise and room impulse responses")
doc.build(STORY, onFirstPage=decorate, onLaterPages=decorate)
reader = PdfReader(PDF)
assert len(reader.pages) == 1, f"One-page handout required; found {len(reader.pages)} pages"
pdf_text = reader.pages[0].extract_text()
assert "Limits and next step" in pdf_text
assert "34 sweeps" in pdf_text
assert "64.2 dBA" in pdf_text
assert sum(1 for image in reader.pages[0].images) >= 1
TEXT.write_text("\n\n".join(PLAIN) + "\n")
print(json.dumps({"pdf": str(PDF), "text": str(TEXT), "pages": len(reader.pages),
                  "words": len(pdf_text.split()), "bytes": PDF.stat().st_size}, indent=2))
