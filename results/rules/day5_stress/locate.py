"""Which number is wrong when the totals do not add up?

One wrong number breaks every equation it appears in, and correcting it must mend all of them at once. So: look for the
smallest set of fields whose correction makes every equation on the page hold (consistency-based diagnosis). Often only
one set qualifies. If several do, Patram's own evidence decides (token probability, the second reading, the amount in
words), and if that is close too, all of them stay flagged: the check must not clear a number it cannot tell apart.
"""
from __future__ import annotations

import math
import re
from itertools import combinations

from .gst import VALID_GST_RATES
from .signals import Equation, agreement_flags, equations, fields_of, token_probs, words_flag

MAX_WRONG = 3      # largest number of wrong values explained on one page
MARGIN = 1.0       # evidence lead (in nats) needed to prefer one explanation over another of the same size


def page_numbers(markdown: str | None) -> set[float]:
    plain = re.sub(r"<[^>]+>|[*`]|\\", " ", markdown or "")
    return {round(float(x.replace(",", "")), 3) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", plain)}


def _mend(eqs: list[Equation], vals: dict, unknown: tuple[str, ...]) -> dict | None:
    """Values for the `unknown` fields that make every equation hold, or None. A value stays None if nothing fixes it."""
    x, left = dict(vals), set(unknown)
    progress = True
    while left and progress:
        progress = False
        for eq in eqs:
            miss = [k for k in eq.fields if k in left]
            if len(miss) == 1:
                v = eq.solve(x, miss[0])
                if v is None or v < 0 and miss[0] != "round_off":
                    return None
                x[miss[0]] = v
                left.discard(miss[0])
                progress = True
    if not all(eq.holds(x) for eq in eqs if not left & set(eq.fields)):
        return None
    if x["igst"] and (x["cgst"] or x["sgst"]):
        return None  # a supply is taxed as CGST + SGST or as IGST, never both
    if any(k not in left and abs(x[k] - vals[k]) < 0.0005 for k in unknown):
        return None  # "corrected" to the value it already had: a smaller set explains the page
    return {k: None if k in left else x[k] for k in unknown}


def locate(rec: dict, markdown: str | None = None) -> dict | None:
    """None when every equation holds. Otherwise
    {"suspects": {field: implied value or None}, "involved": fields of the failing equations,
     "explained": one explanation won, "failing": names of the equations}."""
    pred = rec.get("pred")
    f = fields_of(pred)
    eqs, vals = equations(f), Equation.values(f)
    failing = [eq for eq in eqs if not eq.holds(vals)]
    if not failing:
        return None
    involved = list(dict.fromkeys(k for eq in failing for k in eq.fields))
    result = {"involved": involved, "failing": [eq.name for eq in failing], "explained": False}

    probs, numbers = token_probs(rec) if rec.get("tokens") else {}, page_numbers(markdown)
    disagree = agreement_flags(pred, markdown) if markdown else {}
    words = words_flag(pred, markdown).get("grand_total") if markdown else None

    def evidence(k, implied):
        """How much Patram's own output speaks for k being the wrong one."""
        e = min(-math.log(max(probs.get(k, {}).get("min", 1.0), 1e-6)), 5.0)
        e += 2.0 * bool(disagree.get(k))
        if implied is not None and markdown:
            e += 2.0 * (round(abs(implied), 3) in numbers)
        if k == "grand_total" and words is not None:
            e += 3.0 if words else -3.0
        return e - 2.0 * (not vals[k])  # a tax head that is absent from the page is rarely the culprit

    # Half rates. An invoice prints CGST 9% + SGST 9% for a rate of 18%, and the model may return the 9. A half is never
    # itself a GST rate, so doubling them all is tried as one mistake, however many lines it covers.
    halves = {k: 2 * vals[k] for k in involved if k.endswith("gst_rate")
              and vals[k] not in VALID_GST_RATES and 2 * vals[k] in VALID_GST_RATES}
    starts = [{}] + ([halves] if halves and vals["cgst"] and vals["sgst"] else [])
    # One tax amount copied into all three tax boxes: a supply has CGST + SGST or IGST, so this is one mistake as well.
    if vals["igst"] and vals["igst"] == vals["cgst"] == vals["sgst"]:
        starts = [{"cgst": 0.0, "sgst": 0.0}, {"igst": 0.0}]

    # Lines whose amount is confirmed by the column total: the slip is in that line's quantity or price, nothing else.
    # Settling those first keeps one shifted column from looking like a page full of errors.
    settled = {}
    total = next((eq for eq in eqs if eq.name == "lines add up to taxable value"), None)
    bad_lines = [e for e in failing if e.name.startswith("line ")]
    if len(bad_lines) >= 3 and total and total.holds(vals):
        for eq in bad_lines:
            q, p, _ = eq.fields
            fix = {k: eq.solve(vals, k) for k in (q, p)}
            score = {k: evidence(k, v) + (2.0 if v and k == q and v == int(v) else 0.0) for k, v in fix.items()}
            a, b = sorted(score, key=score.get, reverse=True)
            settled |= {a: fix[a]} if score[a] - score[b] > MARGIN else {a: None, b: None}
        eqs = [eq for eq in eqs if eq.holds(vals) or not eq.name.startswith("line ")]
        failing = [eq for eq in eqs if not eq.holds(vals)]
    mends = {k: 1 for k in settled}
    if settled and not failing:
        return result | {"suspects": settled, "explained": all(v is not None for v in settled.values()), "mends": mends}

    for size in range(1, MAX_WRONG + 1):
        found = []
        for doubled in starts:
            now = vals | doubled
            still = [eq for eq in eqs if not eq.holds(now)]
            extra = size - bool(doubled)
            if not still and extra == 0:
                found.append((sum(evidence(k, None) for k in doubled) + 2.0, doubled))
            pool = list(dict.fromkeys(k for eq in still for k in eq.fields if k not in doubled))
            for ks in combinations(pool, extra) if extra else ():
                if all(set(ks) & set(eq.fields) for eq in still):
                    fix = _mend(eqs, now, ks)
                    if fix is not None:
                        found.append((sum(evidence(k, v) for k, v in fix.items()), doubled | fix))
        if found:
            found.sort(key=lambda t: -t[0])
            close = []
            for e, fix in found:
                if e > found[0][0] - MARGIN and fix not in close:  # the half-rate idea can repeat an ordinary one
                    close.append(fix)
            suspects = {k: v if len(close) == 1 else None for fix in close for k, v in fix.items()}
            # The smallest explanation can be too small. Keep what the second reading disputes, and impossible rates.
            for k in dict.fromkeys(k for eq in failing for k in eq.fields):
                if disagree.get(k) or k.endswith("gst_rate") and vals[k] not in VALID_GST_RATES:
                    suspects.setdefault(k, None)
            return result | {"suspects": suspects | settled, "explained": len(close) == 1,
                             "mends": {k: sum(k in eq.fields for eq in failing) for k in suspects} | mends}
    return result | {"suspects": {k: None for eq in failing for k in eq.fields} | settled}
