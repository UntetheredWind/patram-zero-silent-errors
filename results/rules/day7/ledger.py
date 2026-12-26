"""Trade bills whose columns we do not know: Patram returns the table as printed, and the sums are found on the bill itself.

No field list for the lines, because every wholesaler prints other columns. See discover.py for how the sums are found.
"""
from __future__ import annotations

PROMPTS = {
    "table": ('Parse the table of items as JSON: {"columns": [...], "rows": [[...], ...]}, with every printed column in its order and one row '
              "per item. Copy every value exactly as printed; use an empty string where a cell is empty. Mark anything you cannot read clearly.", 2500),
    "head": ('Give the value of each of these keys: seller_name, seller_gstin, buyer_name, invoice_number, invoice_date, amount_to_pay. Return JSON: '
             '{"values": {key: value or null}, "unclear": [keys whose value is on the page but cannot be read with confidence]}. '
             "Mark anything you cannot read clearly.", 500),
}


import re  # noqa: E402

from .bill import dates, number, plain  # noqa: E402
from .discover import QTY, decide_table, table_of, values  # noqa: E402
from .doubt import strip_marks  # noqa: E402
from .extract import parse_json_answer  # noqa: E402
from .gst import is_valid_gstin  # noqa: E402
from .repair import fold  # noqa: E402

HEAD = ["seller_name", "seller_gstin", "buyer_name", "invoice_number", "invoice_date", "amount_to_pay"]
ROUNDING = 1.0             # bills round the amount to pay to whole rupees


def align(cols: list, rows: list[list]) -> tuple[list[str], list[list]]:
    """One cell per heading. Patram joins headings ("GST% GST Amt.") or cells, and then every value behind them moves to the wrong
    column. The money columns are lined up from the right, what comes before them from the left. "Qty/Fr" 10+1 becomes two columns."""
    cols = [str(c or "") for c in cols]
    longest = max((len(r) for r in rows), default=0)
    if longest > len(cols):
        cols = [x for c in cols for x in (re.split(r"(?<=%)\s+(?=[A-Za-z])", c) if len(re.findall(r"[A-Za-z]{2,}", c)) > 1 else [c])]
    n = len(cols)
    pivot = next((j for j, c in enumerate(cols) if re.search(r"(?i)mrp|m\.r\.p|rate|ptr|p\.t\.r", c)), n)
    out = []
    for r in rows:
        right = n - pivot
        if len(r) != n and len(r) > right:
            left, tail = list(r[:len(r) - right]), list(r[len(r) - right:])
            if len(left) > pivot > 0:
                left = [*left[:pivot - 1], " ".join(str(x) for x in left[pivot - 1:] if x is not None)]
            r = left + [""] * (pivot - len(left)) + tail
        out.append((list(r) + [""] * n)[:n])
    for j in [j for j, c in enumerate(cols) if QTY.search(c) and re.search(r"(?i)/\s*(fr|sch|bon)", c)][::-1]:
        cols[j:j + 1] = [cols[j].split("/")[0], "Free"]
        for r in out:
            m = re.fullmatch(r"\s*(\d+)\s*[+/]\s*(\d+)\s*", str(r[j] if r[j] is not None else ""))
            r[j:j + 1] = [m.group(1), m.group(2)] if m else [r[j], ""]
    return cols, out


def items(cols: list, rows: list) -> tuple[list[str], list[list], set[tuple[int, int]]]:
    """The rows that are items, one cell per heading, and the cells Patram marked as unclear."""
    lists = [list(r.values()) if isinstance(r, dict) else r for r in rows if isinstance(r, (dict, list))]
    cols, lists = align(cols, lists)
    out, marked = [], set()
    for r in lists:
        cells = [strip_marks(c) for c in r]
        words = any(len(re.sub(r"[\W\d_]", "", str(v or ""))) >= 3 for v, _ in cells)
        qty = any(values(cells[j][0]) is not None for j, c in enumerate(cols) if QTY.search(c))
        if words and qty and not re.match(r"(?i)\W*(sub)?\s*total", str(next((v for v, _ in cells if v), ""))):
            marked |= {(len(out), j) for j, (_, mark) in enumerate(cells) if mark}
            out.append(["" if v is None else v for v, _ in cells])
    return cols, out, marked


def read_tables(text: str, page: str | None) -> list[tuple]:
    """[(columns, item rows, unclear cells, source)] of the JSON answer and of the page text, each only if it shows items."""
    a = parse_json_answer(text) or {}
    found = []
    if isinstance(a.get("columns"), list) and isinstance(a.get("rows"), list) and any(QTY.search(str(c)) for c in a["columns"]):
        found.append((*items(a["columns"], a["rows"]), "JSON"))
    if t := table_of(page, pad=False):
        found.append((*items(*t), "page text"))
    return [t for t in found if t[1]]


def decide_ledger(table: str, head: str, page: str | None) -> dict:
    """{"page", "why", "columns", "rows", "cells": {(row, column): {...}}, "head": {field: {...}}, "rules", "paper"}

    A number is accepted if a sum found on this bill confirms it. Words and codes are in no sum: both readings must show them.
    """
    tables = read_tables(table, page)
    tried = [(t, decide_table(t[0], t[1], page, next(((o[0], o[1]) for o in tables if o is not t), ([], [])))) for t in tables]
    # The JSON answer, unless no sum was found in it and one was in the page text.
    (cols, rows, marked, source), found = next((x for x in tried if x[1]["rules"]), tried[0] if tried else
                                               (([], [], set(), "none"), {"rules": [], "cells": {}, "paper": []}))
    other = next((t for t in tables if t[3] != source), None)
    cells, text = found["cells"], plain(page) if source == "JSON" else plain(table)
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            if (i, j) in cells or v in ("", None):
                continue
            same = plain(v) and plain(v) in text
            cells[i, j] = {"decision": "accept" if same and values(v) is None else "review", "value": v, "read": v,
                           "why": "" if same and values(v) is None else "no sum confirms it" if values(v) is not None else "the second reading does not show it"}
    for x in marked & set(cells):
        cells[x] |= {"decision": "review", "why": "Patram marked it as unclear"}
    if other and len(other[1]) > len(rows):
        for x in cells.values():
            x |= {"decision": "review", "why": f"the other reading shows {len(other[1])} lines, this one {len(rows)}: a line is missing"}

    text = plain(page)
    a = parse_json_answer(head) or {}
    given, unclear = a.get("values") if isinstance(a.get("values"), dict) else {}, a.get("unclear") if isinstance(a.get("unclear"), list) else []
    out = {}
    for k in HEAD:
        v, mark = strip_marks(given.get(k))
        if v in (None, "", "null"):
            out[k] = {"decision": "abstain", "value": None, "read": None, "why": "not read"}
            continue
        row = {"decision": "accept", "value": v, "read": v, "why": ""}
        out[k] = row
        if mark or k in unclear:
            row |= {"decision": "review", "why": "Patram marked it as unclear"}
        elif k == "seller_gstin":
            if not is_valid_gstin(fold(v)) or plain(fold(v)) not in text:
                row |= {"decision": "review", "why": "check character wrong, or the second reading differs"}
        elif k == "amount_to_pay":
            x = number(v)
            ends = [sum(q) for j in range(len(cols)) if rows and None not in (q := [number(cells[i, j]["value"]) if (i, j) in cells and
                    cells[i, j]["decision"] == "accept" and values(rows[i][j]) is not None else None for i in range(len(rows))])]
            shown = x is not None and x in {number(n) for n in re.findall(r"\d[\d,]*\.?\d*", page or "")}
            if not shown or not any(abs(s - x) <= ROUNDING for s in ends if s > 10):
                row |= {"decision": "review", "why": "it is not the sum of the confirmed lines"}
        elif k == "invoice_date":
            if not set(dates(v)) & set(dates(page)):
                row |= {"decision": "review", "why": "the second reading does not show it"}
        elif plain(v) not in text:
            row |= {"decision": "review", "why": "the second reading does not show it"}
    every = [*cells.values(), *out.values()]
    doubt = sum(x["decision"] != "accept" for x in every)
    verdict = "abstain" if not rows else "review" if doubt or found["paper"] else "accept"
    why = "no item table was read" if not rows else "; ".join(p["why"] for p in found["paper"]) or (f"{doubt} of {len(every)} values need a look" if doubt else "")
    return {"page": verdict, "why": why, "columns": cols, "rows": rows, "source": source, "cells": cells, "head": out, "rules": found["rules"], "paper": found["paper"]}
