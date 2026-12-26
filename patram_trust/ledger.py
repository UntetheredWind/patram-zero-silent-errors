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


def read_table(text: str, page: str | None) -> tuple[list[str], list[list], set[tuple[int, int]], str]:
    """(columns, item rows, cells Patram marked as unclear, where the table came from) of the JSON answer, or of the page text."""
    a = parse_json_answer(text) or {}
    cols, rows, source = a.get("columns"), a.get("rows"), "JSON"
    if not isinstance(cols, list) or not isinstance(rows, list) or not any(QTY.search(str(c)) for c in cols):
        t = table_of(page)
        if not t:
            return [], [], set(), "none"
        (cols, rows), source = t, "page text"
    cols, out, marked = [str(c or "") for c in cols], [], set()
    for r in rows:
        r = list(r.values()) if isinstance(r, dict) else r if isinstance(r, list) else []
        cells = [strip_marks(c) for c in (list(r) + [""] * len(cols))[:len(cols)]]
        words = any(len(re.sub(r"[\W\d_]", "", str(v or ""))) >= 3 for v, _ in cells)
        qty = any(values(cells[j][0]) for j, c in enumerate(cols) if QTY.search(c))
        if words and qty and not re.match(r"(?i)\W*(sub)?\s*total", str(next((v for v, _ in cells if v), ""))):
            marked |= {(len(out), j) for j, (_, mark) in enumerate(cells) if mark}
            out.append(["" if v is None else v for v, _ in cells])
    return cols, out, marked, source


def decide_ledger(table: str, head: str, page: str | None) -> dict:
    """{"page", "why", "columns", "rows", "cells": {(row, column): {...}}, "head": {field: {...}}, "rules", "paper"}

    A number is accepted if a sum found on this bill confirms it. Words and codes are in no sum: both readings must show them.
    """
    cols, rows, marked, source = read_table(table, page)
    found = decide_table(cols, rows, page) if rows else {"rules": [], "cells": {}, "paper": []}
    cells, text = found["cells"], plain(page)
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            if (i, j) in cells or v in ("", None):
                continue
            same = source == "JSON" and plain(v) and plain(v) in text
            cells[i, j] = {"decision": "accept" if same and values(v) is None else "review", "value": v, "read": v,
                           "why": "" if same and values(v) is None else "no sum confirms it" if values(v) is not None else "the second reading does not show it"}
    for x in marked & set(cells):
        cells[x] |= {"decision": "review", "why": "Patram marked it as unclear"}
    second = table_of(page)
    if second and source == "JSON":
        n = sum(1 for r in second[1] if any(values(c) for c, h in zip(r, second[0]) if QTY.search(h)) and re.search(r"[A-Za-z]{3}", " ".join(r)))
        if n > len(rows):
            for x in cells.values():
                x |= {"decision": "review", "why": f"the page text shows {n} lines, this answer has {len(rows)}: a line is missing"}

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
