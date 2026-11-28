"""Build analysis/CGPRR_calculations.xlsx: every number in the design note, as live formulas.

Every input lives on the Inputs sheet under a defined name (VRAM, MFU, CHATS_RESULT, ...).
Change one there (the panel's "re-plan with a different VRAM / traffic / price") and every
sheet recalculates. Run:  make calc   (or: uv run --with openpyxl python analysis/build_calculations.py)
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.worksheet import Worksheet

OUT = Path(__file__).with_name("CGPRR_calculations.xlsx")

FONT = "Arial"
BLUE = Font(name=FONT, size=10, color="0000FF")
BLACK = Font(name=FONT, size=10, color="000000")
GREEN = Font(name=FONT, size=10, color="008000")
BOLD = Font(name=FONT, size=10, bold=True)
TITLE = Font(name=FONT, size=13, bold=True)
HEAD = Font(name=FONT, size=10, bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
KEY_FILL = PatternFill("solid", fgColor="FFFF00")
OUT_FILL = PatternFill("solid", fgColor="E2EFDA")
THIN = Border(bottom=Side(style="thin", color="BFBFBF"))
WRAP = Alignment(wrap_text=True, vertical="top")

# Indian digit grouping for rupees: 1,23,45,678
INR = ('[>=10000000]"₹"##\\,##\\,##\\,##0;[>=100000]"₹"##\\,##\\,##0;"₹"#,##0')
NUM0, NUM1, NUM2, NUM3 = "#,##0", "#,##0.0", "#,##0.00", "#,##0.000"
PCT = "0.0%"

wb = Workbook()


def name(ws: Worksheet, nm: str, cell: str) -> None:
    col = "".join(c for c in cell if c.isalpha())
    row = "".join(c for c in cell if c.isdigit())
    ref = f"'{ws.title}'!${col}${row}"
    wb.defined_names[nm] = DefinedName(nm, attr_text=ref)


def header(ws: Worksheet, row: int, labels: list[str], widths: list[int] | None = None) -> None:
    for i, lab in enumerate(labels, 1):
        c = ws.cell(row=row, column=i, value=lab)
        c.font, c.fill, c.alignment = HEAD, HEAD_FILL, Alignment(wrap_text=True, vertical="center")
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w


def put(ws: Worksheet, cell: str, value: object, fmt: str | None = None, font: Font = BLACK,
        fill: PatternFill | None = None) -> None:
    c = ws[cell]
    c.value = value
    c.font = font
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill


# =============================================================================== Inputs
inp = wb.active
inp.title = "Inputs"
inp["A1"] = "Inputs: change these cells only (blue = input, yellow = key lever the panel may change)"
inp["A1"].font = TITLE
header(inp, 3, ["Input", "Value", "Unit", "Defined name", "Source / note"], [44, 14, 12, 18, 80])

INPUTS: list[tuple[str, str, float, str, str, str, bool]] = [
    # (section/label, name, value, unit, fmt, source, key?)
    ("— Hardware —", "", 0, "", "", "", False),
    ("GPU memory (VRAM)", "VRAM", 48, "GB", NUM0, "Case data, Exhibit 1 (RTX 6000 Ada, 48 GB)", True),
    ("Alternative card VRAM (what-if)", "VRAM_ALT", 96, "GB", NUM0, "Case data, Exhibit 1 comment: 'if a 96 GB card were available'", True),
    ("Runtime overhead, share of VRAM", "OVERHEAD_FRAC", 0.10, "", PCT, "Case data, B1 ('10% runtime overhead'); read as 10% of total VRAM", False),
    ("Bytes per GB", "GB_BYTES", 1e9, "bytes", "0.0E+0", "Assumption: decimal GB, as in Exhibit 3. A 48 GiB card has ~7% more headroom (conservative)", False),
    ("GPU FP16 tensor throughput (dense)", "TFLOPS_FP16", 364, "TFLOPS", NUM0, "NVIDIA RTX 6000 Ada datasheet, FP16 tensor w/ FP32 accumulate, dense. Verify against current datasheet", False),
    ("Model FLOP utilisation in prefill (MFU)", "MFU", 0.45, "", PCT, "Assumption, LEAST CERTAIN input: 4-bit weight kernels on Ada; measure in week 2 with vLLM benchmark", True),
    ("KV cache bytes per value, 16-bit", "KV_BYTES_16", 2, "bytes", NUM0, "Case B1", False),
    ("KV cache bytes per value, 8-bit", "KV_BYTES_8", 1, "bytes", NUM0, "Case B1", False),
    ("Sequence length for B1", "B1_SEQ", 3500, "tokens", NUM0, "Case B1", False),
    ("— Counsellor Assist traffic —", "", 0, "", "", "", False),
    ("Chats per day, normal", "CHATS_NORMAL", 1500, "chats", NUM0, "Case data, Exhibit 2", True),
    ("Chats per day, counselling season", "CHATS_SEASON", 22000, "chats", NUM0, "Case data, Exhibit 2 (June-September)", True),
    ("Chats on result day", "CHATS_RESULT", 60000, "chats", NUM0, "Case data, Exhibit 2", True),
    ("Share of daily traffic 7-11 PM", "EVENING_SHARE", 0.70, "", PCT, "Case data, Exhibit 2", False),
    ("Length of evening window", "EVENING_HOURS", 4, "hours", NUM0, "Case data, Exhibit 2 (7 PM to 11 PM)", False),
    ("Worst-hour factor within the window", "PEAK_FACTOR", 1.0, "x", NUM2, "Assumption: uniform within 7-11 PM (lower bound). Set 1.3-1.5 to stress-test", True),
    ("Turns per chat", "TURNS", 6, "turns", NUM0, "Case data, Exhibit 2", False),
    ("Prompt tokens per turn (incl. retrieved context)", "PROMPT_TOK", 3200, "tokens", NUM0, "Case data, Exhibit 2 (consultant pipeline)", False),
    ("Output tokens per turn", "OUT_TOK", 280, "tokens", NUM0, "Case data, Exhibit 2", True),
    ("p95 time-to-first-token target", "TTFT_TARGET", 2.5, "s", NUM1, "Case data, Exhibit 2", False),
    ("p95 full-answer target", "FULL_TARGET", 9, "s", NUM1, "Case data, Exhibit 2", False),
    ("— Our design levers —", "", 0, "", "", "", False),
    ("Prompt tokens per turn, our design", "PROMPT_OURS", 1300, "tokens", NUM0, "Assumption: 400 system + 3 filtered chunks x 300. Hard filters let us send fewer chunks", True),
    ("Prefix-cache hit share of prompt", "CACHE_HIT", 0.30, "", PCT, "Assumption: system prompt + earlier turns reused across a chat; measure in load test", False),
    ("Share of turns answered by structured path (no LLM)", "ROUTE_SHARE", 0.60, "", PCT, "Assumption: fee/bond/seat/date lookups via rules (prototype shows the path). Measure on real logs", True),
    ("Target GPU utilisation for p95", "UTIL_TARGET", 0.70, "", PCT, "Assumption: keep queueing delay bounded at p95", False),
    ("Planned p95 TTFT (budget inside 2.5 s target)", "TTFT_PLAN", 1.5, "s", NUM1, "Assumption: leaves 1.0 s margin for queueing and retrieval", False),
    ("Speculative-decoding speed-up", "SPEC_FACTOR", 1.0, "x", NUM2, "1.0 = not used. ~1.5-2x is typical with a small draft model; test before relying on it", True),
    ("— Calendar —", "", 0, "", "", "", False),
    ("Normal days per year (Oct-May)", "DAYS_NORMAL", 243, "days", NUM0, "Calendar: Oct 31+Nov 30+Dec 31+Jan 31+Feb 28+Mar 31+Apr 30+May 31", False),
    ("Season days per year excl. result day", "DAYS_SEASON", 121, "days", NUM0, "Calendar: June-September = 122 days, minus result day", False),
    ("Result days per year", "DAYS_RESULT", 1, "days", NUM0, "Case data", False),
    ("Plan horizon", "YEARS", 3, "years", NUM0, "Case F1", False),
    ("— Hirrx Match —", "", 0, "", "", "", False),
    ("Resume backlog", "BACKLOG", 240000, "resumes", NUM0, "Case data, Exhibit 2", False),
    ("Share scanned", "SCANNED", 0.30, "", PCT, "Case data, Exhibit 2", False),
    ("Open jobs", "JOBS", 3500, "jobs", NUM0, "Case data, Exhibit 2", False),
    ("New resumes per week", "NEW_PER_WEEK", 4000, "resumes", NUM0, "Case data, Exhibit 2", True),
    ("Resume tokens after parsing", "RESUME_TOK", 1900, "tokens", NUM0, "Case data, Exhibit 2", False),
    ("Job description tokens", "JD_TOK", 700, "tokens", NUM0, "Case data, Exhibit 2", False),
    ("Structured-extraction output tokens", "EXTRACT_OUT", 300, "tokens", NUM0, "Assumption: JSON of degrees, positions, skills", False),
    ("OCR pages per scanned resume", "OCR_PAGES", 3, "pages", NUM0, "Assumption", False),
    ("OCR CPU seconds per page per core", "OCR_SEC_PAGE", 2, "s", NUM1, "Assumption: Tesseract-class OCR on CPU", False),
    ("CPU cores usable for OCR", "CPU_CORES", 56, "cores", NUM0, "Case data: 2 x 32 cores; 8 kept for serving", False),
    ("Embedding / re-ranker model size", "EMBED_PARAMS_B", 0.335, "B params", NUM3, "Assumption: e5-large-class encoder and cross-encoder", False),
    ("Re-rank candidates per job", "RERANK_CAND", 200, "pairs", NUM0, "Assumption: after eligibility filter and ANN search", False),
    ("Tokens per re-rank pair", "RERANK_TOK", 512, "tokens", NUM0, "Assumption: truncated resume + job", False),
    ("Jobs re-ranked per new resume", "RERANK_JOBS_NEW", 50, "jobs", NUM0, "Assumption: ANN candidates after specialty filter", False),
    ("KV memory for batch model at night", "BATCH_KV_GB", 20, "GB", NUM0, "Assumption: rest stays with the chat model", False),
    ("KV memory kept for chat at night", "NIGHT_CHAT_KV_GB", 6, "GB", NUM0, "Assumption: night chat traffic is light", False),
    ("Usable batch window per night", "NIGHT_WINDOW_H", 7, "hours", NUM1, "Case: 11 PM-7 AM, minus 1 h margin", False),
    ("Explanations per job (top-10)", "EXPL_PER_JOB", 10, "", NUM0, "Case: top-10 shown to HR", False),
    ("Explanations per new resume", "EXPL_PER_NEW", 5, "", NUM0, "Assumption: new resume enters ~5 top-10 lists", False),
    ("LLM explanation input / output tokens", "EXPL_IN", 2600, "tokens", NUM0, "Case: resume 1,900 + job 700", False),
    ("LLM explanation output tokens", "EXPL_OUT", 150, "tokens", NUM0, "Assumption: two lines", False),
    ("Batched decode speed-up for explanations", "EXPL_BATCH_SPEEDUP", 8, "x", NUM0, "Assumption: offline batch vs single stream", False),
    ("— Costs (INR, incl. GST) —", "", 0, "", "", "", False),
    ("Workstation (sunk)", "WS_COST", 1480000, "INR", INR, "Case data, Exhibit 1", False),
    ("UPS and cooling, one-time", "UPS_COST", 210000, "INR", INR, "Case data, Exhibit 1", False),
    ("UPS and AC upkeep per month", "UPKEEP_MONTH", 6500, "INR", INR, "Case data, Exhibit 1", False),
    ("Electricity tariff", "TARIFF", 9.8, "INR/kWh", NUM2, "Case data, Exhibit 1", True),
    ("Workstation power under load", "LOAD_KW", 1.2, "kW", NUM2, "Case data, Exhibit 1", False),
    ("Workstation power idle", "IDLE_KW", 0.35, "kW", NUM2, "Case data, Exhibit 1", False),
    ("Load hours per day", "LOAD_HOURS_DAY", 8, "hours", NUM1, "Assumption: 4 h evening peak + ~4 h-equivalent of day and night work", False),
    ("Dedicated AC average draw", "AC_KW_AVG", 0.9, "kW", NUM2, "Assumption: 1.5 t inverter AC ~1.5 kW at ~60% duty in Kolkata; not in case data", False),
    ("Second GPU", "GPU2_COST", 890000, "INR", INR, "Case data, Exhibit 1 (also used as replacement cost of a GPU)", True),
    ("Second GPU extra power, load / idle", "GPU2_LOAD_KW", 0.30, "kW", NUM2, "Assumption: 300 W board power under load", False),
    ("Second GPU extra power, idle", "GPU2_IDLE_KW", 0.03, "kW", NUM2, "Assumption", False),
    ("Junior engineer per month", "JUNIOR_MONTH", 55000, "INR", INR, "Case data, Exhibit 1", False),
    ("Junior months in horizon (Apr 2027-Nov 2029)", "JUNIOR_MONTHS", 32, "months", NUM0, "Case data: from April 2027", False),
    ("My CTC per year", "MY_CTC", 1200000, "INR", INR, "Candidate's own CTC (INR 12 L/yr). The case says count your own time as a cost", True),
    ("My months in horizon", "MY_MONTHS", 36, "months", NUM0, "Dec 2026-Nov 2029", False),
    ("GPU annual failure probability", "GPU_FAIL_P", 0.05, "", PCT, "Assumption: workstation GPU in 34-36 C room with dedicated AC", False),
    ("Other parts annual failure cost share", "OTHER_FAIL_P", 0.03, "", PCT, "Assumption: PSU, NVMe, fans; share of non-GPU workstation value", False),
    ("Cloud price, input", "CLOUD_IN", 42, "INR/M tok", NUM0, "Case data, Exhibit 1", True),
    ("Cloud price, output", "CLOUD_OUT", 170, "INR/M tok", NUM0, "Case data, Exhibit 1", True),
    ("Junior time still needed with cloud", "CLOUD_JUNIOR_SHARE", 0.5, "", PCT, "Assumption: no hardware ops, but evaluation and ingestion remain", False),
    ("Rental price per GPU-hour (F2)", "RENT_PRICE", 120, "INR/h", NUM0, "Assumption: 48 GB-class GPU in Indian clouds ~INR 100-180/h; verify current price lists", True),
    ("Rental occupancy of spare hours", "RENT_OCC", 0.5, "", PCT, "Assumption", False),
    ("Nights per year reserved for peak chat", "RESERVED_NIGHTS", 15, "nights", NUM0, "Assumption: result day and peak season nights", False),
]

row = 4
for label, nm, val, unit, fmt, src, key in INPUTS:
    if not nm:
        inp.cell(row=row, column=1, value=label).font = BOLD
        row += 1
        continue
    inp.cell(row=row, column=1, value=label).font = BLACK
    c = inp.cell(row=row, column=2, value=val)
    c.font, c.number_format = BLUE, fmt
    if key:
        c.fill = KEY_FILL
    inp.cell(row=row, column=3, value=unit).font = BLACK
    inp.cell(row=row, column=4, value=nm).font = BLACK
    s = inp.cell(row=row, column=5, value=src)
    s.font, s.alignment = BLACK, WRAP
    name(inp, nm, f"B{row}")
    row += 1

# Model table (Exhibit 3)
row += 1
inp.cell(row=row, column=1, value="Candidate models (Case data, Exhibit 3)").font = BOLD
row += 1
mh = row
for i, lab in enumerate(["Model", "Params (B)", "Layers", "KV heads", "Head dim", "Weights 4-bit (GB)",
                         "Weights 8-bit (GB)", "Decode tok/s (1 stream, 4-bit)", "Quality (300 Qs)"], 1):
    c = inp.cell(row=row, column=i, value=lab)
    c.font, c.fill, c.alignment = HEAD, HEAD_FILL, Alignment(wrap_text=True)
MODELS = {"S": (8, 32, 8, 128, 5.2, 8.9, 118, 0.61), "M": (14, 40, 8, 128, 8.9, 15.4, 74, 0.72),
          "L": (32, 64, 8, 128, 19.0, 34.5, 36, 0.81), "XL": (70, 80, 8, 128, 40.5, 73.0, 15, 0.84)}
FIELDS = ["P", "LAYERS", "KVH", "HD", "W4", "W8", "TOKS", "QUAL"]
FMTS = [NUM0, NUM0, NUM0, NUM0, NUM1, NUM1, NUM0, "0%"]
for m, vals in MODELS.items():
    row += 1
    inp.cell(row=row, column=1, value=f"Model {m}").font = BOLD
    for j, (f, v, fmt) in enumerate(zip(FIELDS, vals, FMTS), 2):
        c = inp.cell(row=row, column=j, value=v)
        c.font, c.number_format = BLUE, fmt
        name(inp, f"{f}_{m}", f"{get_column_letter(j)}{row}")
inp.freeze_panes = "A4"

# =============================================================================== B1
b1 = wb.create_sheet("B1_KV_cache")
b1["A1"] = "B1. KV-cache memory per token and concurrent 3,500-token sequences"
b1["A1"].font = TITLE
b1["A2"] = ("KV bytes per token = 2 (K and V) x layers x KV heads x head dim x bytes per value.  "
            "Free memory = VRAM - 4-bit weights - overhead (10% of VRAM).  Sequences = INT(free / KV per sequence).")
b1["A2"].alignment = WRAP
b1.merge_cells("A2:L2")
b1.row_dimensions[2].height = 30
header(b1, 4, ["Model", "KV precision", "Bytes per value", "KV bytes per token", "KV MB per token",
               "KV GB per 3,500-tok seq", "Weights 4-bit (GB)", "Overhead (GB)", "Free for KV (GB)",
               "Max concurrent seqs (48 GB)", "Free on 96 GB card (GB)", "Max seqs on 96 GB card"],
       [10, 12, 10, 14, 12, 14, 13, 12, 13, 14, 14, 14])
r = 5
for m in MODELS:
    for prec, nb in (("16-bit", "KV_BYTES_16"), ("8-bit", "KV_BYTES_8")):
        put(b1, f"A{r}", f"Model {m}", font=BOLD)
        put(b1, f"B{r}", prec)
        put(b1, f"C{r}", f"={nb}", NUM0, GREEN)
        put(b1, f"D{r}", f"=2*LAYERS_{m}*KVH_{m}*HD_{m}*C{r}", NUM0)
        put(b1, f"E{r}", f"=D{r}/10^6", NUM3)
        put(b1, f"F{r}", f"=D{r}*B1_SEQ/GB_BYTES", NUM3)
        put(b1, f"G{r}", f"=W4_{m}", NUM1, GREEN)
        put(b1, f"H{r}", "=OVERHEAD_FRAC*VRAM", NUM1)
        put(b1, f"I{r}", f"=VRAM-G{r}-H{r}", NUM1)
        put(b1, f"J{r}", f"=MAX(0,INT(I{r}/F{r}))", NUM0, fill=OUT_FILL)
        put(b1, f"K{r}", f"=VRAM_ALT-G{r}-OVERHEAD_FRAC*VRAM_ALT", NUM1)
        put(b1, f"L{r}", f"=MAX(0,INT(K{r}/F{r}))", NUM0, fill=OUT_FILL)
        r += 1
b1[f"A{r + 1}"] = ("Reading: Model L fits 26 sequences (16-bit KV) or 52 (8-bit KV); Model XL fits only 2 or 4, "
                   "so XL is not viable on 48 GB. A 96 GB card at the same bandwidth adds concurrency, not speed: "
                   "XL still decodes at 15 tok/s, so a 280-token answer takes ~19 s against a 9 s p95 target.")
b1[f"A{r + 1}"].alignment = WRAP
b1.merge_cells(f"A{r + 1}:L{r + 1}")
b1.row_dimensions[r + 1].height = 45
b1.freeze_panes = "A5"

# =============================================================================== B2
b2 = wb.create_sheet("B2_Capacity")
b2["A1"] = "B2. Demand in the worst hour, and what one GPU can serve within the p95 targets"
b2["A1"].font = TITLE
header(b2, 3, ["Day type", "Chats per day", "Requests / s", "Prompt tokens / s", "Output tokens / s",
               "LLM req/s, baseline (no routing)", "LLM req/s, our design"],
       [26, 14, 13, 15, 15, 17, 17, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14, 14])
DAYS = [("Normal day", "CHATS_NORMAL"), ("Season day", "CHATS_SEASON"), ("Result day (worst hour)", "CHATS_RESULT")]
for i, (lab, nm) in enumerate(DAYS):
    r = 4 + i
    put(b2, f"A{r}", lab, font=BOLD)
    put(b2, f"B{r}", f"={nm}", NUM0, GREEN)
    put(b2, f"C{r}", f"=B{r}*EVENING_SHARE/EVENING_HOURS*PEAK_FACTOR*TURNS/3600", NUM2, fill=OUT_FILL)
    put(b2, f"D{r}", f"=C{r}*PROMPT_TOK", NUM0, fill=OUT_FILL)
    put(b2, f"E{r}", f"=C{r}*OUT_TOK", NUM0, fill=OUT_FILL)
    put(b2, f"F{r}", f"=C{r}", NUM2)
    put(b2, f"G{r}", f"=C{r}*(1-ROUTE_SHARE)", NUM2)
b2["A8"] = ("Requests/s = chats x 70% / 4 h x worst-hour factor x 6 turns / 3,600. Result day: 60,000 x 0.7 / 4 = "
            "10,500 chats in the hour = 63,000 turns = 17.5 req/s, 56,000 prompt tok/s, 4,900 output tok/s.")
b2["A8"].alignment = WRAP
b2.merge_cells("A8:L8")
b2.row_dimensions[8].height = 30

b2["A10"] = "Design parameters"
b2["A10"].font = BOLD
header_row = 11
for i, lab in enumerate(["Design", "Prompt tokens", "Prefix-cache hit", "Structured-path share"], 1):
    c = b2.cell(row=header_row, column=i, value=lab)
    c.font, c.fill = HEAD, HEAD_FILL
put(b2, "A12", "Baseline (consultant)", font=BOLD)
put(b2, "B12", "=PROMPT_TOK", NUM0, GREEN)
put(b2, "C12", 0, PCT, BLUE)
put(b2, "D12", 0, PCT, BLUE)
put(b2, "A13", "Our design", font=BOLD)
put(b2, "B13", "=PROMPT_OURS", NUM0, GREEN)
put(b2, "C13", "=CACHE_HIT", PCT, GREEN)
put(b2, "D13", "=ROUTE_SHARE", PCT, GREEN)

CAP_HEAD = ["Model", "Design", "Prompt tok", "Uncached prompt tok", "Effective bandwidth (GB/s)",
            "Min decode step (s)", "Context per seq (tok)", "KV per seq, 8-bit (GB)", "Free for KV (GB)",
            "Max step for 9 s p95 (s)", "Batch limit: latency", "Batch limit: memory", "Batch used",
            "Meets p95 full answer?", "Decode step at batch (s)", "Per-stream tok/s", "Prefill GPU-s / req (= TTFT at no queue)",
            "Decode GPU-s / req", "GPU-s / req", "Capacity req/s @ target util", "GPUs needed: season",
            "GPUs needed: result day", "Quality (Exhibit 3)"]
cap_row = 16
b2[f"A{cap_row - 1}"] = ("Capacity per model and design (one GPU, 4-bit weights, 8-bit KV, continuous batching). "
                         "Bandwidth is calibrated from measured single-stream decode: GB/s = weights x tok/s.")
b2[f"A{cap_row - 1}"].font = BOLD
for i, lab in enumerate(CAP_HEAD, 1):
    c = b2.cell(row=cap_row, column=i, value=lab)
    c.font, c.fill, c.alignment = HEAD, HEAD_FILL, Alignment(wrap_text=True, vertical="center")
b2.row_dimensions[cap_row].height = 58
r = cap_row + 1
CAP_ROWS: dict[tuple[str, str], int] = {}
for m in MODELS:
    for drow, dname in ((12, "Baseline"), (13, "Ours")):
        CAP_ROWS[(m, dname)] = r
        put(b2, f"A{r}", f"Model {m}", font=BOLD)
        put(b2, f"B{r}", dname)
        put(b2, f"C{r}", f"=$B${drow}", NUM0)
        put(b2, f"D{r}", f"=C{r}*(1-$C${drow})", NUM0)
        put(b2, f"E{r}", f"=W4_{m}*TOKS_{m}", NUM0)
        put(b2, f"F{r}", f"=1/TOKS_{m}", "0.0000")
        put(b2, f"G{r}", f"=C{r}+OUT_TOK/2", NUM0)
        put(b2, f"H{r}", f"=2*LAYERS_{m}*KVH_{m}*HD_{m}*KV_BYTES_8*G{r}/GB_BYTES", NUM3)
        put(b2, f"I{r}", f"=VRAM-W4_{m}-OVERHEAD_FRAC*VRAM", NUM1)
        put(b2, f"J{r}", "=(FULL_TARGET-TTFT_PLAN)/OUT_TOK*SPEC_FACTOR", "0.0000")
        put(b2, f"K{r}", f"=IF(J{r}>F{r},INT((J{r}-F{r})*E{r}/H{r}),0)", NUM0)
        put(b2, f"L{r}", f"=MAX(0,INT(I{r}/H{r}))", NUM0)
        put(b2, f"M{r}", f"=MIN(K{r},L{r})", NUM0)
        put(b2, f"N{r}", f'=IF(M{r}>=1,"yes","NO")', fill=OUT_FILL)
        put(b2, f"O{r}", f"=IF(M{r}>=1,F{r}+M{r}*H{r}/E{r},0)", "0.0000")
        put(b2, f"P{r}", f"=IF(M{r}>=1,SPEC_FACTOR/O{r},0)", NUM1)
        put(b2, f"Q{r}", f"=2*P_{m}*10^9*D{r}/(TFLOPS_FP16*10^12*MFU)", NUM3)
        put(b2, f"R{r}", f"=IF(M{r}>=1,OUT_TOK*O{r}/(M{r}*SPEC_FACTOR),0)", NUM3)
        put(b2, f"S{r}", f"=Q{r}+R{r}", NUM3)
        put(b2, f"T{r}", f"=IF(M{r}>=1,UTIL_TARGET/S{r},0)", NUM2, fill=OUT_FILL)
        put(b2, f"U{r}", f'=IF(T{r}>0,$C$5*(1-$D${drow})/T{r},"cannot meet p95")', NUM1, fill=OUT_FILL)
        put(b2, f"V{r}", f'=IF(T{r}>0,$C$6*(1-$D${drow})/T{r},"cannot meet p95")', NUM1, fill=OUT_FILL)
        put(b2, f"W{r}", f"=QUAL_{m}", "0%", GREEN)
        r += 1
notes_r = r + 1
NOTES = [
    "Why single-stream decode speed is the wrong capacity number: one stream uses a fraction of the GPU. With continuous "
    "batching each decode step reads the weights once for the whole batch, so throughput grows with batch size until KV-cache "
    "reads and memory run out. But per-stream speed falls as the batch grows, and the 9 s p95 caps the batch.",
    "Model L is latency-bound, not memory-bound: one decode step reads 19 GB of weights, about 27.8 ms at the measured "
    "36 tok/s, so 280 tokens take about 7.8 s even for a single user. With 1.5 s TTFT that is past 9 s, so no batch meets "
    "the p95 unless answers are shorter or speculative decoding (SPEC_FACTOR) works.",
    "Prefill dominates: a 3,200-token prompt on a 32B model is about 1.25 GPU-s per turn at 45% MFU. Our design (fewer, "
    "filtered chunks plus prefix caching) cuts uncached prompt tokens by about 72%. Answering lookups on the structured "
    "path (no LLM) removes about 60% of turns.",
    "Least certain assumption: MFU (prefill efficiency of 4-bit kernels on Ada), with structured-path share a close second. "
    "Both are measured in weeks 2-6 before launch; the go/no-go gate uses measured values.",
    "Prefix caching changes TTFT and prefill cost only for the repeated part of the prompt (system prompt and earlier turns). "
    "Retrieved chunks change every turn, so the hit rate is well below 100%.",
]
for i, n in enumerate(NOTES):
    c = b2.cell(row=notes_r + i, column=1, value=n)
    c.alignment = WRAP
    b2.merge_cells(start_row=notes_r + i, start_column=1, end_row=notes_r + i, end_column=14)
    b2.row_dimensions[notes_r + i].height = 42
b2.freeze_panes = "C17"

# =============================================================================== B3
b3 = wb.create_sheet("B3_Hirrx_batch")
b3["A1"] = "B3. Hirrx backlog: GPU-hours and overnight schedule"
b3["A1"].font = TITLE
header(b3, 3, ["Step", "Value", "Unit", "Formula / note"], [52, 14, 12, 90])
B3_ROWS: list[tuple[str, str, str, str, str]] = [
    ("OCR CPU core-seconds (scanned resumes)", "=BACKLOG*SCANNED*OCR_PAGES*OCR_SEC_PAGE", "core-s", NUM0, "backlog x 30% x pages x s/page; CPU, not GPU"),
    ("OCR wall-clock hours on CPU", "=B4/CPU_CORES/3600", "h", NUM1, "runs on the 2 x 32-core CPUs in parallel with GPU work"),
    ("Extraction model", "Model S", "", "", "Structured JSON extraction is simple; S is fastest. Quality checked on 200 hand-labelled resumes"),
    ("Prefill GPU-s per resume", "=2*P_S*10^9*RESUME_TOK/(TFLOPS_FP16*10^12*MFU)", "s", NUM3, "2 x params x tokens / effective FLOPs"),
    ("Context per sequence", "=RESUME_TOK+EXTRACT_OUT/2", "tokens", NUM0, ""),
    ("KV per sequence, 8-bit", "=2*LAYERS_S*KVH_S*HD_S*KV_BYTES_8*B8/GB_BYTES", "GB", NUM3, ""),
    ("Batch size (no latency target at night)", "=INT(BATCH_KV_GB/B9)", "seqs", NUM0, "KV budget / KV per seq"),
    ("Decode step at that batch", "=1/TOKS_S+B10*B9/(W4_S*TOKS_S)", "s", "0.0000", "weights read once + KV reads"),
    ("Decode GPU-s per resume", "=EXTRACT_OUT*B11/B10", "s", NUM3, ""),
    ("Extraction GPU-s per resume", "=B7+B12", "s", NUM3, ""),
    ("Extraction GPU-hours, backlog", "=B13*BACKLOG/3600", "GPU-h", NUM1, ""),
    ("Embedding GPU-hours (resumes + jobs)", "=(BACKLOG*RESUME_TOK+JOBS*JD_TOK)*2*EMBED_PARAMS_B*10^9/(TFLOPS_FP16*10^12*MFU)/3600", "GPU-h", NUM2, "encoder FLOPs ~ 2 x params x tokens"),
    ("Cross-encoder re-rank GPU-hours (full re-rank)", "=JOBS*RERANK_CAND*RERANK_TOK*2*EMBED_PARAMS_B*10^9/(TFLOPS_FP16*10^12*MFU)/3600", "GPU-h", NUM2, "eligibility rules + ANN first, so only 200 pairs per job reach the cross-encoder"),
    ("Explanations (template, as in prototype)", 0, "GPU-h", NUM2, "built from score features: no LLM, and cannot mention gaps (Incident 2)"),
    ("Optional: LLM explanations with Model M", "=JOBS*EXPL_PER_JOB*(2*P_M*10^9*EXPL_IN/(TFLOPS_FP16*10^12*MFU)+EXPL_OUT/(TOKS_M*EXPL_BATCH_SPEEDUP))/3600", "GPU-h", NUM2, "only if HR asks for prose"),
    ("TOTAL GPU-hours, backlog (template explanations)", "=B14+B15+B16+B17", "GPU-h", NUM1, ""),
    ("Nights needed", "=ROUNDUP(B19/NIGHT_WINDOW_H,0)", "nights", NUM0, "11 PM-6 AM batch window; schedule in December, before the season"),
    ("Night memory check: chat M + chat KV + batch S + batch KV + overhead", "=W4_M+NIGHT_CHAT_KV_GB+W4_S+BATCH_KV_GB+OVERHEAD_FRAC*VRAM", "GB", NUM1, "must be <= VRAM: both models stay loaded, chat has priority"),
    ("Fits in VRAM?", '=IF(B21<=VRAM,"yes","NO")', "", "", ""),
    ("Weekly new resumes: GPU-hours", "=NEW_PER_WEEK*(B13+RESUME_TOK*2*EMBED_PARAMS_B*10^9/(TFLOPS_FP16*10^12*MFU)+RERANK_JOBS_NEW*RERANK_TOK*2*EMBED_PARAMS_B*10^9/(TFLOPS_FP16*10^12*MFU))/3600", "GPU-h/week", NUM2, "extraction + embedding + re-rank against ~50 candidate jobs"),
    ("Nightly Hirrx GPU-hours after backlog", "=B23/7", "GPU-h/night", NUM2, "new resumes ranked within 24 h"),
]
for i, (lab, f, unit, fmt, note) in enumerate(B3_ROWS):
    r = 4 + i
    put(b3, f"A{r}", lab, font=BOLD if "TOTAL" in lab or "Nights" in lab else BLACK)
    put(b3, f"B{r}", f, fmt or None, BLUE if isinstance(f, (int, float)) else BLACK,
        OUT_FILL if lab.startswith(("TOTAL", "Nights", "Fits", "Nightly")) else None)
    put(b3, f"C{r}", unit)
    c = b3.cell(row=r, column=4, value=note)
    c.alignment = WRAP
b3["A27"] = ("Schedule: run the backlog on 3 December nights at low priority in the same serving engine (chat requests pre-empt "
             "batch). Chat traffic overnight is light outside result-day nights, so the next evening is unaffected. OCR runs on CPU.")
b3["A27"].alignment = WRAP
b3.merge_cells("A27:D27")
b3.row_dimensions[27].height = 32

# =============================================================================== F1
f1 = wb.create_sheet("F1_TCO")
f1["A1"] = "F1. Three-year total cost of ownership (INR)"
f1["A1"].font = TITLE
header(f1, 3, ["Line item", "On-prem, 1 GPU", "On-prem, 2 GPUs", "Cloud (if personal data were allowed)", "Note"],
       [46, 18, 18, 22, 80])
put(f1, "A4", "Annual chats", font=BOLD)
put(f1, "B4", "=CHATS_NORMAL*DAYS_NORMAL+CHATS_SEASON*DAYS_SEASON+CHATS_RESULT*DAYS_RESULT", NUM0)
put(f1, "C4", "=B4", NUM0)
put(f1, "D4", "=B4", NUM0)
put(f1, "E4", "1,500 x 243 + 22,000 x 121 + 60,000 x 1")
put(f1, "A5", "Resumes processed in horizon", font=BOLD)
put(f1, "B5", "=BACKLOG+NEW_PER_WEEK*52*YEARS", NUM0)
put(f1, "C5", "=B5", NUM0)
put(f1, "D5", "=B5", NUM0)
put(f1, "E5", "backlog once + new resumes")
LINES: list[tuple[str, str, str, str, str]] = [
    ("Workstation (sunk)", "=WS_COST", "=WS_COST", "0", "already spent: shown for full TCO, excluded from the decision"),
    ("Second GPU", "0", "=GPU2_COST", "0", ""),
    ("UPS and cooling, one-time", "=UPS_COST", "=UPS_COST", "0", ""),
    ("UPS and AC upkeep", "=UPKEEP_MONTH*12*YEARS", "=UPKEEP_MONTH*12*YEARS", "0", ""),
    ("Workstation electricity", "=(LOAD_KW*LOAD_HOURS_DAY+IDLE_KW*(24-LOAD_HOURS_DAY))*TARIFF*365*YEARS",
     "=B11+(GPU2_LOAD_KW*LOAD_HOURS_DAY+GPU2_IDLE_KW*(24-LOAD_HOURS_DAY))*TARIFF*365*YEARS", "0",
     "1.2 kW x load hours + 0.35 kW x idle hours, x tariff"),
    ("AC electricity", "=AC_KW_AVG*24*TARIFF*365*YEARS", "=B12", "0", "assumption, not in case data: Kolkata room is 34-36 C without AC"),
    ("Replacement risk (expected cost)", "=GPU_FAIL_P*GPU2_COST*YEARS+OTHER_FAIL_P*(WS_COST-GPU2_COST)*YEARS",
     "=2*GPU_FAIL_P*GPU2_COST*YEARS+OTHER_FAIL_P*(WS_COST-GPU2_COST)*YEARS", "0",
     "failure probability x replacement cost; downtime handled by degraded mode, not a spare"),
    ("Cloud tokens: Counsellor Assist", "0", "0", "=D4*TURNS*(PROMPT_TOK*CLOUD_IN+OUT_TOK*CLOUD_OUT)/10^6*YEARS",
     "Exhibit 2 tokens at Exhibit 1 prices: 6 x (3,200 in + 280 out) per chat"),
    ("Cloud tokens: Hirrx", "0", "0",
     "=(D5*(RESUME_TOK*CLOUD_IN+EXTRACT_OUT*CLOUD_OUT)+(JOBS*EXPL_PER_JOB+NEW_PER_WEEK*52*YEARS*EXPL_PER_NEW)*(EXPL_IN*CLOUD_IN+EXPL_OUT*CLOUD_OUT))/10^6",
     "extraction per resume + LLM explanations for top-10 entries"),
    ("My time", "=MY_CTC/12*MY_MONTHS", "=B16", "=B16", "own CTC from Inputs (MY_CTC), full time for 36 months"),
    ("Junior engineer", "=JUNIOR_MONTH*JUNIOR_MONTHS", "=B17", "=B17*CLOUD_JUNIOR_SHARE", "cloud still needs ingestion and evaluation work"),
]
for i, (lab, a, b, c_, note) in enumerate(LINES):
    r = 7 + i
    put(f1, f"A{r}", lab)
    for col, f in (("B", a), ("C", b), ("D", c_)):
        put(f1, f"{col}{r}", f"={f}" if not f.startswith("=") else f, INR)
    put(f1, f"E{r}", note)
TOTALS = [
    (19, "TOTAL, 3 years", "=SUM({c}7:{c}17)"),
    (20, "TOTAL excluding sunk workstation (decision view)", "={c}19-{c}7"),
    (21, "TOTAL excluding people (infrastructure only)", "={c}19-{c}16-{c}17"),
    (23, "Hirrx share of cost (by GPU-hours, on-prem; tokens, cloud)", None),
    (24, "Cost per 1,000 chats, fully loaded (excl. sunk)", None),
    (25, "Cost per 1,000 chats, infrastructure only (excl. sunk)", None),
    (26, "Cost per resume ranked, infrastructure only (excl. sunk)", None),
]
for r, lab, f in TOTALS:
    put(f1, f"A{r}", lab, font=BOLD)
    if f:
        for col in "BCD":
            put(f1, f"{col}{r}", f.format(c=col), INR, fill=OUT_FILL)
# Hirrx share: GPU-hours of Hirrx / total load hours in horizon (on-prem); token cost (cloud)
put(f1, "E22", "Allocation: Hirrx GPU-hours (backlog + weekly) / (load hours per day x 365 x years)")
for col in "BC":
    put(f1, f"{col}22", "=('B3_Hirrx_batch'!B19+'B3_Hirrx_batch'!B23*52*YEARS)/(LOAD_HOURS_DAY*365*YEARS)", PCT, GREEN)
put(f1, "A22", "Hirrx share of on-prem GPU load")
put(f1, "D22", 0, PCT, BLUE)
for col in "BC":
    put(f1, f"{col}23", f"={col}22*({col}21-{col}7)", INR)
put(f1, "D23", "=D15", INR)
for col in "BCD":
    put(f1, f"{col}24", f"=({col}20-{col}23)/({col}4*YEARS)*1000", INR, fill=OUT_FILL)
    put(f1, f"{col}25", f"=({col}21-{col}7-{col}23)/({col}4*YEARS)*1000", INR, fill=OUT_FILL)
    put(f1, f"{col}26", f"={col}23/{col}5", "\"₹\"#,##0.00", fill=OUT_FILL)
put(f1, "E24", "(total excl. sunk - Hirrx share) / chats in horizon x 1,000")
put(f1, "E26", "on-prem: Hirrx share of infrastructure / resumes; cloud: Hirrx tokens / resumes")

put(f1, "A28", "Break-even (on-prem 1 GPU vs cloud)", font=TITLE)
put(f1, "A29", "Cloud cost per chat, Exhibit 2 tokens")
put(f1, "B29", "=TURNS*(PROMPT_TOK*CLOUD_IN+OUT_TOK*CLOUD_OUT)/10^6", "\"₹\"#,##0.000")
put(f1, "A30", "Cloud cost per chat, our design (routing + shorter prompts)")
put(f1, "B30", "=TURNS*(1-ROUTE_SHARE)*(PROMPT_OURS*CLOUD_IN+OUT_TOK*CLOUD_OUT)/10^6", "\"₹\"#,##0.000")
put(f1, "A31", "Break-even chats/year, excl. sunk, Exhibit 2 tokens")
put(f1, "B31", "=(B20-D16-D17-D15)/(YEARS*B29)", NUM0, fill=OUT_FILL)
put(f1, "A32", "Break-even chats/year, excl. sunk, our design tokens")
put(f1, "B32", "=(B20-D16-D17-D15)/(YEARS*B30)", NUM0, fill=OUT_FILL)
put(f1, "A33", "Break-even chats/year, incl. sunk workstation, Exhibit 2 tokens")
put(f1, "B33", "=(B19-D16-D17-D15)/(YEARS*B29)", NUM0, fill=OUT_FILL)
put(f1, "A34", "Forecast chats/year")
put(f1, "B34", "=B4", NUM0, fill=OUT_FILL)
put(f1, "A35", "Forecast / break-even (our design tokens)")
put(f1, "B35", "=B34/B32", "0.0x", fill=OUT_FILL)
f1["A37"] = ("Reading: at the forecast volume, on-prem costs less than the cloud plan even when the cloud gets the same "
             "efficiency gains (routing and shorter prompts). On cost alone the margin is moderate, and privacy decides "
             "it: the founder's first line rules out sending personal data to an outside AI company. The second GPU "
             "adds about 9-10 lakh and is not needed for the season under our design (see B2).")
f1["A37"].alignment = WRAP
f1.merge_cells("A37:E37")
f1.row_dimensions[37].height = 45
f1.freeze_panes = "B4"

# =============================================================================== F2
f2 = wb.create_sheet("F2_Spare_hours")
f2["A1"] = "F2. Spare GPU hours at night and what renting them would earn"
f2["A1"].font = TITLE
header(f2, 3, ["Item", "Value", "Unit", "Note"], [48, 14, 12, 90])
F2_ROWS = [
    ("Night window", "=NIGHT_WINDOW_H", "h/night", NUM1, "11 PM-6 AM"),
    ("Hirrx nightly work after backlog", "='B3_Hirrx_batch'!B24", "GPU-h/night", NUM2, ""),
    ("Spare hours per night", "=B4-B5", "h/night", NUM1, ""),
    ("Spare hours per year (excluding reserved peak nights)", "=B6*(365-RESERVED_NIGHTS)", "h/year", NUM0, "keep result-day and peak-season nights free"),
    ("Revenue per year at assumed price and occupancy", "=B7*RENT_PRICE*RENT_OCC", "INR/year", INR, ""),
    ("Revenue over plan horizon", "=B8*YEARS", "INR", INR, ""),
    ("Revenue as share of the 1-GPU decision-view TCO", "=B9/'F1_TCO'!B20", "", PCT, ""),
]
for i, (lab, f, unit, fmt, note) in enumerate(F2_ROWS):
    r = 4 + i
    put(f2, f"A{r}", lab)
    put(f2, f"B{r}", f, fmt, GREEN if "!" in f else BLACK, OUT_FILL)
    put(f2, f"C{r}", unit)
    put(f2, f"D{r}", note)
f2["A12"] = ("Recommendation: do not rent this machine. The same GPU, disks and memory hold student and doctor personal data. "
             "Ada RTX cards have no hardware partitioning (MIG), so isolation would depend on software alone, against a "
             "revenue of about 1-2 lakh a year. If WeAI Labs wants a rental business, buy a separate box on a separate network.")
f2["A12"].alignment = WRAP
f2.merge_cells("A12:D12")
f2.row_dimensions[12].height = 45

# =============================================================================== Summary
sm = wb.create_sheet("Summary", 0)
sm["A1"] = "CGPRR private AI platform: calculation summary (all values are live formulas)"
sm["A1"].font = TITLE
sm["A2"] = ("How to re-plan: change a yellow cell on 'Inputs' (VRAM, traffic, prices, MFU, routing share). Colour code: "
            "blue = input, black = formula, green = link to another sheet, yellow fill = key lever, green fill = result.")
sm["A2"].alignment = WRAP
sm.merge_cells("A2:C2")
sm.row_dimensions[2].height = 30
header(sm, 4, ["Question", "Result", "Where"], [70, 18, 22])
cl, cm = CAP_ROWS[("L", "Ours")], CAP_ROWS[("M", "Ours")]
cmb = CAP_ROWS[("M", "Baseline")]
SUMMARY = [
    ("B1  KV bytes per token, Model L, 16-bit", "='B1_KV_cache'!D9", NUM0, "B1_KV_cache"),
    ("B1  Concurrent 3,500-token seqs, Model L, 16-bit / 8-bit KV", "='B1_KV_cache'!J9&\" / \"&'B1_KV_cache'!J10", None, "B1_KV_cache"),
    ("B1  Concurrent 3,500-token seqs, Model XL, 16-bit / 8-bit KV", "='B1_KV_cache'!J11&\" / \"&'B1_KV_cache'!J12", None, "B1_KV_cache"),
    ("B2  Result-day worst hour: requests/s", "='B2_Capacity'!C6", NUM2, "B2_Capacity"),
    ("B2  Result-day worst hour: prompt tokens/s", "='B2_Capacity'!D6", NUM0, "B2_Capacity"),
    ("B2  Result-day worst hour: output tokens/s", "='B2_Capacity'!E6", NUM0, "B2_Capacity"),
    ("B2  Model L meets 9 s p95 full answer (our design)?", f"='B2_Capacity'!N{cl}", None, "B2_Capacity"),
    ("B2  Model M capacity, our design (req/s at 70% util)", f"='B2_Capacity'!T{cm}", NUM2, "B2_Capacity"),
    ("B2  Model M GPUs needed: season / result day (our design)", f"=TEXT('B2_Capacity'!U{cm},\"0.0\")&\" / \"&TEXT('B2_Capacity'!V{cm},\"0.0\")", None, "B2_Capacity"),
    ("B2  Model M GPUs needed: season, consultant baseline design", f"='B2_Capacity'!U{cmb}", NUM1, "B2_Capacity"),
    ("B3  Hirrx backlog GPU-hours / nights", "=TEXT('B3_Hirrx_batch'!B19,\"0.0\")&\" h / \"&'B3_Hirrx_batch'!B20&\" nights\"", None, "B3_Hirrx_batch"),
    ("F1  3-yr TCO, on-prem 1 GPU, excl. sunk (decision view)", "='F1_TCO'!B20", INR, "F1_TCO"),
    ("F1  3-yr TCO, on-prem 2 GPUs, excl. sunk", "='F1_TCO'!C20", INR, "F1_TCO"),
    ("F1  3-yr TCO, cloud (Exhibit 2 tokens)", "='F1_TCO'!D20", INR, "F1_TCO"),
    ("F1  Cost per 1,000 chats: on-prem 1 GPU / cloud (fully loaded)", "=TEXT('F1_TCO'!B24,\"#,##0\")&\" / \"&TEXT('F1_TCO'!D24,\"#,##0\")", None, "F1_TCO"),
    ("F1  Cost per resume ranked: on-prem / cloud (INR)", "=TEXT('F1_TCO'!B26,\"0.00\")&\" / \"&TEXT('F1_TCO'!D26,\"0.00\")", None, "F1_TCO"),
    ("F1  Break-even chats/year (our-design tokens) vs forecast", "=TEXT('F1_TCO'!B32,\"#,##0\")&\" vs \"&TEXT('F1_TCO'!B34,\"#,##0\")", None, "F1_TCO"),
    ("F2  Spare GPU-hours/year and rental revenue/year", "=TEXT('F2_Spare_hours'!B7,\"#,##0\")&\" h, INR \"&TEXT('F2_Spare_hours'!B8,\"#,##0\")", None, "F2_Spare_hours"),
]
for i, (q, f, fmt, where) in enumerate(SUMMARY):
    r = 5 + i
    put(sm, f"A{r}", q)
    put(sm, f"B{r}", f, fmt, GREEN, OUT_FILL)
    sm[f"B{r}"].alignment = Alignment(horizontal="right")
    put(sm, f"C{r}", where)

for ws in wb.worksheets:
    ws.sheet_view.showGridLines = False
    for row_cells in ws.iter_rows():
        for c in row_cells:
            if c.font is None or c.font.name != FONT:
                c.font = Font(name=FONT, size=c.font.size if c.font else 10, bold=c.font.bold if c.font else False,
                              color=c.font.color if c.font else None)
inp["B" + str([i for i, x in enumerate(INPUTS) if x[1] == "MY_CTC"][0] + 4)].comment = Comment(
    "Candidate's own CTC, INR 12 L per year. The case asks you to count your own time as a cost.", "analysis")

wb.calculation.fullCalcOnLoad = True
wb.save(OUT)
print(f"wrote {OUT}")
