"""The demo: misreads planted in the example bills, and the small server behind the page.

    python tests/test_planted.py
"""
import json
import random
import re
import sys
import threading
import urllib.error
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.document import judge  # noqa: E402
from patram_trust.planted import _like, answer, candidates, equal, one_digit, outcome, plant, trial  # noqa: E402
from patram_trust.translate import with_hindi  # noqa: E402

EXAMPLES = json.loads((ROOT / "docs/demo/examples.json").read_text(encoding="utf-8"))
UNCHECKED = re.compile(r"HSN|number|date|name|description")          # no sum contains these


def many(job: tuple) -> tuple:
    x, both = job
    return x["title"], x["reading"]["kind"], both, trial(x["reading"], 150, both, seed=11)


def known_gap(x: dict, kind: str, both: bool) -> bool:
    """What is allowed to get through, and why."""
    if both and (kind == "receipt" or UNCHECKED.search(x["field"])):
        return True                        # no sum contains it; on receipts a quantity both readings agree on is accepted too
    if kind == "receipt" and x["field"].endswith("name"):
        return True                        # token probability decides names there, and a planted misread keeps the high one of the right name
    return kind != "receipt" and not UNCHECKED.search(x["field"]) and abs(float(x["misread"]) - float(x["printed"])) <= 1      # rounding


def main() -> None:
    assert _like("2,86,000.00", 236000) == "2,36,000.00" and _like("5", 7) == "7" and _like("40.79", 41.79) == "41.79" and _like("9", 12) == "12"
    assert equal("1X", 1.0) and equal(5, 5.0) and not equal("1X", "9X") and not equal("08-Apr-26", "08-Apr-25")

    with ProcessPoolExecutor(6) as pool:
        for title, kind, both, t in pool.map(many, [(x, b) for x in EXAMPLES for b in (False, True)]):
            print(f"{title}, {'both readings' if both else 'one reading'}: {t['corrected']} corrected, {t['held']} held, {len(t['through'])} through of {t['n']}")
            assert t["n"] == 150 and t["corrected"] + t["held"] + len(t["through"]) == 150
            wrong = [x for x in t["through"] if not known_gap(x, kind, both)]
            assert not wrong, wrong

    # Nothing changed means nothing changes; a change that cannot be made is refused, not ignored.
    for x in EXAMPLES:
        a = answer({"reading": x["reading"]})
        assert a["before"] == a["after"] == with_hindi(judge(x["reading"])) and a["can_change"]
        assert answer({"reading": x["reading"], "changes": [{"key": "no.such.field", "new": "1"}]})["refused"] == ["no.such.field"]
    # A misread in one of the two readings is Patram's: the bill is never blamed for it.
    rng = random.Random(5)
    for x in (x for x in EXAMPLES if x["reading"]["kind"] == "gst"):
        said = judge(x["reading"])
        for r in candidates(x["reading"], said) * 3:
            changed = plant(x["reading"], r["key"], one_digit(r["read"], rng))
            assert changed is None or set(judge(changed)["paper"]) <= set(said["paper"]), (x["id"], r["key"])
    invoice = next(x for x in EXAMPLES if x["id"] == "inv_0037")["reading"]
    before = json.dumps(invoice)
    changed = plant(invoice, "grand_total", "308471", both=True)
    assert outcome(judge(invoice), judge(changed), "grand_total") != "through" and json.dumps(invoice) == before, "the original stays as it was"
    assert plant(invoice, "grand_total", "abc") is None

    # The code packed for the browser is the code of this project.
    import zipfile
    with zipfile.ZipFile(ROOT / "docs/demo/code.zip") as z:
        for n in z.namelist():
            assert z.read(n).decode("utf-8") == (ROOT / n).read_text(encoding="utf-8"), f"{n} changed: run scripts/make_demo.py"
        assert "patram_trust/planted.py" in z.namelist()

    from scripts import demo
    server = demo.main(["--no-browser", "--port", "0"])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    home = f"http://127.0.0.1:{server.server_port}/"

    def get(path, body=None, **headers):
        try:
            with urllib.request.urlopen(urllib.request.Request(home + path, data=body, headers=headers), timeout=30) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    assert get("")[0] == 200 and json.loads(get("api/health")[1]) == {"reads": None} and len(json.loads(get("api/examples")[1])) == len(EXAMPLES)
    body = json.dumps({"reading": invoice, "changes": [{"key": "grand_total", "new": "308471"}]}).encode()
    assert json.loads(get("api/answer", body)[1])["outcomes"] == {"grand_total": "held"}
    assert get("api/answer", body, Origin="https://example.com")[0] == 403, "another website must not use the server"
    assert get("api/answer", b"{")[0] == 500 and get("api/read?name=a.png", b"x")[0] == 404 and get("../scripts/demo.py")[0] == 404
    server.shutdown()
    print("ok")


if __name__ == "__main__":
    main()
