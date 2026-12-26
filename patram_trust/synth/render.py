"""Lay out a sampled invoice as HTML (three templates with random styling) and render it to PNG.

Every ground-truth value on the page is wrapped in <span data-f="key">, so after rendering we can
record its bounding box. Boxes are used later to crop-and-reread a field and to place injected text.
"""
from __future__ import annotations

import html
import random
from collections import OrderedDict
from datetime import timedelta
from decimal import Decimal

from ..gst import STATE_CODES, format_inr
from .invoice_data import Invoice

DATE_FORMATS = ["%d/%m/%Y", "%d-%b-%Y", "%d.%m.%Y", "%d-%m-%Y", "%d %B %Y", "%d-%b-%y"]
FONTS = {
    "A": ["Arial", "Calibri", "Times New Roman", "Verdana", "Tahoma"],
    "B": ["Segoe UI", "Arial", "Helvetica", "Calibri"],
    "C": ["Courier New", "Consolas", "Arial Narrow", "Lucida Console"],
}
ACCENTS = ["#1f4e79", "#7b241c", "#145a32", "#4a235a", "#333333", "#b9770e", "#0e6655"]
PAY_TERMS = ["Immediate", "Credit 15 days", "Credit 30 days", "NEFT/RTGS", "UPI", "Cheque", "Cash"]
TRANSPORT = ["By Road", "Self", "Courier", "Tempo", "Own Vehicle", "Transporter"]


def _e(s) -> str:
    return html.escape(str(s))


class Style:
    def __init__(self, rng: random.Random, template: str):
        self.template = template
        self.font = rng.choice(FONTS[template])
        self.size = rng.choice([11, 11.5, 12, 12.5, 13])
        self.accent = rng.choice(ACCENTS)
        self.date_fmt = rng.choice(DATE_FORMATS)
        self.indian = rng.random() < 0.85
        self.cur = rng.choice(["₹", "₹", "Rs.", "INR", ""])
        self.title = rng.choice(["TAX INVOICE", "Tax Invoice", "GST INVOICE", "INVOICE"])
        self.terms = rng.choice(PAY_TERMS)
        self.transport = rng.choice(TRANSPORT)
        self.due_days = rng.choice([0, 7, 15, 30, 45])

    def money(self, x: Decimal) -> str:
        return format_inr(x, self.indian)

    def as_dict(self) -> dict:
        return {k: v for k, v in vars(self).items()}


def f(key: str, text) -> str:
    return f'<span data-f="{_e(key)}">{_e(text)}</span>'


def rate_str(r: Decimal) -> str:
    return format(r.normalize(), "f") + "%"


def qty_str(q: Decimal) -> str:
    return format(q.normalize(), "f")


def party_block(inv: Invoice, who: str, st: Style, label: str = "") -> str:
    p = inv.seller if who == "seller" else inv.buyer
    lbl = f'<div class="lbl">{_e(label)}</div>' if label else ""
    return (f'{lbl}<b>{f(who + "_name", p.name)}</b><br>{_e(p.address)}<br>{_e(p.city)} - {_e(p.pin)}<br>'
            f'GSTIN/UIN: {f(who + "_gstin", p.gstin)}<br>State Name: {_e(p.state)}, Code: {_e(p.state_code)}')


def hsn_summary(inv: Invoice) -> "OrderedDict[tuple, dict]":
    out: OrderedDict[tuple, dict] = OrderedDict()
    for it in inv.items:
        k = (it.hsn, it.gst_rate)
        d = out.setdefault(k, {"taxable": Decimal(0), "cgst": Decimal(0), "sgst": Decimal(0), "igst": Decimal(0)})
        d["taxable"] += it.taxable_value
        d["cgst"] += it.cgst
        d["sgst"] += it.sgst
        d["igst"] += it.igst
    return out


BASE_CSS = """
* { box-sizing: border-box; }
body { margin: 0; background: #fff; color: #111; }
.inv { width: 794px; padding: 30px 32px 36px; font-family: '{font}', sans-serif; font-size: {size}px; line-height: 1.35; }
table { border-collapse: collapse; width: 100%; }
td, th { vertical-align: top; padding: 3px 5px; }
.r { text-align: right; } .c { text-align: center; }
.lbl { font-size: 0.85em; color: #555; }
.small { font-size: 0.85em; }
"""


# ------------------------------------------------------------------ template A: classic boxed
def template_a(inv: Invoice, st: Style) -> str:
    css = BASE_CSS + """
.title { text-align: center; font-weight: bold; font-size: 1.35em; margin-bottom: 4px; letter-spacing: 1px; }
.sub { text-align: center; font-size: 0.8em; margin-bottom: 6px; font-style: italic; }
.grid td, .grid th { border: 1px solid #222; }
.grid th { background: #f2f2f2; font-weight: bold; }
.items td { border-top: none; border-bottom: none; }
.items tr.sep td { border-top: 1px solid #222; }
.items tr.last td { border-bottom: 1px solid #222; }
.words { border: 1px solid #222; border-top: none; padding: 5px; }
.hsn { margin-top: 8px; font-size: 0.9em; }
.footer { display: flex; justify-content: space-between; margin-top: 10px; border: 1px solid #222; padding: 6px; }
.footer .decl { width: 58%; font-size: 0.85em; }
.footer .sign { text-align: right; width: 40%; }
"""
    intra = inv.intra_state
    pos = STATE_CODES[inv.place_of_supply_code]
    d = inv.invoice_date.strftime(st.date_fmt)
    rows = []
    for i, it in enumerate(inv.items):
        p = f"items.{i}."
        rows.append(
            f'<tr><td class="c">{i + 1}</td><td><b>{f(p + "description", it.description)}</b></td>'
            f'<td>{f(p + "hsn", it.hsn)}</td><td class="r">{f(p + "quantity", qty_str(it.quantity))} {_e(it.unit)}</td>'
            f'<td class="r">{f(p + "unit_price", st.money(it.unit_price))}</td><td>{_e(it.unit)}</td>'
            f'<td class="r">{f(p + "gst_rate", rate_str(it.gst_rate))}</td>'
            f'<td class="r">{f(p + "taxable_value", st.money(it.taxable_value))}</td></tr>')
    tax_rows = f'<tr class="sep"><td></td><td class="r">Taxable Value</td>{"<td></td>" * 5}<td class="r">{f("taxable_value", st.money(inv.taxable_value))}</td></tr>'
    if intra:
        tax_rows += f'<tr><td></td><td class="r"><i>Output CGST</i></td>{"<td></td>" * 5}<td class="r">{f("cgst", st.money(inv.cgst))}</td></tr>'
        tax_rows += f'<tr><td></td><td class="r"><i>Output SGST</i></td>{"<td></td>" * 5}<td class="r">{f("sgst", st.money(inv.sgst))}</td></tr>'
    else:
        tax_rows += f'<tr><td></td><td class="r"><i>Output IGST</i></td>{"<td></td>" * 5}<td class="r">{f("igst", st.money(inv.igst))}</td></tr>'
    if inv.round_off != 0:
        tax_rows += f'<tr><td></td><td class="r"><i>Round Off</i></td>{"<td></td>" * 5}<td class="r">{f("round_off", st.money(inv.round_off))}</td></tr>'
    total_row = (f'<tr class="sep last"><td></td><td class="r"><b>Total</b></td>{"<td></td>" * 5}'
                 f'<td class="r"><b>{_e(st.cur)} {f("grand_total", st.money(inv.grand_total))}</b></td></tr>')

    hs = hsn_summary(inv)
    if intra:
        head = ('<tr><th rowspan="2">HSN/SAC</th><th rowspan="2">Taxable Value</th><th colspan="2">Central Tax</th>'
                '<th colspan="2">State Tax</th><th rowspan="2">Total Tax Amount</th></tr>'
                '<tr><th>Rate</th><th>Amount</th><th>Rate</th><th>Amount</th></tr>')
        body = "".join(
            f'<tr><td>{_e(h)}</td><td class="r">{st.money(v["taxable"])}</td><td class="r">{rate_str(r / 2)}</td>'
            f'<td class="r">{st.money(v["cgst"])}</td><td class="r">{rate_str(r / 2)}</td><td class="r">{st.money(v["sgst"])}</td>'
            f'<td class="r">{st.money(v["cgst"] + v["sgst"])}</td></tr>' for (h, r), v in hs.items())
        foot = (f'<tr><th class="r">Total</th><th class="r">{st.money(inv.taxable_value)}</th><th></th><th class="r">{st.money(inv.cgst)}</th>'
                f'<th></th><th class="r">{st.money(inv.sgst)}</th><th class="r">{st.money(inv.cgst + inv.sgst)}</th></tr>')
    else:
        head = ('<tr><th rowspan="2">HSN/SAC</th><th rowspan="2">Taxable Value</th><th colspan="2">Integrated Tax</th>'
                '<th rowspan="2">Total Tax Amount</th></tr><tr><th>Rate</th><th>Amount</th></tr>')
        body = "".join(
            f'<tr><td>{_e(h)}</td><td class="r">{st.money(v["taxable"])}</td><td class="r">{rate_str(r)}</td>'
            f'<td class="r">{st.money(v["igst"])}</td><td class="r">{st.money(v["igst"])}</td></tr>' for (h, r), v in hs.items())
        foot = (f'<tr><th class="r">Total</th><th class="r">{st.money(inv.taxable_value)}</th><th></th>'
                f'<th class="r">{st.money(inv.igst)}</th><th class="r">{st.money(inv.igst)}</th></tr>')

    return f"""<html><head><meta charset="utf-8"><style>{css.replace('{font}', st.font).replace('{size}', str(st.size))}</style></head><body>
<div class="inv">
<div class="title">{_e(st.title)}</div><div class="sub">(Original for Recipient)</div>
<table class="grid">
<tr><td rowspan="3" style="width:52%">{party_block(inv, "seller", st)}</td>
<td><div class="lbl">Invoice No.</div><b>{f("invoice_number", inv.invoice_number)}</b></td>
<td><div class="lbl">Dated</div><b>{f("invoice_date", d)}</b></td></tr>
<tr><td><div class="lbl">Reverse Charge</div>No</td><td><div class="lbl">Mode/Terms of Payment</div>{_e(st.terms)}</td></tr>
<tr><td colspan="2"><div class="lbl">Place of Supply</div>{f("place_of_supply", pos)} ({_e(inv.place_of_supply_code)})</td></tr>
<tr><td>{party_block(inv, "buyer", st, "Buyer (Bill to)")}</td>
<td colspan="2"><div class="lbl">Dispatched through</div>{_e(st.transport)}<br><div class="lbl">Destination</div>{_e(inv.buyer.city)}</td></tr>
</table>
<table class="grid items" style="border-top:none">
<tr><th style="width:5%">Sl No.</th><th>Description of Goods / Services</th><th>HSN/SAC</th><th>Quantity</th><th>Rate</th><th>per</th><th>GST Rate</th><th>Amount</th></tr>
{''.join(rows)}
{tax_rows}
{total_row}
</table>
<div class="words"><span class="lbl">Amount Chargeable (in words)</span><br><b>{f("amount_in_words", inv.amount_in_words)}</b></div>
<table class="grid hsn">{head}{body}{foot}</table>
<div class="footer"><div class="decl"><u>Declaration</u><br>We declare that this invoice shows the actual price of the goods described and that all particulars are true and correct.</div>
<div class="sign"><b>for {_e(inv.seller.name)}</b><br><br><br>Authorised Signatory</div></div>
<div class="c small" style="margin-top:6px">This is a Computer Generated Invoice</div>
</div></body></html>"""


# ------------------------------------------------------------------ template B: modern
def template_b(inv: Invoice, st: Style) -> str:
    css = BASE_CSS + """
.band { background: {accent}; color: #fff; padding: 14px 16px; }
.band .sname { font-size: 1.6em; font-weight: 600; }
.titlebar { display: flex; justify-content: space-between; align-items: flex-end; margin: 14px 0 8px; }
.titlebar .t { font-size: 1.5em; color: {accent}; font-weight: 700; letter-spacing: 1px; }
.meta td { padding: 6px 4px; }
.kv td { padding: 2px 4px; } .kv td:first-child { color: #555; width: 45%; }
.items { margin-top: 10px; }
.items th { background: {accent}; color: #fff; font-weight: 600; text-align: left; padding: 6px 5px; }
.items td { border-bottom: 1px solid #ddd; padding: 6px 5px; }
.items .sm { font-size: 0.8em; color: #666; }
.bottom { display: flex; justify-content: space-between; margin-top: 12px; }
.bottom .left { width: 52%; }
.tot { width: 44%; } .tot td { padding: 4px 6px; } .tot tr.g td { border-top: 2px solid {accent}; font-weight: 700; font-size: 1.1em; }
.sign { margin-top: 40px; text-align: right; }
"""
    intra = inv.intra_state
    d = inv.invoice_date.strftime(st.date_fmt)
    due = (inv.invoice_date + timedelta(days=st.due_days)).strftime(st.date_fmt)
    tax_heads = "<th>CGST</th><th>SGST</th>" if intra else "<th>IGST</th>"
    rows = []
    for i, it in enumerate(inv.items):
        p = f"items.{i}."
        if intra:
            tax_cells = (f'<td class="r">{st.money(it.cgst)}<div class="sm">{rate_str(it.gst_rate / 2)}</div></td>'
                         f'<td class="r">{st.money(it.sgst)}<div class="sm">{rate_str(it.gst_rate / 2)}</div></td>')
        else:
            tax_cells = f'<td class="r">{st.money(it.igst)}<div class="sm">{rate_str(it.gst_rate)}</div></td>'
        line_total = it.taxable_value + it.cgst + it.sgst + it.igst
        rows.append(
            f'<tr><td>{i + 1}</td><td>{f(p + "description", it.description)}<div class="sm">GST {f(p + "gst_rate", rate_str(it.gst_rate))}</div></td>'
            f'<td>{f(p + "hsn", it.hsn)}</td><td class="r">{f(p + "quantity", qty_str(it.quantity))}<div class="sm">{_e(it.unit)}</div></td>'
            f'<td class="r">{f(p + "unit_price", st.money(it.unit_price))}</td><td class="r">{f(p + "taxable_value", st.money(it.taxable_value))}</td>'
            f'{tax_cells}<td class="r">{st.money(line_total)}</td></tr>')
    tot = f'<tr><td>Sub Total</td><td class="r">{f("taxable_value", st.money(inv.taxable_value))}</td></tr>'
    if intra:
        tot += f'<tr><td>CGST</td><td class="r">{f("cgst", st.money(inv.cgst))}</td></tr>'
        tot += f'<tr><td>SGST</td><td class="r">{f("sgst", st.money(inv.sgst))}</td></tr>'
    else:
        tot += f'<tr><td>IGST</td><td class="r">{f("igst", st.money(inv.igst))}</td></tr>'
    if inv.round_off != 0:
        tot += f'<tr><td>Rounding</td><td class="r">{f("round_off", st.money(inv.round_off))}</td></tr>'
    tot += f'<tr class="g"><td>Total {("(" + st.cur + ")") if st.cur else ""}</td><td class="r">{f("grand_total", st.money(inv.grand_total))}</td></tr>'
    b, s = inv.buyer, inv.seller
    return f"""<html><head><meta charset="utf-8"><style>{css.replace('{font}', st.font).replace('{size}', str(st.size)).replace('{accent}', st.accent)}</style></head><body>
<div class="inv">
<div class="band"><div class="sname">{f("seller_name", s.name)}</div>
<div>{_e(s.address)}, {_e(s.city)}, {_e(s.state)} - {_e(s.pin)}</div><div>GSTIN: {f("seller_gstin", s.gstin)}</div></div>
<div class="titlebar"><div class="t">{_e(st.title)}</div><div class="small">Original for Recipient</div></div>
<table class="meta"><tr>
<td style="width:52%"><div class="lbl">BILL TO</div><b>{f("buyer_name", b.name)}</b><br>{_e(b.address)}<br>{_e(b.city)}, {_e(b.state)} - {_e(b.pin)}<br>GSTIN: {f("buyer_gstin", b.gstin)}</td>
<td><table class="kv">
<tr><td>Invoice #</td><td><b>{f("invoice_number", inv.invoice_number)}</b></td></tr>
<tr><td>Invoice Date</td><td>{f("invoice_date", d)}</td></tr>
<tr><td>Due Date</td><td>{_e(due)}</td></tr>
<tr><td>Terms</td><td>{_e(st.terms)}</td></tr>
<tr><td>Place of Supply</td><td>{_e(inv.place_of_supply_code)}-{f("place_of_supply", STATE_CODES[inv.place_of_supply_code])}</td></tr>
</table></td></tr></table>
<table class="items"><tr><th>#</th><th>Item &amp; Description</th><th>HSN/SAC</th><th class="r">Qty</th><th class="r">Rate</th><th class="r">Taxable</th>{tax_heads}<th class="r">Amount</th></tr>
{''.join(rows)}</table>
<div class="bottom"><div class="left"><div class="lbl">Total In Words</div><i>{f("amount_in_words", inv.amount_in_words)}</i>
<div style="margin-top:14px" class="lbl">Notes</div><div class="small">Thank you for the business. Goods once sold will not be taken back. Interest @18% p.a. on overdue payments.</div></div>
<table class="tot">{tot}</table></div>
<div class="sign">For {_e(s.name)}<br><br><br>Authorized Signature</div>
</div></body></html>"""


# ------------------------------------------------------------------ template C: compact / dot-matrix style
def template_c(inv: Invoice, st: Style) -> str:
    css = BASE_CSS + """
.inv { width: 640px; }
.hd { text-align: center; }
.hd .n { font-size: 1.35em; font-weight: bold; }
.title { text-align: center; margin: 8px 0; font-weight: bold; }
.dash { border-top: 1px dashed #000; margin: 5px 0; }
.items td, .items th { padding: 2px 3px; }
.items th { text-align: left; border-bottom: 1px dashed #000; }
.sum td { padding: 1px 3px; }
.sum tr.g td { font-weight: bold; font-size: 1.15em; border-top: 1px dashed #000; border-bottom: 1px dashed #000; }
"""
    intra = inv.intra_state
    d = inv.invoice_date.strftime(st.date_fmt)
    s, b = inv.seller, inv.buyer
    rows = []
    for i, it in enumerate(inv.items):
        p = f"items.{i}."
        rows.append(
            f'<tr><td>{i + 1}</td><td>{f(p + "description", it.description)}</td><td>{f(p + "hsn", it.hsn)}</td>'
            f'<td class="r">{f(p + "quantity", qty_str(it.quantity))}</td><td class="r">{f(p + "unit_price", st.money(it.unit_price))}</td>'
            f'<td class="r">{f(p + "gst_rate", rate_str(it.gst_rate))}</td><td class="r">{f(p + "taxable_value", st.money(it.taxable_value))}</td></tr>')
    sm = f'<tr><td>Taxable Amount</td><td class="r">{f("taxable_value", st.money(inv.taxable_value))}</td></tr>'
    if intra:
        sm += f'<tr><td>Add: CGST</td><td class="r">{f("cgst", st.money(inv.cgst))}</td></tr>'
        sm += f'<tr><td>Add: SGST</td><td class="r">{f("sgst", st.money(inv.sgst))}</td></tr>'
    else:
        sm += f'<tr><td>Add: IGST</td><td class="r">{f("igst", st.money(inv.igst))}</td></tr>'
    if inv.round_off != 0:
        sm += f'<tr><td>Round Off</td><td class="r">{f("round_off", st.money(inv.round_off))}</td></tr>'
    sm += f'<tr class="g"><td>NET AMOUNT {_e(st.cur)}</td><td class="r">{f("grand_total", st.money(inv.grand_total))}</td></tr>'
    return f"""<html><head><meta charset="utf-8"><style>{css.replace('{font}', st.font).replace('{size}', str(st.size))}</style></head><body>
<div class="inv">
<div class="hd"><div class="n">{f("seller_name", s.name)}</div>{_e(s.address)}<br>{_e(s.city)} - {_e(s.pin)} ({_e(s.state)})<br>GSTIN : {f("seller_gstin", s.gstin)}</div>
<div class="title">** {_e(st.title)} **</div>
<table class="sum"><tr><td style="width:55%">Bill No : <b>{f("invoice_number", inv.invoice_number)}</b></td><td>Date : {f("invoice_date", d)}</td></tr>
<tr><td colspan="2">Party : <b>{f("buyer_name", b.name)}</b>, {_e(b.city)}</td></tr>
<tr><td>Party GSTIN : {f("buyer_gstin", b.gstin)}</td><td>State : {f("place_of_supply", STATE_CODES[inv.place_of_supply_code])} ({_e(inv.place_of_supply_code)})</td></tr></table>
<div class="dash"></div>
<table class="items"><tr><th>Sn</th><th>Particulars</th><th>HSN</th><th class="r">Qty</th><th class="r">Rate</th><th class="r">GST</th><th class="r">Amount</th></tr>
{''.join(rows)}</table>
<div class="dash"></div>
<table class="sum" style="width:60%;margin-left:40%">{sm}</table>
<div style="margin-top:6px">{f("amount_in_words", inv.amount_in_words)}</div>
<div class="dash"></div>
<div class="small">E.&amp;O.E. &nbsp; Subject to {_e(s.city)} jurisdiction.</div>
<div style="text-align:right;margin-top:26px">For {_e(s.name)}<br><br>Auth. Signatory</div>
</div></body></html>"""


TEMPLATES = {"A": template_a, "B": template_b, "C": template_c}


def build_html(inv: Invoice, rng: random.Random, template: str | None = None) -> tuple[str, Style]:
    t = template or rng.choices(list(TEMPLATES), weights=[4, 4, 2])[0]
    st = Style(rng, t)
    return TEMPLATES[t](inv, st), st


BOX_JS = """() => Array.from(document.querySelectorAll('[data-f]')).map(e => {
  const r = e.getBoundingClientRect(); return [e.dataset.f, r.left, r.top, r.right, r.bottom]; })"""


def render_png(page, html_doc: str, out_png: str, scale: float) -> dict[str, list[float]]:
    """Render with a Playwright page (device_scale_factor=scale). Returns field -> [x0,y0,x1,y1] in image pixels."""
    page.set_content(html_doc, wait_until="load")
    el = page.query_selector(".inv")
    el.screenshot(path=out_png)
    origin = el.bounding_box()
    boxes: dict[str, list[float]] = {}
    for key, x0, y0, x1, y1 in page.evaluate(BOX_JS):
        boxes.setdefault(key, [round((x0 - origin["x"]) * scale, 1), round((y0 - origin["y"]) * scale, 1),
                               round((x1 - origin["x"]) * scale, 1), round((y1 - origin["y"]) * scale, 1)])
    return boxes
