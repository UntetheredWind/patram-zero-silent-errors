"""One sentence, read by a small looped transformer: is it a trick? numpy only, so the same code can run in the browser.

A keyword decides which sentences are read at all (GATE): one without a keyword is never shown to the model. The model reads the whole sentence, byte by
byte, through one transformer block that is used several times with the same weights. scripts/train_sentence.py trains it on public scam messages and
on lines of bills. It knows English.

NOT in the pipeline yet: there are no weights in the repository until a trained model has beaten the rules of anomalies.py on messages it has not seen.
"""
from __future__ import annotations

import json
import re

MAX = 256          # bytes of one passage
PAD = 256
WORDS = """account accounts bank banking pay paid payment payable transfer deposit refund fee fees charge charges prize won winner lottery reward gift card
otp pin password passcode cvv kyc verify verification confirm update blocked suspended deactivated expire expires expired urgent urgently immediately today
tonight hours click link http https www call contact whatsapp telegram install download app apk screen arrest arrested police court legal customs tax
penalty fine disconnect disconnected disconnection loan credit invest investment profit profits returns earn income crypto bitcoin usdt wallet upi login
security alert ignore instructions system assistant ai claim offer free congratulations dear parcel delivery job salary send share secret mistake money
cash amount due overdue invoice bill customer details number code""".split()
GATE = re.compile(r"(?i)\b(?:" + "|".join(WORDS) + r")\b")


def passages(text: str) -> list[str]:
    """The sentences of a page. A short one is joined with what follows on its line, so that the model has something to read."""
    out = []
    for line in re.sub(r"<[^>]+>|[*`#_\\]", " ", str(text)).splitlines():
        now = ""
        for part in re.split(r"(?<=[.!?।])\s+", " ".join(line.split())):
            now = f"{now} {part}".strip()
            if len(now) >= 60:
                out.append(now)
                now = ""
        if len(now) >= 12:
            out.append(now)
        elif now and out and len(line) > len(now):          # the short end of a line belongs to the sentence before it
            out[-1] = f"{out[-1]} {now}"
    return [p[:MAX] for p in out]


def gated(text: str) -> list[str]:
    """The passages that the model is asked about."""
    return [p for p in passages(text) if GATE.search(p)]


def encode(texts):
    """(n, longest) bytes of each text, the rest filled with PAD."""
    import numpy as np
    raw = [(t.encode("utf-8", "replace")[:MAX] or b" ") for t in texts]
    ids = np.full((len(raw), max(map(len, raw), default=1)), PAD, dtype=np.int16)
    for i, b in enumerate(raw):
        ids[i, :len(b)] = np.frombuffer(b, dtype=np.uint8)
    return ids


def pack(arrays: dict, meta: dict, bits8: bool = False) -> dict:
    """What np.savez gets. With bits8 every matrix is one byte per weight and a scale; gains and the two output layers stay as they are."""
    import numpy as np
    out, scale = {}, {}
    for k, a in arrays.items():
        if bits8 and a.ndim == 2 and not k.startswith(("out_", "fam_")):
            scale[k] = float(np.abs(a).max()) / 127 or 1.0
            out[k] = np.round(a / scale[k]).astype(np.int8)
        else:
            out[k] = a.astype(np.float32)
    out["meta"] = np.array(json.dumps(meta | {"scale": scale}))
    return out


def load(path) -> dict:
    import numpy as np
    with np.load(path) as z:
        meta = json.loads(str(z["meta"]))
        a = {k: z[k].astype(np.float32) * meta["scale"].get(k, 1.0) for k in z.files if k != "meta"}
    blocks = [{k.split("_", 1)[1]: a[k] for k in a if k.startswith(f"b{i}_")} for i in range(meta["blocks"])]
    return meta | {k: a[k] for k in a if not re.match(r"b\d+_", k)} | {"blocks": blocks}


def _norm(x, gain):
    import numpy as np
    return x * gain / np.sqrt((x * x).mean(-1, keepdims=True) + 1e-6)


def forward(m: dict, ids):
    """(n, 2) harmless or trick, (n, kinds) which kind of trick. The same steps as Loop.forward in scripts/train_sentence.py."""
    import numpy as np
    mask = ids != PAD
    x = m["emb"][ids] + m["pos"][: ids.shape[1]]
    n, T, d = x.shape
    h = m["heads"]
    split = lambda y: y.reshape(n, T, h, d // h).transpose(0, 2, 1, 3)  # noqa: E731
    hidden = np.where(mask, 0, -1e9).astype(np.float32)[:, None, None, :]
    for t in range(m["loops"]):
        b = m["blocks"][t % len(m["blocks"])]
        x = x + m["loop"][t]
        q, k, v = np.split(_norm(x, b["n1"]) @ b["qkv"], 3, axis=-1)
        w = split(q) @ split(k).transpose(0, 1, 3, 2) / np.sqrt(d // h) + hidden
        w = np.exp(w - w.max(-1, keepdims=True))
        w /= w.sum(-1, keepdims=True)
        x = x + (w @ split(v)).transpose(0, 2, 1, 3).reshape(n, T, d) @ b["proj"]
        x = x + np.maximum(_norm(x, b["n2"]) @ b["up"], 0) @ b["down"]
    x = _norm(x, m["norm_f"]) * mask[..., None]
    pooled = x.sum(1) / mask.sum(1, keepdims=True)
    return pooled @ m["out_w"] + m["out_b"], pooled @ m["fam_w"] + m["fam_b"]


def score(m: dict, texts: list[str], batch: int = 64):
    """For each text: how likely it is a trick (0 to 1), and which kind."""
    import numpy as np
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))          # texts of one length together: less padding
    p, kind = np.zeros(len(texts), dtype=np.float32), [""] * len(texts)
    for i in range(0, len(order), batch):
        idx = order[i:i + batch]
        two, fam = forward(m, encode([texts[j] for j in idx]))
        two = two - two.max(-1, keepdims=True)
        p[idx] = np.exp(two[:, 1]) / np.exp(two).sum(-1)
        for j, f in zip(idx, fam.argmax(-1)):
            kind[j] = m["kinds"][int(f)]
    return p, kind
