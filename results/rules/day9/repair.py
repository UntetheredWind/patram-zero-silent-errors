"""GSTIN repair and confirmation.

A GSTIN carries a check character, so a misread one is usually recognisable, but 1 random string in 36 passes. A search
over all possible edits would therefore invent valid-looking numbers. Here a candidate counts only if Patram itself read
it: in the Markdown reading, in the spelled-out re-read, or among the runner-up tokens of its first answer. It must
have a valid format, state, PAN holder type and check character, and it must be the only such candidate.
"""
from __future__ import annotations

import re
from itertools import combinations, product

from .gst import PAN_ENTITY_TYPES, is_valid_gstin
from .reread import parse_gstins
from .signals import _value_spans, token_probs

MAX_EDITS = 3        # a candidate further than this from the first reading is a different GSTIN
MAX_LOSS = 5.0       # runner-up tokens: largest log-probability given up against the first answer
LEAD = 2.0           # runner-up tokens: lead the best valid candidate needs over the next valid one
LOW_PROB = 0.7       # a valid GSTIN read with a token below this needs confirmation

# Which kind of character each position holds. Used only to undo look-alikes that the position rules out.
_DIGITS, _LETTERS = {0, 1, 7, 8, 9, 10}, {2, 3, 4, 5, 6, 11, 13}
_TO_DIGIT = {"O": "0", "I": "1", "l": "1", "S": "5", "B": "8", "Z": "2", "G": "6", "Q": "0", "D": "0"}
_TO_LETTER = {"0": "O", "1": "I", "5": "S", "8": "B", "2": "Z", "6": "G", "l": "I"}


def clean(s) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", str(s or ""))


def edits(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def plausible(g: str) -> bool:
    return is_valid_gstin(g) and g[5] in PAN_ENTITY_TYPES


def fold(s: str) -> str:
    """Undo look-alikes where the format leaves no choice (a letter O in the digits of the PAN is a zero)."""
    s = clean(s)
    if len(s) != 15:
        return s.upper()
    return "".join(_TO_DIGIT.get(c, c) if i in _DIGITS else _TO_LETTER.get(c, c) if i in _LETTERS else c
                   for i, c in enumerate(s)).upper()


def _read_elsewhere(first: str, markdown: str | None, rereads: list[dict]) -> dict[str, list[str]]:
    """{source: GSTIN-like strings close to the first reading}"""
    out = {"first answer": [first]}
    if markdown:
        plain = re.sub(r"<[^>]+>|[*`|]|\\", " ", markdown)
        out["markdown"] = re.findall(r"(?<![0-9A-Za-z])[0-9A-Za-z]{13,17}(?![0-9A-Za-z])", plain)
    for r in rereads:
        out[f"re-read {r['strip']}"] = parse_gstins(r["text"])
    return {src: [s for s in found if edits(s.upper(), first.upper()) <= MAX_EDITS] for src, found in out.items()}


def _runners_up(rec: dict, field: str) -> list[tuple[float, str]]:
    """Valid GSTINs made by swapping up to two tokens of the first answer for their runners-up, best first."""
    path = _value_spans("".join(rec["tokens"])).get(field)
    if not path:
        return []
    slots, pos = [], 0
    for i, t in enumerate(rec["tokens"]):
        s, pos = pos, pos + len(t)
        if s < path[1] and pos > path[0]:
            opts = [(clean(t[max(path[0] - s, 0):len(t) - max(pos - path[1], 0)]), 0.0)]
            if s >= path[0] and pos <= path[1]:
                opts += [(x, lp - rec["logprobs"][i]) for x, lp in rec.get("alternatives", {}).get(str(i), [])
                         if x != t and re.fullmatch(r"[0-9A-Za-z]+", x)]
            slots.append(opts)
    best: dict[str, float] = {}
    for m in (0, 1, 2):
        for idx in combinations(range(len(slots)), m):
            for picks in product(*[slots[i][1:] for i in idx]):
                loss = sum(lp for _, lp in picks)
                if loss < -MAX_LOSS - LEAD:
                    continue
                parts = [o[0][0] for o in slots]
                for i, (x, _) in zip(idx, picks):
                    parts[i] = x
                g = fold("".join(parts))
                if plausible(g):
                    best[g] = max(best.get(g, -99.0), loss)
    return sorted(((lp, g) for g, lp in best.items()), reverse=True)


def check_gstin(rec: dict, field: str, markdown: str | None = None, rereads: list[dict] = ()) -> dict | None:
    """{"status": ok | repaired | suspect, "value", "source", "why"}; None if the field is blank."""
    raw = (rec.get("pred") or {}).get(field)
    if not raw:
        return None
    first = clean(raw)
    near = _read_elsewhere(first, markdown, list(rereads))
    valid = {src: sorted({g for g in map(fold, found) if plausible(g) and edits(g, first.upper()) <= MAX_EDITS})
             for src, found in near.items()}
    others = {g for src, gs in valid.items() for g in gs}
    own = first.upper()

    if is_valid_gstin(own):
        rivals = others - {own}
        if rivals:
            return {"status": "suspect", "value": own, "source": "first answer",
                    "why": f"another reading gives a different valid GSTIN ({', '.join(sorted(rivals))})"}
        low = token_probs(rec).get(field, {}).get("min", 0.0) if rec.get("tokens") else 1.0
        confirmed = any(own in map(fold, found) for src, found in near.items() if src.startswith("re-read"))
        if low < LOW_PROB and not confirmed:
            return {"status": "suspect", "value": own, "source": "first answer",
                    "why": f"valid, but read with probability {low:.2f} and not confirmed by the re-read"}
        return {"status": "ok", "value": own, "source": "first answer", "why": ""}

    if len(others) == 1:
        g = others.pop()
        return {"status": "repaired", "value": g, "source": ", ".join(s for s, gs in valid.items() if g in gs),
                "why": "check character failed; the only valid reading"}
    if len(others) > 1:
        return {"status": "suspect", "value": own, "source": "first answer",
                "why": f"check character failed; {len(others)} different valid readings"}
    alts = _runners_up(rec, field) if rec.get("tokens") else []
    # If the page text repeats the first answer to the letter, the two agree and only the model's second thoughts differ. That is
    # as likely a faulty bill as a misread (day 5: 3 of 6 such repairs were wrong), so the candidate is offered, not taken.
    if alts and own in re.sub(r"<[^>]+>|[*`|\\]", " ", markdown or "").upper():
        return {"status": "suspect", "value": own, "source": "first answer", "why": f"check character failed, yet both readings agree; perhaps {alts[0][1]}"}
    # No other reading shows it, and one in 36 wrong GSTINs fits the check character by chance. On the 100 new invoices this happened three
    # times, each with more than one character changed: one was right, two were wrong, the only wrong values we accepted there. So those are offered as well.
    if alts and edits(alts[0][1], own) > 1:
        return {"status": "suspect", "value": own, "source": "first answer", "why": f"check character failed, and no reading shows a valid one; perhaps {alts[0][1]}"}
    if alts and alts[0][0] >= -MAX_LOSS and (len(alts) == 1 or alts[0][0] - alts[1][0] >= LEAD):
        return {"status": "repaired", "value": alts[0][1], "source": "runner-up tokens",
                "why": "check character failed; the only valid runner-up"}
    return {"status": "suspect", "value": own, "source": "first answer",
            "why": "check character failed; " + ("several valid runners-up" if alts else "no valid reading found")}
