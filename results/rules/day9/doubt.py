"""Patram's own ways of saying "I am not sure", asked for in the wording it was trained on, and turned into signals.

    marks      it wraps text it cannot read clearly in <partial_blur> or <heavy_blur>, or lists the key as unclear
    sure       it says how sure it is of each value: high, medium or low
    table      OCR 3.0: only the item table, as JSON, marked the same way; a third reading of the lines
    conflict   it says whether the numbers on the page agree with each other

Whether these can be trusted is a measurement (scripts/score_doubt.py), not an assumption: BharatGen's own launch page notes
that the model marks light and heavy blur alike.
"""
from __future__ import annotations

import re

from .discover import name_columns
from .extract import parse_json_answer

KEYS = ["invoice_number", "invoice_date", "seller_name", "seller_gstin", "buyer_name", "buyer_gstin", "place_of_supply",
        "taxable_value", "cgst", "sgst", "igst", "grand_total"]
ABSENT = "eway_bill_number"          # on none of our pages: a value here is made up
PROMPTS = {
    "marks": (f"Give the value of each of these keys: {', '.join([*KEYS, ABSENT])}. Return JSON: "
              '{"values": {key: value or null}, "not_on_page": [keys that do not appear or are empty], '
              '"unclear": [keys whose value is on the page but cannot be read with confidence]}. '
              "Mark anything you cannot read clearly.", 700),
    "sure": (f"{', '.join(KEYS)}, each with how sure you are. Return JSON: "
             '{key: {"value": value or null, "confidence": "high", "medium" or "low"}}.', 900),
    "table": ('Parse the table of items as JSON: {"columns": [...], "rows": [[...], ...]}, one row per item. '
              "Mark anything you cannot read clearly.", 1400),
    "conflict": ("Do the numbers printed on this invoice agree with each other: quantity x rate on each line, the sum of the lines, "
                 "the tax, the grand total and the amount in words? Return JSON: "
                 '{"consistent": true or false, "conflicts": [what disagrees with what, with the printed values]}.', 500),
}
_MARK = re.compile(r"<(partial|slight|heavy)_blur>(.*?)</\1_blur>", re.S)


def strip_marks(v) -> tuple[object, str | None]:
    """('2,252', 'partial') for '<partial_blur>2,252</partial_blur>'; an empty mark stands for a value left out."""
    if not isinstance(v, str):
        return v, None
    m = _MARK.search(v)
    if not m:
        return v, None
    return _MARK.sub(lambda x: x.group(2), v).strip() or None, m.group(1)


def marks(text: str) -> dict[str, dict]:
    """{key: {"value", "doubt"}}; doubt is True if Patram marked the value or listed the key as unclear."""
    a = parse_json_answer(text)
    values = a.get("values") if a else None
    if not isinstance(values, dict):
        return {}
    unclear = {str(k) for k in a.get("unclear") or []} if isinstance(a.get("unclear"), list) else set()
    out = {}
    for k in [*KEYS, ABSENT]:
        if k in values:
            v, mark = strip_marks(values[k])
            out[k] = {"value": v, "doubt": mark is not None or k in unclear}
    return out


def sure(text: str) -> dict[str, dict]:
    """{key: {"value", "doubt", "level"}}; doubt is anything less than high."""
    a = parse_json_answer(text) or {}
    out = {}
    for k in KEYS:
        if isinstance(a.get(k), dict):
            v, mark = strip_marks(a[k].get("value"))
            level = str(a[k].get("confidence") or "").lower()
            out[k] = {"value": v, "doubt": mark is not None or level != "high", "level": level}
    return out


def table(text: str) -> list[dict[str, dict]]:
    """The item rows, each {field: {"value", "doubt"}}, with the columns named as in our own prompt."""
    a = parse_json_answer(text) or {}
    cols, rows = a.get("columns"), a.get("rows")
    if not isinstance(cols, list) or not isinstance(rows, list):
        return []
    where = name_columns([str(c) for c in cols])
    out = []
    for r in rows:
        r = list(r.values()) if isinstance(r, dict) else r
        if isinstance(r, list) and len(r) > max(where.values(), default=0):
            cells = {f: strip_marks(r[i]) for f, i in where.items()}
            out.append({f: {"value": v, "doubt": mark is not None} for f, (v, mark) in cells.items()})
    return out


def conflict(text: str) -> bool | None:
    """True if Patram says the page disagrees with itself; None if the answer cannot be used."""
    a = parse_json_answer(text)
    return None if not a or not isinstance(a.get("consistent"), bool) else not a["consistent"]
