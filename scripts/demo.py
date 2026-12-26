"""The demo: pick a bill, change what Patram read, and see whether the checks notice. No GPU needed for the examples.

    python scripts/demo.py                          # opens http://127.0.0.1:8000
    python scripts/demo.py reports/bill.json        # with bills of your own, read before by scripts/check_document.py
    python scripts/demo.py --model bharatgenai/Patram1.5-7B     # on a GPU machine: upload a bill and Patram reads it live
    python scripts/demo.py --api                    # the same without a GPU: uploaded pages are sent to BharatGen's Patram API (key: patram_trust/api.py)

Only this computer can reach the page.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import threading
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.document import KINDS, read  # noqa: E402
from patram_trust.planted import answer  # noqa: E402
from patram_trust.report import data_url  # noqa: E402

LARGEST = 40_000_000      # bytes of an upload
NONE = "data:image/gif;base64,R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw=="


def own(name: str, reading: dict, image: str | None) -> dict:
    return {"id": f"own-{name}", "title": name, "note": KINDS[reading["kind"]] + ". We do not know what is really printed here: compare with the page.",
            "image": image or NONE, "reading": reading, "misread": {}, "known": False}


class Demo(SimpleHTTPRequestHandler):
    examples: list[dict] = []
    ask, reads = None, "gpu"          # "api": pages leave this computer, and the page says so
    busy = threading.Lock()              # one page at a time on the GPU

    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(ROOT / "docs/demo"), **k)

    def log_message(self, *a):
        pass

    def reply(self, value, status: int = 200) -> None:
        body = value.encode() if isinstance(value, str) else json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8" if isinstance(value, str) else "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/health":
            self.reply({"reads": self.reads if self.ask else None})
        elif path == "/api/examples":
            self.reply(self.examples)
        else:
            super().do_GET()

    def do_POST(self):
        size, url = int(self.headers.get("Content-Length") or 0), urlparse(self.path)
        if size > LARGEST:
            self.close_connection = True
            return self.reply("this file is too large", 413)
        body = self.rfile.read(size)
        # Another website open in the same browser must not be able to use this server. (Refusing before reading would cut the connection.)
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc != self.headers.get("Host"):
            return self.reply("wrong origin", 403)
        try:
            if url.path == "/api/answer":
                self.reply(answer(json.loads(body)))
            elif url.path == "/api/read" and self.ask:
                self.reply(self.read_upload(Path(parse_qs(url.query).get("name", ["bill.jpg"])[0]).name, body))
            else:
                self.reply("not here", 404)
        except (SystemExit, Exception) as e:  # noqa: BLE001  (say what went wrong instead of dropping the connection)
            self.reply(f"{type(e).__name__}: {e}", 500)

    def read_upload(self, name: str, body: bytes) -> list[dict]:
        from scripts.check_document import level, pages
        with tempfile.TemporaryDirectory() as tmp, self.busy:
            file = Path(tmp) / name
            file.write_bytes(body)
            out = []
            for title, image in pages(file):
                image, _ = level(image)
                out.append(own(title, read(type(self).ask, image), data_url(image)))
            return out


def main(argv: list[str] | None = None) -> ThreadingHTTPServer:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reports", nargs="*", type=Path, help="saved answers of your own bills, from scripts/check_document.py")
    ap.add_argument("--model", help="load Patram and accept uploads (needs a GPU)")
    ap.add_argument("--api", action="store_true", help="accept uploads and have BharatGen's Patram API read them (no GPU)")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    Demo.examples = json.loads((ROOT / "docs/demo/examples.json").read_text(encoding="utf-8"))
    for f in reversed(a.reports):
        saved = json.loads(f.read_text(encoding="utf-8"))
        Demo.examples.insert(0, own(f.stem, saved["reading"], saved.get("image")))
    if a.api or a.model:
        from scripts.check_document import hosted, patram
        Demo.ask, Demo.reads = staticmethod(hosted() if a.api else patram(a.model)), "api" if a.api else "gpu"
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Demo)
    print(f"open http://127.0.0.1:{server.server_port}   (Ctrl+C stops it)", flush=True)
    if not a.no_browser:
        webbrowser.open(f"http://127.0.0.1:{server.server_port}")
    return server


if __name__ == "__main__":
    try:
        main().serve_forever()
    except KeyboardInterrupt:
        pass
