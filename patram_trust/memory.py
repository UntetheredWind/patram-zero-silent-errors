"""What earlier finished bills can say about this one: a supplier's (or buyer's) GSTIN and name, and whether the bill was saved before.

A GSTIN or a name is in no sum, so a person has to compare it. But a shop buys from the same suppliers again and again. The rules:
- Only finished bills are remembered, and only a GSTIN whose check character fits. A bill saved with a note teaches nothing.
- A marked value is confirmed without a person only if GSTIN AND name are both the remembered ones.
- In every other case the remembered value is offered, never filled in: another branch or a namesake is possible.
- An accepted GSTIN that is not the remembered one of that name goes back to the person.

The memory is plain data and belongs to the caller; the demo page keeps it in the browser. Nothing here writes or sends anything.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

from .gst import is_valid_gstin
from .repair import edits

WHO = ("seller", "buyer")
PORTAL = "the same name and GSTIN that you compared with the GST portal"


def plain_name(v) -> str:
    """Without spaces, punctuation and capitals. Vowel signs of Indian scripts are marks, not punctuation: they stay."""
    return "".join(c for c in unicodedata.normalize("NFC", str(v or "")).casefold() if unicodedata.category(c)[0] not in "PZSC")


def plain_code(v) -> str:
    return re.sub(r"[\W_]", "", str(v or "")).upper()


def alike(a: str, b: str) -> bool:
    return a == b or min(len(a), len(b)) >= 6 and SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.9


def recall(rows: list[dict], memory: dict) -> list[dict]:
    """The rows of one bill (finish.settle), before anything a person entered, seen with the memory. A row may gain "known": the value to offer."""
    out = {r["key"]: dict(r) for r in rows}
    for who in WHO:
        g, n = out.get(f"{who}_gstin"), out.get(f"{who}_name")
        known = [x for x in memory.get("parties", []) if x["who"] == who]
        if not g or not n or not known:
            continue
        gstin, name = plain_code(g["value"] or g["read"]), plain_name(n["value"] or n["read"])
        same_number, same_name = [x for x in known if x["gstin"] == gstin], [x for x in known if name and alike(plain_name(x["name"]), name)]
        if same_number:
            if exact := [x for x in same_number if plain_name(x["name"]) == name]:
                for r in (g, n):
                    if r["by"] is None:
                        r |= {"by": "memory", "why": PORTAL if any(x.get("from") == "portal" for x in exact) else "the same name and GSTIN as on an earlier bill you finished"}
            else:
                x = same_number[-1]
                close = alike(plain_name(x["name"]), name)
                if close and g["by"] is None:
                    g |= {"by": "memory", "why": "the same name and GSTIN as on an earlier bill you finished"}
                n |= {"by": None, "known": x["name"], "why": f"on an earlier bill this GSTIN belongs to \"{x['name']}\""}
        elif same_name:
            x = min(same_name, key=lambda x: edits(gstin, x["gstin"]))
            if g["by"] is None:
                g |= {"known": x["gstin"], "why": g["why"] + "; the last bills from this name had another one" if gstin else "not read; known from an earlier bill"}
            else:
                g |= {"by": None, "known": x["gstin"], "why": "not the GSTIN this name had on an earlier bill: another branch, or a mistake"}
        elif g["by"] is None and gstin:
            close = [x for x in known if edits(gstin, x["gstin"]) <= 2]
            if len({x["gstin"] for x in close}) == 1:
                g |= {"known": close[0]["gstin"], "why": g["why"] + f"; almost the GSTIN of \"{close[0]['name']}\""}
    return [out[r["key"]] for r in rows]


def entry(rows: list[dict], ticket: str) -> dict | None:
    """What identifies a bill: supplier and invoice number. `ticket` is the page it came from, so saving one page twice is no double bill."""
    v = {r["key"]: r["value"] for r in rows}
    number, seller = plain_code(v.get("invoice_number")), plain_code(v.get("seller_gstin")) or plain_name(v.get("seller_name"))
    if not number or not seller:
        return None
    return {"seller": seller, "number": number, "shown": str(v["invoice_number"]), "name": str(v.get("seller_name") or ""), "date": str(v.get("invoice_date") or ""), "ticket": ticket}


def seen_before(rows: list[dict], ticket: str, bills: list[dict]) -> list[dict]:
    """A problem in the shape of finish.problems() if another page with this supplier and number was finished before."""
    e = entry(rows, ticket)
    old = next((b for b in bills if e and b["ticket"] != ticket and (b["seller"], b["number"]) == (e["seller"], e["number"])), None)
    return [{"text": f"you saved invoice {old['shown']} from this supplier before: do not enter or pay it twice", "keys": ["invoice_number"]}] if old else []


def learn(memory: dict, rows: list[dict], ticket: str, clean: bool) -> dict:
    """The memory after this finished bill. `clean`: the final values fit together."""
    parties, bills = list(memory.get("parties", [])), list(memory.get("bills", []))
    v = {r["key"]: r for r in rows}
    for who in WHO if clean else ():
        g, n = v.get(f"{who}_gstin"), v.get(f"{who}_name")
        if g and n and n["value"] and is_valid_gstin(plain_code(g["value"])):
            x = {"who": who, "gstin": plain_code(g["value"]), "name": str(n["value"])}
            parties = [p for p in parties if (p["who"], p["gstin"], plain_name(p["name"])) != (who, x["gstin"], plain_name(x["name"]))] + [x]
    e = entry(rows, ticket)
    if e:
        bills = [b for b in bills if (b["ticket"], b["seller"], b["number"]) != (e["ticket"], e["seller"], e["number"])] + [e]
    return {"parties": parties, "bills": bills}


def confirm(memory: dict, party: dict) -> dict:
    """The memory after a person compared this name and GSTIN with the GST portal (portal.compare agreed)."""
    x = {"who": party["who"], "gstin": plain_code(party["gstin"]), "name": str(party["name"]), "from": "portal"}
    parties = [p for p in memory.get("parties", []) if (p["who"], p["gstin"], plain_name(p["name"])) != (x["who"], x["gstin"], plain_name(x["name"]))]
    return {"parties": parties + [x], "bills": list(memory.get("bills", []))}
