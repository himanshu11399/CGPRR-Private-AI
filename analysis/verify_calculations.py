"""Independent check of CGPRR_calculations.xlsx (LibreOffice is not required).

1. Evaluates EVERY formula cell with pycel and fails on any Excel error value.
2. Recomputes the headline numbers in plain Python, written separately from the
   workbook formulas, and fails if the two disagree. A formula that evaluates
   cleanly but points at the wrong row is caught here, not by step 1.

Run:  make calc   (pycel needs openpyxl 3.0: uv run --with "openpyxl==3.0.10" --with pycel python analysis/verify_calculations.py)
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from openpyxl import load_workbook
from pycel import ExcelCompiler

XLSX = Path(__file__).with_name("CGPRR_calculations.xlsx")

# ---------------------------------------------------------------- independent model
VRAM, OVH, GB = 48.0, 0.10, 1e9
FEFF = 364e12 * 0.45
MODELS = {"S": (8, 32, 8, 128, 5.2, 118), "M": (14, 40, 8, 128, 8.9, 74),
          "L": (32, 64, 8, 128, 19.0, 36), "XL": (70, 80, 8, 128, 40.5, 15)}


def req_s(chats: float) -> float:
    return chats * 0.70 / 4 * 1.0 * 6 / 3600


def capacity(m: str, prompt: float, cache: float) -> tuple[int, float]:
    p, layers, kvh, hd, w4, tps = MODELS[m]
    bw, t0 = w4 * tps, 1 / tps
    kvseq = 2 * layers * kvh * hd * 1 * (prompt + 140) / GB
    smax = (9 - 1.5) / 280
    b_lat = int((smax - t0) * bw / kvseq) if smax > t0 else 0
    b = min(b_lat, int((VRAM - w4 - OVH * VRAM) / kvseq))
    if b < 1:
        return 0, 0.0
    step = t0 + b * kvseq / bw
    gpu_s = 2 * p * 1e9 * prompt * (1 - cache) / FEFF + 280 * step / b
    return b, 0.70 / gpu_s


def expected() -> dict[str, float]:
    chats = 1500 * 243 + 22000 * 121 + 60000
    my, junior = 1200000 / 12 * 36, 55000 * 32
    cloud_chat = chats * 6 * (3200 * 42 + 280 * 170) / 1e6 * 3
    resumes = 240000 + 4000 * 52 * 3
    cloud_hirrx = (resumes * (1900 * 42 + 300 * 170)
                   + (3500 * 10 + 4000 * 52 * 3 * 5) * (2600 * 42 + 150 * 170)) / 1e6
    power = (1.2 * 8 + 0.35 * 16) * 9.8 * 365 * 3
    ac = 0.9 * 24 * 9.8 * 365 * 3
    repl = 0.05 * 890000 * 3 + 0.03 * (1480000 - 890000) * 3
    onprem_excl_sunk = 210000 + 6500 * 36 + power + ac + repl + my + junior
    cloud_total = cloud_chat + cloud_hirrx + my + junior * 0.5
    c_ours = 6 * 0.4 * (1300 * 42 + 280 * 170) / 1e6
    _, cap_m = capacity("M", 1300, 0.30)
    b_l, _ = capacity("L", 1300, 0.30)
    return {
        "B1 L 16-bit bytes/token": 2 * 64 * 8 * 128 * 2,
        "B1 L 16-bit seqs": math.floor((48 - 19.0 - 4.8) / (262144 * 3500 / GB)),
        "B1 L 8-bit seqs": math.floor((48 - 19.0 - 4.8) / (131072 * 3500 / GB)),
        "B1 XL 16-bit seqs": math.floor((48 - 40.5 - 4.8) / (327680 * 3500 / GB)),
        "B2 result req/s": req_s(60000),
        "B2 result prompt tok/s": req_s(60000) * 3200,
        "B2 result output tok/s": req_s(60000) * 280,
        "B2 L batch (ours)": b_l,
        "B2 M capacity (ours)": cap_m,
        "B2 M GPUs season (ours)": req_s(22000) * 0.4 / cap_m,
        "F1 annual chats": chats,
        "F1 on-prem excl sunk": onprem_excl_sunk,
        "F1 cloud total": cloud_total,
        "F1 break-even ours": (onprem_excl_sunk - my - junior * 0.5 - cloud_hirrx) / (3 * c_ours),
    }


def main() -> int:
    wb = load_workbook(XLSX)
    xl = ExcelCompiler(filename=str(XLSX))
    errors, n = [], 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="):
                    n += 1
                    v = xl.evaluate(f"'{ws.title}'!{c.coordinate}")
                    if isinstance(v, str) and v.startswith("#"):
                        errors.append((ws.title, c.coordinate, v, c.value))
    print(f"evaluated {n} formulas, {len(errors)} errors")
    for e in errors[:20]:
        print("  ERROR", e)

    b2 = wb["B2_Capacity"]
    row_of = {(b2[f"A{r}"].value, b2[f"B{r}"].value): r for r in range(17, 25)}
    rm, rl = row_of[("Model M", "Ours")], row_of[("Model L", "Ours")]
    got = {
        "B1 L 16-bit bytes/token": xl.evaluate("'B1_KV_cache'!D9"),
        "B1 L 16-bit seqs": xl.evaluate("'B1_KV_cache'!J9"),
        "B1 L 8-bit seqs": xl.evaluate("'B1_KV_cache'!J10"),
        "B1 XL 16-bit seqs": xl.evaluate("'B1_KV_cache'!J11"),
        "B2 result req/s": xl.evaluate("'B2_Capacity'!C6"),
        "B2 result prompt tok/s": xl.evaluate("'B2_Capacity'!D6"),
        "B2 result output tok/s": xl.evaluate("'B2_Capacity'!E6"),
        "B2 L batch (ours)": xl.evaluate(f"'B2_Capacity'!M{rl}"),
        "B2 M capacity (ours)": xl.evaluate(f"'B2_Capacity'!T{rm}"),
        "B2 M GPUs season (ours)": xl.evaluate(f"'B2_Capacity'!U{rm}"),
        "F1 annual chats": xl.evaluate("'F1_TCO'!B4"),
        "F1 on-prem excl sunk": xl.evaluate("'F1_TCO'!B20"),
        "F1 cloud total": xl.evaluate("'F1_TCO'!D20"),
        "F1 break-even ours": xl.evaluate("'F1_TCO'!B32"),
    }
    mismatches = 0
    for k, want in expected().items():
        ok = math.isclose(float(got[k]), float(want), rel_tol=1e-9, abs_tol=1e-9)
        mismatches += not ok
        print(f"{'ok ' if ok else 'BAD'} {k:<28} workbook={float(got[k]):>16,.3f}  python={float(want):>16,.3f}")
    return int(bool(errors) or bool(mismatches))


if __name__ == "__main__":
    sys.exit(main())
