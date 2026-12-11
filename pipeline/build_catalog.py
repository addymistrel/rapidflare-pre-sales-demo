"""Datasheet PDFs -> one Excel catalog, in a single run. No LLM calls.

Usage:
    python -m pipeline.build_catalog --input fde-datasheets --output output/catalog.xlsx

Sheets written:
    About                 what each sheet is and how to read it
    Products              one row per product, normalised columns (filter / compare)
    Specs                 one row per product x attribute, raw + parsed value, source file + page
    Relationships         system -> module it contains, kit/system -> compatible modules
    Attribute_Dictionary  raw attribute -> column, parser, unit, coverage
    QA_Log                parse problems, gaps and data oddities found during the run
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .attribute_map import ATTRIBUTE_MAP
from .extract import RawDatasheet, extract_datasheet
from .normalize import guess_parser, parse, slugify

CATEGORY_FROM_DEVICE_TYPE = {
    "system-on-module": "Module",
    "developer kit": "Developer Kit",
    "board kit": "Board Kit",
}


class QA:
    def __init__(self):
        self.rows = []

    def add(self, severity, product_id, check, detail, source_file="", page=None):
        self.rows.append(dict(severity=severity, product_id=product_id, check=check,
                              detail=detail, source_file=source_file, page=page))


def product_id_from_file(name: str) -> str:
    return re.sub(r"_datasheet$", "", Path(name).stem, flags=re.I)


def lookup(attribute: str):
    """Return (column, parser, unit, group, description, in_dictionary)."""
    if attribute in ATTRIBUTE_MAP:
        return (*ATTRIBUTE_MAP[attribute], True)
    return None


# ---------------------------------------------------------------------------
def build(input_dir: Path, output: Path) -> dict:
    pdfs = sorted(input_dir.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"No PDFs found in {input_dir}")

    qa = QA()
    spec_rows, products, provenance = [], [], {}
    auto_columns = {}   # attribute -> (column, parser) for attributes not in the dictionary
    seen_attrs = defaultdict(lambda: {"spec_types": set(), "products": set()})

    for pdf in pdfs:
        ds: RawDatasheet = extract_datasheet(pdf)
        pid = product_id_from_file(pdf.name)
        for w in ds.warnings:
            qa.add("error", pid, "extraction", w, pdf.name)

        prod = {"product_id": pid, "product_name": ds.title}
        prov = {"product_name": (pdf.name, 1, ds.title)}
        spec_rows.append(dict(product_id=pid, product_name=ds.title, spec_type="Header",
                              attribute="Product Name", raw_value=ds.title, column="product_name",
                              value_num=None, value_min=None, value_max=None, unit=None,
                              mode="", parse_ok=True, parse_note="", source_file=pdf.name, page=1))
        spec_rows.append(dict(product_id=pid, product_name=ds.title, spec_type="Header",
                              attribute="Summary", raw_value=ds.summary, column="summary",
                              value_num=None, value_min=None, value_max=None, unit=None,
                              mode="", parse_ok=True, parse_note="", source_file=pdf.name, page=1))

        seen_here = set()
        for r in ds.rows:
            seen_attrs[r.attribute]["spec_types"].add(r.spec_type)
            seen_attrs[r.attribute]["products"].add(pid)

            if r.attribute in seen_here:
                qa.add("warning", pid, "duplicate attribute",
                       f"'{r.attribute}' appears more than once; first value kept", pdf.name, r.page)
                continue
            seen_here.add(r.attribute)

            entry = lookup(r.attribute)
            if entry:
                column, parser, unit, _group, _desc, _ = entry
            else:
                if r.attribute not in auto_columns:
                    auto_columns[r.attribute] = ("x_" + slugify(r.attribute), guess_parser(r.value))
                    qa.add("warning", pid, "unmapped attribute",
                           f"'{r.attribute}' is not in the attribute dictionary; auto column "
                           f"'{auto_columns[r.attribute][0]}' created", pdf.name, r.page)
                column, parser = auto_columns[r.attribute]
                unit = None

            p = parse(r.value, parser)
            if not p.ok:
                qa.add("warning", pid, "parse", f"{r.attribute} = '{r.value}': {p.note}", pdf.name, r.page)

            spec_rows.append(dict(
                product_id=pid, product_name=ds.title, spec_type=r.spec_type,
                attribute=r.attribute, raw_value=r.value, column=column,
                value_num=p.value_num if parser != "bool" else p.value_num,
                value_min=p.value_min, value_max=p.value_max, unit=unit,
                mode="super" if "super mode" in r.attribute.lower() else "base",
                parse_ok=p.ok, parse_note=p.note, source_file=pdf.name, page=r.page))

            # Wide-sheet cell(s)
            if parser == "range":
                prod[f"{column}_min"], prod[f"{column}_max"] = p.value_min, p.value_max
                prov[f"{column}_min"] = prov[f"{column}_max"] = (pdf.name, r.page, r.value)
            elif parser in ("num", "gbe"):
                prod[column] = p.value_num if p.ok else r.value
                prov[column] = (pdf.name, r.page, r.value)
            else:  # text, list, bool
                prod[column] = p.value_text if p.value_text is not None else r.value
                prov[column] = (pdf.name, r.page, r.value)

        # ---- derived fields -------------------------------------------------
        dev_type = (prod.get("device_type") or "").lower()
        if dev_type in CATEGORY_FROM_DEVICE_TYPE:
            prod["product_category"] = CATEGORY_FROM_DEVICE_TYPE[dev_type]
            prov["product_category"] = (pdf.name, prov["device_type"][1], f"derived from Device Type '{prod['device_type']}'")
        elif prod.get("manufacturer"):
            prod["product_category"] = "Partner System"
            prov["product_category"] = (pdf.name, prov["manufacturer"][1], "derived: no Device Type row, has Manufacturer row")
        else:
            prod["product_category"] = "Unknown"
            qa.add("warning", pid, "category", "could not determine product category", pdf.name)

        if not prod.get("manufacturer"):
            prefix = pdf.name.split("_")[0]
            prod["manufacturer"] = prefix
            prov["manufacturer"] = (pdf.name, None, f"derived from file name prefix '{prefix}' (no Manufacturer row)")
            qa.add("info", pid, "derived value", f"manufacturer '{prefix}' derived from file name", pdf.name)

        prod["summary"] = ds.summary
        prov["summary"] = (pdf.name, 1, "summary paragraph")
        prod["source_file"] = pdf.name
        prod["source_pages"] = ds.page_count
        products.append(prod)
        provenance[pid] = prov

    specs_df = pd.DataFrame(spec_rows)
    products_df = _order_product_columns(pd.DataFrame(products))
    rel_df = _relationships(products_df, qa)
    _quality_checks(products_df, qa)
    dict_df = _attribute_dictionary(seen_attrs, auto_columns, len(products_df))
    qa_df = pd.DataFrame(qa.rows, columns=["severity", "product_id", "check", "detail", "source_file", "page"])
    sev_order = {"error": 0, "warning": 1, "info": 2}
    qa_df = qa_df.sort_values(by=["severity", "product_id"], key=lambda s: s.map(sev_order) if s.name == "severity" else s)

    output.parent.mkdir(parents=True, exist_ok=True)
    _write_excel(output, products_df, specs_df, rel_df, dict_df, qa_df, provenance)
    return dict(products=len(products_df), specs=len(specs_df), relationships=len(rel_df),
                attributes=len(dict_df), qa=qa_df["severity"].value_counts().to_dict())


# ---------------------------------------------------------------------------
def _order_product_columns(df: pd.DataFrame) -> pd.DataFrame:
    order = ["product_id", "product_name", "product_category"]
    for attr, (col, parser, *_rest) in ATTRIBUTE_MAP.items():
        cols = [f"{col}_min", f"{col}_max"] if parser == "range" else [col]
        order += [c for c in cols if c not in order]
    order = [c for c in order if c in df.columns]
    extra = [c for c in df.columns if c not in order and c not in ("summary", "source_file", "source_pages")]
    tail = ["summary", "source_file", "source_pages"]
    return df[order + extra + tail]


def _relationships(products: pd.DataFrame, qa: QA) -> pd.DataFrame:
    by_name = {n.lower(): pid for n, pid in zip(products["product_name"], products["product_id"])}
    rows = []
    for _, p in products.iterrows():
        cm = p.get("compute_module")
        if isinstance(cm, str) and cm:
            target = by_name.get(cm.lower())
            rows.append(dict(from_product_id=p.product_id, from_product=p.product_name,
                             relation="contains_module", to_product=cm, to_product_id=target or "",
                             in_catalog="Yes" if target else "No", basis="'Compute Modules' row",
                             source_file=p.source_file))
            if not target:
                qa.add("warning", p.product_id, "missing related product",
                       f"Built on '{cm}', which is not in the catalog", p.source_file)
        # kits and systems -> every catalog module of the same family
        fam = p.get("module_family")
        if p.product_category != "Module" and isinstance(fam, str) and fam:
            same = products[(products.module_family == fam) & (products.product_category == "Module")]
            for _, m in same.iterrows():
                if isinstance(cm, str) and m.product_name.lower() == cm.lower():
                    continue
                rows.append(dict(from_product_id=p.product_id, from_product=p.product_name,
                                 relation="same_module_family", to_product=m.product_name,
                                 to_product_id=m.product_id, in_catalog="Yes",
                                 basis=f"'Compute Module Families' = {fam}", source_file=p.source_file))
    return pd.DataFrame(rows, columns=["from_product_id", "from_product", "relation", "to_product",
                                       "to_product_id", "in_catalog", "basis", "source_file"])


def _num(v):
    return v if isinstance(v, (int, float)) and not pd.isna(v) else None


def _quality_checks(products: pd.DataFrame, qa: QA) -> None:
    for _, p in products.iterrows():
        pid, src = p.product_id, p.source_file
        get = lambda c: p.get(c) if c in p.index and not (isinstance(p.get(c), float) and pd.isna(p.get(c))) else None

        if (get("lifecycle_status") or "").upper() == "EOL":
            qa.add("info", pid, "lifecycle", "End-of-life product: agent should warn before recommending it", src)

        cooling, cond = get("cooling") or "", get("op_temp_condition") or ""
        if "fanless" in cooling.lower() and "airflow" in cond.lower():
            qa.add("warning", pid, "contradiction", f"Cooling = '{cooling}' but condition = '{cond}'", src)

        if get("shock_rating") and get("shock_rating") == get("vibration_rating"):
            qa.add("warning", pid, "suspicious value", f"Shock and vibration ratings are identical: '{get('shock_rating')}'", src)

        if get("ai_tops") is not None and not get("ai_perf_basis"):
            qa.add("info", pid, "comparability", "TOPS given without precision/sparsity basis; not directly comparable across generations", src)
        if get("fp4_tflops") is not None:
            qa.add("info", pid, "comparability", "Quotes FP4 TFLOPS (Blackwell); do not compare with INT8 TOPS of older modules", src)
        if get("ai_tops") is None and get("ai_tops_super") is None and get("fp4_tflops") is None:
            qa.add("info", pid, "missing value", "No AI performance (TOPS) figure in the table", src)

        if p.product_category == "Module":
            for c in ("memory_gb", "power_w_max", "cuda_cores"):
                if get(c) is None:
                    qa.add("warning", pid, "missing value", f"Module has no '{c}'", src)
        if p.product_category == "Partner System":
            for c in ("op_temp_min_c", "op_temp_max_c", "power_input_v_min"):
                if get(c) is None:
                    qa.add("warning", pid, "missing value", f"System has no '{c}'", src)
        if p.product_category in ("Developer Kit", "Board Kit") and get("form_factor"):
            qa.add("info", pid, "inherited value", f"Kit lists module form factor '{get('form_factor')}' (describes the module, not the kit)", src)

        # Facts in the summary paragraph that the table does not carry
        summary = p.summary or ""
        known_tops = {_num(get(c)) for c in ("ai_tops", "ai_tops_super", "fp4_tflops")} - {None}
        for m in re.finditer(r"(\d[\d,]*)\s*(?:INT8\s*|FP4\s*)?(TOPS|TFLOPS)", summary):
            n = float(m.group(1).replace(",", ""))
            if m.group(2) == "TOPS" and n not in known_tops:
                qa.add("info", pid, "summary-only fact", f"Summary says '{m.group(0)}' but no matching TOPS value in table", src, 1)
        known_w = {_num(get(c)) for c in ("power_w_max", "power_super_w_max", "max_power_consumption_w", "poe_budget_w")} - {None}
        for m in re.finditer(r"(\d+(?:\.\d+)?)\s*W\b", summary):
            if float(m.group(1)) not in known_w:
                qa.add("info", pid, "summary-only fact", f"Summary mentions '{m.group(0)}' not in the power rows", src, 1)
        for m in re.finditer(r"\$\s?\d[\d,]*", summary):
            qa.add("info", pid, "summary-only fact", f"Price '{m.group(0)}' appears only in the summary", src, 1)
        for kw in ("ECC", "ConnectX", "lifecycle", "MIG", "PCIe Gen5", "functional safety"):
            if kw.lower() in summary.lower():
                qa.add("info", pid, "summary-only fact", f"Summary mentions '{kw}', which has no table row", src, 1)


def _attribute_dictionary(seen, auto_columns, n_products) -> pd.DataFrame:
    rows = []
    for attr, info in sorted(seen.items(), key=lambda kv: (-len(kv[1]["products"]), kv[0])):
        if attr in ATTRIBUTE_MAP:
            col, parser, unit, group, desc = ATTRIBUTE_MAP[attr]
            mapped = "Yes"
        else:
            (col, parser), unit, group, desc, mapped = auto_columns[attr], None, "Unmapped", "", "No (auto)"
        rows.append(dict(raw_attribute=attr, spec_types=", ".join(sorted(info["spec_types"])),
                         column=col, parser=parser, unit=unit, group=group, description=desc,
                         products_with_value=len(info["products"]),
                         coverage_pct=round(100 * len(info["products"]) / n_products),
                         in_dictionary=mapped))
    return pd.DataFrame(rows)


ABOUT = [
    ("Sheet", "What it is"),
    ("Products", "One row per product. Normalised, typed columns for filtering and comparing. "
                 "Ranges are split into _min/_max. Blank = not stated in the datasheet. "
                 "Hover a cell to see its source file, page and raw text."),
    ("Specs", "Source of truth: one row per product x datasheet attribute, with the raw text, "
              "parsed number(s), unit, base/super mode, and the source file + page it came from."),
    ("Relationships", "Which module a partner system contains, and which catalog modules share a kit/system's module family."),
    ("Attribute_Dictionary", "Every attribute seen in the datasheets, the column it maps to, its parser/unit and how many products have it."),
    ("QA_Log", "Everything the pipeline noticed: parse failures, missing values, contradictions, "
               "facts that only exist in the summary text, and comparability warnings."),
    ("", ""),
    ("Comparing AI performance", "ai_tops is quoted on different bases (INT8 sparse, INT8 dense, not stated). "
                                 "Blackwell (Thor) parts quote fp4_tflops. Check ai_perf_basis / QA_Log before ranking."),
    ("Temperatures", "op_temp_* = device ambient (systems/kits). module_ttp_max_c and junction_max_c are module limits, not ambient."),
    ("Generated by", "pipeline/build_catalog.py (deterministic PDF parsing, no LLM)."),
]


def _write_excel(path, products, specs, rel, dictionary, qa_df, provenance):
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame(ABOUT[1:], columns=ABOUT[0]).to_excel(xw, sheet_name="About", index=False)
        products.to_excel(xw, sheet_name="Products", index=False)
        specs.to_excel(xw, sheet_name="Specs", index=False)
        rel.to_excel(xw, sheet_name="Relationships", index=False)
        dictionary.to_excel(xw, sheet_name="Attribute_Dictionary", index=False)
        qa_df.to_excel(xw, sheet_name="QA_Log", index=False)

        wb = xw.book
        header_fill = PatternFill("solid", fgColor="1F2937")
        for ws in wb.worksheets:
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = header_fill
                cell.alignment = Alignment(vertical="center", wrap_text=True)
            ws.freeze_panes = "C2" if ws.title == "Products" else "A2"
            if ws.max_row > 1:
                ws.auto_filter.ref = ws.dimensions
            for i, col in enumerate(ws.columns, start=1):
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                ws.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 60)

        ws = wb["About"]
        ws.column_dimensions["A"].width = 26
        ws.column_dimensions["B"].width = 120
        for row in ws.iter_rows(min_row=2):
            row[1].alignment = Alignment(wrap_text=True, vertical="top")

        # Provenance comments on every Products cell: file, page, raw text.
        ws = wb["Products"]
        headers = [c.value for c in ws[1]]
        for row in ws.iter_rows(min_row=2):
            pid = row[0].value
            prov = provenance.get(pid, {})
            for cell, col in zip(row, headers):
                if cell.value is None or col not in prov:
                    continue
                f, page, raw = prov[col]
                where = f"{f}, page {page}" if page else f
                c = Comment(f"Source: {where}\nRaw: {raw}"[:500], "pipeline")
                c.width, c.height = 320, 90
                cell.comment = c


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", default="fde-datasheets", type=Path, help="folder of datasheet PDFs")
    ap.add_argument("--output", default="output/catalog.xlsx", type=Path, help="Excel file to write")
    args = ap.parse_args(argv)
    stats = build(args.input, args.output)
    print(f"Wrote {args.output}")
    for k, v in stats.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
