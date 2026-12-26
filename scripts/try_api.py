"""Does BharatGen's Patram API answer like the open weights on our GPUs? Ten synthetic invoices, drawn by chance from the 100 new ones.

    python scripts/try_api.py            # sends the 10 pages to the API (needs a key, see patram_trust/api.py) and saves the answers
    python scripts/try_api.py --score    # compares the saved answers, no key needed

The bills of the test with people are left out of the draw. Saved: outputs/day8/api/<id>.json
"""
from __future__ import annotations

import json
import random
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.document import judge, read  # noqa: E402
from patram_trust.extract import parse_json_answer  # noqa: E402
from patram_trust.signals import fields_of  # noqa: E402

OUT = ROOT / "outputs/day8/api"
USED = {"unread-076", "unread-030", "unread-023", "unread-047", "unread-071", "unread-009", "unread-025", "unread-057", "unread-068", "unread-075", "unread-074", "unread-064"}


def drawn() -> list[str]:
    return sorted(random.Random(26).sample([f"unread-{i:03}" for i in range(100) if f"unread-{i:03}" not in USED], 10))


def one(pid: str) -> str:
    from PIL import Image
    from scripts.check_document import hosted, level
    if (OUT / f"{pid}.json").exists():
        return f"{pid}: already there"
    start = time.time()
    image, turned = level(Image.open(next((ROOT / "data/unread_invoices/images").glob(f"{pid}.*"))).convert("RGB"))
    try:
        reading = read(hosted(), image, "gst")
    except Exception as e:  # noqa: BLE001  (one failed page must not stop the others)
        return f"{pid}: FAILED {type(e).__name__}: {str(e)[:200]}"
    (OUT / f"{pid}.json").write_text(json.dumps({"id": pid, "turned": turned, "seconds": round(time.time() - start, 1), "reading": reading}, ensure_ascii=False), encoding="utf-8")
    return f"{pid}: {time.time() - start:.0f} s"


def score() -> None:
    from scripts.evaluate import count_page
    from scripts.score_stress import field_rows
    gpu = {r["id"]: r for r in read_jsonl(ROOT / "outputs/day7/unread_invoices.jsonl")}
    total, n = {"API": Counter(), "GPU": Counter()}, Counter()
    print("| Page | fields | different from the GPU answer | same page text | wrong from Patram, API and GPU | accepted, API and GPU | wrong and accepted, API and GPU | questions | seconds |\n|" + "---|" * 9)
    for pid in drawn():
        if not (OUT / f"{pid}.json").exists():
            print(f"| {pid} | not read |")
            continue
        run = {"API": json.loads((OUT / f"{pid}.json").read_text(encoding="utf-8")), "GPU": gpu[pid]}
        gold = json.loads((ROOT / f"data/unread_invoices/labels/{pid}.json").read_text(encoding="utf-8"))["ground_truth"]
        c, first = {}, {}
        for name, r in run.items():
            c[name], d = Counter(), judge(r["reading"])
            pred = parse_json_answer(r["reading"]["answers"]["extract"]["text"])
            first[name] = fields_of(pred)
            d = {"page": d["page"], "fields": {x["key"]: x for x in d["rows"]}}
            count_page(c[name], pid, *field_rows({"pred": pred}, d, gold), d)
            total[name] += c[name]
        differ = [k for k in first["API"].keys() | first["GPU"].keys() if str(first["API"].get(k)) != str(first["GPU"].get(k))]
        a = run["API"]["reading"]
        same = a["answers"]["markdown"]["text"] == gpu[pid]["reading"]["answers"]["markdown"]["text"]
        asked = len(a["answers"]) + len(a["rereads"]) + len(a.get("look", [])) + len(a.get("alone", {}))
        n += Counter(pages=1, same=same, fields=len(first["API"]), differ=len(differ), asked=asked)
        both = lambda f: f"{f(c['API'])} and {f(c['GPU'])}"  # noqa: E731
        print(f"| {pid} | {len(first['API'])} | {', '.join(sorted(differ)) or 'none'} | {'yes' if same else 'no'} | {both(lambda x: x['plain wrong'])} | "
              f"{both(lambda x: x['accept', True] + x['accept', False])} | {both(lambda x: x['accept', False])} | {asked} | {run['API']['seconds']:.0f} |")
    print(f"\n{n['pages']} pages: {n['differ']} of {n['fields']} fields different, page text the same on {n['same']}, {n['asked']} questions.")
    for name, c in total.items():
        good, bad = c["accept", True], c["accept", False]
        print(f"{name}: {c['plain wrong']} wrong from Patram, {good + bad} accepted, {bad} of them wrong")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    from scripts.saved import unpack
    unpack()
    if "--score" not in sys.argv:
        OUT.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(3) as pool:           # well below the limit of 100 questions a minute
            for line in pool.map(one, drawn()):
                print(line, flush=True)
    score()


if __name__ == "__main__":
    main()
