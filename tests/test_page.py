"""The demo page as a judge meets it on a website: a real browser, only static files, and somebody's own bill read live. A stand-in answers for Patram's API: no key, no credits.

    python tests/test_page.py          # needs internet (Python for the browser) and Microsoft Edge or Google Chrome; about a minute
"""
import json
import random
import re
import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust import api  # noqa: E402
from scripts.smoke_test import invoice, right, stand_in  # noqa: E402

KEY = "test-key-of-nobody"


class Files(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def numbers() -> None:
    """The totals on the page are those of the README."""
    page, readme = ((ROOT / f).read_text(encoding="utf-8") for f in ("docs/demo/index.html", "README.md"))
    values, alone, ours, share = re.search(r"\| \*\*All\*\* \| \*\*([\d,]+)\*\* \| \*\*([\d,]+)\*\* \| \*\*(\d+)\*\* \| \*\*([\d.]+%)\*\*", readme).groups()
    said = re.search(r"Measured, not promised: [^<]+", page).group()
    assert all(x in said for x in (f"{alone} of {values}", f"{ours} wrong values", share)), said


def main() -> None:
    numbers()
    from playwright.sync_api import Error, sync_playwright
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Files, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    rng = random.Random(27)
    bills = {"photo": invoice(rng), "pdf-1": invoice(rng), "pdf-2": invoice(rng)}
    reader, asked, elsewhere = stand_in(bills, rng), [], []

    class Any:          # the stand-in looks only at the size of the picture
        size = (100, 100)

    def patram(route):
        r = route.request
        allow = {"access-control-allow-origin": "*", "access-control-allow-headers": "authorization,content-type"}
        if r.method == "OPTIONS":
            return route.fulfill(status=200, headers=allow)
        if r.headers.get("authorization") != f"Bearer {KEY}":
            return route.fulfill(status=401, headers=allow, body='{"error":{"message":"Authentication Error"}}')
        body = json.loads(r.post_data)
        picture, words = body["messages"][0]["content"]
        assert picture["image_url"]["url"].startswith("data:image/") and body["model"] == api.MODEL and body["temperature"] == 0
        asked.append(words["text"])
        said = reader(Any, words["text"], body["max_tokens"])["text"]
        route.fulfill(status=200, headers=allow, content_type="application/json", body=json.dumps({"choices": [{"message": {"content": said}, "finish_reason": "stop"}]}))

    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = None
        for channel in ("msedge", "chrome"):
            try:
                browser = browser or p.chromium.launch(channel=channel)
            except Error:
                pass
        if not browser:
            print("NOT TESTED: no Edge or Chrome here\nok")
            return
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.on("request", lambda r: elsewhere.append(r.url) if not r.url.startswith(("http://127.0.0.1", "https://cdn.jsdelivr.net/", "data:", "blob:", api.URL)) else None)
        context.route(api.URL, patram)
        page = context.new_page()
        broken = []
        page.on("pageerror", lambda e: broken.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/docs/demo/index.html")
        ready = lambda: page.wait_for_function("latest && !document.getElementById('busy').textContent && !document.getElementById('result').hidden", timeout=90_000)  # noqa: E731
        ready()
        text = lambda sel: page.locator(sel).inner_text()  # noqa: E731
        assert page.locator("#again").is_hidden(), "recomputing needs the server"

        # the tour
        page.click("#steps button:nth-child(1)")
        page.wait_for_function("now.id === 'inv_0037' && latest?.after.rows.length && !document.getElementById('result').hidden")
        first = text("#rows tr:nth-child(1)")
        assert "misread by Patram" in first and "corrected to" in first, first
        page.click("#steps button:nth-child(2)")
        page.wait_for_function("Object.keys(latest?.outcomes || {}).length === 1")
        assert re.search("caught|got through", text("#rows tr:nth-child(1)"))
        page.click("#steps button:nth-child(3)")
        page.wait_for_function("now.id === 'fresh_misprint-line-04' && document.querySelector('#paper b')")
        page.click("#steps button:nth-child(4)")                      # door 3: orders to an AI reader on the page
        page.wait_for_function("now.id === 'hidden-plain-06' && /orders to an AI reader/.test(document.getElementById('odd').textContent)")
        page.click("#steps button:nth-child(5)")                      # door 3: the box for the GST portal's answer opens
        page.wait_for_function("now.id === 'inv_0037' && document.querySelector('#portal details')?.open")
        page.click("#steps button:nth-child(6)")                      # door 4: 1,000 too much typed into the total
        page.wait_for_function("mode === 'save' && state?.problems.length && document.getElementById('xlsx').disabled")
        assert "grand total" in text("#wrong") and "typed by you" in text("#rows"), text("#wrong")
        page.evaluate("mine(now).settled = {}")
        page.click("#steps button:nth-child(7)")
        page.wait_for_function("/What got through/.test(document.getElementById('played').textContent)", timeout=60_000)
        assert len(page.locator("#steps button").all()) == 8
        print("  step 7:", text("#played").replace("\n", " "))

        # the seller, compared with what a person copied from the GST portal (made up here: the portal is not opened)
        page.click("#steps button:nth-child(1)")
        page.wait_for_function("now.id === 'inv_0037' && latest && !document.getElementById('busy').textContent")
        page.click("#t-save")
        page.wait_for_function("mode === 'save' && state && !document.getElementById('busy').textContent")
        seller = page.evaluate("Object.fromEntries(state.rows.filter(r => r.key.startsWith('seller')).map(r => [r.key, r.value]))")
        answer = lambda name, status="Active": (f"GSTIN/UIN\n{seller['seller_gstin']}\nLegal Name of Business\n{name}\nTrade Name\n{name}\n"  # noqa: E731
                                                f"Effective Date of registration\n01/07/2017\nGSTIN / UIN  Status\n{status}\nTaxpayer Type\nRegular\n")
        page.locator("#portal details:not([open]) summary").click() if page.locator("#portal details:not([open])").count() else None      # the tour may have opened it already
        assert seller["seller_gstin"] in text("#portal code") and page.locator("#portal a").get_attribute("href").startswith("https://services.gst.gov.in/")
        for pasted, said, known in ((answer("SOMEBODY ELSE AND SONS"), "Does not agree", False), (answer(seller["seller_name"], "Cancelled suo-moto"), "cancelled", False),
                                    ("nothing useful", "does not read like", False), (answer(seller["seller_name"].upper()), "Agrees", True)):
            page.fill("#pasted", pasted)
            page.click("#compare")
            page.wait_for_function(f"document.getElementById('portal-said').textContent.includes({json.dumps(said)})")
            assert page.locator("#remember").count() == known, (said, text("#portal-said"))
        page.click("#remember")
        page.wait_for_function("(memory.parties || []).some(p => p.from === 'portal') && !document.getElementById('busy').textContent")
        assert "Forget all" in text("#known") and json.loads(page.evaluate("localStorage.getItem('patram-memory')"))["parties"][0]["gstin"] == seller["seller_gstin"]
        page.locator("#portal").screenshot(path=str(ROOT / "outputs/portal_box.png")) if (ROOT / "outputs").is_dir() else None
        page.evaluate("memory = {}; localStorage.removeItem('patram-memory')")
        print("  GST portal:", text("#portal-said").replace("\n", " ")[:160])

        # a bill of one's own: no key, a wrong key, a photo, a PDF
        photo, pdf = Path(tmp) / "my bill (1).png", Path(tmp) / "two pages.pdf"
        bills["photo"]["image"].rotate(3, expand=True, fillcolor="white").save(photo)
        bills["pdf-1"]["image"].save(pdf, save_all=True, append_images=[bills["pdf-2"]["image"]], resolution=110)
        page.click("#steps button:nth-child(8)")
        page.set_input_files("#file", str(photo))
        page.click("#go")
        assert "key first" in text("#reading")
        over = lambda: page.wait_for_function("!document.getElementById('go').disabled", timeout=120_000)  # noqa: E731
        page.fill("#key", "wrong")
        page.click("#go")
        over()
        assert "401" in text("#reading") and "Check the API key" in text("#reading") and "wrong" not in text("#reading"), text("#reading")
        page.fill("#key", KEY)
        for file, names in ((photo, ["photo"]), (pdf, ["pdf-1", "pdf-2"])):
            before, count = page.evaluate("examples.length"), len(asked)
            page.set_input_files("#file", str(file))
            page.click("#go")
            over()
            assert "Read in" in text("#reading"), text("#reading")
            ready()
            assert page.evaluate("examples.length") == before + len(names)
            for n, name in enumerate(names):
                x = page.evaluate(f"examples[{before + n}].reading")
                assert x["kind"] == "gst", x["kind"]
                from patram_trust.document import judge
                truth, rows = bills[name]["truth"], {r["key"]: r for r in judge(x)["rows"]}
                taken = [k for k in truth if truth[k] not in (None, 0) and k in rows and rows[k]["decision"] == "accept"]
                # pdf-2 is read with a total one paisa off (1,20,008.26 for 1,20,008.25); the sums allow that as rounding, the second reading must not.
                assert len(taken) >= 8 and all(right("gst", k, rows[k]["value"], truth[k]) for k in taken), (name, len(taken), [k for k in taken if not right("gst", k, rows[k]["value"], truth[k])])
            print(f"  {file.name}: {len(asked) - count} questions, {text('#reading')}")
        assert "accepted" in text("#ours")

        kept = page.evaluate("JSON.stringify([{...localStorage}, {...sessionStorage}, document.cookie, location.href, examples])")
        assert KEY not in kept, "the key is saved somewhere"
        blocked = page.evaluate("fetch('https://example.com/').then(() => 'sent', () => 'blocked')")
        assert blocked == "blocked" and not [u for u in elsewhere if "example.com" not in u], elsewhere

        page.click("#lang")
        assert "1. गलती" in text("#steps")
        page.click("#lang")
        for width in (375, 768, 1600):
            page.set_viewport_size({"width": width, "height": 800})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"wider than a screen of {width}"
            if len(sys.argv) > 1:
                page.evaluate("scrollTo(0, 0)")
                page.screenshot(path=f"{sys.argv[1]}/page_{width}.png")
        assert not broken, broken
        browser.close()
    server.shutdown()
    print("ok")


if __name__ == "__main__":
    main()
