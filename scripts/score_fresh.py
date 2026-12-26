"""Score the fresh stress pages (seed 37), which the rules changed on day 5 have never seen. Once, with the rules frozen.

    python scripts/score_fresh.py -v           # also printed by scripts/evaluate.py

Three tables: what reaches the user; reader wrong or paper wrong; and the 20 crooked pages of the first stress set, read as
they were and read again after straightening, judged by the same rules.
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
from scripts.score_stress import DATA, HEAD, RUN, line, load, stress_page  # noqa: E402

FRESH, KEYS = "outputs/day5/stress_fresh", "data/stress_fresh"
GROUPS = ["Blur, strong", "Photocopy, strong", "Skew, strong, straightened", "Wrong on the paper", "Wrong on the paper and blurred"]


def group(lab: dict) -> str:
    if lab["condition"] == "misprint":
        return "Wrong on the paper" + (" and blurred" if lab.get("damage") else "")
    return f"{lab['condition'].capitalize()}, strong" + (", straightened" if lab["condition"] == "skew" else "")


def jobs(folder: Path, prefix: str, data: Path) -> list[tuple]:
    text = {r["id"]: r["text"] for r in read_jsonl(folder / "markdown_raw.jsonl")}
    again = defaultdict(list)
    for r in read_jsonl(folder / "reread_raw.jsonl"):
        again[r["id"]].append(r)
    out = []
    for r in read_jsonl(folder / "extract_raw.jsonl"):
        if r["id"].startswith(prefix):
            lab = json.loads((data / f"labels/{r['id'][len(prefix):]}.json").read_text(encoding="utf-8"))
            out.append(({**r, "id": r["id"][len(prefix):]}, text.get(r["id"]), again[r["id"]], lab))
    return out


def table(pool, title: str, named: list[tuple[str, tuple]], order: list[str]) -> list[tuple]:
    c, pages, silent = defaultdict(Counter), defaultdict(Counter), []
    for (g, _), r in zip(named, pool.map(stress_page, [j for _, j in named], chunksize=4)):
        c[g].update(r["c"])
        pages[g][r["page"]] += 1
        silent += [(g, *x) for x in r["silent"]]
    print(f"\n{title}\n\n| Page | " + HEAD)
    for g in order:
        if g in c:
            print(line(g, c[g], pages[g]))
    print(line("All", sum(c.values(), Counter()), sum(pages.values(), Counter())))
    return silent


def main(verbose: bool = False) -> None:
    if not (ROOT / FRESH / "extract_raw.jsonl").exists():
        print("\nFresh stress pages: not read yet")
        return
    fresh = jobs(ROOT / FRESH, "fresh_", ROOT / KEYS)
    after = jobs(ROOT / FRESH, "seen_", ROOT / DATA)
    ids = {j[0]["id"] for j in after}
    before = [j for j in load(ROOT / RUN, ROOT / DATA) if j[0]["id"] in ids]
    with ProcessPoolExecutor(6) as pool:
        silent = table(pool, "Fresh stress pages, 10 other invoices: scored once, rules frozen beforehand", [(group(j[3]), j) for j in fresh], GROUPS)
        named = [(f"Turned by {5 if j[3]['strength'] == 'medium' else 10} degrees, {w}", j) for w, js in (("read as it was", before), ("straightened first", after)) for j in js]
        table(pool, "Does straightening help? The 20 crooked pages of the first set, under today's rules", named, sorted({g for g, _ in named}))
    c = defaultdict(Counter)
    for rec, text, again, lab in fresh:
        found, g = paper_errors(rec, text, again), group(lab)
        faulty = lab["condition"] == "misprint"
        c[g]["pages"] += 1
        c[g]["said"] += bool(found)
        c[g]["right"] += faulty and any(set(e["fields"]) & set(lab["wrong_on_paper"]) for e in found)
        if verbose and bool(found) != faulty:
            print("verdict:", rec["id"], found)
    print("\n| Reader wrong or paper wrong? | pages | said: this bill disagrees with itself | and points at the wrong value |\n|---|---|---|---|")
    for g in GROUPS:
        print(f"| {g} | {c[g]['pages']} | {c[g]['said']} | {c[g]['right'] if g.startswith('Wrong') else '-'} |")
    for x in silent if verbose else []:
        print("silent:", *x, sep=" | ")


if __name__ == "__main__":
    main("-v" in sys.argv)
