"""Reader wrong or paper wrong? How often the verdict is right.

    python scripts/score_paper.py              # false alarms on invoices whose paper is right; hits on faulty ones (no GPU)
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.paper import paper_errors  # noqa: E402

RIGHT = {"day 2 invoices": ("outputs/day2", "outputs/day3/design/reread_raw.jsonl"), "day 3 invoices": ("outputs/day3/holdout", None),
         "day 4 invoices": ("outputs/day4/fresh_english", None), "Hindi, day 4 first": ("outputs/day4/run", None),
         "Hindi, day 4 second": ("outputs/day4/fresh_hindi", None)}


def pages(folder: Path, more: Path | None = None) -> list[tuple]:
    text = {r["id"]: r["text"] for r in read_jsonl(folder / "markdown_raw.jsonl")}
    again = defaultdict(list)
    for r in read_jsonl(more or folder / "reread_raw.jsonl"):
        again[r["id"]].append(r)
    return [(r, text.get(r["id"]), again[r["id"]]) for r in read_jsonl(folder / "extract_raw.jsonl")]


def judge_set(job) -> tuple[str, int, list]:
    name, folder, more = job
    ps = pages(ROOT / folder, ROOT / more if more else None)
    return name, len(ps), [(r["id"], e) for r, t, a in ps for e in paper_errors(r, t, a)]


def main() -> None:
    with ProcessPoolExecutor(5) as pool:
        done = list(pool.map(judge_set, [(n, *v) for n, v in RIGHT.items()]))
    print("\n| Bills whose paper is right | pages | wrongly blamed |\n|---|---|---|")
    for name, n, hits in done:
        print(f"| {name} | {n} | {len({i for i, _ in hits})} |")
    for name, _, hits in done:
        for i, e in hits:
            print("  false alarm:", name, i, e)
    stress = ROOT / "outputs/day5/stress"
    if not (stress / "extract_raw.jsonl").exists():
        return
    c, wrong = defaultdict(Counter), []
    for r, t, a in pages(stress):
        lab = json.loads((ROOT / f"data/stress/labels/{r['id']}.json").read_text(encoding="utf-8"))
        found = paper_errors(r, t, a)
        g = f"wrong on the paper: {lab['strength']}" if lab["condition"] == "misprint" else f"paper right: {lab['condition']}"
        c[g]["pages"] += 1
        c[g]["said"] += bool(found)
        c[g]["named"] += any(set(e["fields"]) & set(lab.get("wrong_on_paper", [])) for e in found)
        if bool(found) != (lab["condition"] == "misprint"):
            wrong.append((r["id"], found))
    print("\n| Stress pages | pages | said: this bill disagrees with itself | and points at the wrong value |\n|---|---|---|---|")
    for g in sorted(c):
        print(f"| {g} | {c[g]['pages']} | {c[g]['said']} | {c[g]['named'] if g.startswith('wrong') else '-'} |")
    for x in wrong:
        print("  not as it should be:", *x)


if __name__ == "__main__":
    main()
