"""A second look that repeats fewer mistakes: enlarged parts of the page, numbers and codes copied character by character.

Read twice in the same way, Patram repeats about half of its own misreadings. In a trial on 33 pages this way of asking repeated 12 of 49,
the page written out as text 26 (scripts/score_look.py). Still 12, so the look may object to a value, but its agreement proves nothing.

The questions are those of the trial, word for word. Only TOTALS is new: it is asked when a bill seems to be printed wrong.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from . import hindi
from .bill import dates, number, page_numbers, plain

SPELL = " Put a space between all characters of every number and code, like this: 1 2 5 . 9 4"
COPY = " Copy every number and code exactly as printed, even if it looks wrong. If one is not printed, write -. Write nothing else."
INVOICE = ("Write the invoice number and the invoice date, one line each, like: invoice number | value. "
           "Then for every item line write one line: its description, HSN/SAC code, quantity, rate and taxable value, separated by |.") + COPY + SPELL
RECEIPT = ("For every article on this receipt write one line: its name, quantity, unit price and amount, separated by |. "
           "Then one line each for subtotal, tax, total, cash and change, like: total | number.") + COPY + SPELL
TOTALS = "Write one line each for the taxable value, CGST, SGST, IGST, round off and grand total of this invoice, like: grand total | number." + COPY + SPELL
BUDGET = 800          # the longest finished answer had 371 tokens; now and then Patram repeats one character until the budget ends


def printed_part(image):
    """The page without its empty margins: from the first to the last row and column with some detail in it."""
    import numpy as np
    g = np.asarray(image.convert("L")).astype(int)
    edge = np.abs(np.diff(g, axis=1)) > 40
    h, w = g.shape
    rows, cols = np.where(edge.mean(1) > 0.004)[0], np.where(edge.mean(0) > 0.004)[0]
    if len(rows) < 20 or len(cols) < 20:
        return image
    p = int(0.015 * max(h, w))
    return image.crop((max(cols[0] - p, 0), max(rows[0] - p, 0), min(cols[-1] + p, w), min(rows[-1] + p, h)))


def views(image) -> list[tuple[str, object]]:
    """The upper and the lower 60% of the printed part, enlarged up to three times."""
    from PIL import Image
    part = printed_part(image)
    w, h = part.size
    zoom = min(max(2400 / w, 1.0), 3.0)
    return [(name, part.crop((0, int(a * h), w, int(b * h))).resize((int(w * zoom), int((int(b * h) - int(a * h)) * zoom)), Image.LANCZOS))
            for name, a, b in (("top", 0, 0.6), ("bottom", 0.4, 1))]


def take(ask, image, question: str, parts=("top", "bottom")) -> list[dict]:
    """The answers for the parts of the page. `ask(image, prompt, budget)` is one question to Patram."""
    return [{"view": name, "question": "totals" if question == TOTALS else "lines", **ask(shown, question, BUDGET)} for name, shown in views(image) if name in parts]


def _closed(cell: str) -> str:
    if not re.search(r"[^\W\d_]", cell) and all(len(x) <= 3 for x in cell.split()):     # one number, however it was spaced; "0709 113.8" is two
        return re.sub(r"\s+", "", cell)
    return re.sub(r"(?<!\S)\S(?: \S(?!\S))+", lambda m: m.group().replace(" ", ""), cell).strip()


def lines_of(text: str) -> list[str]:
    """The lines of an answer with the spaces inside numbers and codes closed again: '1 2 5 . 9 4' and '1 25 .94' are 125.94."""
    text = re.sub(r"(?i)<br\s*/?>", " ", re.sub(r"(?i)</tr>", "\n", text or "")).translate(hindi.DIGITS)
    return [" | ".join(map(_closed, x.split("|"))) for x in text.splitlines()]


def as_page(answers: list[str]) -> str:
    """The answers for the parts of a page as one text. The parts overlap: a line both show is kept once."""
    out: dict[str, str] = {}
    for a in answers:
        for x in lines_of(a):
            if re.search(r"\d", x):
                out.setdefault(plain(x), x.replace("|", " "))
    return "\n".join(out.values())


def shows(kind: str, value, article: str | None, answers: list[str], row: list | None = None) -> bool:
    """Does one of these answers show the value, on the line of its article? A line that cannot be found shows nothing.
    `row`: the other numbers of that line, to tell it from another line with the same article."""
    return any(_shown(kind, value, article, a, row or []) for a in answers)


def row_of(f: dict, k: str) -> tuple[str | None, list]:
    """(article, the other numbers on its line) of a field like items.2.hsn; (None, []) for one that is on no line."""
    if not k.startswith("items."):
        return None, []
    line = k[:k.rindex(".") + 1]
    return f.get(line + "description"), [f.get(line + x) for x in ("hsn", "quantity", "unit_price", "taxable_value") if line + x != k]


def _shown(kind: str, value, article: str | None, answer: str, row: list) -> bool:
    lines = lines_of(answer)
    if article:
        a = plain(article)
        like = [max((SequenceMatcher(None, a, plain(x)[i:i + len(a)]).ratio() for i in range(max(1, len(plain(x)) - len(a) + 1))), default=0) for x in lines]
        if not like or max(like) < 0.7:
            return False
        near = [lines[i:i + 1 + ("|" not in x)] for i, x in enumerate(lines) if like[i] >= max(like) - 0.05]        # receipts: numbers may be below
        others = [abs(number(v)) for v in row if number(v)]
        fits = [sum(any(abs(v - n) < 0.001 for x in part for n in page_numbers(x)) for v in others) for part in near]
        lines = [x for part, n in zip(near, fits) if n == max(fits) for x in part]
    if kind in ("hsn", "invoice_number"):
        return bool(plain(value)) and any(plain(value) in ([plain(p) for p in re.split(r"[|\s]|</?t[dh][^>]*>", x)] if article else plain(x)) for x in lines)
    if kind == "invoice_date":
        wanted = set(dates(value))
        bare = {f"{a:02d}{b:02d}{y}" for y, a, b in wanted}                         # "2 0 1 0 2 0 2 5": the strokes between are lost
        return any(wanted & set(dates(x)) or any(d in re.sub(r"\D", "", x) for d in bare) for x in lines)
    if kind in ("description", "name"):
        return bool(plain(value)) and any(plain(value) in plain(x) for x in lines)
    v = number(value)
    return v is not None and any(abs(n - abs(v)) < 0.001 for x in lines for n in page_numbers(x))
