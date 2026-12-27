"""Record the demo for the video: clicks through the real page at speaking pace. No sound; you add your voice.

    python scripts/record_demo.py --bill photo.jpg          # with a live reading through the Patram API (needs a key)
    python scripts/record_demo.py                           # without that scene

Writes to outputs/video/: demo.mp4 (silent, 1920 x 1080), voice.md (what to say, and when) and demo.srt (subtitles). Needs Microsoft Edge or Google Chrome.
Everything on screen is real: the page, the checks, the output of evaluate.py. Only the waiting for the API is cut, and the picture says so.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import html
import os
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from playwright.async_api import async_playwright  # noqa: E402

OUT, SIZE, PACE = ROOT / "outputs/video", (1440, 810), 2.15          # words a second
POINTER = """addEventListener('DOMContentLoaded', () => {
  const p = document.createElement('div'); p.id = 'pointer';
  p.innerHTML = '<svg width="26" height="32" viewBox="0 0 26 32"><path d="M2 2v24l6-6 4 10 5-2-4-9h9z" fill="#111" stroke="#fff" stroke-width="2"/></svg>';
  p.style.cssText = 'position:fixed;left:700px;top:420px;z-index:99;pointer-events:none'; document.body.append(p);
  addEventListener('mousemove', e => { p.style.left = e.clientX - 2 + 'px'; p.style.top = e.clientY - 2 + 'px'; }, true);
  addEventListener('mousedown', () => p.animate([{transform: 'scale(1)'}, {transform: 'scale(.75)'}, {transform: 'scale(1)'}], 220), true);
});"""


class Film:
    """Frames of the page with their time in the film. Time spent in `cut()` is not in it."""

    pace = PACE

    def __init__(self, page, session):
        self.page, self.session, self.frames, self.off, self.gone, self.spoken = page, session, [], False, 0.0, []
        self.at = (700.0, 420.0)

    async def roll(self) -> None:
        async def frame(e):
            if not self.off:
                self.frames.append((time.time() - self.start - self.gone, base64.b64decode(e["data"])))
            await self.session.send("Page.screencastFrameAck", {"sessionId": e["sessionId"]})
        self.start = time.time()
        self.session.on("Page.screencastFrame", lambda e: asyncio.ensure_future(frame(e)))
        await self.session.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": 1920, "maxHeight": 1080})

    def now(self) -> float:
        return time.time() - self.start - self.gone

    async def cut(self, wait) -> float:
        self.off, begin = True, time.time()
        await wait
        self.gone += time.time() - begin
        self.off = False
        return time.time() - begin

    async def go(self, target, click: bool = True, dx: float = 0.5) -> None:
        box = await target.bounding_box()
        x, y = box["x"] + box["width"] * dx, box["y"] + min(box["height"] / 2, 60)
        (a, b), n = self.at, 28
        for i in range(1, n + 1):
            t = i / n
            t = t * t * (3 - 2 * t)
            await self.page.mouse.move(a + (x - a) * t, b + (y - b) * t)
            await asyncio.sleep(0.018)
        self.at = (x, y)
        if click:
            await asyncio.sleep(0.15)
            await self.page.mouse.click(x, y)

    async def say(self, text: str, *moves) -> None:
        """One scene: the moves start at once, and the scene lasts as long as it takes to say the text."""
        begin = self.now()
        for m in moves:
            await m() if callable(m) else await asyncio.sleep(m)
        text = text() if callable(text) else text
        end = begin + len(text.split()) / self.pace + 1.0
        while self.now() < end:
            await asyncio.sleep(0.05)
        self.spoken.append((begin, self.now(), text))


async def act(film: Film, home: str, bill: Path | None, table: str, team: str, repo: str) -> None:
    page = film.page
    pick = lambda title: page.locator("#pick button", has_text=title).first  # noqa: E731
    find = page.locator
    settled = lambda: page.wait_for_function("document.getElementById('busy').textContent === '' && !document.getElementById('result').hidden")  # noqa: E731

    async def look(selector: str, block: str = "center"):
        await page.evaluate("([s, b]) => document.querySelector(s).scrollIntoView({behavior: 'smooth', block: b})", [selector, block])
        await asyncio.sleep(0.7)

    async def top():
        await page.evaluate("scrollTo({top: 0, behavior: 'smooth'})")
        await asyncio.sleep(0.6)

    def ring(selector: str, on: bool = True):
        return page.evaluate("([s, on]) => document.querySelectorAll(s).forEach(e => { e.style.outline = on ? '3px solid #d9480f' : ''; e.style.outlineOffset = '3px'; })", [selector, on])

    async def open_bill(title: str):
        await ring("#played", False)
        await top()
        await pick(title).evaluate("e => e.scrollIntoView({behavior: 'smooth', block: 'nearest', inline: 'center'})")          # the row of bills is wider than the page
        await asyncio.sleep(0.5)
        await film.go(pick(title))
        await settled()
        assert await pick(title).get_attribute("aria-pressed") == "true", f"{title} is not open"

    # off camera: the page is loaded, and the supplier's bill is finished, as on another day
    await page.goto(home)
    await settled()
    await pick("A bill to remember").click()
    await settled()
    await find("#xlsx").click()
    await page.wait_for_function("document.getElementById('saved').textContent !== ''")
    await pick("An ordinary invoice").click()
    await settled()
    await page.mouse.move(*film.at)
    await asyncio.sleep(0.5)
    await film.roll()

    await film.say("This is an ordinary GST invoice. Patram 1.5 read 36 values from it. One of them is wrong. Nothing tells you that, or which one. In a shop, that number goes straight into the books.",
                   3.5, lambda: film.go(find("#plain"), False), lambda: ring(".two .box:first-child"), 5, lambda: ring(".two .box:first-child", False))
    await film.say("Our checks find it. Patram read 88,080. But 14 times 5,220 is 73,080, the totals agree, and Patram's second reading shows it too. So it is corrected, with the reason next to it.",
                   lambda: film.go(find("#t-fool")), 0.8, lambda: look("#rows tr"), lambda: ring("#rows tr:first-child"), lambda: film.go(find("#rows tr").first, False, 0.75), 7, lambda: ring("#rows tr:first-child", False))
    played = {}

    async def hundred():
        await film.go(find("#many"))
        await page.wait_for_selector("#played .key b", timeout=60000)
        played["n"] = [int(x.split()[0]) for x in await find("#played .key b").all_inner_texts()]
        await ring("#played")

    await film.say(lambda: "Let us try to fool it. I change one digit, as if Patram had misread it. Caught. Now a hundred times: {} corrected, {} held for a person, {} got through.".format(*played["n"][:2], played["n"][2] or "none"),
                   lambda: look(".tabs"), 1.2, lambda: film.go(find("#one")), 4.2, hundred)
    await film.say("Sometimes the reader is right and the bill is wrong. 283 times 1,000 is not 2 lakh 86 thousand. A language model may quietly repair that. We tell you to dispute the bill.",
                   lambda: open_bill("The bill itself is wrong"), lambda: ring("#paper .paper"), lambda: film.go(find("#paper .paper").first, False, 0.3))
    if bill:
        got = {}

        async def live():
            await top()
            await film.go(pick("Your own bill"), False)
            await page.set_input_files("input[type=file]", str(bill))
            await asyncio.sleep(3)
            got["s"] = 3 + await film.cut(page.wait_for_function("document.getElementById('busy').textContent === '' || /failed/i.test(document.getElementById('busy').textContent)", timeout=300000))
            assert await find("#busy").inner_text() == "", await find("#busy").inner_text()
            await page.evaluate("""s => { const d = document.createElement('div'); d.id = 'cutnote'; d.textContent = `Read live in ${s} seconds. The wait is cut here.`;
                d.style.cssText = 'position:fixed;bottom:22px;left:50%;transform:translateX(-50%);background:#1c1b1a;color:#fff;padding:9px 18px;border-radius:8px;font-size:17px;z-index:50'; document.body.append(d); }""", round(got["s"]))
            got["text"] = await find("#ours").inner_text()
            await film.go(find("#ours"), False)
            await ring(".two .box:last-child")

        await film.say(lambda: f"Now a bill from outside the demo. Patram reads it live, through BharatGen's API, so no GPU is needed. {got['text'].replace(',', ' and').replace('0 to check', 'none to check')}.", 1.5, live, 3)
        await page.evaluate("document.getElementById('cutnote').remove()")
    known = find(".fix button", has_text="Known:")

    async def settle_rest():
        while await find("#rows tr.open .fix button").count() and not await find("#wrong input").count():
            await page.evaluate("document.querySelector('#rows tr.open .fix button').click()")
            await settled()
            await asyncio.sleep(0.35)

    await film.say("This photo is badly blurred. But the supplier is known from an earlier bill, so its GSTIN is one click. And look: this bill was saved before, so do not pay it twice. The reasons come in Hindi too. Then it goes to Excel.",
                   lambda: open_bill("Badly blurred"), lambda: film.go(find("#t-save")), settled, lambda: look(".tabs", "start"), 0.6, lambda: film.go(known.first), settled, 0.8, lambda: film.go(known.first), settled, 0.4, settle_rest,
                   lambda: ring("#wrong li"), lambda: film.go(find("#wrong li"), False, 0.3), 2.2, lambda: page.evaluate("document.getElementById('lang').click()"), 3.2,
                   lambda: film.go(find("#wrong input")), 0.4, lambda: film.go(find("#xlsx")), 1.0)
    await page.evaluate("document.getElementById('lang').click()")

    sheet = lambda body: f"<!doctype html><meta charset=utf-8><style>body{{margin:0;height:100vh;box-sizing:border-box;font-family:system-ui,'Segoe UI'}}</style>{body}"  # noqa: E731
    pointer = POINTER.replace("addEventListener('DOMContentLoaded', () => {", "(() => {", 1).rstrip(";").removesuffix("})") + "})();"
    await page.set_content(sheet(f"<body style='background:#14171c;color:#dfe3e8;padding:60px 60px'><pre style='font:17px/1.9 Consolas,monospace;margin:0;white-space:pre-wrap'>{table}</pre>"))
    await page.evaluate(pointer)
    await film.say("Does it work beyond a demo? We froze our rules before Patram read each test, and scored once. On 24,000 values, Patram alone gave 1,054 wrong ones without a warning. 185 got past us. "
                   "With the final rules, on 84 invoices we did not make: 88 wrong, and none got past us. One command recomputes this in seconds.", 8, lambda: ring("#all"), 6, lambda: ring("#all", False), lambda: ring("#new"))
    await page.goto(home)
    await settled()

    async def code():
        row = find("#rows tr", has=page.locator("input[aria-label='line 2, HSN']")).first
        await row.evaluate("e => { e.scrollIntoView({behavior: 'smooth', block: 'center'}); e.style.outline = '3px solid #d9480f'; }")
        await asyncio.sleep(0.8)
        await film.go(row, False, 0.35)

    await film.say("This one got past us at first: an HSN code, misread the same way twice. No sum contains it. We list all 185, each with its cause.",
                   lambda: open_bill("One that got past us"), code)
    lines = "".join(f"<div style='font-size:22px;color:#5d5a55;margin-top:10px'>{html.escape(x)}</div>" for x in (team, repo) if x)
    await page.set_content(sheet("<body style='background:#f6f4ef;display:grid;place-content:center;text-align:center;color:#1c1b1a'><h1 style='font-size:64px;margin:0'>Zero silent errors</h1>"
                                 f"<p style='font-size:28px;margin:18px 0 26px'>Patram reads. The bill checks.<br>A person looks only where it matters.</p>{lines}"))
    await film.say("We also told Patram to mark what it was unsure of. It marked 3 of 111 wrong values. So do not ask the model if it is right. Let the bill prove it. "
                   "Patram reads. The bill checks. A person looks only where it matters.")


JOIN = """async ([frames, end]) => {
  const c = Object.assign(document.createElement('canvas'), {width: 1920, height: 1080}); document.body.append(c); const g = c.getContext('2d', {alpha: false});
  const get = async i => createImageBitmap(await (await fetch(i + '.jpg')).blob());
  const type = ['video/mp4;codecs=avc1.640028', 'video/mp4', 'video/webm;codecs=vp9'].find(t => MediaRecorder.isTypeSupported(t));
  g.drawImage(await get(0), 0, 0, 1920, 1080);
  const rec = new MediaRecorder(c.captureStream(30), {mimeType: type, videoBitsPerSecond: 9e6}), parts = []; rec.ondataavailable = e => parts.push(e.data);
  const ahead = new Map(); let last = 0; rec.start(1000); const t0 = performance.now();
  await new Promise(done => { const timer = setInterval(() => {
    const t = (performance.now() - t0) / 1000; let i = last; while (i + 1 < frames.length && frames[i + 1] <= t) i++;
    for (let j = i; j < Math.min(i + 12, frames.length); j++) if (!ahead.has(j)) { ahead.set(j, null); get(j).then(b => ahead.set(j, b)); }
    const b = ahead.get(i); if (b) { g.drawImage(b, 0, 0, 1920, 1080); for (const k of [...ahead.keys()]) if (k < i) { ahead.get(k)?.close(); ahead.delete(k); } last = i; }
    if (t > end + 0.3) { clearInterval(timer); done(); } }, 15); });
  await new Promise(done => { rec.onstop = done; rec.stop(); });
  const blob = new Blob(parts, {type}); const a = Object.assign(document.createElement('a'), {href: URL.createObjectURL(blob), download: type.includes('mp4') ? 'demo.mp4' : 'demo.webm'}); a.click(); return type; }"""


async def browser(p):
    for channel in ("msedge", "chrome"):
        try:
            return await p.chromium.launch(channel=channel, args=["--disable-background-timer-throttling"])
        except Exception:  # noqa: BLE001
            continue
    sys.exit("This needs Microsoft Edge or Google Chrome.")


async def record(home: str, a, table: str) -> Film:
    async with async_playwright() as p:
        b = await browser(p)
        page = await b.new_page(viewport={"width": SIZE[0], "height": SIZE[1]}, device_scale_factor=1920 / SIZE[0])
        await page.add_init_script(POINTER)
        film = Film(page, await page.context.new_cdp_session(page))
        await act(film, home, a.bill, table, a.team, a.repo)
        await film.session.send("Page.stopScreencast")
        await b.close()
    return film


async def join(film: Film) -> Path:
    """The frames as one film, in real time, by the browser's own encoder."""
    shots = OUT / "frames"
    shots.mkdir(parents=True, exist_ok=True)
    for old in shots.glob("*.jpg"):
        old.unlink()
    for i, (_, data) in enumerate(film.frames):
        (shots / f"{i}.jpg").write_bytes(data)

    class Quiet(SimpleHTTPRequestHandler):
        def __init__(self, *x, **k):
            super().__init__(*x, directory=str(shots), **k)

        def log_message(self, *x):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    async with async_playwright() as p:
        b = await browser(p)
        page = await b.new_page(viewport={"width": 1920, "height": 1080})
        page.set_default_timeout(0)
        await page.goto(f"http://127.0.0.1:{server.server_port}/")
        async with page.expect_download(timeout=0) as d:
            await page.evaluate(JOIN, [[round(t, 3) for t, _ in film.frames], round(film.spoken[-1][1], 3)])
        got = await d.value
        path = OUT / got.suggested_filename
        await got.save_as(path)
        await b.close()
    server.shutdown()
    return path


def texts(film: Film) -> None:
    clock = lambda t: f"{int(t // 60)}:{int(t % 60):02}"  # noqa: E731
    stamp = lambda t: f"{int(t // 3600):02}:{int(t % 3600 // 60):02}:{int(t % 60):02},{int(t % 1 * 1000):03}"  # noqa: E731
    say = ["# What to say\n", "Play demo.mp4 without sound and read along. The numbers are the ones in this recording.\n", "| From | Say |", "|---|---|"] + [f"| {clock(a)} | {t} |" for a, _, t in film.spoken]
    (OUT / "voice.md").write_text("\n".join(say) + f"\n\nEnds at {clock(film.spoken[-1][1])}. The limit is 3:00.\n", encoding="utf-8")
    out, n = [], 0
    for a, b, t in film.spoken:                                     # subtitles of at most 12 words
        words, step = t.split(), 12
        for i in range(0, len(words), step):
            n += 1
            x, y = (a + (b - a - 0.6) * k / len(words) for k in (i, min(i + step, len(words))))
            out.append(f"{n}\n{stamp(x)} --> {stamp(y)}\n{' '.join(words[i:i + step])}\n")
    (OUT / "demo.srt").write_text("\n".join(out), encoding="utf-8")


def real_output() -> str:
    """The first table of evaluate.py --check, as it was just printed."""
    r = subprocess.run([sys.executable, "scripts/evaluate.py", "--check"], cwd=ROOT, capture_output=True, encoding="utf-8", env=os.environ | {"PYTHONUTF8": "1"})
    if r.returncode:
        sys.exit("evaluate.py --check does not reproduce the published numbers")
    lines = r.stdout.splitlines()
    rows = [[c.strip().replace("**", "") for c in x.strip("|").split("|")] for x in lines if x.startswith("|")][:12]
    rows = [r for r in rows if not set("".join(r)) <= {"-"}]
    rows[0] = ["test, scored once with frozen rules", "", "values", "wrong, Patram alone", "wrong, with our checks", "accepted", "right"]
    keep = [[r[0][:62], *r[2:]] for r in rows]
    wide = [max(len(r[i]) for r in keep) for i in range(len(keep[0]))]
    text = []
    for r in keep:
        line = html.escape("  ".join(c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(r, wide))))
        text.append(f"<span id=all>{line}</span>" if r[0] == "All" else f"<span id=new>{line}</span>" if r[0].startswith("100 new") else line)
    return "<b style='color:#7ee787'>&gt; python scripts/evaluate.py --check</b>\n\n" + "\n".join(text) + f"\n\n{html.escape(lines[-1])}"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bill", type=Path, help="a synthetic bill to read live; it is sent to BharatGen's API")
    ap.add_argument("--pace", type=float, default=PACE, help="words a second")
    ap.add_argument("--team", default="")
    ap.add_argument("--repo", default="")
    a = ap.parse_args()
    Film.pace = a.pace
    OUT.mkdir(parents=True, exist_ok=True)
    from scripts import demo
    server = demo.main(["--no-browser", "--port", "0"] + (["--api"] if a.bill else []))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    film = asyncio.run(record(f"http://127.0.0.1:{server.server_port}/", a, real_output()))
    server.shutdown()
    texts(film)
    print(f"{len(film.frames)} frames, {film.spoken[-1][1]:.0f} s; now joining them, which takes as long again", flush=True)
    path = asyncio.run(join(film))
    print(f"{path.relative_to(ROOT)}, {path.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
