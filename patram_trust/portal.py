"""Is the seller registered, and under this name? What the GST portal answers, compared with the bill.

No sum on a bill can say whether a GSTIN belongs to the seller, or whether the registration was cancelled. Only the GST portal can ("Search Taxpayer",
by GSTIN/UIN, without login). It asks for the letters in a picture, so that a person and not a program does the search: we do not get around that. The
person searches, copies the answer and pastes it here; this module reads the pasted text and compares it with the bill.

The labels are those of the portal's own manual (tutorial.gst.gov.in, "Search Taxpayers using GSTIN/UIN"): GSTIN/UIN, Legal Name of Business, Trade Name,
Effective date of registration, Constitution of Business, GSTIN/UIN Status, Taxpayer Type, ..., Effective Date of Cancellation. A value is whatever
stands between its label and the next one, on the same line or below it. Nothing here opens a connection.
"""
from __future__ import annotations

import re
from datetime import date

from .bill import dates
from .bill import number
from .gst import is_valid_gstin
from .memory import alike, plain_code, plain_name

SEARCH = "https://services.gst.gov.in/services/searchtp"
LABELS = {
    "status": r"GSTIN\s*/\s*UIN\s*Status",
    "gstin": r"(?:Search Result based on\s*)?GSTIN\s*/\s*UIN(?:\s*of the Taxpayer)?",
    "legal": r"Legal Name of (?:the )?Business",
    "trade": r"Trade Name",
    "since": r"Effective Date of Registration",
    "form": r"Constitution of Business",
    "type": r"Taxpayer Type",
    "until": r"(?:Effective )?Date of Cancellation",
    "": r"Administrative Office|Other Office|Principal Place of Business|Additional Place of Business|Nature of (?:Core )?Business Activit(?:y|ies)|Dealing in Goods and Services|"
        r"Details of Return Filed|(?:Whether )?Aadhaa?r Authenticated\??|e-?KYC Verified\??|Show Filing Table|Financial Year|Name\(s\) of the Proprietor",
}
FOUND = re.compile("|".join(f"(?P<{k or 'rest'}>{rx})" for k, rx in LABELS.items()), re.I)
GSTIN = re.compile(r"\b\d{2}[A-Z0-9]{13}\b")


def read(pasted: str) -> dict:
    """{"gstin", "legal", "trade", "since", "form", "status", "type", "until"}: what the pasted answer says, each as text; a label that is not there is missing."""
    text = re.sub(r"[ \t\xa0]+", " ", str(pasted or "").replace("\r", "\n"))
    marks = list(FOUND.finditer(text))
    out = {}
    for m, after in zip(marks, [*marks[1:], None]):
        value = " ".join(text[m.end():after.start() if after else len(text)].split()).strip(" :-–|")
        if m.lastgroup != "rest" and value and m.lastgroup not in out:
            out[m.lastgroup] = value[:200]
    if code := GSTIN.search(text.upper()):
        out["gstin"] = code[0]
    elif "gstin" in out:
        del out["gstin"]
    return out


def day(v) -> date | None:
    """The day of a date as India writes it: 20/12/2026, 20 Dec 2026, or 2026-12-20."""
    found = dates(v)
    if len(found) != 1:
        return None
    year, x, y = found[0]
    month, d = (x, y) if re.search(r"\b\d{4}[-/.]\d{1,2}[-/.]\d{1,2}\b", str(v)) else (y, x)
    try:
        return date(year, month, d)
    except ValueError:
        return None


def _same_name(bill: str, *registered: str) -> bool:
    """The name on the bill is the legal or the trade name, give or take "M/s", a full stop or a misread letter, or one is the start of the other."""
    a = re.sub(r"^m/?s\.?\s*", "", str(bill or "").strip(), flags=re.I)
    a = plain_name(a)
    for r in registered:
        b = plain_name(re.sub(r"^m/?s\.?\s*", "", str(r or "").strip(), flags=re.I))
        if a and b and (alike(a, b) or min(len(a), len(b)) >= 6 and (a.startswith(b) or b.startswith(a))):
            return True
    return False


def compare(pasted: str, values: dict, who: str = "seller") -> dict:
    """{"said": what the portal's answer says, "found": [{"level": stop | contradiction | unusual | fine, "text", "keys"}], "agrees": bool,
    "party": {"who", "gstin", "name"} to remember if everything agrees}. `values`: the bill's values by key."""
    said, found = read(pasted), []
    name, code = values.get(f"{who}_name"), plain_code(values.get(f"{who}_gstin"))
    billed = day(values.get("invoice_date"))

    def add(level, text, *keys):
        found.append({"level": level, "text": text, "keys": list(keys)})

    if re.search(r"GSTIN\s*/\s*UIN that you have entered is invalid", str(pasted or ""), re.I):          # the portal's own words for a number it does not know
        add("contradiction", "the GST portal answered that this GSTIN is invalid: compare the number with the paper; if it was read right, nobody is registered under it", f"{who}_gstin")
        return {"said": said, "found": found, "agrees": False, "party": None}
    if not ({"legal", "status", "since"} & set(said)):
        add("unusual", "this does not read like the portal's answer; copy everything from \"Legal Name of Business\" down to \"Principal Place of Business\"")
        return {"said": said, "found": found, "agrees": False, "party": None}
    if said.get("gstin") and code and said["gstin"] != code:
        add("stop", f"the portal's answer is about {said['gstin']}, the bill says {code}: search for the bill's number, or the bill's number was misread", f"{who}_gstin")
        return {"said": said, "found": found, "agrees": False, "party": None}
    if not said.get("gstin"):
        add("unusual", "the pasted text does not show which GSTIN it is about; copy the line \"GSTIN/UIN\" as well", f"{who}_gstin")
    elif not code:
        add("unusual", f"the bill's GSTIN was not read; the portal's answer is about {said['gstin']}", f"{who}_gstin")

    registered = [said[k] for k in ("legal", "trade") if said.get(k) and plain_name(said[k]) not in ("", "na", "notavailable")]
    if registered and name:
        if _same_name(name, *registered):
            add("fine", f"the name on the bill is the registered one: \"{registered[-1]}\"")
        else:
            add("contradiction", f"this GSTIN is registered to \"{registered[0]}\"" + (f" (trade name \"{registered[1]}\")" if len(registered) > 1 and plain_name(registered[1]) != plain_name(registered[0]) else "") + f", the bill says \"{name}\"",
                f"{who}_name", f"{who}_gstin")
    elif not registered:
        add("unusual", "the pasted text shows no name to compare", f"{who}_name")

    status, since, until = (said.get("status") or "").lower(), day(said.get("since")), day(said.get("until"))
    if status.startswith("active"):
        add("fine", "the registration is active")
    elif "cancel" in status:
        if until and billed and billed >= until:
            add("contradiction", f"the registration was cancelled from {until:%d/%m/%Y}, and the bill is dated {billed:%d/%m/%Y}: this seller may not charge GST on it", f"{who}_gstin")
        elif until and billed:
            add("unusual", f"the registration was cancelled from {until:%d/%m/%Y}; the bill is from before that day", f"{who}_gstin")
        else:
            add("contradiction", "the registration is cancelled; compare the day of cancellation with the date of the bill", f"{who}_gstin")
    elif "suspend" in status:
        add("unusual", "the registration is suspended", f"{who}_gstin")
    elif status:
        add("unusual", f"the portal shows the status \"{said['status'][:40]}\"", f"{who}_gstin")
    else:
        add("unusual", "the pasted text shows no status; copy the line \"GSTIN/UIN Status\" as well", f"{who}_gstin")
    if since and billed and billed < since:
        add("contradiction", f"registered from {since:%d/%m/%Y}, and the bill is dated {billed:%d/%m/%Y}: before the registration", "invoice_date", f"{who}_gstin")
    charged = [k for k in ("cgst", "sgst", "igst", "tax") if (number(values.get(k)) or 0) > 0]
    if who == "seller" and "composition" in (said.get("type") or "").lower() and charged:
        add("contradiction", "the portal lists a composition dealer, who must not charge GST, and this bill does", *charged)

    order = {"stop": 0, "contradiction": 1, "unusual": 2, "fine": 3}
    found.sort(key=lambda x: order[x["level"]])
    agrees = all(x["level"] == "fine" for x in found) and len(found) >= 2
    party = {"who": who, "gstin": code, "name": str(name)} if agrees and is_valid_gstin(code) and name else None
    return {"said": said, "found": found, "agrees": agrees, "party": party}
