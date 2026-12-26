"""The last step: a person settles the marked values, the sums are checked once more, and the bill goes to Excel or Tally.

A person can mistype as well, and a typed error is as silent as a misread one. So the same sums are run on the final values. Nothing open is ever exported:
every value is accepted by the checks, confirmed or typed by a person, or left empty on purpose, and the file says which.
Standard library only: it also runs in the browser.
"""
from __future__ import annotations

import base64
import io
import re
import zipfile
from xml.sax.saxutils import escape, unescape

from . import bill, slip
from .checks import other_document
from .document import judge
from .extract import HEADER_FIELDS, ITEM_FIELDS
from .gst import is_valid_gstin
from .memory import learn, recall, seen_before
from .score import norm_date
from .sense import odd
from .signals import NUMERIC, equations, rule_flags

RECEIPT_NUMBERS = {*bill.TOTALS, "quantity", "unit_price", "amount"}
LEDGERS = {"taxable_value": "Purchase", "cgst": "Input CGST", "sgst": "Input SGST", "igst": "Input IGST", "round_off": "Round Off"}     # must exist in Tally
BY = {"checks": "accepted by the checks", "repair": "corrected by the checks", "confirmed": "confirmed by a person", "typed": "typed by a person", "memory": "same as on an earlier finished bill", "empty": "left empty by a person"}


def is_number(kind: str, key: str) -> bool:
    name = key.split(".")[-1]
    return name in {"gst": NUMERIC, "receipt": RECEIPT_NUMBERS, "slip": {*slip.NUMBERS, *slip.BAGS}}.get(kind, set())


def to_number(kind: str, v) -> float | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if kind == "receipt":
        return bill.number(v)
    s = re.sub(r"[₹,\s]|(?i:rs\.?)", "", str(v))
    return float(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) else None


def settle(reading: dict, settled: dict, memory: dict | None = None) -> list[dict]:
    """Every value with who decided it: {"key", "field", "value", "read", "by": checks | repair | memory | confirmed | typed | empty | None while it is open, "why"}.

    `settled`: {key: what the person entered, or None for "not on the bill, or nobody can read it"}.
    """
    d, first, out = judge(reading), [], []
    for r in d["rows"]:
        if r["decision"] == "accept" and d["page"] != "abstain":
            fixed = r["read"] is not None and str(r["read"]) != str(r["value"]) and to_number(d["kind"], r["value"]) != to_number(d["kind"], r["read"])
            first.append({**r, "by": "repair" if fixed else "checks"})
        else:
            first.append({**r, "by": None})
    for r in recall(first, memory) if memory and d["page"] != "abstain" else first:
        k = r["key"]
        if k in settled:
            new = settled[k] if settled[k] is None or str(settled[k]).strip() else None
            if new is not None and is_number(d["kind"], k):
                x = to_number(d["kind"], new)
                same = x is not None and x == to_number(d["kind"], r["read"] if r["read"] is not None else "")
                out.append({**r, "value": new if x is None else x, "by": "confirmed" if same else "typed", "bad": x is None})
            else:
                by = "empty" if new is None else "confirmed" if str(new).strip() == str(r["read"]).strip() else "typed"
                out.append({**r, "value": new if new is None else str(new).strip(), "by": by})
        else:
            out.append(r)
    return out


def _nested(values: dict, header: list[str], items: list[str]) -> dict:
    n = 1 + max([int(k.split(".")[1]) for k in values if k.startswith("items.")], default=-1)
    return {k: values.get(k) for k in header} | {"line_items": [{c: values.get(f"items.{i}.{c}") for c in items} for i in range(n)]}


def problems(kind: str, rows: list[dict]) -> list[dict]:
    """What does not fit in the final values: {"text", "keys"}. Not a verdict on who is wrong: a slip of the finger, or the paper."""
    out = [{"text": f"{r['field']}: \"{r['value']}\" is not a number", "keys": [r["key"]]} for r in rows if r.get("bad")]
    v = {r["key"]: None if r.get("bad") else r["value"] for r in rows}
    if kind == "gst":
        pred = _nested(v, HEADER_FIELDS, ITEM_FIELDS)
        flat = {k: pred[k] for k in HEADER_FIELDS} | {f"items.{i}.{c}": x for i, it in enumerate(pred["line_items"]) for c, x in it.items()}
        out += [{"text": f"{e.name}: does not work out", "keys": list(e.fields)} for e in equations(flat) if not e.holds(e.values(flat))]
        out += [{"text": f"{k.split('_')[0]}'s GSTIN {v[k]}: the check character does not fit", "keys": [k]} for k in ("seller_gstin", "buyer_gstin") if v.get(k) and not is_valid_gstin(str(v[k]))]
        state = [k for k, bad in rule_flags(pred).get("state_vs_tax", {}).items() if bad]
        out += [{"text": "the states of seller and buyer do not fit the kind of tax", "keys": state}] if state else []
    elif kind == "receipt":
        out += [{"text": f"{s['name']}: does not work out", "keys": list(s["fields"])} for s in bill.sums(v) if not s["holds"]]
    elif kind == "slip":
        held = slip._check({k: v.get(k) for k in slip.NUMBERS})
        out += [{"text": f"{n}: does not work out", "keys": list(slip.SUMS[n][0])} for n, ok in held.items() if not ok]
        out += [{"text": why, "keys": [k]} for k, why in slip.limits({k: v.get(k) for k in (*slip.NUMBERS, *slip.BAGS)}).items() if not any(k in slip.SUMS[n][0] for n, ok in held.items() if not ok)]
    return out


# ------------------------------------------------------------------ Excel, written by hand: a workbook is a zip of small XML files

def _col(n: int) -> str:
    return (_col(n // 26 - 1) if n >= 26 else "") + chr(65 + n % 26)


def _clean(s) -> str:
    return escape(re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", str(s)))


def _sheet(rows: list[list]) -> str:
    """Text is stored as text, so nothing printed on a bill can turn into a formula. A leading title row is bold."""
    out = []
    for i, row in enumerate(rows, 1):
        cells = []
        for j, x in enumerate(row):
            at = f'r="{_col(j)}{i}"'
            if isinstance(x, (int, float)) and not isinstance(x, bool):
                cells.append(f'<c {at} s="{2 if x != int(x) else 3}"><v>{x!r}</v></c>')
            elif x not in (None, ""):
                cells.append(f'<c {at} s="{int(i == 1)}" t="inlineStr"><is><t xml:space="preserve">{_clean(x)}</t></is></c>')
        out.append(f'<row r="{i}">{"".join(cells)}</row>')
    widths = [min(60, max([len(str(r[j])) for r in rows if j < len(r) and r[j] is not None], default=8) + 2) for j in range(max(map(len, rows)))]
    cols = "".join(f'<col min="{j}" max="{j}" width="{w}" customWidth="1"/>' for j, w in enumerate(widths, 1))
    return ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
            f'state="frozen"/></sheetView></sheetViews><cols>{cols}</cols><sheetData>{"".join(out)}</sheetData></worksheet>')


def workbook(sheets: dict[str, list[list]]) -> bytes:
    head, main = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n', "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel, office = "http://schemas.openxmlformats.org/package/2006/relationships", "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    kind = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    names = list(enumerate(sheets, 1))
    files = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{kind}.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="{kind}.styles+xml"/>'
        + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{kind}.worksheet+xml"/>' for i, _ in names) + "</Types>",
        "_rels/.rels": f'<Relationships xmlns="{rel}"><Relationship Id="rId1" Type="{office}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{main}" xmlns:r="{office}"><sheets>' + "".join(f'<sheet name="{_clean(n)}" sheetId="{i}" r:id="rId{i}"/>' for i, n in names) + "</sheets></workbook>",
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{rel}">' + "".join(f'<Relationship Id="rId{i}" Type="{office}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i, _ in names)
        + f'<Relationship Id="rId{len(names) + 1}" Type="{office}/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'<styleSheet xmlns="{main}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/>'
        '</fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="4"><xf xfId="0"/><xf xfId="0" fontId="1" applyFont="1"/>'
        '<xf xfId="0" numFmtId="4" applyNumberFormat="1"/><xf xfId="0" numFmtId="3" applyNumberFormat="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        **{f"xl/worksheets/sheet{i}.xml": _sheet(sheets[n]) for i, n in names}}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), head + text, zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def excel(bills: list[dict]) -> bytes:
    """`bills`: [{"name", "kind", "rows", "problems"}] -> one row per bill, one per line on a bill, and who decided each value."""
    value = lambda b, r: to_number(b["kind"], r["value"]) if r["value"] is not None and is_number(b["kind"], r["key"]) else r["value"]  # noqa: E731
    heads, lines = [], []
    for b in bills:
        for r in b["rows"]:
            m = re.fullmatch(r"(?:items|cell)\.(\d+)\.(\w+)", r["key"])
            name = re.sub(r"^line \d+, ", "", r["field"])
            if not m and name not in heads:
                heads.append(name)
            elif m and name not in lines:
                lines.append(name)
    register, items = [["bill", *heads, "note"]], [["bill", "line", *lines]]
    who = [["bill", "field", "value", "decided by", "what Patram read", "why it was looked at"]]
    for b in bills:
        top, body = {}, {}
        for r in b["rows"]:
            m, name = re.fullmatch(r"(?:items|cell)\.(\d+)\.(\w+)", r["key"]), re.sub(r"^line \d+, ", "", r["field"])
            (body.setdefault(int(m.group(1)), {}) if m else top)[name] = value(b, r)
            who.append([b["name"], r["field"], value(b, r), BY[r["by"]], r["read"], r["why"]])
        register.append([b["name"], *(top.get(h) for h in heads), "; ".join(p["text"] for p in [*b["problems"], *b.get("odd", [])])])
        items += [[b["name"], i + 1, *(body[i].get(c) for c in lines)] for i in sorted(body)]
    return workbook({"Bills": register, **({"Lines": items} if len(items) > 1 else {}), "Who decided": who})


# ------------------------------------------------------------------ Tally

def tally(b: dict, page: str) -> str:
    """One purchase entry (accounting voucher) in the shape of Tally's published import sample. Raises ValueError where Tally would book something wrong."""
    v = {r["key"]: r["value"] for r in b["rows"]}
    if b["kind"] != "gst":
        raise ValueError("Only GST invoices can go to Tally so far")
    if other_document(page):
        raise ValueError(f"This is a {other_document(page)}, not a purchase: enter it by hand")
    date = str(norm_date(v.get("invoice_date")) or "")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
        raise ValueError("The invoice date is missing or not a date")
    if not v.get("seller_name") or not v.get("invoice_number"):
        raise ValueError("The seller's name and the invoice number are needed")
    paise = {k: round((to_number("gst", v[k]) or 0) * 100) if v.get(k) is not None else 0 for k in (*LEDGERS, "grand_total")}
    if paise["grand_total"] <= 0 or sum(paise[k] for k in LEDGERS) != paise["grand_total"]:
        raise ValueError("Taxable value, tax and round off do not add up to the grand total: Tally would refuse the entry")

    def entry(name: str, p: int, party: bool = False) -> str:          # a debit is written as a negative amount
        return (f"<ALLLEDGERENTRIES.LIST><LEDGERNAME>{_clean(name)}</LEDGERNAME><ISDEEMEDPOSITIVE>{'Yes' if p < 0 else 'No'}</ISDEEMEDPOSITIVE>"
                f"<ISPARTYLEDGER>{'Yes' if party else 'No'}</ISPARTYLEDGER><AMOUNT>{p / 100:.2f}</AMOUNT></ALLLEDGERENTRIES.LIST>")
    day, number = date.replace("-", ""), _clean(v["invoice_number"])
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER><BODY><IMPORTDATA><REQUESTDESC><REPORTNAME>Vouchers</REPORTNAME></REQUESTDESC>'
            '<REQUESTDATA><TALLYMESSAGE><VOUCHER VCHTYPE="Purchase" ACTION="Create" OBJVIEW="Accounting Voucher View">'
            f"<DATE>{day}</DATE><VOUCHERTYPENAME>Purchase</VOUCHERTYPENAME><REFERENCE>{number}</REFERENCE><REFERENCEDATE>{day}</REFERENCEDATE>"
            f"<PARTYLEDGERNAME>{_clean(v['seller_name'])}</PARTYLEDGERNAME><PERSISTEDVIEW>Accounting Voucher View</PERSISTEDVIEW><ISINVOICE>No</ISINVOICE>"
            f"<NARRATION>Supplier invoice {number}, GSTIN {_clean(v.get('seller_gstin') or 'not given')}</NARRATION>"
            + entry(v["seller_name"], paise["grand_total"], party=True) + "".join(entry(name, -paise[k]) for k, name in LEDGERS.items() if paise[k])
            + "</VOUCHER></TALLYMESSAGE></REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>\n")


def finish(request: dict) -> dict:
    """{"bills": [{"name", "reading", "settled", "ticket", "insist"}], "format": None | "xlsx" | "tally", "memory"} -> the state of each bill, and with a
    format the file and the memory after these bills. "insist": save although something does not fit."""
    bills, memory = [], request.get("memory") or {}
    earlier = list(memory.get("bills", []))
    for x in request["bills"]:
        rows, kind, ticket = settle(x["reading"], x.get("settled", {}), memory), x["reading"]["kind"], x.get("ticket") or x["name"]
        still = [r["key"] for r in rows if r["by"] is None]
        page = (x["reading"]["answers"].get("markdown") or {}).get("text") or ""
        wrong, twice = ([], []) if still else (problems(kind, rows), seen_before(rows, ticket, earlier))
        earlier = learn({"bills": earlier}, rows, ticket, False)["bills"]          # two photos of one bill in the same file
        bills.append({"name": x["name"], "kind": kind, "rows": rows, "open": still, "problems": wrong + twice, "rechecked": kind != "trade", "page": page,
                      "ticket": ticket, "clean": not wrong, "odd": odd(kind, rows, page), "insist": x.get("insist") or request.get("insist")})
    out = {"bills": [{k: b[k] for k in ("name", "kind", "rows", "open", "problems", "odd", "rechecked")} for b in bills]}
    if fmt := request.get("format"):
        b = bills[0]
        if any(x["open"] for x in bills):
            return out | {"refused": "Some values are still open"}
        if any(r.get("bad") for x in bills for r in x["rows"]):
            return out | {"refused": "One of the entries is not a number"}
        if any(not x["clean"] and not x["insist"] for x in bills):
            return out | {"refused": "The final values do not fit together"}
        if any(x["problems"] and not x["insist"] for x in bills):
            return out | {"refused": "One of these bills was saved before"}
        try:
            data = excel(bills) if fmt == "xlsx" else tally(b, b["page"]).encode("utf-8")
        except ValueError as e:
            return out | {"refused": str(e)}
        safe = re.sub(r"[^\w.-]+", "_", b["name"] if len(bills) == 1 else f"{len(bills)}_bills").strip("_") or "bill"
        out |= {"file": {"name": f"{safe}{'.xlsx' if fmt == 'xlsx' else '-tally.xml'}", "data": base64.b64encode(data).decode(),
                         "type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if fmt == "xlsx" else "application/xml"}}
        for x in bills:
            memory = learn(memory, x["rows"], x["ticket"], x["clean"])
        out["memory"] = memory
        if fmt == "tally":
            out["ledgers"] = sorted({unescape(m) for m in re.findall(r"<LEDGERNAME>(.*?)</LEDGERNAME>", data.decode("utf-8"))})
    return out
