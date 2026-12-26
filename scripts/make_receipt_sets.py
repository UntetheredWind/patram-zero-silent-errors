"""Get the answer keys of two public receipt benchmarks, without their images.

    .venv/Scripts/python scripts/make_receipt_sets.py      # -> data/cord/{validation,test}.jsonl, data/sroie/{train,test}.jsonl

CORD v2 (Indonesia, CC BY 4.0): items, sums and payment. SROIE, ICDAR 2019 (Malaysia, in English): company, address, date and
total. SROIE comes from a copy with corrected answers, which states CC BY 4.0 for the original too; the official download page
needs an account, so we could not confirm that there.

Only the text columns are read, by range requests at a fixed revision; the notebooks on Kaggle load the images themselves. The
checks are designed on the first receipts of CORD validation and SROIE train. Both test sets are scored once, afterwards.
"""
from __future__ import annotations

import io
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CORD = "https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/7f0115a4b758a71d6473b8d085751692da2fef98/data/"
SROIE = "https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE/resolve/bffe40c26759f3376ec2b3ae9031dbba54cd587c/data/"
FILES = {("cord", "validation"): CORD + "validation-00000-of-00001-cc3c5779fe22e8ca.parquet",
         ("cord", "test"): CORD + "test-00000-of-00001-9c204eb3f4e11791.parquet",
         ("sroie", "train"): SROIE + "train-00000-of-00001.parquet", ("sroie", "test"): SROIE + "test-00000-of-00001.parquet"}
DESIGN = 60                # receipts of each benchmark the checks are designed on


class Remote(io.RawIOBase):
    """A read-only file that fetches only the bytes asked for."""

    def __init__(self, url: str):
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD")) as r:
            self.url, self.size, self.pos, self.fetched = url, int(r.headers["Content-Length"]), 0, 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset + (0, self.pos, self.size)[whence]
        return self.pos

    def read(self, n=-1):
        n = self.size - self.pos if n is None or n < 0 else min(n, self.size - self.pos)
        if n <= 0:
            return b""
        ask = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{self.pos + n - 1}"})
        with urllib.request.urlopen(ask) as r:
            data = r.read()
        self.pos += len(data)
        self.fetched += len(data)
        return data


def fetch(which: tuple[str, str]) -> str:
    import pyarrow.parquet as pq
    name, split = which
    src = Remote(FILES[which])
    file = pq.ParquetFile(src, pre_buffer=False)
    if name == "cord":
        rows = [json.loads(r) for r in file.read(columns=["ground_truth"]).column("ground_truth").to_pylist()]
        rows = [{"id": f"{split}-{i:03d}", "size": r["meta"].get("image_size"), "truth": r["gt_parse"]} for i, r in enumerate(rows)]
    else:                  # the text of the receipt as well, but only for the receipts the checks are designed on
        text = split == "train"
        cols = file.read_row_group(0, columns=["key", "entities"] + ["words"] * text) if text else file.read(columns=["key", "entities"])
        rows = [{"id": f"{split}-{i:03d}", "key": r["key"], "truth": r["entities"], **({"words": r["words"]} if text else {})}
                for i, r in enumerate(cols.to_pylist()[:DESIGN if text else None])]
    (ROOT / f"data/{name}").mkdir(parents=True, exist_ok=True)
    with open(ROOT / f"data/{name}/{split}.jsonl", "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    return f"{name} {split}: {len(rows)} receipts, {src.fetched / 1e6:.1f} of {src.size / 1e6:.0f} MB fetched"


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        print(*pool.map(fetch, FILES), sep="\n")
