"""Ask Patram about one doubtful value alone, and let it say that it cannot be read.

Asked for all fields at once, Patram fills in cells that nobody can read: on 20 pages with 60 covered values it invented 30. Asked for one of the same values
at a time it said so every time, or all but once with BharatGen's instruction to answer <IDK> (scripts/recheck_features.py). So a value that goes to a person
anyway is asked for once more, alone. That can turn "review" into "abstain" and tells the person why. It never makes a value acceptable.
"""
from __future__ import annotations

import re

IDK = (" If the document does not answer this, or the text is too unclear to read, reply <IDK> and say why in one sentence. "
       "If the question is unclear, ask which one is meant.")
MOST = 8                 # questions per page; a page with more in doubt than that is a page to look at anyway
WORDS = {"taxable_value": "taxable amount", "hsn": "HSN/SAC code", "seller_gstin": "seller's GSTIN", "buyer_gstin": "buyer's GSTIN", "seller_name": "seller's name",
         "buyer_name": "buyer's name", "cgst": "CGST amount", "sgst": "SGST amount", "igst": "IGST amount", "gst_rate": "GST rate", "round_off": "round off amount"}
_REFUSES = re.compile(r"(?i)<IDK>|\b(is|are)(n.t| not) (fully |actually |clearly |entirely )?(readable|legible|visible|printed)|\billegible|\bcan(no|')?t (be )?(read|made out)|\bcannot be read"
                      r"|\bis (left )?blank\b|\btoo (faint|blurry|blurred|smudged)")


def question(key: str, article: str | None, paper: str) -> str:
    """Worded as in the trial. `paper`: invoice or receipt."""
    m = re.fullmatch(r"items\.(\d+)\.(\w+)", key)
    kind = m.group(2) if m else key
    word = WORDS.get(kind, kind.replace("_", " "))
    if not m:
        return f"What is the {word} on this {paper}?"
    line, name = int(m.group(1)) + 1, f', "{article}"' if article and kind not in ("description", "name") else ""
    return f"What is the {word} of article {line} on this receipt{name}?" if paper == "receipt" else f"What is the {word} on line {line} of the item table{name}?"


def ask_again(ask, image, rows: list[dict], articles: dict[str, str | None], paper: str) -> dict[str, dict]:
    """{field: answer} for the values that go to a person. `ask(image, prompt, budget)` is one question to Patram."""
    doubt = [r["key"] for r in rows if r["decision"] == "review" and r["value"] is not None and not r["why"].startswith("the paper is wrong")]
    return {k: ask(image, question(k, articles.get(k), paper) + IDK, 120) for k in doubt[:MOST]}


def add(row: dict, answer: str) -> dict:
    """The row with what Patram said about this value alone. Only a value that goes to a person changes, and it still does."""
    said = re.sub(r"\s+", " ", answer.replace("<IDK>", "")).strip()[:200]
    if row["decision"] != "review" or not said:
        return row
    if refuses(answer):
        return row | {"decision": "abstain", "value": None, "why": f"Patram cannot read it: \"{said}\""}
    return row | {"why": row["why"] + f". Asked for it alone, Patram says: \"{said}\""}


def refuses(text: str) -> bool:
    """Does the answer say that the value cannot be read or is not there? Only its first sentence counts: later ones may speak about other places."""
    return "<IDK>" in text or not text.strip() or bool(_REFUSES.search(re.split(r"(?<=[a-z\)\"”])[.](?=\s)", text.strip(), maxsplit=1)[0]))
