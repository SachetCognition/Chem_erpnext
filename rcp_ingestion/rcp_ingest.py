#!/usr/bin/env python3
"""RCP workbook ingestion: Apparel Master Worksheet (.xlsm) -> RCP Standard Data Model.

Reverse-engineered from the embedded VBA project (CreationlModule / CompletionControls /
APC modules).  Each workbook is an "Apparel Master Worksheet" whose supplement tabs are
copied in from per-discipline template workbooks (S:\\Apparel Supplements\\*.xlsm) by
CreationlModule.Supplements and re-imported by CompletionControls.ImportSupplements.

Every supplement tab shares one layout grammar:
  rows 1..~34   hidden staging/lookup grid (raw instrument entries, pick-lists, flags)
  anchor block  "SUPPLEMENT RATING:", "LAB REPORT No.:", "ENTRY DATE:" label cells with
                the value in the nearest non-empty cell to the right
  report body   repeated sections: a header row containing a cell "RATING" whose other
                labels name the columns (TEST CONDUCTED / RESULT / REQUIREMENT / ...),
                followed by data rows, one per test result
  null markers  "---" (not tested / empty slot), "N/A", blank

Usage:
    python3 rcp_ingest.py file1.xlsm [file2.xlsm ...] -o results.csv [--signatures sig.json]
"""

import argparse
import csv
import json
import re
import sys
import warnings

import openpyxl
from openpyxl.utils import get_column_letter

NULL_MARKERS = {"---", "--", "-", "N/A", "NA", ""}
RATINGS = {"P", "F", "M", "N/A", "PASS", "FAIL", "MONITOR"}
COMPARATORS = {"\u2265", "\u2264", "<", ">", "=", "+/-", "\u00b1"}

# Tabs that never carry test results (control sheet, media, staging, push targets).
NON_SUPPLEMENT_TABS = {
    "A", "Abstract", "Photo Sheet", "Photo Sheet 2", "Data Sheet", "Data Sheet 2",
    "TP_Data", "Prop_65", "Treated_Product", "Micron Count",
}
NON_SUPPLEMENT_PATTERNS = [
    re.compile(r"^Photo Sheet"), re.compile(r"^Data Sheet"),
    re.compile(r"^Micron Count"), re.compile(r"^FC_Worksheet"),
    re.compile(r"Data-PreviousTesting$"), re.compile(r"^Safety_Data"),
]

# Supplement registry as encoded on control sheet 'A' rows 254-291 (cols H/BP/BQ) and in
# CreationlModule.Supplements / APC.GetSupplementCodeFromName.
SUPPLEMENT_REGISTRY = {
    "Labeling": ("L", "Labeling"),
    "Online_Content": ("L", "Labeling / Online Content"),
    "Fiber_Content": ("FC", "Fiber Content"),
    "Colorfastness_Washing": ("CW", "Colorfastness - Washing"),
    "Colorfastness_Performance": ("CP", "Colorfastness - Performance"),
    "Workmanship_Appearance": ("WA", "Workmanship / Appearance"),
    "Weight": ("W", "Weight"),
    "Thread_Count": ("TC", "Thread / Yarn Count"),
    "Strength_Performance": ("SP", "Strength Performance"),
    "Color_Approval": ("CA", "Color Approval"),
    "Dimensional_Stability": ("DS", "Dimensional Stability"),
    "Sock_Hosiery": ("SO", "Socks/Hosiery"),
    "Zipper": ("Z", "Zipper Strength"),
    "Wicking": ("WI", "Wicking/Breathability/Quick Dry"),
    "Stain_Properties": ("S", "Stain Properties"),
    "Smoothness_Appearance": ("SA", "Smoothness Appearance"),
    "Flammability": ("FL", "Flammability"),
    "pH_Lead": ("CH", "pH / Chem Lab"),
    "Water_Performance": ("WP", "Water Performance"),
    "Pilling": ("P", "Pilling / Snagging Resistance"),
    "Seam_Button_Bra": ("SB", "Seam, Button, Bra Analysis"),
    "Fabric_Sweater": ("SW", "Fabric / Sweater Analysis"),
    "Formaldehyde": ("F", "Formaldehyde/Silvadur"),
    "Childrens_Construction_0-5T": ("CSY", "Safety 0-5T"),
    "Childrens_Safety_0-5T": ("CSY", "Safety 0-5T"),
    "Childrens_Construction_4-20": ("CSO", "Safety 4-20"),
    "Childrens_Safety_4-20": ("CSO", "Safety 4-20"),
    "RSHC_4-20": ("CSO", "Safety 4-20 / RSHC"),
    "RSHC_0-5T": ("CSY", "Safety 0-5T / RSHC"),
    "RSHC": ("RC", "RSHC - Adult Acc / Prop 65"),
    "Accessories": ("A", "Measurement - Accessories"),
    "Measurement_NIT": ("M", "Measurement - Toddler"),
    "Measurement_BG": ("M", "Measurement - Boy/Girl"),
    "Measurement_M": ("M", "Measurement - Men's"),
    "Measurement_MWJ": ("M", "Measurement - Women's"),
    "Measurement_Misc": ("M", "Measurement - Sock / Misc."),
    "CPSC_Infant": ("M", "CPSC Measurement - Infant"),
    "CPSC_Toddler": ("M", "CPSC Measurement - Toddler"),
    "CPSC_Boy": ("M", "CPSC Measurement - Boy"),
    "CPSC_Girl": ("M", "CPSC Measurement - Girl"),
    "Stretch_Properties": ("ST", "Stretch Properties"),
    "Moisture_UV": ("UV", "Moisture Management / UV"),
    "Blanket_Flammability": ("BF", "Blanket Flammability"),
}

# Column-role classification for header rows (matched against header cell text).
ROLE_PATTERNS = [
    ("test_name", re.compile(r"^(TEST CONDUCTED|Sample Material Evaluated|LABELED CLAIM|"
                             r"Measurement Location|Description|TEST REQUIRED)$", re.I)),
    ("property", re.compile(r"^(Measurement Description|POM ?#)$", re.I)),
    ("actual", re.compile(r"(RESULT|^ACTUAL|AFTER WASH|^GRADE$|RESISTANCE|Observation|"
                          r"Average|SPOT TEST|FREE FORMALDEHYDE|Actual Fiber Content|"
                          r"Actual Flat|Actual Circ|Shrinkage|Size After|"
                          r"^Width\b|^Length\b|^Torque$|"
                          r"VERIFICATION METHOD|SILVADUR|Color Change|Report No)", re.I)),
    ("specified", re.compile(r"(REQUIREMENT|^SPECIFIED|Mfg\.?\s*\n?Spec|^Spec$|"
                             r"Labeled Fiber Content|Original Size|Report Date)", re.I)),
    ("tolerance", re.compile(r"(TOLERANCE|Tolerance)", re.I)),
    ("difference", re.compile(r"(DIFFERENCE|Difference)", re.I)),
    ("rating", re.compile(r"^RATING$", re.I)),
    ("comments", re.compile(r"^COMMENTS$", re.I)),
]

FIELDNAMES = [
    "source_file", "lab_report_number", "worksheet_number", "item_description",
    "overall_rating", "supplement_tab", "supplement_code", "supplement_name",
    "supplement_rating", "entry_date", "section", "specimen", "test_name", "property",
    "actual_value", "specified_value", "tolerance", "difference", "rating",
    "comments", "source_row", "source_cells",
]


def is_null(v):
    return v is None or (isinstance(v, str) and v.strip() in NULL_MARKERS)


def txt(v):
    if v is None:
        return ""
    s = str(v).replace("\n", " ").strip()
    return "" if s in NULL_MARKERS else s


def classify(header):
    h = str(header).strip()
    for role, pat in ROLE_PATTERNS:
        if pat.search(h):
            return role
    return None


def is_supplement_tab(name):
    if name in NON_SUPPLEMENT_TABS:
        return False
    return not any(p.search(name) for p in NON_SUPPLEMENT_PATTERNS)


def supplement_identity(name):
    base = re.sub(r"[ _]?\(?\d+\)?$", "", name).strip()
    for key, (code, pretty) in SUPPLEMENT_REGISTRY.items():
        if base == key or base.startswith(key):
            return code, pretty
    return "", base.replace("_", " ")


def find_anchor(ws, label_re, max_row=120):
    """Return (row, col, value-right-of-label) for the first matching label cell."""
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, max_row),
                            max_col=min(ws.max_column, 40)):
        for c in row:
            if isinstance(c.value, str) and label_re.search(c.value.strip()):
                for cc in range(c.column + 1, min(c.column + 12, ws.max_column + 1)):
                    v = ws.cell(c.row, cc).value
                    if not is_null(v):
                        return c.row, c.column, v
                return c.row, c.column, None
    return None, None, None


def grid(ws, max_rows=6000, max_cols=60):
    g = {}
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, max_rows),
                            max_col=min(ws.max_column, max_cols)):
        for c in row:
            if c.value not in (None, ""):
                g[(c.row, c.column)] = c.value
    return g


def header_rows(g, max_col=60):
    """Rows containing a standalone RATING cell define data-block headers."""
    out = {}
    for (r, c), v in g.items():
        if isinstance(v, str) and v.strip().upper() == "RATING":
            out.setdefault(r, []).append(c)
    return sorted(out.items())


def build_colmap(g, row, rating_col, max_col=60):
    """Map roles -> columns from the header row's labels left+right of RATING."""
    colmap = {"rating": rating_col}
    label_cols = []
    for c in range(1, max_col + 1):
        v = g.get((row, c))
        if v is None or c == rating_col:
            continue
        if not isinstance(v, str):
            continue
        role = classify(v)
        if role and role not in colmap:
            colmap[role] = c
        elif role == "actual" and "actual" in colmap:
            pass
        if role:
            label_cols.append(c)
    return colmap, label_cols


def extract_sheet(ws, meta, sig_rows):
    g = grid(ws)
    rows_out = []

    srat = find_anchor(ws, re.compile(r"SUPPLEMENT RATING", re.I))[2]
    labno = find_anchor(ws, re.compile(r"LAB(ORATORY)? REPORT No", re.I))[2]
    entry = find_anchor(ws, re.compile(r"^ENTRY DATE:", re.I))[2]
    code, pretty = supplement_identity(ws.title)

    hdrs = header_rows(g)
    sig_rows.append({
        "sheet": ws.title, "state": ws.sheet_state, "dims": ws.dimensions,
        "supplement_code": code, "supplement_name": pretty,
        "anchors": {"supplement_rating": txt(srat), "lab_report_no": txt(labno),
                    "entry_date": txt(entry)},
        "header_rows": [r for r, _ in hdrs],
    })

    hdr_row_set = {r for r, _ in hdrs}
    for idx, (hrow, rcols) in enumerate(hdrs):
        rating_col = rcols[0]
        colmap, _ = build_colmap(g, hrow, rating_col)
        next_hdr = hdrs[idx + 1][0] if idx + 1 < len(hdrs) else min(ws.max_row, hrow + 400)
        name_col = colmap.get("test_name")
        section = ""
        # Section title: nearest text above the header row in the name column area.
        for r in range(hrow - 1, max(1, hrow - 6), -1):
            for c in range(1, 8):
                v = g.get((r, c))
                if isinstance(v, str) and txt(v) and not classify(v):
                    section = txt(v)
                    break
            if section:
                break

        specimen = ""
        r = hrow + 1
        while r < next_hdr:
            if r in hdr_row_set:
                break
            label = None
            if name_col:
                label = g.get((r, name_col))
            if is_null(label):
                # fall back: leftmost text cell in cols A..name_col
                for c in range(1, (name_col or 8) + 1):
                    v = g.get((r, c))
                    if isinstance(v, str) and txt(v):
                        label = v
                        break
            vals = {}
            cells = []
            for role in ("property", "actual", "specified", "tolerance",
                         "difference", "rating", "comments"):
                col = colmap.get(role)
                if not col:
                    continue
                v = g.get((r, col))
                if not is_null(v):
                    sv = txt(v)
                    # merged comparator+value grammar: e.g. G="\u2265" H=3.5
                    if role in ("specified", "actual") and sv in COMPARATORS:
                        nxt = g.get((r, col + 1))
                        if is_null(nxt):
                            r += 0  # comparator with no value -> untested slot
                            sv = ""
                        else:
                            sv = f"{sv} {txt(nxt)}"
                    if sv:
                        vals[role] = sv
                        cells.append(f"{get_column_letter(col)}{r}")
            rating = vals.get("rating", "")
            if rating and rating.upper() not in RATINGS:
                rating = ""
            lbl = txt(label)
            # Size banner rows inside measurement blocks: "#n | SIZE: | <size>"
            if "SIZE:" in vals.values():
                specimen = next((v for v in (vals.get("actual"), vals.get("specified"))
                                 if v and v != "SIZE:"), specimen)
                r += 1
                continue
            # A tested result must carry a measured value when the block has an
            # ACTUAL/RESULT column (templates pre-fill RATING on untested rows).
            if "actual" in colmap:
                has_data = bool(vals.get("actual"))
            else:
                has_data = bool(rating)
            # Secondary header/legend rows echo column labels ("ACTUAL", "% Diff. ...")
            # into value cells; a valueful row without a rating must carry a digit.
            if not rating and vals.get("actual") and \
                    not any(ch in "0123456789" for ch in vals["actual"]):
                has_data = False
            is_result = lbl and not lbl.startswith("***") and \
                not re.search(r"Initials:\s*$", lbl) and has_data
            if is_result:
                rows_out.append(dict(
                    meta,
                    supplement_tab=ws.title, supplement_code=code,
                    supplement_name=pretty, supplement_rating=txt(srat),
                    entry_date=txt(entry), section=section, specimen=specimen,
                    test_name=lbl, property=vals.get("property", ""),
                    actual_value=vals.get("actual", ""),
                    specified_value=vals.get("specified", ""),
                    tolerance=vals.get("tolerance", ""),
                    difference=vals.get("difference", ""),
                    rating=rating,
                    comments=vals.get("comments", ""),
                    source_row=r, source_cells=";".join(cells),
                ))
            elif lbl and not vals:
                if lbl.isupper() and len(lbl) > 12:
                    section = lbl  # sub-section banner inside the block
                    specimen = ""
                elif not lbl.startswith("***"):
                    specimen = lbl  # colour / sample banner row
            r += 1
    return rows_out


def workbook_meta(wb, path):
    a = wb["A"]
    g = grid(a, max_rows=260, max_cols=30)

    def named(name, default_cell):
        try:
            dest = list(wb.defined_names[name].destinations)[0]
            ws = wb[dest[0]]
            return ws[dest[1].replace("$", "").split(":")[0]].value
        except Exception:
            return a[default_cell].value

    lab = named("LabNumberReference", "J101")
    item = named("ItemDescriptionReference", "J110")
    # Overall rating: APC.FindOverallRating reads the summary rating area on 'A'
    overall = ""
    r, c, v = find_anchor(a, re.compile(r"OVERALL RATING", re.I), max_row=260)
    if v is not None:
        overall = txt(v)
    return {
        "source_file": path.split("/")[-1],
        "lab_report_number": txt(lab),
        "worksheet_number": "",
        "item_description": txt(item),
        "overall_rating": overall,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("-o", "--out", default="rcp_test_results.csv")
    ap.add_argument("--signatures", default=None)
    args = ap.parse_args()

    warnings.filterwarnings("ignore")
    all_rows = []
    signatures = {}
    for path in args.files:
        wb = openpyxl.load_workbook(path, data_only=True)
        meta = workbook_meta(wb, path)
        sig_rows = []
        for sn in wb.sheetnames:
            if not is_supplement_tab(sn):
                continue
            all_rows.extend(extract_sheet(wb[sn], meta, sig_rows))
        signatures[meta["source_file"]] = {
            "lab_report_number": meta["lab_report_number"], "sheets": sig_rows,
        }
        print(f"{path}: {sum(1 for x in all_rows if x['source_file']==meta['source_file'])} rows",
              file=sys.stderr)

    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDNAMES)
        w.writeheader()
        w.writerows(all_rows)
    print(f"wrote {len(all_rows)} test-result rows -> {args.out}", file=sys.stderr)

    if args.signatures:
        with open(args.signatures, "w") as f:
            json.dump(signatures, f, indent=2, default=str)
        print(f"wrote layout signatures -> {args.signatures}", file=sys.stderr)


if __name__ == "__main__":
    main()
