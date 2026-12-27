"""The answer for a person: what to look at first, with the reason, next to the page itself. One HTML file, nothing loaded from elsewhere."""
from __future__ import annotations

import base64
import io
import re
from html import escape

from .paper import money
from .stakes import split

VERDICT = {"accept": ("✓ Nothing to check", "#1a7f4b"), "review": ("! Look at the marked values", "#a15c00"), "abstain": ("✕ Not reliable, enter this one by hand", "#b3261e")}
NAMES_ONLY = "✓ The numbers are confirmed; compare the rest by eye"      # slips: no check can speak for a name
WORDING_ONLY = "! Money and tax values are accepted; compare the names by eye"
ODD = "! Read as printed, but look at the document itself"          # sense.py has something to say, and nothing else is open
NOT_PROVEN = "This does not show that the document is genuine: nobody asked the seller or the GST portal."
WORD = {"accept": "✓ accepted", "review": "! check", "abstain": "✕ no value"}
CSS = """body{font:15px/1.45 system-ui,"Segoe UI","Nirmala UI",sans-serif;margin:0;color:#1d1d1f;background:#f5f5f3}
main{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:24px;max-width:1300px;margin:auto;padding:24px}
@media(max-width:800px){main{grid-template-columns:minmax(0,1fr)}figure{position:static!important;order:2}}
figure{margin:0;position:sticky;top:24px;align-self:start}img{width:100%;border:1px solid #ccc;background:#fff}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:24px 0 8px}.v{color:#fff;border-radius:8px;padding:12px 16px;margin:16px 0}
.v b{font-size:18px}.p,.o{border-left:4px solid #b3261e;background:#fff;padding:8px 12px;margin:8px 0}.o{border-color:#a15c00}
table{border-collapse:collapse;width:100%;background:#fff}td,th{border:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top;overflow-wrap:break-word}td:nth-child(3){white-space:nowrap}
th{background:#eee;font-weight:600}.review{color:#a15c00}.abstain{color:#b3261e}.accept{color:#1a7f4b}small{color:#555}summary{cursor:pointer;margin:20px 0 8px;font-weight:600}"""


LEVEL = {"stop": "Stop and ask:", "contradiction": "Cannot both be true:", "unusual": "Unusual:"}          # sense.py


def headline(d: dict) -> str:
    money, wording = split(d["rows"])
    if d["page"] == "accept" and d.get("odd"):
        return ODD
    if d["page"] == "accept" and (money or wording):
        return NAMES_ONLY
    return WORDING_ONLY if d["page"] == "review" and wording and not money and not d["paper"] and not d.get("cut_off") else VERDICT[d["page"]][0]


def show(v) -> str:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return re.sub(r"\.00$", "", money(v)) if abs(v) >= 1000 else f"{v:.10g}"
    return "" if v is None else str(v)


def _table(rows: list[dict]) -> str:
    line = lambda r: (f"<tr><td>{escape(r['field'])}</td><td><b>{escape(show(r['value']))}</b>"  # noqa: E731
                      + (f"<br><small>Patram read: {escape(show(r['read']))}</small>" if show(r["read"]) != show(r["value"]) else "")
                      + f"</td><td class={r['decision']}>{WORD[r['decision']]}</td><td>{escape(r['why'])}</td></tr>")
    return "<table><tr><th>Field</th><th>Value</th><th>Status</th><th>Why</th></tr>" + "".join(map(line, rows)) + "</table>"


def data_url(image) -> str:
    """The page as text, small enough to keep next to the answers."""
    small, buf = image.convert("RGB"), io.BytesIO()
    small.thumbnail((1400, 1800))
    small.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def html(name: str, kind: str, d: dict, image: str | None = None) -> str:
    """Every text that comes from the document is escaped: a page must not be able to write into its own report."""
    first, second = split(d["rows"])
    look, fine = first + second, [r for r in d["rows"] if r["decision"] == "accept"]
    word, colour = headline(d), VERDICT["review" if d["page"] == "accept" and d.get("odd") else d["page"]][1]
    why = d["why"] if d["why"] != "; ".join(d["paper"]) else f"{len(look)} of {len(d['rows'])} values need a look; the bill itself is wrong, see below"
    pic = ""
    if image is not None:
        pic = f'<figure><img alt="The document" src="{escape(image)}"></figure>'
    paper = "".join(f"<div class=p>{escape(p)}</div>" for p in d["paper"])
    odd = "".join(f"<div class={'p' if o['level'] == 'stop' else 'o'}><b>{LEVEL[o['level']]}</b> {escape(o['text'])}</div>" for o in d.get("odd") or [])
    sense = (f"{odd}<small>Either the document is odd, or Patram misread it. No value was changed or held back because of this.</small>" if odd else f"<small>Nothing odd found. {NOT_PROVEN}</small>")
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{escape(name)}</title><style>{CSS}</style>'
            f"<main>{pic}<section><h1>{escape(name)}</h1><small>{escape(kind)}. {len(fine)} of {len(d['rows'])} values accepted.</small>"
            f'<div class=v style="background:{colour}"><b>{word}</b><br>{escape(why)}</div>'
            + (f"<h2>Wrong on the paper itself, not misread</h2>{paper}" if paper else "")
            + f"<h2>Does this document make sense?</h2>{sense}"
            + (f"<h2>Check these first: they decide money or tax ({len(first)})</h2>{_table(first)}" if first else "")
            + (f"<h2>{'Then the names' if first else 'Names'} and descriptions ({len(second)})</h2>{_table(second)}" if second else "")
            + (f"<details{'' if look else ' open'}><summary>Accepted ({len(fine)})</summary>{_table(fine)}</details>" if fine else "")
            + "<p><small>Accepted means that a check found evidence for the value. A wrong value can still pass; the README says how often.</small></p></section></main></html>")


def text(name: str, kind: str, d: dict) -> str:
    """The same for the terminal."""
    first, second = split(d["rows"])
    look = first + second
    out = [f"{name}: {headline(d)}", f"  {kind}; {len(d['rows']) - len(look)} of {len(d['rows'])} values accepted" + (f"; {d['why']}" if d["why"] else "")]
    out += [f"  wrong on the paper: {p}" for p in d["paper"]] + [f"  does this make sense? {LEVEL[o['level']]} {o['text']}" for o in d.get("odd") or []]
    line = lambda r: f"  {WORD[r['decision']]:<11} {r['field']}: {show(r['value']) or '-'}   ({r['why']})"  # noqa: E731
    return "\n".join(out + ["  -- money and tax"] * bool(first and second) + [line(r) for r in first] + ["  -- names and descriptions"] * bool(first and second) + [line(r) for r in second])
