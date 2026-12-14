"""Step 2: turn raw cell strings into typed values (numbers, ranges, booleans, lists)."""
from __future__ import annotations

import re
from dataclasses import dataclass

NUM = r"-?\d[\d,]*(?:\.\d+)?"
RANGE_SEP = r"\s*(?:–|—|-|~|to)\s*"   # en dash, em dash, hyphen, tilde, "to"


@dataclass
class Parsed:
    value_num: float | None = None
    value_min: float | None = None
    value_max: float | None = None
    value_text: str | None = None
    ok: bool = True
    note: str = ""


def _to_float(s: str) -> float:
    return float(s.replace(",", ""))


def _num(v: str) -> Parsed:
    m = re.search(NUM, v)
    if not m:
        return Parsed(value_text=v, ok=False, note="no number found")
    n = _to_float(m.group())
    return Parsed(value_num=n, value_min=n, value_max=n, value_text=v)


def _range(v: str) -> Parsed:
    m = re.search(rf"({NUM}){RANGE_SEP}({NUM})", v)
    if m:
        lo, hi = _to_float(m.group(1)), _to_float(m.group(2))
        return Parsed(value_min=lo, value_max=hi, value_num=hi, value_text=v)
    p = _num(v)  # single value, e.g. "30 W"
    if p.ok:
        p.note = "single value, stored as min = max"
    return p


def _bool(v: str) -> Parsed:
    low = v.strip().lower()
    if low in ("yes", "true", "y"):
        return Parsed(value_num=1, value_text="Yes")
    if low in ("no", "false", "n", "none"):
        return Parsed(value_num=0, value_text="No")
    return Parsed(value_text=v, ok=False, note="not a yes/no value")


def _list(v: str) -> Parsed:
    items = [i.strip() for i in v.split(",") if i.strip()]
    return Parsed(value_text="; ".join(items))


def _gbe(v: str) -> Parsed:
    m = re.search(rf"({NUM})\s*G(?:b)?E", v, re.I)
    if m:
        n = _to_float(m.group(1))
        return Parsed(value_num=n, value_min=n, value_max=n, value_text=v)
    m = re.search(rf"({NUM})\s*(?:M|Mb)E", v, re.I)  # e.g. 100MbE
    if m:
        n = _to_float(m.group(1)) / 1000
        return Parsed(value_num=n, value_min=n, value_max=n, value_text=v)
    return Parsed(value_text=v, ok=False, note="unrecognised Ethernet speed")


PARSERS = {
    "num": _num,
    "range": _range,
    "bool": _bool,
    "list": _list,
    "gbe": _gbe,
    "text": lambda v: Parsed(value_text=v),
}


def parse(value: str, parser: str) -> Parsed:
    if value is None or value.strip() == "":
        return Parsed(ok=False, note="empty value")
    return PARSERS[parser](value)


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def guess_parser(value: str) -> str:
    """For attributes missing from the dictionary: best-effort type guess."""
    v = value.strip()
    if v.lower() in ("yes", "no"):
        return "bool"
    if re.fullmatch(rf"{NUM}(?:{RANGE_SEP}{NUM})\s*[A-Za-z°/%]*", v):
        return "range"
    if re.fullmatch(rf"{NUM}\s*[A-Za-z°/%]*", v):
        return "num"
    return "text"
