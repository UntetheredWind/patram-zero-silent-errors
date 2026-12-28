"""Settling and saving a bill, and Patram's API in place of a GPU (against a stand-in server; the real one is not called). No GPU, no internet.

    python tests/test_finish.py
"""
import base64
import io
import json
import random
import re
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from patram_trust import api  # noqa: E402
from patram_trust.finish import BY, finish, is_number, problems, settle  # noqa: E402
from patram_trust.planted import answer, one_digit  # noqa: E402
from patram_trust.translate import with_hindi  # noqa: E402

EXAMPLES = {x["id"]: x["reading"] for x in json.loads((ROOT / "docs/demo/examples.json").read_text(encoding="utf-8"))}


def run(name: str, settled=None, **more) -> dict:
    return finish({"bills": [{"name": name, "reading": EXAMPLES[name], "settled": settled or {}}], **more})


def cells(data: str) -> dict[str, list[list]]:
    """The workbook read back with nothing but an XML parser."""
    z, ns = zipfile.ZipFile(io.BytesIO(base64.b64decode(data))), "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    assert z.testzip() is None
    names = [s.get("name") for s in ElementTree.fromstring(z.read("xl/workbook.xml")).iter(f"{ns}sheet")]
    out = {}
    for i, n in enumerate(names, 1):
        assert b"<f>" not in z.read(f"xl/worksheets/sheet{i}.xml"), "no formula, ever"
        out[n] = [["".join(c.itertext()) for c in r] for r in ElementTree.fromstring(z.read(f"xl/worksheets/sheet{i}.xml")).iter(f"{ns}row")]
    return out


def saving() -> None:
    for name in EXAMPLES:
        b = run(name)["bills"][0]
        assert (not b["open"]) or "refused" in run(name, format="xlsx"), "nothing is saved while a value is open"
        confirmed = {k: next(r["read"] for r in b["rows"] if r["key"] == k) for k in b["open"]}
        r = run(name, confirmed, format="xlsx", insist=True)
        sheets = cells(r["file"]["data"])
        assert len(sheets["Who decided"]) == len(b["rows"]) + 1 and not r["bills"][0]["open"]
        assert sum(x[3] == BY["confirmed"] for x in sheets["Who decided"] if len(x) > 3) >= sum(v is not None and v != "" for v in confirmed.values()) - 1, name
        empty = run(name, dict.fromkeys(b["open"]), format="xlsx", insist=True)
        assert all(r["value"] is None for r in empty["bills"][0]["rows"] if r["by"] == "empty")
    both = finish({"bills": [{"name": n, "reading": EXAMPLES[n]} for n in ("inv_0037", "hidden-plain-06")], "format": "xlsx"})
    assert len(cells(both["file"]["data"])["Bills"]) == 3 and with_hindi(both) == answer({"finish": {"bills": [{"name": n, "reading": EXAMPLES[n]} for n in ("inv_0037", "hidden-plain-06")], "format": "xlsx"}})
    evil = cells(run("inv_0037", {"seller_name": '=HYPERLINK("x")&<b>\x07'}, format="xlsx")["file"]["data"])
    assert any('=HYPERLINK("x")&<b>' in x for x in evil["Bills"][1]), "text stays text"


def typing_slips() -> None:
    """A person changes one digit while settling a number or a GSTIN of a GST invoice, a slip or a receipt: do the final sums notice?"""
    rng, seen, missed, near = random.Random(3), 0, [], []
    for name, kind in (("inv_0037", "gst"), ("hidden-plain-06", "gst"), ("real_06", "slip"), ("validation-021", "receipt")):
        rows = settle(EXAMPLES[name], {})
        fine = {r["key"]: r["read"] for r in rows if r["by"] is None}
        if name == "real_06":                                         # Patram took the net weight for the bags: as read, the slip's sums do not hold; a person puts it right first
            assert problems(kind, settle(EXAMPLES[name], fine)), name
            fine |= {"net_weight_kg": 1300, "bag_weight_kg": 25}
        assert not problems(kind, settle(EXAMPLES[name], fine)), name
        for r in rows * 6:
            if r["by"] in ("checks", "repair") and r["value"] not in (None, 0) and (is_number(kind, r["key"]) or r["key"].endswith("gstin")):
                new = one_digit(r["value"], rng)
                seen += 1
                if not problems(kind, settle(EXAMPLES[name], fine | {r["key"]: new})):
                    off = abs(int(re.sub(r"\D", "", str(new)) or 0) - int(re.sub(r"\D", "", str(r["value"])) or 0))
                    (near if off == 1 and is_number(kind, r["key"]) else missed).append((name, r["key"]))          # one unit in the last digit is within the rounding the sums allow
    print(f"typing slips in numbers and GSTINs: {seen - len(missed) - len(near)} of {seen} noticed; within rounding: {sorted(set(near))}; the others: {sorted(set(missed))}")
    # On that receipt no sum contains a quantity (no price for one piece is printed) or the card payment (no change is printed).
    assert all(n == "validation-021" and (k.endswith("quantity") or k == "card_paid") for n, k in missed) and seen > 250
    assert run("inv_0037", {"grand_total": "abc"}, format="xlsx", insist=True)["refused"] == "One of the entries is not a number"
    assert "do not fit" in run("inv_0037", {"grand_total": "308471"}, format="xlsx")["refused"]
    r = next(r for r in run("inv_0037", {"grand_total": "₹ 3,08,971.00"})["bills"][0]["rows"] if r["key"] == "grand_total")
    assert r["by"] == "confirmed" and r["value"] == 308971


def to_tally() -> None:
    x = ElementTree.fromstring(base64.b64decode(run("inv_0037", format="tally")["file"]["data"]))
    v = x.find(".//VOUCHER")
    amounts = {e.findtext("LEDGERNAME"): float(e.findtext("AMOUNT")) for e in v.findall("ALLLEDGERENTRIES.LIST")}
    assert abs(sum(amounts.values())) < 0.001 and amounts["Indus Services"] == 308971 and amounts["Purchase"] == -261840 and amounts["Round Off"] == 0.2
    assert v.findtext("DATE") == "20260408" and v.findtext("REFERENCE") == "IS/26-27/503"
    assert all((e.findtext("ISDEEMEDPOSITIVE") == "Yes") == (float(e.findtext("AMOUNT")) < 0) for e in v.findall("ALLLEDGERENTRIES.LIST"))
    hindi = {r["key"]: r["read"] for r in run("hi-0007")["bills"][0]["rows"] if r["by"] is None}
    assert "credit note" in run("hi-0007", hindi, format="tally", insist=True)["refused"]
    assert "Only GST" in run("real_06", dict.fromkeys(run("real_06")["bills"][0]["open"]), format="tally")["refused"]
    assert "add up" in run("inv_0037", {"grand_total": 308471}, format="tally", insist=True)["refused"] and "date" in run("inv_0037", {"invoice_date": None}, format="tally")["refused"]


def the_api() -> None:
    got, plan = [], []

    class Server(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            got.append((self.headers["Authorization"], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            status, body = plan.pop(0)
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())
    server = HTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    waits, page = [], Image.new("RGB", (40, 30), "white")
    new = lambda: api.reader("secret-1", f"http://127.0.0.1:{server.server_port}/v1", wait=waits.append)  # noqa: E731
    reply = lambda text, steps=None, why="stop": {"choices": [{"message": {"content": text}, "finish_reason": why, "logprobs": {"content": [{"token": t, "logprob": p} for t, p in steps]} if steps else None}]}  # noqa: E731

    plan[:] = [(429, {"error": "slow down"}), (200, reply('{"a": 1}', [('{"a"', -0.1), (": 1}", -0.2)]))]
    r = new()(page, "read", 50)
    assert r["tokens"] == ['{"a"', ": 1}"] and r["logprobs"] == [-0.1, -0.2] and not r["truncated"] and waits == [20]
    auth, body = got[-1]
    sent = body["messages"][0]["content"]
    assert auth == "Bearer secret-1" and body["temperature"] == 0 and body["max_tokens"] == 50 and body["logprobs"] and sent[1]["text"] == "read"
    assert Image.open(io.BytesIO(base64.b64decode(sent[0]["image_url"]["url"].split(",")[1]))).size == (40, 30)
    plan[:] = [(400, {"error": "logprobs is not supported"}), (200, reply("x", why="length")), (200, reply("y"))]
    ask = new()
    r = ask(page, "read", 5)
    assert r["truncated"] and r["tokens"] == ["x"] and r["logprobs"] == [api.UNSURE], "no probabilities: nothing counts as sure"
    ask(page, "again", 5)
    assert "logprobs" not in got[-1][1]
    plan[:] = [(401, {"error": "bad key secret-1"})]
    try:
        new()(page, "read", 5)
        raise SystemExit("a refused key must be an error")
    except RuntimeError as e:
        assert "401" in str(e) and "secret-1" not in str(e)
    server.shutdown()
    assert not re.search(r"\.env", "".join(x for x in (ROOT / ".gitignore").read_text().splitlines() if x.startswith("!"))) and ".env" in (ROOT / ".gitignore").read_text().splitlines()


def main() -> None:
    saving()
    typing_slips()
    to_tally()
    the_api()
    print("ok")


if __name__ == "__main__":
    main()
