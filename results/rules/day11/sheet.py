"""A table of numbers that is no bill: a mark sheet, say. Nobody tells us its columns.

What a bill's checks do with tax, these do with any table: find the sums the page itself keeps, and let them speak for the numbers they fit.

    across     some columns add up to another one on most rows                       Theory + Practical = Total
    down       a column adds up to the number in the row called total                 the marks add up to 412
    share      the percentage printed is one column's total out of another's          412 of 500 is 82.40%
    verdict    "PASS" is printed, and every paper has its pass mark, or one has not

A number is accepted if a sum that holds includes it and a second reading of the page shows the same number at that place. A sum that breaks while both
readings agree is the paper's own mistake, and is said to be that. Names and roll numbers are in no sum: for them only the two readings can agree.

decide(page, second, asked): page is the page as Markdown, second the same page as JSON (any shape: rows are found as lists of objects), asked a few values
asked for by name ({"percentage": ..., "result": ..., "roll_number": ..., "student_name": ...}).
"""
from __future__ import annotations

import json
import math
import re
from itertools import combinations

from .bill import number, plain
from .discover import split, values
from .extract import parse_json_answer

TOTAL = re.compile(r"(?i)\btotal\b|\bgrand\b|aggregate|योग|कुल")
PERCENT = r"(?:percentage|percent|per cent|प्रतिशत)"
SERIAL = re.compile(r"(?i)\bs\.?\s*no|\bsr\b|\bsl\b|^#|code|क्र|roll|अनुक्रमांक")
LEAST = re.compile(r"(?i)\bmin|\bpass|उत्तीर्णांक|न्यूनतम")
FULL = re.compile(r"(?i)\bmax|\bfull|पूर्णांक|अधिकतम")
VERDICT = r"(?:result|परिणाम|परीक्षाफल)"
FAIL = re.compile(r"(?i)\bfail|अनुत्तीर्ण|not\s+qualified|\bcompartment")
PASS = re.compile(r"(?i)\bpass|उत्तीर्ण|\bqualified")


def tables(page: str | None) -> list[tuple[list[str], list[list[str]]]]:
    """Every table of a page text, written with | or as HTML: (headings, rows as printed)."""
    out, lines = [], (page or "").splitlines()
    i = 0
    while i < len(lines) - 1:
        if lines[i].count("|") >= 2 and re.fullmatch(r"[\s|:\-]+", lines[i + 1]) and "-" in lines[i + 1]:
            rows, k = [], i + 2
            while k < len(lines) and lines[k].count("|") >= 2:
                rows.append(split(lines[k]))
                k += 1
            out.append((split(lines[i]), rows))
            i = k
        else:
            i += 1
    for t in re.findall(r"(?is)<table.*?</table>", page or ""):
        rows = []
        for tr in re.findall(r"(?is)<tr.*?</tr>", t):
            cells = []
            for attrs, text in re.findall(r"(?is)<t[dh]([^>]*)>(.*?)</t[dh]>", tr):
                span = re.search(r"colspan\D{0,3}(\d+)", attrs)
                cells += [re.sub(r"<[^>]+>|[*`]", " ", text).strip()] + [""] * (int(span.group(1)) - 1 if span else 0)
            rows.append(cells)
        if len(rows) > 1:
            out.append((rows[0], rows[1:]))
    return out


def _rows_of(second) -> tuple[list[dict], list]:
    """(the objects that stand in lists: the rows of a table; every other value)."""
    rows, rest = [], []

    def walk(x, in_list=False):
        if isinstance(x, dict):
            if in_list and sum(not isinstance(v, (dict, list)) for v in x.values()) >= 2:
                rows.append(x)
            else:
                for v in x.values():
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v, True)
        elif x is not None:
            rest.append(x)
    walk(second)
    return rows, rest


def load(answer: str | None):
    """Patram's JSON answer, whatever its shape; None if it is none."""
    t = re.sub(r"```(?:json)?", "", answer or "").strip()
    try:
        return json.loads(t)
    except ValueError:
        return parse_json_answer(answer or "")


def _numbers(xs) -> set[float]:
    return {n for x in xs for n in [number(x) if not isinstance(x, (int, float)) or isinstance(x, bool) else float(x)] if n is not None}


def _fits(share: float, printed: str) -> bool:
    """Rounded or cut off to the decimals the page prints."""
    d = len(printed.split(".")[1]) if "." in printed else 0
    p = float(printed)
    return abs(share - p) <= 0.5 * 10 ** -d + 1e-9 or math.floor(share * 10 ** d + 1e-9) / 10 ** d == p


def decide(page: str | None, second=None, asked: dict | None = None) -> dict:
    """{"rules": the sums found, in words, "values": [{"where", "row", "column", "read", "decision", "why"}], "paper": the paper's own mistakes}.
    "twice" on a value: the second reading shows it too, whatever the sums say."""
    asked = asked or {}
    text = re.sub(r"[*_`]", "", page or "")
    out = {"rules": [], "values": [], "paper": []}
    found = tables(page)
    rows2, rest2 = _rows_of(second)
    loose = _numbers(rest2) | _numbers(asked.values()) | {n for r in rows2 if TOTAL.search(" ".join(map(str, r.values()))) for n in _numbers(r.values())}

    def put(where, row, column, read, ok, why, shown):
        out["values"].append({"where": where, "row": row, "column": column, "read": read, "decision": "accept" if ok else "review", "why": "" if ok else why, "twice": bool(shown)})

    num, body, total, cols, label = [], [], None, [], []
    if found:
        cols, rows = max(found, key=lambda t: sum(values(c) is not None for r in t[1] for c in r))
        n = len(cols)
        for r in rows:
            if any(TOTAL.search(c) for c in r if values(c) is None):
                figures = [c for c in r if values(c) is not None][-n:]     # a heading across two columns shifts the row: its numbers stand at the right
                total = r if len(r) == n else [""] * (n - len(figures)) + figures
            elif any(values(c) is not None for c in r):
                body.append((r + [""] * n)[:n])
        label = [" ".join(c for c in r if c and values(c) is None) for r in body]
        num = [[values(c) for c in r] for r in body]
        cols_n = [j for j in range(n) if body and sum(r[j] is not None for r in num) * 2 >= len(body) and not SERIAL.search(cols[j])
                  and [r[j] for r in num] != [float(k + 1) for k in range(len(body))]]
    else:
        cols_n = []
    tot = [values(c) for c in total] if total else [None] * len(cols)

    # across: columns that add up to another one
    across = []
    for c in cols_n:
        for size in (2, 3):
            for xs in combinations([j for j in cols_n if j != c], size):
                got = [(i, sum(r[x] for x in xs) == r[c]) for i, r in enumerate(num) if all(r[x] is not None for x in (*xs, c))]
                holds, breaks = [i for i, t in got if t], [i for i, t in got if not t]
                if len(holds) >= 2 and len(holds) >= 2 * len(breaks):
                    across.append({"inputs": xs, "result": c, "holds": holds, "breaks": breaks})
            if any(r["result"] == c for r in across):
                break
    out["rules"] += [" + ".join(cols[x] for x in r["inputs"]) + " = " + cols[r["result"]] for r in across]

    # down: a column and the number in the total row
    full = {j: sum(r[j] for r in num) for j in cols_n if all(r[j] is not None for r in num)}
    down = {j: full[j] == tot[j] for j in full if tot[j] is not None}
    out["rules"] += [f"{cols[j]} adds up to {tot[j]:g}" for j, ok in down.items() if ok]

    def other(i: int, j: int) -> set[float]:
        """What the second reading has at row i, column j: under the same heading, else anywhere in that row."""
        words = plain(max((c for c in body[i] if c and values(c) is None), key=len, default=""))
        plainly = [r for r in rows2 if not TOTAL.search(" ".join(map(str, r.values())))]
        exact = [r for r in plainly if words and any(plain(v) == words for v in r.values())]              # "Science" is also in "Social Science"
        hits = exact if len(exact) == 1 else [r for r in plainly if words and words in plain(" ".join(map(str, r.values())))]
        r = hits[0] if len(hits) == 1 else plainly[i] if len(plainly) == len(body) else None
        if r is None:
            return set()
        same = [v for k, v in r.items() if plain(k) == plain(cols[j])]
        return _numbers(same) if len(same) == 1 else _numbers(r.values())

    settled = {}
    for i, r in enumerate(num):
        for j in cols_n:
            if r[j] is None:
                continue
            broken = [a for a in across if i in a["breaks"] and j in (*a["inputs"], a["result"])]
            held = any(i in a["holds"] and j in (*a["inputs"], a["result"]) for a in across) or down.get(j)
            shown = r[j] in other(i, j)
            ok = bool(held) and not broken and shown
            why = ("breaks a sum the other rows keep" if broken else "its column does not add up to the total printed" if down.get(j) is False and not held
                   else "no sum confirms it" if not held else "the second reading does not show it")
            settled[i, j] = ok
            put("cell", label[i], cols[j], body[i][j], ok, why, shown)
            for a in broken:
                if a["result"] == j and all(num[i][x] in other(i, x) for x in (*a["inputs"], j)):
                    out["paper"].append(f"{label[i]}: {' + '.join(f'{num[i][x]:g}' for x in a['inputs'])} is {sum(num[i][x] for x in a['inputs']):g}, the page prints {r[j]:g}; both readings agree")
    for j in cols_n:
        if tot[j] is None:
            continue
        shown = tot[j] in loose
        put("total", None, cols[j], total[j], bool(down.get(j)) and shown, "the column adds up to another number" if down.get(j) is False else "no sum confirms it" if j not in down
            else "the second reading does not show it", shown)
        if down.get(j) is False and shown and all(num[i][j] in other(i, j) for i in range(len(num))):
            out["paper"].append(f"the column {cols[j]} adds up to {full[j]:g}, the page prints {tot[j]:g}; both readings agree")

    # share: the percentage is one total out of another
    m = re.search(rf"(?i){PERCENT}[^\d\n]{{0,20}}(\d{{1,3}}(?:\.\d+)?)", text) or re.search(r"(\d{1,3}(?:\.\d+)?)\s*%", text)
    good = {j: full[j] for j, ok in down.items() if ok}
    if m:
        printed = m.group(1)
        pairs = [(a, b) for a in good for b in good if a != b and 0 < good[a] <= good[b]]
        fit = [(a, b) for a, b in pairs if _fits(100 * good[a] / good[b], printed)]
        shown = float(printed) in loose
        put("percentage", None, None, printed, bool(fit) and shown, "no sum confirms it" if not fit else "the second reading does not show it", shown)
        if fit:
            out["rules"].append(f"{printed}% is {cols[fit[0][0]]} out of {cols[fit[0][1]]}")
        whole = [j for j in good if FULL.search(cols[j])]
        if not fit and shown and whole and cols_n and cols_n[-1] in good and cols_n[-1] != whole[0]:
            a, b = good[cols_n[-1]], good[whole[0]]
            out["paper"].append(f"{a:g} of {b:g} is {100 * a / b:.2f}%, the page prints {printed}%; both readings agree")

    # verdict: passed, if every paper has its pass mark
    m = re.search(rf"(?i){VERDICT}\s*[:\-–]?\s*([^\n|]{{0,30}})", text)
    if m and (FAIL.search(m.group(1)) or PASS.search(m.group(1))):
        printed = "fail" if FAIL.search(m.group(1)) else "pass"
        also = str(asked.get("result") or "")
        shown = ("fail" if FAIL.search(also) else "pass" if PASS.search(also) else None) == printed
        least = [j for j in cols_n if LEAST.search(cols[j])]
        mark = re.search(r"(?i)(?:minimum|\bmin\b|pass)[^\d\n|]{0,40}?(\d{1,3})\b", "\n".join(x for x in text.splitlines() if "|" not in x))
        got = [j for j in cols_n if not LEAST.search(cols[j]) and not FULL.search(cols[j])][-1:]
        need = [r[least[0]] for r in num] if least else [float(mark.group(1))] * len(num) if mark else None
        if not need or not got:
            put("result", None, None, m.group(1).strip(), False, "nothing on the page says when a paper is passed", shown)
        elif not all(settled.get((i, got[0])) and (not least or settled.get((i, least[0]))) for i in range(len(num))):
            put("result", None, None, m.group(1).strip(), False, "the marks it follows from are not settled", shown)
        else:
            short = [i for i, r in enumerate(num) if r[got[0]] < need[i]]
            follows = "fail" if short else "pass"
            put("result", None, None, m.group(1).strip(), follows == printed and shown, "it does not follow from the marks" if follows != printed else "the second reading does not show it", shown)
            if follows != printed and shown:
                out["paper"].append((f"{label[short[0]]} has {num[short[0]][got[0]]:g} where {need[short[0]]:g} are needed, and the page prints a pass" if short
                                     else "every paper has its pass mark, and the page prints a fail") + "; both readings agree")

    # in no sum: only the two readings can agree
    for where, key in (("roll", "roll_number"), ("name", "student_name")):
        v = asked.get(key)
        if v not in (None, ""):
            there = plain(v) in plain(text) and (where != "roll" or any(plain(v) == plain(x) for x in rest2))
            put(where, None, None, str(v), bool(there), "the readings differ, and no sum can tell", there)
    return out
