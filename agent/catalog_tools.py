"""Tools the agent can call. Every number comes from the Excel catalog, never from the model.

Each result carries citations (datasheet file + page) taken from the Specs sheet.
"""
from __future__ import annotations

import difflib
import json
import math
import re
from pathlib import Path

import pandas as pd

CATALOG = Path(__file__).resolve().parent.parent / "output" / "catalog.xlsx"

HIGHLIGHT_COLS = ["manufacturer", "module_family", "compute_module", "ai_tops", "ai_tops_super",
                  "fp4_tflops", "memory_gb", "power_w_max", "op_temp_min_c", "op_temp_max_c",
                  "cooling", "power_input_v_min", "power_input_v_max", "certifications",
                  "application_domains", "ip_rating"]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _clean(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


class Catalog:
    def __init__(self, path: Path = CATALOG):
        self.path = path
        self.products = pd.read_excel(path, sheet_name="Products")
        self.specs = pd.read_excel(path, sheet_name="Specs")
        self.relationships = pd.read_excel(path, sheet_name="Relationships")
        self.dictionary = pd.read_excel(path, sheet_name="Attribute_Dictionary")
        self.qa = pd.read_excel(path, sheet_name="QA_Log")
        self._names = {}
        for pid, name in zip(self.products.product_id, self.products.product_name):
            self._names[_norm(pid)] = pid
            self._names[_norm(name)] = pid

    # ------------------------------------------------------------------ helpers
    def resolve(self, name: str) -> tuple[str | None, list[str]]:
        """Map a user-typed product name to a product_id. Returns (id, suggestions)."""
        n = _norm(name)
        if n in self._names:
            return self._names[n], []
        hits = {pid for key, pid in self._names.items() if n and (n in key or key in n)}
        if len(hits) == 1:
            return hits.pop(), []
        close = difflib.get_close_matches(n, list(self._names), n=5, cutoff=0.5)
        suggestions = sorted({self.name_of(self._names[c]) for c in close} | {self.name_of(h) for h in hits})
        return None, suggestions

    def name_of(self, pid: str) -> str:
        return self.products.loc[self.products.product_id == pid, "product_name"].iloc[0]

    def cite(self, pid: str, column: str) -> str | None:
        """'file p.N' for a Products column (handles _min/_max range columns)."""
        base = re.sub(r"_(min|max)$", "", column)
        rows = self.specs[(self.specs.product_id == pid) & (self.specs.column.isin([column, base]))]
        if rows.empty:
            return None
        r = rows.iloc[0]
        return f"{r.source_file} p.{int(r.page)}"

    def _row(self, pid: str) -> pd.Series:
        return self.products[self.products.product_id == pid].iloc[0]

    def _qa_notes(self, pid: str) -> list[str]:
        q = self.qa[(self.qa.product_id == pid) & (self.qa.check != "derived value")]
        return [f"[{r.severity}] {r.detail}" for r in q.itertuples()]

    def columns_reference(self) -> str:
        """Compact list of filterable columns for the system prompt."""
        d = self.dictionary.drop_duplicates("column").set_index("column")
        groups: dict[str, list[str]] = {}
        for col in self.products.columns:
            if col in ("summary", "source_file", "source_pages", "product_id"):
                continue
            base = re.sub(r"_(min|max)$", "", col)
            group = d.loc[base, "group"] if base in d.index else "Identity"
            unit = d.loc[base, "unit"] if base in d.index else None
            groups.setdefault(group, []).append(col if pd.isna(unit) or unit is None else f"{col}[{unit}]")
        return "\n".join(f"- {g}: {', '.join(cols)}" for g, cols in groups.items())

    # -------------------------------------------------------------------- tools
    def list_products(self, category: str | None = None) -> dict:
        df = self.products
        if category:
            df = df[df.product_category.str.lower() == category.lower()]
        cols = ["product_name", "product_category", "manufacturer", "module_family", "compute_module",
                "lifecycle_status", "memory_gb", "ai_tops", "ai_tops_super", "fp4_tflops",
                "power_w_min", "power_w_max"]
        out = [{c: _clean(r[c]) for c in cols if _clean(r[c]) is not None} for _, r in df.iterrows()]
        return {"count": len(out), "products": out,
                "note": "Use get_product for full specs with page citations."}

    @staticmethod
    def _attr_filter(rows: pd.DataFrame, attributes: list[str]) -> pd.DataFrame:
        """Keyword match, deliberately broad: 'op_temp_min_c' -> any attribute mentioning 'temp',
        so the model always sees sibling values (min AND max, base AND super)."""
        stop = {"min", "max", "the", "and", "count", "num", "has", "gb", "gbps", "c", "w", "v", "mm", "g"}
        tokens = {t for a in attributes for t in re.split(r"[^a-z0-9]+", a.lower()) if len(t) >= 2 and t not in stop}
        tokens |= {_norm(a) for a in attributes}
        if not tokens:
            return rows
        return rows[rows.apply(lambda r: r.attribute == "Product Name" or any(
            t in _norm(r.attribute) or t in _norm(r.column) for t in tokens), axis=1)]

    def get_product(self, product: str, attributes: list[str] | None = None) -> dict:
        pid, sugg = self.resolve(product)
        if not pid:
            return {"error": f"No product matching '{product}' in the catalog.", "did_you_mean": sugg}
        rows = self.specs[(self.specs.product_id == pid) & (self.specs.spec_type != "Header")]
        if attributes:
            rows = self._attr_filter(rows, attributes)
        p = self._row(pid)
        rel = self.relationships[(self.relationships.from_product_id == pid) | (self.relationships.to_product_id == pid)]
        return {
            "product": p.product_name,
            "category": p.product_category,
            "manufacturer": p.manufacturer,
            "datasheet": p.source_file,
            "summary (page 1)": p.summary,
            "specs": [{"attribute": r.attribute, "value": r.raw_value, "page": int(r.page)} for r in rows.itertuples()],
            "related_products": [f"{r.from_product} --{r.relation}--> {r.to_product}"
                                 + ("" if r.in_catalog == "Yes" else " (NOT in catalog)") for r in rel.itertuples()],
            "data_notes": self._qa_notes(pid),
        }

    def compare_products(self, products: list[str], attributes: list[str] | None = None) -> dict:
        ids, errors = [], []
        for name in products:
            pid, sugg = self.resolve(name)
            (ids.append(pid) if pid else errors.append({"not_found": name, "did_you_mean": sugg}))
        if not ids:
            return {"error": "None of the products were found.", "details": errors}
        rows = self.specs[self.specs.product_id.isin(ids) & (self.specs.attribute != "Summary")]
        if attributes:
            rows = self._attr_filter(rows, attributes)
        order = list(dict.fromkeys(rows.attribute))
        table = []
        for attr in order:
            line = {"attribute": attr}
            for pid in ids:
                hit = rows[(rows.product_id == pid) & (rows.attribute == attr)]
                line[self.name_of(pid)] = (f"{hit.iloc[0].raw_value} (p.{int(hit.iloc[0].page)})"
                                           if not hit.empty else "not stated")
            table.append(line)
        return {"datasheets": {self.name_of(p): self._row(p).source_file for p in ids},
                "comparison": table,
                "data_notes": {self.name_of(p): self._qa_notes(p) for p in ids},
                "not_found": errors}

    @staticmethod
    def _check(value, op: str, target) -> str:
        """Evaluate one condition on one value -> 'pass' | 'fail' | 'unknown' (value not stated)."""
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return "unknown"
        if op == "exists":
            return "pass"
        if op == "contains":
            return "pass" if str(target).lower() in str(value).lower() else "fail"
        try:
            v, t = float(value), float(target)
            ok = {"=": v == t, "==": v == t, "!=": v != t, ">": v > t,
                  ">=": v >= t, "<": v < t, "<=": v <= t}[op]
        except (TypeError, ValueError, KeyError):
            eq = str(value).strip().lower() == str(target).strip().lower()
            ok = (not eq) if op == "!=" else eq
        return "pass" if ok else "fail"

    def filter_products(self, conditions: list[dict], category: str | None = None,
                        exclude_eol: bool = False, sort_by: str | None = None,
                        descending: bool = True, limit: int = 20) -> dict:
        df = self.products.copy()
        if category:
            df = df[df.product_category.str.lower() == category.lower()]
        used_cols = []
        for cond in conditions:
            col = cond.get("column")
            if col not in self.products.columns:
                close = difflib.get_close_matches(str(col), list(self.products.columns), n=3)
                return {"error": f"Unknown column '{col}'.", "did_you_mean": close}
            used_cols.append(col)

        # A column that no product in scope states at all (e.g. GMSL inputs for modules) is
        # "not applicable" here; don't turn every product into a "possible match" because of it.
        not_applicable = [c for c in used_cols if df[c].isna().all()]

        matches, possible, eol_excluded = [], [], []
        for _, r in df.iterrows():
            results = {c["column"]: self._check(r[c["column"]], c.get("op", "="), c.get("value"))
                       for c in conditions}
            if "fail" in results.values():
                continue
            is_eol = str(r.lifecycle_status).upper() == "EOL"
            values = {c: _clean(r[c]) for c in used_cols}
            cites = {c: self.cite(r.product_id, c) for c in used_cols if self.cite(r.product_id, c)}
            if all(v == "pass" for v in results.values()):
                if exclude_eol and is_eol:
                    eol_excluded.append(r.product_name)
                    continue
                # Headline specs ride along with every match, so the agent can justify a
                # recommendation even if it doesn't call get_product afterwards.
                highlights = {c: _clean(r[c]) for c in HIGHLIGHT_COLS
                              if c not in used_cols and _clean(r[c]) is not None}
                cites.update({c: self.cite(r.product_id, c) for c in highlights if self.cite(r.product_id, c)})
                item = {"product_name": r.product_name, "product_category": r.product_category,
                        "lifecycle_status": _clean(r.lifecycle_status), **values,
                        "key_specs": highlights, "citations": cites}
                if sort_by and sort_by in r.index:
                    item[sort_by] = _clean(r[sort_by])
                matches.append(item)
            elif not any(results[c] == "unknown" and c in not_applicable for c in results):
                # no failures, some values not stated (and the column is used in this category)
                possible.append({"product_name": r.product_name,
                                 "lifecycle_status": _clean(r.lifecycle_status),
                                 "meets": {c: values[c] for c, v in results.items() if v == "pass"},
                                 "not_stated_in_datasheet": [c for c, v in results.items() if v == "unknown"],
                                 "citations": cites})
        if sort_by:
            def key(m):
                v = m.get(sort_by)
                if not isinstance(v, (int, float)):
                    return (1, 0)          # missing / non-numeric values last
                return (0, -v if descending else v)
            matches.sort(key=key)
        other = []
        if category and not matches:
            # Nothing in the requested category: say where matches DO exist (e.g. a GMSL search
            # on modules -> partner systems), so the agent doesn't conclude "nothing exists".
            wider = self.filter_products(conditions, None, exclude_eol, sort_by, descending, limit)
            other = [{"product_name": m["product_name"], "product_category": m["product_category"]}
                     for m in wider["matches"]]
        return {
            "match_count": len(matches),
            "matches": matches[:limit],
            "matches_in_other_categories": other,
            "columns_not_stated_by_any_product_in_scope": not_applicable,
            "possible_matches": possible,
            "eol_matches_excluded": eol_excluded,
            "note": ("possible_matches meet every stated requirement but the datasheet is silent on the "
                     "columns in not_stated_in_datasheet; report exactly those columns as unknown."),
        }


TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "list_products",
        "description": "List every product in the catalog (or one category) with headline specs. Use for overviews and to see what exists.",
        "parameters": {"type": "object", "properties": {
            "category": {"type": "string", "enum": ["Module", "Developer Kit", "Board Kit", "Partner System"]}}}}},
    {"type": "function", "function": {
        "name": "get_product",
        "description": "All datasheet specs for one product, each with its page number, plus summary, related products and data-quality notes. Pass attributes to narrow it (e.g. ['temperature','power']).",
        "parameters": {"type": "object", "properties": {
            "product": {"type": "string", "description": "Product name, e.g. 'Jetson Orin NX 16GB'"},
            "attributes": {"type": "array", "items": {"type": "string"},
                           "description": "Optional keywords to filter attributes"}},
            "required": ["product"]}}},
    {"type": "function", "function": {
        "name": "compare_products",
        "description": "Side-by-side comparison of 2+ products, every value with its page. Pass attributes to focus the comparison.",
        "parameters": {"type": "object", "properties": {
            "products": {"type": "array", "items": {"type": "string"}},
            "attributes": {"type": "array", "items": {"type": "string"}}},
            "required": ["products"]}}},
    {"type": "function", "function": {
        "name": "filter_products",
        "description": "Find products meeting numeric/text requirements using exact catalog values. Conditions are ANDed. Also reports products that could not be verified because a value is missing.",
        "parameters": {"type": "object", "properties": {
            "conditions": {"type": "array", "items": {"type": "object", "properties": {
                "column": {"type": "string", "description": "A Products column name from the column list"},
                "op": {"type": "string", "enum": ["=", "!=", ">", ">=", "<", "<=", "contains", "exists"]},
                "value": {"type": ["string", "number"]}},
                "required": ["column", "op"]}},
            "category": {"type": "string", "enum": ["Module", "Developer Kit", "Board Kit", "Partner System"]},
            "exclude_eol": {"type": "boolean", "description": "Drop end-of-life products"},
            "sort_by": {"type": "string"},
            "descending": {"type": "boolean"},
            "limit": {"type": "integer"}},
            "required": ["conditions"]}}},
]


def run_tool(catalog: Catalog, name: str, args: dict) -> str:
    fn = getattr(catalog, name, None)
    if fn is None or name not in {t["function"]["name"] for t in TOOL_SCHEMAS}:
        return json.dumps({"error": f"unknown tool {name}"})
    try:
        return json.dumps(fn(**args), default=str, ensure_ascii=False)
    except Exception as e:  # surface tool errors to the model instead of crashing
        return json.dumps({"error": f"{type(e).__name__}: {e}"})
