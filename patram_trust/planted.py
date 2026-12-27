"""Plant a misread in Patram's own answers and judge them again: the demo's way of asking "and what if it had read this wrong?"

The change goes where a real misread would be: into the JSON answer, and if asked also into the page text, in the place of that value. All
else stays as Patram answered, its high confidence in the changed value too, so nothing gives the planted error away.
"""
from __future__ import annotations

import copy
import json
import random
import re

from .bill import number
from .document import judge
from .extract import parse_json_answer
from .finish import finish
from .translate import with_hindi

ANSWER = {"gst": ["extract"], "receipt": ["bill"], "slip": ["slip", "slip_copy"]}        # where the values are; the first is the one changed
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _get(answer: dict, key: str):
    """(the object holding this field, its name there), or None if the answer has no such field."""
    m = re.fullmatch(r"items\.(\d+)\.(\w+)", key)
    if not m:
        return (answer, key) if key in answer else None
    lines = answer.get("line_items") or []
    i = int(m.group(1))
    return (lines[i], m.group(2)) if i < len(lines) and isinstance(lines[i], dict) and m.group(2) in lines[i] else None


def _like(token: str, new: float) -> str:
    """The new number written the way the old one stood on the page: same commas, same decimals."""
    digits = f"{new:.{len(token.split('.')[1]) if '.' in token else 0}f}"
    if sum(c.isdigit() for c in digits) != sum(c.isdigit() for c in token):
        return digits
    fresh = iter(c for c in digits if c.isdigit())
    return "".join(next(fresh) if c.isdigit() else c for c in token)


def _in_page(page: str, key: str, old, new, answer: dict) -> str | None:
    """The page text with this value changed in its own place; None if it is not found there."""
    x, y = number(old) if not isinstance(old, str) or _NUMBER.fullmatch(old.strip()) else None, number(new)
    if x is None or y is None:
        return page.replace(str(old), str(new), 1) if str(old) in page else None
    same = lambda t, v: v is not None and number(t.replace(",", "") if re.search(r",\d\d,|\.\d\d$", t) else t) == v  # noqa: E731
    lines = page.split("\n")
    place = None
    if key.startswith("items."):
        item = _get(answer, key)[0]
        values = [number(v) for k, v in item.items() if k not in ("description", "name", "hsn") and number(v)]
        like = [sum(any(same(t, v) for t in _NUMBER.findall(line)) for v in values) for line in lines]
        best = max(range(len(lines)), key=like.__getitem__)
        hits = [m for m in _NUMBER.finditer(lines[best]) if same(m.group(), x)]
        price = next((m.start() for m in _NUMBER.finditer(lines[best]) if same(m.group(), number(item.get("unit_price")))), None)
        if key.endswith("quantity") and price is not None:       # the line number may be the same digit
            hits = [m for m in hits if m.start() < price][-1:] or hits
        place = (best, hits[-1 if key.endswith(("amount", "taxable_value")) else 0]) if hits else None
    else:
        place = next(((n, m) for n in range(len(lines) - 1, -1, -1) for m in reversed(list(_NUMBER.finditer(lines[n]))) if same(m.group(), x)), None)
    if not place:
        return None
    n, m = place
    lines[n] = lines[n][:m.start()] + _like(m.group(), y) + lines[n][m.end():]
    return "\n".join(lines)


def plant(reading: dict, key: str, new, both: bool = False) -> dict | None:
    """The reading as if Patram had read `new` there, in one reading or in both. None if this value cannot be changed that way."""
    names = ANSWER.get(reading["kind"], [])
    out = reading | {"answers": dict(reading["answers"])}
    for n, name in enumerate(names if both else names[:1]):
        answer = copy.deepcopy(parse_json_answer(reading["answers"][name]["text"]))
        spot = _get(answer, key) if isinstance(answer, dict) else None
        if spot is None:
            return None
        old = spot[0][spot[1]]
        if isinstance(old, (int, float)) and not isinstance(old, bool):
            try:
                new = float(str(new).replace(",", ""))
            except ValueError:
                return None
            new = int(new) if new == int(new) else new
        if both and n == 0 and "markdown" not in reading["answers"]:
            return None
        if both and n == 0:
            page = _in_page(reading["answers"]["markdown"]["text"], key, old, new, answer)
            if page is None:
                return None
            out["answers"]["markdown"] = reading["answers"]["markdown"] | {"text": page}
        spot[0][spot[1]] = new
        out["answers"][name] = reading["answers"][name] | {"text": json.dumps(answer, ensure_ascii=False)}
    return out


def equal(a, b) -> bool:
    # A corrected value is a plain number, where Patram may have read "1X" or "@28,000".
    loose = any(isinstance(v, (int, float)) for v in (a, b))
    x, y = (number(v) if loose or _NUMBER.fullmatch(str(v).strip()) else None for v in (a, b))
    return abs(x - y) < 0.005 if x is not None and y is not None else str(a).strip() == str(b).strip()


def outcome(before: dict, after: dict, key: str) -> str:
    """What became of a misread planted at `key`: "corrected", "held" (a person looks) or "through": some accepted value is not what
    it was before. A wrong "correction" of another field counts as through as well."""
    was = {r["key"]: r for r in before["rows"]}
    if after["page"] != "abstain" and any(r["decision"] == "accept" and r["key"] in was and not equal(r["value"], was[r["key"]]["value"]) for r in after["rows"]):
        return "through"
    row = next((r for r in after["rows"] if r["key"] == key), None)
    return "corrected" if row and row["decision"] == "accept" and after["page"] != "abstain" else "held"


def one_digit(v, rng: random.Random):
    """The value with one digit changed, never into a leading zero; None if it has no digit."""
    s = str(int(v) if isinstance(v, float) and v == int(v) else v)
    at = rng.choice([i for i, c in enumerate(s) if c.isdigit()] or [None])
    if at is None:
        return None
    first = not any(c.isdigit() for c in s[:at])
    return s[:at] + rng.choice([d for d in "0123456789" if d != s[at] and not (first and d == "0")]) + s[at + 1:]


def candidates(reading: dict, before: dict) -> list[dict]:
    """Accepted values with a digit in them, as Patram read them."""
    return [r for r in before["rows"] if r["decision"] == "accept" and equal(r["value"], r["read"]) and re.search(r"\d", str(r["read"]))
            and plant(reading, r["key"], r["read"]) is not None]


def trial(reading: dict, n: int = 100, both: bool = False, seed: int = 1) -> dict:
    """`n` one-digit misreads, one at a time: {"n", "corrected", "held", "through": [what got through]}"""
    before, rng = judge(reading), random.Random(seed)
    rows = candidates(reading, before)
    out = {"n": 0, "corrected": 0, "held": 0, "through": []}
    for _ in range(n * 3 if rows else 0):
        if out["n"] == n:
            break
        r = rng.choice(rows)
        new = one_digit(r["read"], rng)
        changed = plant(reading, r["key"], new, both)
        if changed is None:
            continue
        what = outcome(before, judge(changed), r["key"])
        out["n"] += 1
        if what == "through":
            out["through"].append({"field": r["field"], "printed": r["read"], "misread": new})
        else:
            out[what] += 1
    return out


def answer(request: dict) -> dict:
    return with_hindi(_answer(request))


def _answer(request: dict) -> dict:
    """What the demo page asks: {"reading", "changes": [{"key", "new", "both"}], "trial": n}, or {"finish": ...} to settle and save. Runs on a server or in the browser."""
    if "finish" in request:
        return finish(request["finish"])
    if "portal" in request:          # what a person copied from the GST portal, compared with the bill
        from .portal import compare
        out = compare(request["portal"]["pasted"], request["portal"]["values"], request["portal"].get("who", "seller"))
        if out["party"] and "memory" in request["portal"]:
            from .memory import confirm
            out["memory"] = confirm(request["portal"]["memory"], out["party"])
        return out
    reading = request["reading"]
    before = judge(reading)
    if request.get("trial"):
        return trial(reading, request["trial"], request.get("both", False), request.get("seed", 1))
    refused = []
    for c in request.get("changes", []):
        changed = plant(reading, c["key"], c["new"], c.get("both", False))
        if changed is None:
            refused.append(c["key"])
        else:
            reading = changed
    after = judge(reading)
    fixed = [c["key"] for c in request.get("changes", []) if c["key"] not in refused]
    return {"before": before, "after": after, "refused": refused, "can_change": [r["key"] for r in before["rows"] if plant(request["reading"], r["key"], r["read"]) is not None],
            "outcomes": {k: outcome(before, after, k) for k in fixed}}
