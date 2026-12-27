"""Somebody's own bill for the demo page: from the file to Patram's answers. Used by scripts/demo.py, and by the page itself in the browser (docs/demo/reader.js)."""
from __future__ import annotations

import json
from pathlib import Path

from .document import KINDS, read
from .report import data_url

NONE = "data:image/gif;base64,R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw=="
NOTE = "We do not know what is really printed here: compare with the page."


def own(name: str, reading: dict, image: str | None) -> dict:
    return {"id": f"own-{name}", "title": name, "note": f"{KINDS[reading['kind']]}. {NOTE}", "image": image or NONE, "reading": reading, "misread": {}, "known": False}


def read_file(ask, file: Path) -> list[dict]:
    from scripts.check_document import level, pages
    out = []
    for title, image in pages(file):
        image, _ = level(image)
        out.append(own(title, read(ask, image), data_url(image)))
    return out


def in_browser(names, secret: str, post, tell) -> str:
    """Pages that lie in the browser's own small file system. `post(url, body, secret)` asks Patram, `tell(n)` counts the questions. JSON: {"bills"} or {"error"}."""
    from .api import reader
    try:
        ask, out = reader(secret, post=lambda *a: tuple(post(*a))), []

        def counted(*a):
            tell(ask.state["calls"] + 1)
            return ask(*a)
        for name in names:
            out += read_file(counted, Path(name))
        return json.dumps({"bills": out}, ensure_ascii=False)
    except Exception as e:  # noqa: BLE001  (the page says what went wrong)
        return json.dumps({"error": " ".join(str(e).split())[:400] or type(e).__name__})
