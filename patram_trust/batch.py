"""Run Patram over a dataset, one JSON line per (prompt, page), appended as soon as it is ready.

Re-running skips what is already in the output file, so a dropped session can resume.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .extract import EXTRACT_PROMPT, MARKDOWN_PROMPT, parse_json_answer

PROMPTS = {"extract": (EXTRACT_PROMPT, 1500), "markdown": (MARKDOWN_PROMPT, 2500)}


def read_jsonl(path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass  # last line of an interrupted write; that page is simply redone
    return out


def run(model, processor, data: str, out: str, prompt: str, limit: int | None = None,
        deadline: float | None = None) -> int:
    """Returns the number of pages still missing (0 when complete)."""
    from . import runner
    text, budget = PROMPTS[prompt]
    data, out = Path(data), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{prompt}_raw.jsonl"
    done = {r["id"] for r in read_jsonl(path)}
    pages = [json.loads(l) for l in open(data / "manifest.jsonl", encoding="utf-8")][:limit]
    todo = [m for m in pages if m["id"] not in done]
    print(f"{prompt}: {len(pages) - len(todo)} done, {len(todo)} to do", flush=True)
    if path.exists() and not path.read_bytes().endswith(b"\n") and path.stat().st_size:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n")
    for n, m in enumerate(todo):
        if deadline and time.time() > deadline:
            print("time budget reached, stopping cleanly", flush=True)
            return len(todo) - n
        r = runner.ask(model, processor, str(data / m["image"]), text, max_new_tokens=budget)
        rec = {"id": m["id"], "template": m["template"], "prompt": prompt, **r}
        if prompt == "extract":
            rec["pred"] = parse_json_answer(r["text"])
            rec["parsed"] = rec["pred"] is not None
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if n % 10 == 0 or n == len(todo) - 1:
            print(f"  {m['id']} {r['seconds']}s, {r['n_output_tokens']} tokens", flush=True)
    return 0
