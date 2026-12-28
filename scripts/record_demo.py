"""Record the demo for the video: clicks through the eight-step tour on the real page at speaking pace.

    python scripts/record_demo.py                           # silent, you add your voice; step 8 only shows the form
    python scripts/record_demo.py --bill photo.jpg          # step 8 reads this bill live through the Patram API (needs a key)
    uv run --isolated --no-project --python 3.12 --with kokoro --with pip --with "torch==2.8.*" --with playwright --with numpy --with pillow \
        --with opencv-python-headless python -u scripts/record_demo.py --voice          # Kokoro speaks it, and each scene lasts as long as its line

Writes to outputs/video/: demo.mp4 (1920 x 1080), voice.md (what to say, and when) and demo.srt (subtitles). With --voice demo.mp4 has the voice
and demo_silent.mp4 is the picture alone; this needs ffmpeg. Needs Microsoft Edge or Google Chrome.
Everything on screen is real: the page, the checks, the output of evaluate.py. Only the waiting for the API is cut, and the picture says so.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import html
import os
import re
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
AFTER, LIMIT = 0.45, 178.0          # with --voice: seconds a scene stays after its line; the film may not be longer (the hackathon allows 3:00)
PORTAL = "The GSTIN/UIN that you have entered is invalid. Please enter a valid GSTIN/UIN."          # the real portal's words for our made-up number
POINTER = """addEventListener('DOMContentLoaded', () => {
  const p = document.createElement('div'); p.id = 'pointer';
  p.innerHTML = '<svg width="26" height="32" viewBox="0 0 26 32"><path d="M2 2v24l6-6 4 10 5-2-4-9h9z" fill="#111" stroke="#fff" stroke-width="2"/></svg>';
  p.style.cssText = 'position:fixed;left:700px;top:420px;z-index:99;pointer-events:none'; document.body.append(p);
  addEventListener('mousemove', e => { p.style.left = e.clientX - 2 + 'px'; p.style.top = e.clientY - 2 + 'px'; }, true);
  addEventListener('mousedown', () => p.animate([{transform: 'scale(1)'}, {transform: 'scale(.75)'}, {transform: 'scale(1)'}], 220), true);
});"""


class Film:
    """Frames of the page with their time in the film. Time spent in `cut()` is not in it."""

    pace, voice = PACE, None          # voice: speak() of scripts/voice_demo.py with --voice

    def __init__(self, page, session):
        self.page, self.session, self.frames, self.off, self.gone, self.spoken, self.voiced, self.cue = page, session, [], False, 0.0, [], [], None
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
        """One scene: the moves start at once, and the scene lasts as long as it takes to say the text.
        If a move clicks a button of the tour, the words start as the pointer sets off for it and not before: the voice does not run far ahead of the picture."""
        begin, self.cue = self.now(), None
        for m in moves:
            await m() if callable(m) else await asyncio.sleep(m)
        text = text() if callable(text) else text
        begin = self.cue if self.cue is not None else begin
        if self.voice:
            await asyncio.sleep(0.2)          # the last frames of the moves arrive before the cut
            marks: list = []
            sound = asyncio.ensure_future(asyncio.to_thread(self.voice, text, marks))
            await self.cut(sound)          # making the speech is not part of the film
            self.voiced.append((sound.result(), marks))
            end = max(self.now(), begin + marks[-1][1]) + AFTER
        else:
            end = begin + len(text.split()) / self.pace + 1.0
        while self.now() < end:
            await asyncio.sleep(0.05)
        self.spoken.append((begin, self.now(), text))


async def act(film: Film, home: str, bill: Path | None, table: str, team: str, repo: str) -> None:
    page = film.page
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

    async def step(n: int, shows: str):
        """Click button n of the tour and wait until the page shows what that step is there for; a step that does not get there stops the recording."""
        await ring("#played, #paper .paper, #odd .paper, #portal details, #portal-said li, #fool .sw, #wrong li, #rows tr", False)
        await page.evaluate("document.querySelector('#portal details')?.removeAttribute('open')")          # step 5's answer must not stay in the next steps' picture
        await top()
        button = find("#steps button").nth(n - 1)
        film.cue = film.now()          # the words start as the pointer sets off for the button
        await film.go(button)
        await page.wait_for_function(f"!document.getElementById('busy').textContent && ({shows})", timeout=60000)
        print(f"reached: {await button.inner_text()}", flush=True)
        await asyncio.sleep(0.8)

    counts = {}

    async def count():
        await page.wait_for_selector("#played .key b", timeout=60000)
        counts["n"] = [int(x.split()[0]) for x in await find("#played .key b").all_inner_texts()]
        await ring("#played")

    def counted() -> str:
        return "{} corrected, {} held for a person, {} got through.".format(*counts["n"][:2], counts["n"][2] or "none")

    # off camera: the page is loaded, on the ordinary invoice
    await page.goto(home)
    await settled()
    await find("#pick button", has_text="An ordinary invoice").click()
    await settled()
    await page.mouse.move(*film.at)
    await asyncio.sleep(0.5)
    await film.roll()

    await film.say("A wrong number can reach your books in four ways. Patram 1.5 read this invoice. One value is wrong, and nothing says so.",
                   2.5, lambda: film.go(find("#plain"), False), lambda: ring(".two .box:first-child"), 4, lambda: ring(".two .box:first-child", False))
    await film.say("First, Patram misreads. Here the sums did not fit, and another of Patram's own readings showed the right amount. So the number is corrected, and the page says so.",
                   lambda: step(1, "now.id === 'inv_0037' && mode === 'fool' && !document.getElementById('result').hidden"), lambda: look("#rows tr"),
                   lambda: ring("#rows tr:first-child"), lambda: film.go(find("#rows tr").first, False, 0.75))
    got = {}

    async def fooled():
        got["one"] = await page.evaluate("Object.values(latest.outcomes)[0]")
        await look("#rows tr")
        await ring("#rows tr:first-child")

    async def hundred():
        await look(".tabs", "start")
        await film.go(find("#many"))
        await count()

    told = {"corrected": "It is caught and corrected.", "held": "It is caught, and a person is asked.", "through": "This one got through."}
    await film.say(lambda: f"Now we do it by hand. One digit is changed, as if Patram had misread it. {told[got['one']]}",
                   lambda: step(2, "Object.keys(latest?.outcomes || {}).length === 1"), fooled)
    await film.say(lambda: f"Now a hundred misreads, one at a time. {counted()}", hundred)
    await film.say("Second, the bill itself is wrong. Patram read it right, but the printed sum does not work out. We correct nothing: that is between you and the seller. All 30 new misprinted bills were held back.",
                   lambda: step(3, "now.id === 'fresh_misprint-line-04' && document.querySelector('#paper b')"), lambda: look(".two", "start"),
                   lambda: ring("#paper .paper"), lambda: film.go(find("#paper .paper").first, False, 0.3))
    await film.say("Third, the paper is not what it seems. A line on this invoice gives orders to AI readers. Patram did not follow it, and the page warns you.",
                   lambda: step(4, "now.id === 'hidden-plain-06' && /orders to an AI reader/.test(document.getElementById('odd').textContent)"),
                   lambda: ring("#odd .paper"), lambda: film.go(find("#odd li").first, False, 0.3))
    await film.say("No sum can tell whether this GSTIN belongs to this seller. So you search the GST portal and paste its answer, and the page compares.",
                   lambda: step(5, "now.id === 'inv_0037' && document.querySelector('#portal details')?.open"),
                   lambda: ring("#portal details"), lambda: film.go(find("#pasted"), False))

    async def paste():
        await ring("#portal details", False)
        await film.go(find("#pasted"))
        await find("#pasted").fill(PORTAL)
        await film.go(find("#compare"))
        await page.wait_for_selector("#portal-said li", timeout=60000)
        warning = await find("#portal-said").inner_text()
        assert "this GSTIN is invalid" in warning, f"the page did not warn about the portal's answer: {warning}"
        await look("#portal-said")
        await ring("#portal-said li")

    await film.say("Tried on the real portal, it called our made-up number invalid, and the page warns.", paste)
    await film.say("Fourth, the person fixing it slips. Somebody typed too much into the total. The sums run again on what was typed, and the bill cannot be saved until someone has looked.",
                   lambda: step(6, "mode === 'save' && state?.problems.length && document.getElementById('xlsx').disabled"), lambda: look("#wrong"),
                   lambda: ring("#wrong li"), lambda: film.go(find("#wrong li").first, False, 0.3))
    await film.say("Now, what still gets past us. Patram reads every bill twice, and sometimes it makes the same mistake both times. We plant that here, a hundred times, one value at a time.",
                   lambda: step(7, "document.querySelector('#played .key b')"), lambda: look(".tabs", "start"), lambda: ring("#fool .sw"))
    await film.say(lambda: f"{counted()} Where no sum touches a value, like a date or a code, the mistake passes. That is why we do not claim zero.",
                   count, lambda: look("#played"))

    if not bill:
        await film.say("Last, your own bill. Add a Patram API key, and a photo or a PDF. Patram reads it live, with no GPU.",
                       lambda: step(8, "!document.getElementById('own').hidden"), lambda: ring("#own"), lambda: film.go(find("#go"), False))
    else:
        async def live():
            await step(8, "true")
            await page.evaluate("tab('save', false)")
            await page.set_input_files("#pick input[type=file]", str(bill))
            await asyncio.sleep(3)
            got["s"] = 3 + await film.cut(page.wait_for_function("document.getElementById('busy').textContent === '' || /failed/i.test(document.getElementById('busy').textContent)", timeout=300000))
            assert await find("#busy").inner_text() == "", await find("#busy").inner_text()
            await page.evaluate("""s => { const d = document.createElement('div'); d.id = 'cutnote'; d.textContent = `Read live in ${s} seconds. The wait is cut here.`;
                d.style.cssText = 'position:fixed;bottom:22px;left:50%;transform:translateX(-50%);background:#1c1b1a;color:#fff;padding:9px 18px;border-radius:8px;font-size:17px;z-index:50'; document.body.append(d); }""", round(got["s"]))
            got["text"] = await find("#ours").inner_text()
            await film.go(find("#ours"), False)
            await ring(".two .box:last-child")

        await film.say(lambda: f"Last, your own bill. Patram reads it live, through BharatGen's API, so no GPU is needed. {re.sub(r'\b0 to check', 'none to check', got['text'].replace(',', ' and'))}.", live, 3)
        await page.evaluate("document.getElementById('cutnote').remove()")

    sheet = lambda body: f"<!doctype html><meta charset=utf-8><style>body{{margin:0;height:100vh;box-sizing:border-box;font-family:system-ui,'Segoe UI'}}</style>{body}"  # noqa: E731
    pointer = POINTER.replace("addEventListener('DOMContentLoaded', () => {", "(() => {", 1).rstrip(";").removesuffix("})") + "})();"
    await page.set_content(sheet(f"<body style='background:#14171c;color:#dfe3e8;padding:60px 40px'><pre style='font:15px/1.9 Consolas,monospace;margin:0;white-space:pre-wrap'>{table}</pre>"))
    await page.evaluate(pointer)
    await film.say("These are the results. Ten tests. For each one we froze our rules before Patram read it, and scored once.")
    await film.say("In all, 23,832 values. Patram alone got 1,054 wrong, with no warning. Our checks stopped more than four in five of those: 185 still got through. "
                   "And 90.7% of all values needed no person.", lambda: ring("#all"))
    await film.say("On 84 invoices we did not make ourselves, none got past us.", lambda: ring("#all", False), lambda: ring("#new"))
    await film.say("One command recomputes every number here.", lambda: ring("#new", False), lambda: ring("#same"))
    card = lambda body: sheet(f"<body style='background:#f6f4ef;display:grid;place-content:center;text-align:center;color:#1c1b1a'>{body}")  # noqa: E731
    await page.set_content(card("<p style='font-size:30px;margin:0'>Asked to mark its own doubts, Patram marked</p><h1 style='font-size:150px;margin:20px 0'>3 of 111</h1>"
                                "<p style='font-size:30px;margin:0'>wrong values.</p>"))
    await film.say("One more number. Asked to mark its own doubts, Patram marked only 3 of 111 wrong values.")
    lines = "".join(f"<div style='font-size:22px;color:#5d5a55;margin-top:10px'>{html.escape(x)}</div>" for x in (team, repo) if x)
    await page.set_content(card("<h1 style='font-size:64px;margin:0'>Zero silent errors</h1>"
                                f"<p style='font-size:28px;margin:18px 0 26px'>Patram reads. The bill checks.<br>A person looks only where it matters.</p>{lines}"))
    await film.say("So let the bill prove it. Patram reads. The bill checks. A person looks only where it matters.")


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
    picture = "demo_silent.mp4" if film.voiced else "demo.mp4 without sound"
    say = ["# What to say\n", f"Play {picture} and read along. The numbers are the ones in this recording.\n", "| From | Say |", "|---|---|"] + [f"| {clock(a)} | {t} |" for a, _, t in film.spoken]
    (OUT / "voice.md").write_text("\n".join(say) + f"\n\nEnds at {clock(film.spoken[-1][1])}. The limit is 3:00.\n", encoding="utf-8")
    out, n = [], 0
    said = [(a + x, a + y, s) for (a, _, _), (_, marks) in zip(film.spoken, film.voiced) for x, y, s in marks]          # each sentence, when it is spoken
    for a, b, t in said or [(a, b - 0.6, t) for a, b, t in film.spoken]:          # subtitles of at most 12 words
        words, step = t.split(), 12
        for i in range(0, len(words), step):
            n += 1
            x, y = (a + (b - a) * k / len(words) for k in (i, min(i + step, len(words))))
            out.append(f"{n}\n{stamp(x)} --> {stamp(y)}\n{' '.join(words[i:i + step])}\n")
    (OUT / "demo.srt").write_text("\n".join(out), encoding="utf-8")


def real_output() -> str:
    """The first table of evaluate.py --check, as it was just printed."""
    r = subprocess.run([sys.executable, "scripts/evaluate.py", "--check"], cwd=ROOT, capture_output=True, encoding="utf-8", env=os.environ | {"PYTHONUTF8": "1"})
    if r.returncode:
        sys.exit("evaluate.py --check does not reproduce the published numbers")
    lines = r.stdout.splitlines()
    rows = [[c.strip().replace("**", "") for c in x.strip("|").split("|")] for x in lines if x.startswith("|")][:13]
    rows = [r for r in rows if not set("".join(r)) <= {"-"}]
    rows[0] = ["test, scored once with frozen rules", "", "values", "wrong, Patram alone", "wrong, with our checks", "accepted", "right"]
    keep = [[r[0][:78], *r[2:]] for r in rows]
    assert keep[-1][0] == "All", "the first table of evaluate.py has changed"
    outside = [r for r in keep if r[0].startswith("84 ")]          # the words of the film name these numbers: the table must show them
    assert len(keep) == 12 and {"23,832", "1,054", "185", "90.7%"} <= set(keep[-1]) and len(outside) == 1 and outside[0][3] == "0", "the film's words no longer match the table"
    wide = [max(len(r[i]) for r in keep) for i in range(len(keep[0]))]
    text = []
    for r in keep:
        line = html.escape("  ".join(c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(r, wide))))
        text.append(f"<span id=all>{line}</span>" if r[0] == "All" else f"<span id=new>{line}</span>" if r[0].startswith("84 ") else line)
    return "<b style='color:#7ee787'>&gt; python scripts/evaluate.py --check</b>\n\n" + "\n".join(text) + f"\n\n<span id=same>{html.escape(lines[-1])}</span>"


def with_voice(film: Film, picture: Path) -> Path:
    """The speech laid under the picture, each line at the start of its scene."""
    import numpy as np
    from scripts.voice_demo import RATE
    length = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(picture)]))
    track = np.zeros(int(length * RATE), dtype=np.float32)
    for (begin, _, _), (sound, _) in zip(film.spoken, film.voiced):
        at = int(begin * RATE)
        part = sound[:len(track) - at]
        track[at:at + len(part)] += part
    out = OUT / "demo.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(picture), "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
                    "-t", f"{length:.3f}", str(out)], input=track.tobytes(), check=True)
    return out


def timing(film: Film) -> None:
    print(f"{'scene':>5}  {'start':>6}  {'speech':>6}  {'scene':>6}  {'silence after':>13}  first words")
    for i, ((a, b, t), (_, marks)) in enumerate(zip(film.spoken, film.voiced), 1):
        print(f"{i:>5}  {a:6.1f}  {marks[-1][1]:6.1f}  {b - a:6.1f}  {b - a - marks[-1][1]:13.1f}  {t[:40]}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bill", type=Path, help="a synthetic bill to read live; it is sent to BharatGen's API")
    ap.add_argument("--pace", type=float, default=PACE, help="words a second")
    ap.add_argument("--team", default="")
    ap.add_argument("--repo", default="")
    ap.add_argument("--voice", action="store_true", help="speak the words with Kokoro (scripts/voice_demo.py); each scene lasts as long as its line")
    ap.add_argument("--no-join", action="store_true", help="only walk through, for tuning: no film is written")
    a = ap.parse_args()
    Film.pace = a.pace
    if a.voice:
        from scripts.voice_demo import speak
        Film.voice = staticmethod(speak)
    OUT.mkdir(parents=True, exist_ok=True)
    from scripts import demo
    server = demo.main(["--no-browser", "--port", "0"] + (["--api"] if a.bill else []))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    film = asyncio.run(record(f"http://127.0.0.1:{server.server_port}/", a, real_output()))
    server.shutdown()
    texts(film)
    end = film.spoken[-1][1]
    long = a.voice and end + 0.3 > LIMIT          # the joined film is 0.3 s longer than its last scene
    if long or a.no_join:
        if a.voice:
            timing(film)
        if long:
            sys.exit(f"the film would be {end + 0.3:.1f} s long, the most is {LIMIT:.0f}: shorten the words")
        return print(f"{end:.1f} s; not joined")
    print(f"{len(film.frames)} frames, {end:.0f} s; now joining them, which takes as long again", flush=True)
    path = asyncio.run(join(film))
    if a.voice:
        path = with_voice(film, path.replace(OUT / f"demo_silent{path.suffix}"))
        timing(film)
    print(f"{path.relative_to(ROOT)}, {path.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
