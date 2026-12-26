"""A targeted third reading of the GSTINs: spelled out character by character, on the page and on enlarged strips.

Why spelled out: the model normally writes a GSTIN in tokens of one to three characters, and most of its misreads
are a letter dropped or doubled inside such a token. Separating the characters makes it write one at a time.
Why strips: a third of the page, enlarged, shows each character bigger. The strips are fixed fractions of the page and
overlap, so nothing here needs to know where on the page a GSTIN is.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

GSTIN_PROMPT = ("List every GSTIN (15-character GST registration number) printed in this image, one per line. "
                "Copy it exactly and put a space between all characters, like: 1 2 A B C. "
                "If there is no GSTIN in the image, answer: none")
STRIPS = {"page": None, "strip0": (0.0, 0.4), "strip1": (0.3, 0.7), "strip2": (0.6, 1.0)}


def cut(image, strip: tuple[float, float] | None, zoom: float = 2.0):
    if strip is None:
        return image
    w, h = image.size
    part = image.crop((0, int(strip[0] * h), w, int(strip[1] * h)))
    return part.resize((int(part.width * zoom), int(part.height * zoom)), 3)  # 3 = bicubic


def parse_gstins(text: str) -> list[str]:
    """GSTIN-like strings in a spelled-out answer. Length is not enforced: a wrong length is evidence too."""
    out = []
    for line in text.splitlines():
        line = re.sub(r"(?i)gstin(/uin)?|[*`:|.,\-]", " ", line)
        for run in re.findall(r"(?<![0-9A-Za-z])[0-9A-Za-z](?:\s+[0-9A-Za-z])+(?![0-9A-Za-z])|[0-9A-Za-z]{13,17}", line):
            s = re.sub(r"\s+", "", run)
            if 13 <= len(s) <= 17 and re.search(r"\d", s) and s not in out:
                out.append(s)
    return out


def run(model, processor, data: str, out: str, ids: list[str], deadline: float | None = None) -> int:
    """GPU side. Appends one JSON line per (page, strip); re-running skips what is done. Returns how many are left."""
    from PIL import Image

    from . import runner
    from .batch import read_jsonl
    path = Path(out) / "reread_raw.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    done = {(r["id"], r["strip"]) for r in read_jsonl(path)}
    todo = [(i, s) for i in ids for s in STRIPS if (i, s) not in done]
    print(f"reread: {len(done)} done, {len(todo)} to do", flush=True)
    for n, (i, s) in enumerate(todo):
        if deadline and time.time() > deadline:
            print("time budget reached, stopping cleanly", flush=True)
            return len(todo) - n
        image = Image.open(next((Path(data) / "images").glob(f"{i}.*"))).convert("RGB")
        r = runner.ask(model, processor, cut(image, STRIPS[s]), GSTIN_PROMPT, max_new_tokens=200)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"id": i, "strip": s, **r}, ensure_ascii=False) + "\n")
        if n < 8 or n % 40 == 0:
            print(f"  {i} {s} {r['seconds']}s, {r['n_input_tokens']} in: {r['text']!r}", flush=True)
    return 0
