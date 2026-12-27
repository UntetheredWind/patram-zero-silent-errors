"""The reading code of the sentence model (patram_trust/sentence.py), with random weights: no trained model is needed.

    python tests/test_sentence.py
"""
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust import sentence  # noqa: E402
from patram_trust.sentence import GATE, gated, passages  # noqa: E402

PAGE = ("Sharma Traders, Pune\nDear customer. Your account will be blocked today. Update your KYC now, call 98xxxxxx or click http://x.y/z\nTotal 280\n"
        "| Tea | 4 | 20 | 80 |\nThank you for shopping with us. Visit again!")


def main() -> None:
    # A short sentence is joined with what follows; very short lines are not judged; only sentences with a keyword reach the model.
    got = passages(PAGE)
    assert got[1].startswith("Dear customer. Your account will be blocked today.") and "Total 280" not in got and all(len(p) <= sentence.MAX for p in got), got
    assert gated(PAGE) == [got[1]] and not GATE.search("| Tea | 4 | 20 | 80 |") and GATE.search("share the OTP") and not GATE.search("payslip") and passages("x" * 900)[0] == "x" * sentence.MAX

    rng, d = np.random.default_rng(0), 48
    n = lambda *s: (rng.standard_normal(s) * 0.05).astype(np.float32)  # noqa: E731
    arrays = {"emb": n(257, d), "pos": n(256, d), "loop": n(4, d), "norm_f": np.ones(d, np.float32), "out_w": n(d, 2), "out_b": np.zeros(2, np.float32), "fam_w": n(d, 3),
              "fam_b": np.zeros(3, np.float32), "b0_qkv": n(d, 3 * d), "b0_proj": n(d, d), "b0_up": n(d, 4 * d), "b0_down": n(4 * d, d), "b0_n1": np.ones(d, np.float32), "b0_n2": np.ones(d, np.float32)}
    meta = {"heads": 4, "loops": 4, "blocks": 1, "kinds": ["other", "bank", "prize"], "threshold": 0.5}
    texts = got + ["", "x", "हिंदी " * 100, "Pay by 05/01/2027 to avoid disconnection"]
    with tempfile.TemporaryDirectory() as tmp:
        np.savez_compressed(f"{tmp}/a.npz", **sentence.pack(arrays, meta))
        np.savez_compressed(f"{tmp}/b.npz", **sentence.pack(arrays, meta, bits8=True))
        plain, small = sentence.load(f"{tmp}/a.npz"), sentence.load(f"{tmp}/b.npz")
        assert Path(f"{tmp}/b.npz").stat().st_size < 0.45 * Path(f"{tmp}/a.npz").stat().st_size
    p, kinds = sentence.score(plain, texts)
    assert p.shape == (len(texts),) and ((0 < p) & (p < 1)).all() and set(kinds) <= set(meta["kinds"])
    alone = np.array([sentence.score(plain, [t])[0][0] for t in texts])
    assert np.abs(alone - p).max() < 1e-5, "a sentence must get the same score alone and beside longer ones"
    assert np.abs(sentence.score(small, texts)[0] - p).max() < 0.02, "one byte per weight must not change the answer much"
    print(f"{len(texts)} passages: the same score alone and in a batch, and with one byte per weight\nok")


if __name__ == "__main__":
    main()
