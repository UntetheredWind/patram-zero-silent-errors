"""Ask Patram through BharatGen's own API instead of a GPU here. The page image is sent to BharatGen's server.

The key comes from the API keys page of the Patram playground. Put it in the environment as PATRAM_API_KEY, or in a file `.env` next to the README
(git ignores that file) as PATRAM_API_KEY=... It is never printed and never written anywhere.
"""
from __future__ import annotations

import base64
import io
import json
import math
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

URL, MODEL = "https://api-fnvaqy8u.bharatgen.com/v1/chat/completions", "patram1.5-7B"
UNSURE = math.log(0.5)       # if the server sends no token probabilities: treat everything as hesitant, so that what no sum confirms goes to a person


def key() -> str | None:
    if os.environ.get("PATRAM_API_KEY"):
        return os.environ["PATRAM_API_KEY"].strip()
    env = Path(__file__).resolve().parents[1] / ".env"
    lines = env.read_text(encoding="utf-8-sig").splitlines() if env.exists() else []
    return next((x.split("=", 1)[1].strip().strip("\"'") for x in lines if x.strip().startswith("PATRAM_API_KEY=")), None) or None


def _picture(image) -> str:
    buf = io.BytesIO()
    image.convert("RGB").save(buf, "PNG")          # exactly the pixels the model gets on a GPU here
    kind = "png"
    if buf.tell() > 6_000_000:
        buf, kind = io.BytesIO(), "jpeg"
        image.convert("RGB").save(buf, "JPEG", quality=95)
    return f"data:image/{kind};base64," + base64.b64encode(buf.getvalue()).decode()


def reader(secret: str, url: str = URL, model: str = MODEL, wait=time.sleep):
    """ask(image, prompt, budget), like scripts/check_document.py has it for a GPU."""
    state = {"logprobs": True, "calls": 0}

    def send(body: dict) -> dict:
        data = json.dumps(body).encode("utf-8")
        for turn in range(6):
            try:
                state["calls"] += 1
                request = urllib.request.Request(url, data=data, headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json", "User-Agent": "patram-trust"})
                with urllib.request.urlopen(request, timeout=300) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                said = e.read().decode("utf-8", "replace")[:300].replace(secret, "[key]")
                if e.code in (429, 500, 502, 503, 504) and turn < 5:
                    wait(20 if e.code == 429 else 3 * (turn + 1))       # 100 requests a minute
                    continue
                if e.code == 400 and body.get("logprobs") and "logprob" in said.lower():
                    state["logprobs"] = False
                    return send({k: v for k, v in body.items() if k not in ("logprobs", "top_logprobs")})
                hint = " Check the key in PATRAM_API_KEY." if e.code in (401, 403) else ""
                raise RuntimeError(f"Patram's API says {e.code}: {said}{hint}") from None
            except urllib.error.URLError as e:
                if turn == 5:
                    raise RuntimeError(f"Patram's API cannot be reached: {e.reason}") from None
                wait(3 * (turn + 1))
        raise RuntimeError("Patram's API kept refusing")

    def ask(image, prompt: str, budget: int) -> dict:
        start = time.time()
        content = [{"type": "image_url", "image_url": {"url": _picture(image)}}, {"type": "text", "text": prompt}]
        r = send({"model": model, "messages": [{"role": "user", "content": content}], "temperature": 0, "max_tokens": budget} | ({"logprobs": True, "top_logprobs": 5} if state["logprobs"] else {}))
        choice = r["choices"][0]
        text = choice["message"].get("content") or ""
        steps = [s for s in (choice.get("logprobs") or {}).get("content") or []]
        whole = steps and "".join(s["token"] for s in steps).strip().startswith(text.strip()[:200])
        # The runners-up wherever the model hesitated, as patram_trust/runner.py keeps them.
        others = {str(i): [[t["token"], round(t["logprob"], 4)] for t in s.get("top_logprobs") or []] for i, s in enumerate(steps) if whole and s["logprob"] < -0.01}
        return {"text": text, "alternatives": others, "tokens": [s["token"] for s in steps] if whole else [text], "logprobs": [round(s["logprob"], 4) for s in steps] if whole else [UNSURE],
                "truncated": choice.get("finish_reason") == "length", "seconds": round(time.time() - start, 2), "precision": "BharatGen API"}
    ask.state = state
    return ask
