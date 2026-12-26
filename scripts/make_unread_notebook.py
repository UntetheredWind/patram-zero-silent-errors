"""Write the notebook that reads receipts Patram has never seen, for a frozen test of the rules changed after the first scores.

    python scripts/make_unread_notebook.py       # -> outputs/day7/patram_3_unread_receipts.ipynb and unread_rows.json

150 receipts from the training part of CORD v2 and 100 from that of SROIE. We train nothing, and the rules were designed on other receipts (CORD validation,
SROIE train 0 to 59). A receipt whose answer key equals that of one we have seen, or of one chosen before, is left out. The keys are compared by this
program only; nobody looks at them before the rules are frozen.

Each receipt is read as in the first tests. The CORD receipts are then asked again in the four ways of the second-look trial; which one counts is decided
by that trial (scripts/score_look.py), not by these answers. The notebook prints no scores.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from scripts import make_receipt_notebooks as receipts  # noqa: E402
from scripts.make_look_notebook import COPY, RECEIPT, SPELL  # noqa: E402
from scripts.make_look_notebook import RUN as LOOK  # noqa: E402
from scripts.make_receipt_sets import CORD, DESIGN, FILES, Remote  # noqa: E402
from scripts.make_teammate_notebooks import PACK, build  # noqa: E402

URLS = {"cord": CORD + "train-00000-of-00004-b4aaeceff1d90ecb.parquet", "sroie": FILES["sroie", "train"]}
WANTED = {"cord": 150, "sroie": 100}
HOURS = 9               # nothing new is started after this; Kaggle ends a run at 12 hours
NAME = "patram_3_unread_receipts"


def same_key(truth) -> str:
    return json.dumps(truth, sort_keys=True, ensure_ascii=False).lower()


def choose() -> dict[str, list[int]]:
    """The first rows of each file that are not a copy of a receipt already seen or chosen; their keys go to data/, unread."""
    import pyarrow.parquet as pq
    rows, known = {}, {same_key(r["truth"]) for f in ("cord/validation", "cord/test", "sroie/train", "sroie/test") for r in read_jsonl(ROOT / f"data/{f}.jsonl")}
    for name, url in URLS.items():
        file, start = pq.ParquetFile(Remote(url), pre_buffer=False), DESIGN if name == "sroie" else 0
        if name == "cord":
            truths = [json.loads(x)["gt_parse"] for x in file.read(columns=["ground_truth"]).column("ground_truth").to_pylist()]
        else:
            truths = file.read(columns=["entities"]).column("entities").to_pylist()
        rows[name], copies = [], 0
        with open(ROOT / f"data/{name}/unread.jsonl", "w", encoding="utf-8") as fh:
            for i in range(start, len(truths)):
                if len(rows[name]) == WANTED[name]:
                    break
                if same_key(truths[i]) in known:
                    copies += 1
                    continue
                known.add(same_key(truths[i]))
                rows[name].append(i)
                fh.write(json.dumps({"id": f"unread-{i:03d}", "truth": truths[i]}, ensure_ascii=False) + "\n")
        print(f"{name}: {len(rows[name])} receipts, rows {rows[name][0]} to {rows[name][-1]}, {copies} copies left out")
    return rows


VIEWS = LOOK[LOOK.index("def printed_part"):LOOK.index("left = 0")]
ASK = f'''
# The CORD receipts again, in four ways
import numpy as np
from concurrent.futures import ThreadPoolExecutor
COPY, SPELL, RECEIPT = {COPY!r}, {SPELL!r}, {RECEIPT!r}
''' + VIEWS + '''
pages = [json.loads(x) for x in open("data/cord_unread/manifest.jsonl")]
with open(f"{OUT}/look_raw.jsonl", "w", encoding="utf-8") as out:
    for n, p in enumerate(pages):
        if time.time() > DEADLINE:
            left += len(pages) - n
            break
        image = Image.open("data/cord_unread/" + p["image"]).convert("RGB")
        for enlarged in (False, True):
            for view, shown in views(image, enlarged):
                for spelled in (False, True):
                    try:
                        r = runner.ask(model, processor, shown, RECEIPT + COPY + (SPELL if spelled else ""), max_new_tokens=1400 if spelled else 700)
                    except Exception as e:       # one failed answer must not cost the others; it counts as "shows nothing"
                        torch.cuda.empty_cache()
                        r = {"text": "", "error": repr(e)[:300]}
                        print(p["id"], view, r["error"])
                    out.write(json.dumps({"id": p["id"], "kind": "receipt", "view": view, "spelled": spelled, "size": shown.size, **r}, ensure_ascii=False) + "\\n")
                    out.flush()
        print(f"asked again: {n + 1}/{len(pages)}, {(time.time() - T0) / 60:.0f} min", flush=True)
'''


def main() -> None:
    rows = choose()
    source = receipts.build([[n, "unread", URLS[n], 0, 10_000, 0] for n in URLS], "unread")
    data, setup, run = (source["cells"][i] for i in (1, 2, 4))
    data["source"] += f"\nROWS = {json.dumps(rows)}"
    old = "for i in range(start, min(stop, len(images))):"
    assert setup["source"].count(old) == 1 and run["source"].count("7 * 3600") == 1
    setup["source"] = setup["source"].replace(old, "for i in ROWS[name]:")
    run["source"] = run["source"].replace("7 * 3600", f"{HOURS} * 3600") + "\n" + ASK
    nb = build(NAME, "Patram reads 250 receipts it has never seen", "From the training parts of CORD v2 and SROIE, CC BY 4.0. About 5 to 8 hours; it stops by itself after 9.", source)
    out = ROOT / "outputs/day7"
    (out / f"{NAME}.ipynb").write_text(json.dumps(nb, indent=1), encoding="utf-8")
    (out / "unread_rows.json").write_text(json.dumps(rows), encoding="utf-8")
    assert PACK.count("NAME")
    print(f"{NAME}.ipynb {(out / f'{NAME}.ipynb').stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
