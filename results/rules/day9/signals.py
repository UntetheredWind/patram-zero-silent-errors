"""Candidate trust signals: per-field evidence that an extracted value may be wrong.

None of these look at the ground truth. Every signal answers per field: True (flags it), False (looks
fine) or None (says nothing about this field on this page). scripts/analyse_run.py measures how well
each one separates wrong answers from right ones.
"""
from __future__ import annotations

import json
import math
import re

from .extract import HEADER_FIELDS, ITEM_FIELDS
from . import hindi
from .gst import STATE_NAME_TO_CODE, VALID_GST_RATES, amount_in_words, is_valid_gstin
from .score import MONEY_FIELDS, norm_date, norm_money, norm_state, norm_text, normalise

NUMERIC = MONEY_FIELDS | {"quantity", "unit_price", "gst_rate"}
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_DATE = re.compile(rf"(?<!\d)(?:\d{{1,2}}[-/. ](?:\d{{1,2}}|{_MONTH})[-/. ]\d{{2,4}}|\d{{4}}-\d{{2}}-\d{{2}})(?!\d)", re.I)
_NUM = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null")


def fields_of(pred: dict | None) -> dict[str, object]:
    """Flatten an extraction to {"seller_gstin": ..., "items.0.hsn": ...}."""
    pred = pred or {}
    out = {k: pred.get(k) for k in HEADER_FIELDS}
    for i, it in enumerate(pred.get("line_items") or []):
        for k in ITEM_FIELDS:
            out[f"items.{i}.{k}"] = it.get(k) if isinstance(it, dict) else None
    return out


# ------------------------------------------------------------------ token probabilities

def _value_spans(text: str) -> dict[str, tuple[int, int]]:
    """Character span of every scalar in the first JSON object of `text`, keyed by path."""
    spans: dict[str, tuple[int, int]] = {}

    def ws(i):
        while i < len(text) and text[i] in " \t\r\n":
            i += 1
        return i

    def value(i, path):
        i = ws(i)
        ch = text[i]
        if ch == "{":
            i = ws(i + 1)
            while text[i] != "}":
                key, i = json.decoder.scanstring(text, i + 1)
                i = ws(i)
                assert text[i] == ":"
                i = ws(value(i + 1, f"{path}.{key}" if path else key))
                if text[i] == ",":
                    i = ws(i + 1)
            return i + 1
        if ch == "[":
            i, n = ws(i + 1), 0
            while text[i] != "]":
                i = ws(value(i, f"{path}.{n}"))
                n += 1
                if text[i] == ",":
                    i = ws(i + 1)
            return i + 1
        if ch == '"':
            _, j = json.decoder.scanstring(text, i + 1)
            spans[path] = (i + 1, j - 1)
            return j
        m = _NUM.match(text, i)
        if not m:
            raise ValueError(f"bad JSON at {i}")
        spans[path] = m.span()
        return m.end()

    value(text.index("{"), "")
    return {k.replace("line_items.", "items.", 1): v for k, v in spans.items()}


def token_probs(rec: dict) -> dict[str, dict]:
    """{field: {"min": lowest token probability, "mean": geometric mean, "first": index of weakest token}}."""
    text = "".join(rec["tokens"])
    try:
        spans = _value_spans(text)
    except (ValueError, IndexError, AssertionError):
        return {}
    starts, pos = [], 0
    for t in rec["tokens"]:
        starts.append(pos)
        pos += len(t)
    out = {}
    for path, (a, b) in spans.items():
        idx = [i for i, (s, t) in enumerate(zip(starts, rec["tokens"])) if s < b and s + len(t) > a]
        if idx:
            lps = [rec["logprobs"][i] for i in idx]
            out[path] = {"min": math.exp(min(lps)), "mean": math.exp(sum(lps) / len(lps)),
                         "weakest": idx[lps.index(min(lps))]}
    return out


# ------------------------------------------------------------------ arithmetic

TAX_HEADS = ("cgst", "sgst", "igst")


class Equation:
    """One sum the page must satisfy. `solve(vals, k)` gives the value of field k that the others imply."""

    def __init__(self, name, fields, holds, solve):
        self.name, self.fields, self.holds, self.solve = name, fields, holds, solve

    @staticmethod
    def values(f: dict) -> dict[str, float | None]:
        out = {k: normalise(k.split(".")[-1], v) for k, v in f.items() if k.split(".")[-1] in NUMERIC}
        return {k: (v or 0.0) if k in TAX_HEADS or k == "round_off" else v for k, v in out.items()}


def equations(f: dict) -> list[Equation]:
    """Every equation that can be checked on this answer (all its fields were read as numbers)."""
    v = Equation.values(f)
    n = len({k.split(".")[1] for k in f if k.startswith("items.")})
    eqs: list[Equation] = []

    def add(name, fields, holds, solve):
        if all(v.get(k) is not None for k in fields):
            eqs.append(Equation(name, fields, holds, solve))

    for i in range(n):
        q, p, t = (f"items.{i}.{c}" for c in ("quantity", "unit_price", "taxable_value"))

        def solve_line(x, k, q=q, p=p, t=t):
            if k == t:
                return round(x[q] * x[p] + 1e-9, 2)
            other = x[p] if k == q else x[q]
            return round(x[t] / other, 3 if k == q else 2) if other else None
        add(f"line {i + 1}: quantity x price", [q, p, t],
            lambda x, q=q, p=p, t=t: abs(x[q] * x[p] - x[t]) <= 0.0151, solve_line)
    lines = [f"items.{i}.taxable_value" for i in range(n)]
    rates = [f"items.{i}.gst_rate" for i in range(n)]
    if n:
        def total(x):
            return sum(x[k] for k in lines) - x["taxable_value"]
        add("lines add up to taxable value", lines + ["taxable_value"], lambda x: abs(total(x)) <= 0.015,
            lambda x, k: round(x[k] + total(x) if k == "taxable_value" else x[k] - total(x), 2))
        tol = 0.011 * n + 0.005  # tax is rounded per line, so the sum may drift by a paisa per line

        def gap(x):
            return sum(x[a] * x[b] / 100 for a, b in zip(lines, rates)) - sum(x[k] for k in TAX_HEADS)

        def solve_tax(x, k):
            if k in TAX_HEADS:
                return round(x[k] + gap(x), 2)
            i = int(k.split(".")[1])
            if k == lines[i]:
                return round(x[k] - gap(x) * 100 / x[rates[i]], 2) if x[rates[i]] else None
            fits = [r for r in VALID_GST_RATES if abs(gap(x) + x[lines[i]] * (r - x[k]) / 100) <= tol]
            return fits[0] if len(fits) == 1 else None
        add("tax matches the rates", lines + rates + list(TAX_HEADS), lambda x: abs(gap(x)) <= tol, solve_tax)
    add("CGST equals SGST", ["cgst", "sgst"], lambda x: abs(x["cgst"] - x["sgst"]) <= 0.0151,  # an odd paisa goes to one of them
        lambda x, k: x["sgst" if k == "cgst" else "cgst"])
    parts = ["taxable_value", *TAX_HEADS, "round_off"]

    def off(x):
        return sum(x[k] for k in parts) - x["grand_total"]
    add("parts add up to grand total", parts + ["grand_total"],
        lambda x: abs(off(x)) <= 0.015 and abs(x["round_off"]) <= 0.505,
        lambda x, k: round(x[k] + off(x) if k == "grand_total" else x[k] - off(x), 2))
    return eqs


# ------------------------------------------------------------------ GST rules

def rule_flags(pred: dict | None) -> dict[str, dict[str, bool]]:
    """{rule: {field: flagged}} for the fields each rule could be evaluated on.

    A failing rule flags every field it involves: it knows something is wrong, not which value.
    """
    f = fields_of(pred)
    zero = lambda k: norm_money(f.get(k)) or 0.0  # noqa: E731  (absent tax heads count as 0)
    rules: dict[str, dict[str, bool]] = {}

    def add(rule, fields, bad):
        d = rules.setdefault(rule, {})
        for k in fields:
            d[k] = d.get(k, False) or bool(bad)

    for k in ("seller_gstin", "buyer_gstin"):
        if f[k]:
            add("gstin_check", [k], not is_valid_gstin(str(f[k])))

    # State code of the buyer's GSTIN against the place of supply, and seller vs buyer state against tax type.
    s_code = str(f["seller_gstin"] or "")[:2]
    b_code = str(f["buyer_gstin"] or "")[:2]
    pos = (hindi.state_code(f["place_of_supply"]) if hindi.is_hindi(f["place_of_supply"]) else
           STATE_NAME_TO_CODE.get(str(norm_state(f["place_of_supply"]) or "").lower()))
    printed = re.search(r"\d+", str(f["place_of_supply"] or "").translate(hindi.DIGITS))
    if pos and printed:                     # "Tamil Nadu (13)": the name says 33
        add("state_vs_tax", ["place_of_supply"], printed.group().zfill(2) != pos)
    if pos and b_code:
        add("state_vs_tax", ["buyer_gstin", "place_of_supply"], pos != b_code)
    if pos and s_code and (zero("cgst") or zero("sgst") or zero("igst")):
        intra = s_code == pos
        ok = (zero("cgst") > 0 and zero("sgst") > 0 and zero("igst") == 0) if intra else \
             (zero("igst") > 0 and zero("cgst") == 0 and zero("sgst") == 0)
        add("state_vs_tax", ["seller_gstin", "place_of_supply", "cgst", "sgst", "igst"], not ok)

    for eq in equations(f):
        add("totals", eq.fields, not eq.holds(eq.values(f)))
    return rules


# ------------------------------------------------------------------ second reading (Markdown parse)

def _letters(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.lower())


def words_flag(pred: dict | None, markdown: str) -> dict[str, bool]:
    """Grand total against the amount in words, which only the Markdown reading contains."""
    total = norm_money((pred or {}).get("grand_total"))
    m = re.search(r"\bRup[a-z]*\s([^|<]*?)\bOnly\b", markdown, flags=re.I | re.S)  # "Rupess" happens
    if total is not None and hindi.words_in(markdown):
        same = hindi.words_match(total, markdown)
        return {} if same is None else {"grand_total": not same}
    if total is None or not m:
        return {}
    return {"grand_total": _letters(amount_in_words(total)) != "rupees" + _letters(m.group(1)) + "only"}


def agreement_flags(pred: dict | None, markdown: str) -> dict[str, bool]:
    """Flag every extracted value that cannot be found anywhere in the Markdown reading."""
    plain = re.sub(r"<[^>]+>|[*`]|\\", " ", markdown)
    ids = re.sub(r"\s+", "", plain).upper()
    text = " " + (norm_text(plain) or "") + " "
    nums = {round(float(x.replace(",", "")), 3) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", plain)}
    dates = {norm_date(x) for x in _DATE.findall(plain)}
    out = {}
    for k, v in fields_of(pred).items():
        kind = k.split(".")[-1]
        n = normalise(kind, v)
        if n is None or (kind in MONEY_FIELDS and n == 0):
            continue
        if kind in ("invoice_number", "seller_gstin", "buyer_gstin", "hsn"):
            out[k] = n not in ids
        elif kind == "invoice_date":
            out[k] = n not in dates
        elif isinstance(n, float):
            out[k] = abs(n) not in nums
        else:
            out[k] = f" {norm_text(n)} " not in text
    return out


def all_flags(rec: dict, markdown: str | None) -> dict[str, dict[str, bool]]:
    pred = rec.get("pred")
    flags = rule_flags(pred)
    if markdown is not None:
        flags["amount_in_words"] = words_flag(pred, markdown)
        flags["two_prompts_disagree"] = agreement_flags(pred, markdown)
    return flags
