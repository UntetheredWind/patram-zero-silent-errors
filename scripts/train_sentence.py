"""Train the small looped transformer of patram_trust/sentence.py: is this sentence a trick?

    python scripts/train_sentence.py --lines bill_lines.json --out outputs/day10/model            # needs PyTorch, pandas, scikit-learn; a GPU helps
    python scripts/train_sentence.py --lines bill_lines.json --out outputs/day10/smoke --smoke    # one minute: does everything fit together?

Tricks:    scam messages of rasheq/scam-shield-sms (CC BY 4.0), its own training part.
Harmless:  its safe messages, the ordinary messages of CloveAI/india-spam-sms (MIT), and lines of bills (scripts/make_sentence_notebook.py).
Left out:  advertising ("spam" in both sets): an advert on a bill is no trick. Its scores are reported, nothing is learned from it.
Never read here: the test part of scam-shield-sms, and the bills kept for the last count.

Every size is compared at the same false alarms: the threshold is where 1% of the harmless validation lines are warned about, taken for bill lines,
safe messages and Indian messages separately, the strictest of the three. Beside it two simpler methods on the same lines: the rules of
anomalies.py, and letter groups with logistic regression.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust import sentence  # noqa: E402
from patram_trust.anomalies import SAYS  # noqa: E402
from patram_trust.sentence import GATE, MAX, PAD, passages  # noqa: E402

SCAM = "https://huggingface.co/datasets/rasheq/scam-shield-sms/resolve/596ea9aab799041e8629e77b22e43909c008bc36/"
INDIA = "https://huggingface.co/datasets/CloveAI/india-spam-sms/resolve/79e13373770653740dcc96756c7650d93a82b263/data/train-00000-of-00001.parquet"
SIZES = {          # name: width, heads, loops, one block used again and again?
    "loop 128 x6": (128, 4, 6, True),
    "loop 96 x6": (96, 4, 6, True),
    "loop 192 x6": (192, 6, 6, True),
    "loop 128 x3": (128, 4, 3, True),
    "six separate layers, 128": (128, 4, 6, False),
}
SEED = 7


def fetch(url: str, folder: Path) -> Path:
    path = folder / url.rsplit("/", 1)[1]
    if not path.exists():
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "python"}), timeout=120) as r:
            path.write_bytes(r.read())
    return path


def data(folder: Path, lines: Path, smoke: bool) -> dict:
    """{"train" | "val": [(text, 1 trick | 0 harmless, kind, where it is from)], "adverts": [text]}"""
    import pandas as pd
    folder.mkdir(parents=True, exist_ok=True)
    part = {name: pd.read_csv(fetch(SCAM + f"{name}.csv", folder)) for name in ("train", "val")}
    india = pd.read_parquet(fetch(INDIA, folder))
    bills = json.loads(lines.read_text(encoding="utf-8"))
    late = lambda text: int(hashlib.md5(text.encode()).hexdigest(), 16) % 10 == 0  # noqa: E731  (a tenth of the Indian messages is validation)
    out = {"train": [], "val": [], "adverts": []}
    for name, frame in part.items():
        for text, label, kind in zip(frame["text"].astype(str), frame["label"], frame["family"].astype(str)):
            if label == "spam":
                out["adverts"] += [text] * (name == "val")
            else:
                out[name].append((text, int(label == "scam"), kind if label == "scam" else "", "scam" if label == "scam" else "safe"))
    for text, label in zip(india["text"].astype(str), india["label"]):
        if int(label):
            out["adverts"] += [text] * late(text)
        else:
            out["val" if late(text) else "train"].append((text, 0, "", "india"))
    for name in ("train", "val"):
        out[name] += [(text, 0, "", "bill") for text in bills[name]]
    if smoke:
        r = random.Random(SEED)
        out = {k: r.sample(v, min(len(v), 3000 if k == "train" else 1500)) for k, v in out.items()}
    return out


def rules(text: str) -> bool:
    """The sentences that anomalies.py would warn about: the method to beat."""
    return any(re.search("(?i)" + rx, s) and not (harmless and re.search(harmless, s)) for s in re.split(r"[\n!?]|\.(?=\s|$)", text) for _, rx, harmless in SAYS.values())


def measure(p: np.ndarray, rows: list, cut: float | None = None) -> dict:
    """Tricks caught while only `1 - cut` of each kind of harmless line is warned about; for a yes/no method the shares as they are."""
    where = np.array([r[3] for r in rows])
    gate = np.array([bool(GATE.search(r[0][:MAX])) for r in rows])
    harmless = [k for k in ("bill", "safe", "india") if (where == k).any()]
    t = 0.5 if cut is None else max(float(np.quantile(p[where == k], cut)) for k in harmless)
    said = p > t
    scam = where == "scam"
    out = {"threshold": round(t, 4), "tricks caught": round(float(said[scam].mean()), 4),
           "tricks with a keyword": round(float(gate[scam].mean()), 4), "caught, keyword needed": round(float((said & gate)[scam].mean()), 4)}
    return out | {f"warned, {k}": round(float(said[where == k].mean()), 4) for k in harmless} | {f"warned, {k}, keyword needed": round(float((said & gate)[where == k].mean()), 4) for k in harmless}


def baseline(d: dict) -> dict:
    """Letter groups and logistic regression, on the same training lines."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    words = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), max_features=200000, sublinear_tf=True, lowercase=True)
    model = LogisticRegression(C=4.0, max_iter=300).fit(words.fit_transform([r[0][:MAX] for r in d["train"]]), [r[1] for r in d["train"]])
    p = model.predict_proba(words.transform([r[0][:MAX] for r in d["val"]]))[:, 1]
    return {"1% false alarms": measure(p, d["val"], 0.99), "0.5% false alarms": measure(p, d["val"], 0.995)}


def augment(text: str, trick: int, r: random.Random, crop: float = 0.25) -> str:
    """Sometimes only a part of the message, as the keyword would cut it out, and sometimes the letters a reading of a photo gets wrong."""
    if r.random() < crop:
        parts = [p for p in passages(text) if GATE.search(p)] if trick else passages(text)
        text = r.choice(parts) if parts else text
    x = r.random()
    if x < 0.05:
        text = text.upper()
    elif x < 0.10:
        text = text.lower()
    elif x < 0.20:
        swap = {"0": "O", "O": "0", "1": "l", "l": "1", "5": "S", "S": "5", ",": ".", " ": ""}
        text = "".join(swap.get(c, c) if r.random() < 0.03 else c for c in text)
    return text


def train(name: str, d: dict, kinds: list[str], out: Path, minutes: float, epochs: int, log, lr: float = 2e-3, warmup: int = 200, kind_weight: float = 0.3, crop: float = 0.25) -> dict:
    import torch
    from sklearn.metrics import roc_auc_score
    from torch import nn

    width, heads, loops, shared = SIZES[name]
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(SEED)
    r = random.Random(SEED)

    class Block(nn.Module):
        def __init__(self):
            super().__init__()
            P = lambda *s: nn.Parameter(torch.randn(*s) * 0.02)  # noqa: E731
            self.qkv, self.proj, self.up, self.down = P(width, 3 * width), P(width, width), P(width, 4 * width), P(4 * width, width)
            self.n1, self.n2 = nn.Parameter(torch.ones(width)), nn.Parameter(torch.ones(width))

    class Loop(nn.Module):
        def __init__(self):
            super().__init__()
            P = lambda *s: nn.Parameter(torch.randn(*s) * 0.02)  # noqa: E731
            self.emb, self.pos, self.loop = P(PAD + 1, width), P(MAX, width), P(loops, width)
            self.blocks = nn.ModuleList([Block() for _ in range(1 if shared else loops)])
            self.norm_f = nn.Parameter(torch.ones(width))
            self.out_w, self.out_b = P(width, 2), nn.Parameter(torch.zeros(2))
            self.fam_w, self.fam_b = P(width, len(kinds)), nn.Parameter(torch.zeros(len(kinds)))
            self.drop = nn.Dropout(0.1)

        def forward(self, ids):          # the same steps as sentence.forward
            norm = lambda x, g: x * g / torch.sqrt((x * x).mean(-1, keepdim=True) + 1e-6)  # noqa: E731
            mask = ids != PAD
            x = self.emb[ids] + self.pos[: ids.shape[1]]
            n, T, _ = x.shape
            split = lambda y: y.view(n, T, heads, width // heads).transpose(1, 2)  # noqa: E731
            for t in range(loops):
                b = self.blocks[t % len(self.blocks)]
                x = x + self.loop[t]
                q, k, v = (norm(x, b.n1) @ b.qkv).chunk(3, -1)
                w = (split(q) @ split(k).transpose(-1, -2) / math.sqrt(width // heads)).masked_fill(~mask[:, None, None, :], float("-inf")).softmax(-1)
                x = x + self.drop((w @ split(v)).transpose(1, 2).reshape(n, T, width) @ b.proj)
                x = x + self.drop(torch.relu(norm(x, b.n2) @ b.up) @ b.down)
            x = norm(x, self.norm_f) * mask[..., None]
            pooled = x.sum(1) / mask.sum(1, keepdim=True)
            return pooled @ self.out_w + self.out_b, pooled @ self.fam_w + self.fam_b

    def arrays(model) -> dict:
        a = {k: getattr(model, k).detach().float().cpu().numpy() for k in ("emb", "pos", "loop", "norm_f", "out_w", "out_b", "fam_w", "fam_b")}
        for i, b in enumerate(model.blocks):
            a |= {f"b{i}_{k}": getattr(b, k).detach().float().cpu().numpy() for k in ("qkv", "proj", "up", "down", "n1", "n2")}
        return a

    def scores(model, texts: list[str]) -> np.ndarray:
        model.eval()
        order, p = sorted(range(len(texts)), key=lambda i: len(texts[i])), np.zeros(len(texts), dtype=np.float32)
        with torch.no_grad():
            for i in range(0, len(order), 512):
                idx = order[i:i + 512]
                two, _ = model(torch.from_numpy(sentence.encode([texts[j] for j in idx]).astype(np.int64)).to(dev))
                p[idx] = two.float().softmax(-1)[:, 1].cpu().numpy()
        return p

    model = Loop().to(dev)
    weights = sum(p.numel() for p in model.parameters())
    rows, size = d["train"], 256
    steps = epochs * math.ceil(len(rows) / size)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    plan = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / warmup) * 0.5 * (1 + math.cos(math.pi * min(1.0, s / steps))))
    scaler = torch.amp.GradScaler(enabled=dev == "cuda")
    kind_of = {k: i for i, k in enumerate(kinds)}
    val_texts = [x[0] for x in d["val"]]
    val_y = np.array([x[1] for x in d["val"]])
    hard = np.array([x[3] in ("scam", "safe") for x in d["val"]])          # tricks against the harmless messages most like them
    start, best, history = time.time(), None, []
    for epoch in range(epochs):
        model.train()
        order = list(range(len(rows)))
        r.shuffle(order)
        texts = {i: augment(rows[i][0], rows[i][1], r, crop) for i in order}
        chunks = [sorted(order[i:i + size * 50], key=lambda i: len(texts[i])) for i in range(0, len(order), size * 50)]          # similar lengths together
        batches = [c[i:i + size] for c in chunks for i in range(0, len(c), size)]
        r.shuffle(batches)
        total, ones, kinds_ = 0.0, 0.0, 0.0
        for idx in batches:
            ids = torch.from_numpy(sentence.encode([texts[i] for i in idx]).astype(np.int64)).to(dev)
            y = torch.tensor([rows[i][1] for i in idx], device=dev)
            fam = torch.tensor([kind_of.get(rows[i][2], 0) if rows[i][1] else -100 for i in idx], device=dev)
            with torch.autocast(dev, enabled=dev == "cuda"):
                two, which = model(ids)
                one = nn.functional.cross_entropy(two.float(), y, label_smoothing=0.05)
                kind = nn.functional.cross_entropy(which.float(), fam, ignore_index=-100) if (fam >= 0).any() else one * 0
                loss = one + kind_weight * kind
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            plan.step()
            total, ones, kinds_ = total + float(loss), ones + float(one), kinds_ + float(kind)
        p = scores(model, val_texts)
        got = measure(p, d["val"], 0.99)
        # Area under the curve does not depend on the threshold: 1.0 is perfect, 0.5 is guessing.
        more = {"loss, trick or harmless": round(ones / len(batches), 4), "loss, kind of trick": round(kinds_ / len(batches), 4),
                "auc": round(float(roc_auc_score(val_y, p)), 4), "auc, scam against safe": round(float(roc_auc_score(val_y[hard], p[hard])), 4)}
        history.append({"epoch": epoch + 1, "loss": round(total / len(batches), 4), "minutes": round((time.time() - start) / 60, 1)} | got | more)
        log(f"  {name}, epoch {epoch + 1}: loss {history[-1]['loss']} (trick or harmless {more['loss, trick or harmless']}, kind {more['loss, kind of trick']}), "
            f"tricks caught {got['tricks caught']:.1%}, auc {more['auc']}, scam against safe {more['auc, scam against safe']}, {history[-1]['minutes']} min")
        if best is None or got["tricks caught"] > best[0]:
            best = (got["tricks caught"], epoch + 1, {k: v.detach().clone() for k, v in model.state_dict().items()})
        if (time.time() - start) / 60 > minutes:
            log(f"  {name}: stopped after {epoch + 1} epochs, the time for this size is used up")
            break
    model.load_state_dict(best[2])
    p = scores(model, val_texts)
    meta = {"name": name, "width": width, "heads": heads, "loops": loops, "blocks": len(model.blocks), "kinds": kinds, "weights": weights,
            "threshold": measure(p, d["val"], 0.99)["threshold"], "trained": "scripts/train_sentence.py", "seed": SEED}
    file = out / ("sentence_" + re.sub(r"\W+", "_", name))
    np.savez_compressed(f"{file}.npz", **sentence.pack(arrays(model), meta))
    np.savez_compressed(f"{file}_8bit.npz", **sentence.pack(arrays(model), meta, bits8=True))
    # The numpy code must give what PyTorch gave, and one byte per weight must not change the answers much.
    some = val_texts[:: max(1, len(val_texts) // 400)]
    plain, _ = sentence.score(sentence.load(f"{file}.npz"), some)
    small, _ = sentence.score(sentence.load(f"{file}_8bit.npz"), some)
    here = scores(model, some)
    assert np.abs(plain - here).max() < 0.02, f"numpy and PyTorch disagree by {np.abs(plain - here).max():.4f}"
    t = time.time()
    sentence.score(sentence.load(f"{file}_8bit.npz"), some[:200])
    return {"weights": weights, "MB with one byte per weight": round(Path(f"{file}_8bit.npz").stat().st_size / 1e6, 2), "best epoch": best[1], "epochs": len(history),
            "minutes": history[-1]["minutes"], "1% false alarms": measure(p, d["val"], 0.99), "0.5% false alarms": measure(p, d["val"], 0.995),
            "adverts warned": round(float((scores(model, d["adverts"]) > meta["threshold"]).mean()), 4) if d["adverts"] else None,
            "numpy against PyTorch, largest difference": round(float(np.abs(plain - here).max()), 5),
            "one byte per weight, largest difference": round(float(np.abs(small - plain).max()), 4),
            "milliseconds a passage, numpy on this CPU": round(1000 * (time.time() - t) / len(some[:200]), 2), "history": history}, p


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines", type=Path, required=True, help="bill lines, from scripts/make_sentence_notebook.py")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--minutes", type=float, default=8.0, help="at most this long for one size")
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--lr", type=float, default=2e-3, help="the largest learning rate")
    ap.add_argument("--warmup", type=int, default=200, help="steps until the learning rate is at its largest")
    ap.add_argument("--only", nargs="+", choices=list(SIZES), help="train these sizes only")
    ap.add_argument("--kind-weight", type=float, default=0.3, help="how much the kind of trick counts in the loss; 0 switches it off")
    ap.add_argument("--crop", type=float, default=0.25, help="how often only one passage of a message is shown; 0 switches it off")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    lines = []

    def log(text: str) -> None:
        print(text, flush=True)
        lines.append(text)
        (a.out / "log.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    d = data(a.out / "downloads", a.lines, a.smoke)
    kinds = ["other"] + sorted(k for k in {r[2] for r in d["train"] if r[1]} if sum(r[2] == k for r in d["train"]) >= 50)
    count = lambda rows: {k: sum(r[3] == k for r in rows) for k in ("scam", "safe", "india", "bill")}  # noqa: E731
    log(f"training lines {count(d['train'])}, validation lines {count(d['val'])}, adverts kept apart {len(d['adverts'])}, kinds of trick {len(kinds)}")
    results = {"lines": {"train": count(d["train"]), "validation": count(d["val"])}, "kinds": kinds,
               "rules of anomalies.py": measure(np.array([float(rules(r[0])) for r in d["val"]]), d["val"]), "letter groups, logistic regression": baseline(d)}
    log(f"rules: {results['rules of anomalies.py']}")
    log(f"letter groups: {results['letter groups, logistic regression']['1% false alarms']}")
    sizes = ["loop 96 x6"] if a.smoke else a.only or list(SIZES)
    results["settings"] = {"lr": a.lr, "warmup": a.warmup, "epochs": a.epochs, "minutes": a.minutes, "kind weight": a.kind_weight, "crop": a.crop}
    log(f"settings: {results['settings']}")
    best = None
    for name in sizes:
        results[name], p = train(name, d, kinds, a.out, 0.5 if a.smoke else a.minutes, 1 if a.smoke else a.epochs, log, a.lr, a.warmup, a.kind_weight, a.crop)
        log(f"{name}: {results[name]['weights']:,} weights, {results[name]['MB with one byte per weight']} MB, {results[name]['1% false alarms']}")
        (a.out / "metrics.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
        if best is None or results[name]["1% false alarms"]["tricks caught"] > best[0]:
            best = (results[name]["1% false alarms"]["tricks caught"], name, p)
    # What the best size gets wrong on the validation lines: for the next round of training, not for the last count.
    rows, p = d["val"], best[2]
    worst = sorted(range(len(rows)), key=lambda i: p[i] if rows[i][1] else -p[i])
    missed = [f"{p[i]:.3f}\t{rows[i][3]}\t{rows[i][0][:MAX]!r}" for i in worst if rows[i][1]][:60]
    alarms = [f"{p[i]:.3f}\t{rows[i][3]}\t{rows[i][0][:MAX]!r}" for i in worst if not rows[i][1]][:60]
    (a.out / "validation_mistakes.txt").write_text(f"best size: {best[1]}\n\ntricks with the lowest score\n" + "\n".join(missed) + "\n\nharmless lines with the highest score\n" + "\n".join(alarms) + "\n", encoding="utf-8")
    log(f"best on the validation lines: {best[1]}, {best[0]:.1%} of the tricks at 1% false alarms. The test part has not been read.")


if __name__ == "__main__":
    main()
