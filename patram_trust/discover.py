"""Sums nobody told us about: which columns of a bill's table multiply, add up or take a percentage?

Trade bills differ in their columns: free pieces, discounts, tax inside or on top. There is no template here. Patram returns the
table as printed; every relation of a few simple forms is tried on it, and one that holds on the rows of this very bill is
taken as a rule of this bill. The rule then speaks for the numbers it fits, and a row that breaks it holds a wrong number.

    product            quantity x rate = amount
    product less %     quantity x rate, less discount % = taxable
    product less       quantity x rate, less a discount in rupees = taxable; with "plus %" also the tax on top
    less %, plus %     amount less 5% = taxable; taxable plus 12% = net
    share              taxable x 12% = tax
    sum                taxable + tax = net
    column total       a column adds up to a number printed below the table
"""
from __future__ import annotations

import re

from .bill import number, plain

QTY = re.compile(r"(?i)qty|quantity|\bqnty|pcs|nos\b|billed")
RATE = re.compile(r"(?i)rate|price|ptr|pts")
PCT = re.compile(r"(?i)%|disc|\bdis\b|\bds\b|gst|vat|tax|\bcd\b|sch|scm")
TAX = re.compile(r"(?i)gst|vat|tax|cess")
DISCOUNT = re.compile(r"(?i)disc|\bdis\b|\bds\b|\bds\.|less|sch")
NOT_MONEY = re.compile(r"(?i)hsn|sac|batch|exp|pack|mfg|mfr|\bsr|\bsl|\bsn\b|^#|no\.?$|code|date|mrp|m\.r\.p|locn")   # printed, but in no sum
HALF = 0.0051              # printed amounts are rounded to the paisa


# How our own field names appear as column headings.
HEADS = {"hsn": [r"hsn|sac"], "quantity": [r"qty|quantity"], "gst_rate": [r"gst.*(rate|%)|(rate|%).*gst|tax rate", r"^gst$"],
          "unit_price": [r"^(unit )?(rate|price)", r"price|rate"], "taxable_value": [r"taxable", r"amount"],
          "description": [r"desc|item|particular|product|goods"]}


def name_columns(cols: list[str]) -> dict[str, int]:
    """{field: column}, each column used once."""
    where: dict[str, int] = {}
    for field, tries in HEADS.items():
        hits = [i for rx in tries for i, c in enumerate(cols) if re.search(rx, c.strip(), re.I) and i not in where.values()]
        if hits:
            where[field] = hits[0]
    return where


def split(row: str) -> list[str]:
    return [re.sub(r"<br\s*/?>|[*`]", " ", c).strip() for c in row.strip().strip("|").split("|")]


def table_of(markdown: str | None, pad: bool = True) -> tuple[list[str], list[list[str]]] | None:
    """The item table of a page text: the one with a quantity and the most filled cells. pad: give every row one cell per heading."""
    best, found = 0, None
    lines = (markdown or "").splitlines()
    for i, line in enumerate(lines[:-1]):
        if line.count("|") < 4 or not re.fullmatch(r"[\s|:\-]+", lines[i + 1]) or not any(QTY.search(c) for c in split(line)):
            continue
        cols, rows = split(line), []
        for r in lines[i + 2:]:
            if r.count("|") < 3:
                break
            cells = split(r)
            rows.append((cells + [""] * len(cols))[:len(cols)] if pad else cells)
        size = sum(bool(c) for r in rows for c in r)
        if size > best:
            best, found = size, (cols, rows)
    return found


def values(cell) -> float | None:
    """A cell that is one number, with at most a unit, a percent sign or a currency around it."""
    s = str(cell if cell is not None else "").strip()
    return number(s) if re.fullmatch(r"(?i)[^\d]{0,4}\d[\d,]*(\.\d+)?\s*%?\s*[a-z.]{0,8}", s) else None


FORMS = {   # name: (how many inputs, value, what is printed)
    "product": (2, lambda a, b: a * b, "{0} x {1}"),
    "product less %": (3, lambda a, b, p: a * b * (1 - p / 100), "{0} x {1}, less {2} %"),
    "product less": (3, lambda a, b, d: a * b - d, "{0} x {1} less {2}"),
    "product less plus %": (4, lambda a, b, d, p: (a * b - d) * (1 + p / 100), "{0} x {1} less {2}, plus {3} %"),
    "less %": (2, lambda a, p: a * (1 - p / 100), "{0} less {1}%"),
    "plus %": (2, lambda a, p: a * (1 + p / 100), "{0} plus {1}%"),
    "share": (2, lambda a, p: a * p / 100, "{1}% of {0}"),
    "sum": (2, lambda a, b: a + b, "{0} + {1}"),
}


def tolerance(form: str, xs: list[float]) -> float:
    """Every printed input may be rounded by half a paisa, and so is the result."""
    if form.startswith("product less") and form != "product less %":
        return HALF * 2.5
    if form.startswith("product"):
        return HALF + 0.00006 * xs[0] + (0.005 * xs[0] if round(xs[1], 2) == xs[1] and xs[0] != int(xs[0]) else 0)
    return HALF * (2 if form != "sum" else 1.2)


def candidates(cols: list[str], num: list[list[float | None]]):
    """(form, input columns, result column) worth trying, by what the headings allow."""
    n = len(cols)
    filled = [j for j in range(n) if sum(r[j] is not None for r in num) >= max(1, 0.5 * len(num))]
    money = [j for j in filled if not NOT_MONEY.search(cols[j])]
    qty = [j for j in filled if QTY.search(cols[j])]
    rate = [j for j in money if j not in qty]
    pct = [j for j in money if PCT.search(cols[j]) and not re.search(r"(?i)am(ou)?n?t|value", cols[j]) and all(r[j] is None or 0 <= r[j] <= 100 for r in num)]
    for c in money:
        if c in qty:
            continue
        for q in qty:
            for r in rate:
                if r != c and RATE.search(cols[r]):
                    yield "product", (q, r), c
                    for p in pct:
                        if p not in (c, r):
                            yield "product less %", (q, r, p), c
                    for d in money:
                        if d not in (c, r, q) and DISCOUNT.search(cols[d]):
                            yield "product less", (q, r, d), c
                            for p in pct:
                                if p not in (c, r, d) and TAX.search(cols[p]):
                                    yield "product less plus %", (q, r, d, p), c
        if RATE.search(cols[c]) and not re.search(r"(?i)net", cols[c]) or c in pct:
            continue                          # a price or a percentage is where a sum starts, not what it makes
        for a in money:
            if a == c or a in qty:
                continue
            for p in pct:
                if p not in (a, c):
                    yield "less %", (a, p), c
                    yield "plus %", (a, p), c
                    if (TAX.search(cols[c]) or TAX.search(cols[p])) and not DISCOUNT.search(cols[p]) and not re.search(r"(?i)net|gross|total", cols[c]):
                        yield "share", (a, p), c
            for b in money:
                if b not in (a, c) and b not in qty and TAX.search(cols[b]) and not (TAX.search(cols[a]) and b < a):
                    yield "sum", (a, b), c


def _test(form: str, xs: list[float], y: float) -> bool | None:
    """True or False; None if the row says nothing (a zero, or a percentage of nothing)."""
    if any(x is None for x in xs) or y is None or not y or not xs[0] or form != "product less %" and not xs[1]:
        return None
    if form in ("product less", "product less plus %") and not xs[2]:
        return None                # no discount on this row
    return abs(FORMS[form][1](*xs) - y) <= tolerance(form, xs)


def rules(cols: list[str], rows: list[list]) -> list[dict]:
    """The relations this bill keeps: {"form", "inputs", "result", "holds": rows, "breaks": rows}.

    One must hold on most of the rows it can be tried on. On a bill with one row that is a single coincidence away, so there the
    result must have at least four digits.
    """
    num = [[values(c) for c in r] for r in rows]
    out = []
    for form, xs, c in candidates(cols, num):
        got = [(i, _test(form, [r[x] for x in xs], r[c])) for i, r in enumerate(num)]
        holds, breaks = [i for i, t in got if t], [i for i, t in got if t is False]
        if len(holds) >= 2 and len(holds) >= 2 * len(breaks) or len(holds) == 1 and not breaks and num[holds[0]][c] >= 10:
            out.append({"form": form, "inputs": xs, "result": c, "holds": holds, "breaks": breaks})
    # Two results for one calculation: on rows without tax or discount both fit, and the one that breaks elsewhere is no rule.
    clean = {(r["form"], r["inputs"]) for r in out if not r["breaks"]}
    out = [r for r in out if not r["breaks"] or (r["form"], r["inputs"]) not in clean]
    # "less 0%" says no more than "the same number twice", and a product less 0% is the plain product.
    plainer = {(r["inputs"][:2], r["result"]) for r in out if r["form"] == "product"}
    return [r for r in out if not (r["form"] == "product less %" and (r["inputs"][:2], r["result"]) in plainer)]


def totals(cols: list[str], rows: list[list], page: str | None) -> dict[int, float]:
    """{column: its sum} where the page prints that sum outside the table's own rows."""
    if len(rows) < 2:
        return {}
    inside = {plain(" ".join(str(c) for c in r)) for r in rows}
    outside = " ".join(line for line in (page or "").splitlines() if plain(line) not in inside)
    seen = {number(x) for x in re.findall(r"\d[\d,]*\.?\d*", outside)}
    out = {}
    for j, c in enumerate(cols):
        xs = [values(r[j]) for r in rows]
        if None not in xs and not NOT_MONEY.search(c) and "%" not in c and not RATE.search(c):
            s = round(sum(xs), 2)
            if s in seen and s > max(xs) and (s >= 1000 or s >= 100 and s != int(s)):      # "5 pieces" is on every page
                out[j] = s
    return out


def decide_table(cols: list[str], rows: list[list], page: str | None, second: tuple | None = None) -> dict:
    """{"rules": in words, "cells": {(row, column): {"decision", "value", "read", "why"}}, "paper": [...]} for every number in a sum.
    second: the table as read a second time, if not simply the one in the page text."""
    second = second or table_of(page)
    found, sums = rules(cols, rows), totals(cols, rows, page)
    num = [[values(c) for c in r] for r in rows]

    def other(i: int) -> dict[int, set[float]]:
        """{column: numbers the second reading has there}. The row is found by its words, else by its place; the column by its heading."""
        if not second:
            return {}
        words = max((plain(c) for c in rows[i] if c is not None and values(c) is None), key=len, default="")
        hits = [r for r in second[1] if words and words in plain(" ".join(r))]
        r = hits[0] if len(hits) == 1 else second[1][i] if len(second[1]) == len(rows) else None
        if not r:
            return {}
        heads = [plain(c) for c in second[0]]
        anywhere = {v for c, v in zip(second[0], map(values, r)) if v is not None and not NOT_MONEY.search(c)}
        return {j: {values(r[heads.index(plain(c))])} if heads.count(plain(c)) == 1 else anywhere for j, c in enumerate(cols)}

    used = {j for r in found for j in (*r["inputs"], r["result"])} | set(sums)
    cells, paper = {}, []
    for i in range(len(rows)):
        there = other(i)
        good = {j for r in found if i in r["holds"] for j in (*r["inputs"], r["result"])} | set(sums)
        bad = [r for r in found if i in r["breaks"]]
        for j in used:
            if num[i][j] is None:
                continue
            row = {"decision": "accept", "value": rows[i][j], "read": rows[i][j], "why": ""}
            if j not in good:
                row |= {"decision": "review", "why": "breaks a sum the other rows keep" if any(j in (*r["inputs"], r["result"]) for r in bad) else "no sum confirms it"}
            elif num[i][j] not in there.get(j, () if len(rows) == 1 else (num[i][j],)):
                # One row: a single coincidence would be enough. More rows: sums allow for rounding, so a last digit may still be wrong.
                row |= {"decision": "review", "why": "the second reading does not show it"}
            cells[i, j] = row
        if not bad:
            continue
        involved = {j for r in bad for j in (*r["inputs"], r["result"])}
        fixes = [(j, v) for j in involved - good for v in there.get(j, ()) if v is not None and v != num[i][j] and all(
            _test(r["form"], [v if x == j else num[i][x] for x in r["inputs"]], v if r["result"] == j else num[i][r["result"]]) is not False
            for r in found if j in (*r["inputs"], r["result"]))]
        if len(fixes) == 1 and num[i][fixes[0][0]] not in there[fixes[0][0]]:
            j, v = fixes[0]
            cells[i, j] |= {"decision": "accept", "value": v, "why": "corrected: the second reading shows it, and it fits every sum of this row"}
            for r in bad:
                for x in (*r["inputs"], r["result"]):
                    if x != j and cells[i, x]["decision"] == "review":
                        cells[i, x] |= {"decision": "accept", "why": ""}
        elif all(num[i][j] in there.get(j, ()) for j in involved):
            r = bad[0]
            shown = FORMS[r["form"]][2].format(*[f"{num[i][x]:g}" for x in r["inputs"]])
            paper.append({"row": i, "why": f"row {i + 1} prints {shown} = {num[i][r['result']]:g}, but that makes "
                                           f"{FORMS[r['form']][1](*[num[i][x] for x in r['inputs']]):.2f}; both readings agree"})
    words = [(FORMS[r["form"]][2].format(*[cols[x] for x in r["inputs"]]) + f" = {cols[r['result']]}").replace("%%", "%") for r in found]
    return {"rules": words + [f"{cols[j]} adds up to {s:g}" for j, s in sums.items()], "cells": cells, "paper": paper}
