"""Is the reader wrong, or the paper?

When the numbers on a bill do not agree, either Patram misread one or the bill was printed wrong. The first is ours to repair.
The second must never be "repaired": the printed number is what the buyer has to dispute.

The difference shows in the readings. A misread rarely repeats itself in the same place when the page is read again in another
way. So if both readings show the same numbers, each in its own row and column, and they still do not agree, the paper is wrong.
If the readings differ, the reader is the first suspect and nothing is said about the paper.

One trap (seen on day 5): asked for JSON, Patram sometimes writes the number that would be right instead of the one printed. The
page text still shows the printed one, so a value that fits every sum but differs from its own cell there is not accepted.

A second trap (real pharmacy bills, 25 December): Patram can misread a number the same way twice. If an enlarged second look was taken, the
paper is blamed only when that shows the same numbers too.
"""
from __future__ import annotations

import re

from . import hindi
from .discover import name_columns, table_of, values
from .gst import GSTIN_RE, VALID_GST_RATES, is_valid_gstin
from .locate import page_numbers
from .look import lines_of, row_of, shows
from .repair import clean, edits, fold
from .reread import parse_gstins
from .score import norm_text, normalise
from .signals import TAX_HEADS, Equation, equations, fields_of, rule_flags

_KIND = re.compile(r"(?i)credit\s*note|debit\s*note|क्रेडिट\s*नोट|डेबिट\s*नोट")
_LABELS = {"taxable_value": r"taxable|sub ?total|कर योग्य|कुल", "cgst": r"cgst|central tax|सीजीएसटी", "sgst": r"sgst|state tax|एसजीएसटी",
           "igst": r"igst|integrated tax|आईजीएसटी", "grand_total": r"total|net amount|payable|कुल|योग"}
_UNITS = dict(zip("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(1, 20)))
_TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))


def money(x: float) -> str:
    """12,34,567.50, as Indian bills print it."""
    whole, paise = f"{abs(x):.2f}".split(".")
    head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", whole[:-3])
    return ("-" if x < 0 else "") + (f"{head},{whole[-3:]}" if head else whole[-3:]) + "." + paise


def words_amount(markdown: str) -> float | None:
    """The amount in English words as a number; None if there is none or a word is not one we know."""
    m = re.search(r"\bRupees\s([^|<]*?)\bOnly\b", markdown, flags=re.I | re.S)
    if not m:
        return None
    total = part = 0
    rupees = None
    for w in re.findall(r"[a-z]+", m.group(1).lower()):
        if w == "and":
            rupees, total, part = (total + part if rupees is None else rupees), 0, 0
        elif w in _UNITS or w in _TENS:
            part += _UNITS.get(w) or _TENS[w]
        elif w == "hundred":
            part *= 100
        elif w in ("thousand", "lakh", "crore"):
            total += part * {"thousand": 1e3, "lakh": 1e5, "crore": 1e7}[w]
            part = 0
        elif w not in ("paise", "rupees"):
            return None
    if "paise" in m.group(1).lower():
        return None if rupees is None else rupees + (total + part) / 100
    return total + part if rupees is None else None


def page_rows(pred: dict | None, markdown: str | None) -> tuple[int | None, list[dict | None]]:
    """(number of item rows in the page text, for each line of the answer its row there as {field: cell}). None if not to be told."""
    items = [x if isinstance(x, dict) else {} for x in (pred or {}).get("line_items") or []]
    t = table_of((markdown or "").translate(hindi.DIGITS))
    if not t or not items:
        return None, [None] * len(items)
    where = name_columns(t[0])
    if not {"quantity", "taxable_value"} <= set(where):
        return None, [None] * len(items)
    rows = [r for r in t[1] if values(r[where["quantity"]]) is not None and values(r[where["taxable_value"]]) is not None]
    cells = [{k: r[j] for k, j in where.items()} for r in rows]
    if len(cells) == len(items):
        return len(cells), cells

    def like(it: dict, row: dict) -> int:
        return sum(in_cell(k, it.get(k), row) is True for k in ("description", "hsn", "quantity", "unit_price", "taxable_value"))
    out: list[dict | None] = []
    for it in items:
        best = max(cells, key=lambda r: like(it, r), default=None)
        out.append(best if best and like(it, best) >= 3 else None)
    return len(cells), out


def in_cell(kind: str, v, row: dict) -> bool | None:
    """Does the page text show this value in its own cell? None if that column was not found or the cell cannot be read."""
    cell = row.get(kind)
    if v is None or cell is None:
        return None
    if kind == "description":
        a, b = norm_text(v), norm_text(cell)
        return None if not a or not b else f" {a} " in f" {b} "
    if kind == "hsn":
        code = re.sub(r"\D", "", cell)
        return None if not code else re.sub(r"\D", "", str(v)) == code
    a, b = normalise(kind, v), values(re.sub(r"\s\d+(\.\d+)?%$", "", cell))
    return None if a is None or b is None else abs(abs(a) - b) < 0.005


def in_total(kind: str, v, markdown: str) -> bool | None:
    """Does the page text show this amount on a line with its label (or the next one: amounts wrap)? None if no such label is there."""
    x, lines = normalise(kind, v), markdown.translate(hindi.DIGITS).splitlines()
    near = [page_numbers(" ".join(lines[n:n + 2])) for n, line in enumerate(lines) if re.search(_LABELS[kind], line, re.I)]
    return None if x is None or not near else any(round(abs(x), 3) in found for found in near)


def _explain(eq: Equation, vals: dict) -> str:
    if eq.name.startswith("line "):
        q, p, t = (vals[k] for k in eq.fields)
        return f"{eq.name.split(':')[0]} prints {q:g} x {money(p)} = {money(t)}, but that makes {money(q * p)}"
    if eq.name == "lines add up to taxable value":
        *lines, t = eq.fields
        return f"the lines add up to {money(sum(vals[k] for k in lines))}, but the bill prints {money(vals[t])}"
    *parts, t = eq.fields
    if eq.name == "parts add up to grand total":
        return f"value, tax and rounding add up to {money(sum(vals[k] for k in parts))}, but the bill prints a total of {money(vals[t])}"
    if eq.name == "CGST equals SGST":
        return f"CGST is {money(vals['cgst'])} and SGST is {money(vals['sgst'])}; they must be equal"
    return "the tax does not match the printed rates"


def paper_errors(rec: dict, markdown: str | None, rereads: list[dict] = (), look: list[dict] | None = None) -> list[dict]:
    """[{"what": sum | words | gstin | tax type, "fields": those to look at, "why": in plain words, "sure"}]; empty if the paper
    is fine or if the readings differ, so that the reader may be to blame. The amount in words is read only once, so there it
    stays open whether the paper or the reader is wrong: "sure" is False."""
    pred = rec.get("pred")
    if not pred or not markdown or _KIND.search(markdown):
        return []
    f, out = fields_of(pred), []
    eqs, vals = equations(f), Equation.values(f)
    _, rows = page_rows(pred, markdown)

    def shown(k: str) -> bool:
        kind = k.split(".")[-1]
        if k.startswith("items."):
            row = rows[int(k.split(".")[1])]
            return row is not None and in_cell(kind, f[k], row) is True
        return in_total(kind, f[k], markdown) is True

    def looked(k: str) -> bool:
        """The same in the enlarged look (look.py); True if none was taken."""
        kind, m = k.split(".")[-1], k.startswith("items.")
        texts = [r.get("text") or "" for r in look or () if r["question"] == ("lines" if m else "totals")]
        article, others = row_of(f, k)
        return look is None or (shows(kind, f[k], article, texts, others) if m else any(in_total(kind, f[k], "\n".join(lines_of(t))) for t in texts))

    failing = [eq for eq in eqs if not eq.holds(vals)]
    works = {k for eq in eqs if eq.holds(vals) for k in eq.fields}
    blamed = []
    for eq in failing:
        fields = [k for k in eq.fields if vals[k] and k != "round_off"]
        rates = [k for k in fields if k.endswith("gst_rate")]
        if any(vals[k] not in VALID_GST_RATES for k in rates) or not all(map(shown, [k for k in fields if k not in rates])):
            continue            # 9% is no GST rate, only half of one: the reader took CGST for the whole
        if eq.name == "parts add up to grand total":
            gap = abs(sum(vals[k] for k in eq.fields[:-1]) - vals["grand_total"])
            if not any(vals[k] for k in TAX_HEADS) or gap <= 1.0 or abs(vals["round_off"]) > 1.0:
                continue        # a tax the reader left out, or a rounding line left out or misread: no bill is rounded by more than a rupee
        blamed.append(eq)
    if [eq for eq in blamed if eq.name != "tax matches the rates"]:      # that one alone rests on rates, which are read once
        seen = [eq for eq in blamed if all(looked(k) for k in eq.fields if vals[k] and k != "round_off" and not k.endswith("gst_rate"))]
        same = any(eq.name != "tax matches the rates" for eq in seen)
        blamed = seen if same else blamed            # one sum that is wrong on paper is enough; the look need not confirm them all
        common = set.intersection(*(set(eq.fields) for eq in blamed)) - {"round_off"}
        out.append({"what": "sum", "fields": sorted(common - works) or sorted(common) or list(blamed[0].fields), "sure": same,
                    "why": "; ".join(_explain(eq, vals) for eq in blamed[:2]) + ("" if same else "; an enlarged second look does not show the same, so Patram may have misread it")})
    said = words_amount(markdown)
    if not failing and said and vals.get("grand_total") and "grand_total" in works and abs(said - vals["grand_total"]) > 0.005 and shown("grand_total"):
        out.append({"what": "words", "fields": ["grand_total"], "sure": False, "why": f"the figures agree on {money(vals['grand_total'])}, but the amount in words is {money(said)}"})

    printed = re.sub(r"<[^>]+>|[*`|\\]", " ", markdown).upper()
    sure = {}
    for k in ("seller_gstin", "buyer_gstin"):
        g = clean(f[k]).upper()
        both = bool(g) and bool(re.search(rf"(?<![0-9A-Z]){g}(?![0-9A-Z])", printed))
        sure[k] = both and is_valid_gstin(g)
        spelled = [s for r in rereads for s in parse_gstins(r["text"]) if edits(s.upper(), g) <= 3]
        # Dropped letters, and O for 0, repeat between readings: only a number of the right form counts, spelled out twice the same.
        if both and not sure[k] and GSTIN_RE.match(g) and len(spelled) >= 2 and all(fold(s) == g for s in spelled):
            out.append({"what": "gstin", "fields": [k], "sure": True, "why": f"every reading shows {g}, and its check character is wrong"})
    flags = rule_flags(pred).get("state_vs_tax", {})
    if all(sure.values()) and any(flags.get(k) for k in TAX_HEADS) and not flags.get("buyer_gstin"):
        s, b, heads = clean(f["seller_gstin"])[:2], clean(f["buyer_gstin"])[:2], [k for k in TAX_HEADS if vals.get(k)]
        if heads and all(map(shown, heads)):
            out.append({"what": "tax type", "fields": heads, "sure": True, "why": (
                f"seller and buyer are in the same state ({s}), but the bill charges IGST" if s == b else
                f"seller ({s}) and buyer ({b}) are in different states, but the bill charges CGST and SGST")})
    return out
