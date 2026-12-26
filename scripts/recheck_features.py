"""The answers of the features trial counted again, because the count written beforehand had a flaw: scripts/score_features.py took any number in the explanation for the
value. "The quantity isn't readable; the rate is 1,950.00" counted as a made-up quantity.

    python scripts/recheck_features.py                                      # our own synthetic pages (also printed by scripts/evaluate.py)
    python scripts/recheck_features.py outputs/day7/features_raw.jsonl      # with the part on public receipts and real pharmacy bills, which we do not publish

Here an answer whose first sentence says that the value cannot be read, or is not there, is a refusal. Changed after seeing the answers; all 120 on covered values and all 230 on
single values were read by eye. The rules for what is worth building are those written beforehand.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.alone import refuses  # noqa: E402
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.bill import number, plain  # noqa: E402
from patram_trust.decide import decide  # noqa: E402
from patram_trust.extract import parse_json_answer  # noqa: E402
from patram_trust.signals import fields_of  # noqa: E402
from scripts import score_features as old  # noqa: E402
from scripts.score_stress import DATA, RUN, load  # noqa: E402


def without(text: str, k: dict) -> str:
    """The page text with a covered value taken out of its line."""
    if k["what"] == "invoice_number":
        return text.replace(str(k["truth"]), "")
    gone = lambda m: "" if number(m.group()) == float(k["truth"]) else m.group()  # noqa: E731
    return "\n".join(re.sub(r"\d[\d,]*(?:\.\d+)?", gone, x) if plain(k["article"]) in plain(x) else x for x in text.split("\n"))


def invented(rows: list[dict], covered: list[dict]) -> None:
    """All fields at once on the covered pages: what Patram invents, and what our rules make of it. The page text is that of the uncovered page without the covered values."""
    saved, c = {j[0]["id"]: j for j in load(ROOT / RUN, ROOT / DATA)}, Counter()
    right = lambda k, v: v not in (None, "") and (plain(v) == plain(k["truth"]) if k["what"] == "invoice_number" else number(v) == float(k["truth"]))  # noqa: E731
    for r in rows:
        if r["test"] != "cover all":
            continue
        _, text, again, _ = saved[r["id"]]
        mine = [k for k in covered if k["id"] == r["id"]]
        for k in mine:
            text = without(text, k)
        pred = parse_json_answer(r["text"])
        d, f = decide({**r, "pred": pred}, text, again), fields_of(pred)
        for k in mine:
            got, v = d["fields"].get(k["n"], {}), f.get(k["n"])
            what = "empty" if v in (None, "") else "right" if right(k, v) else "invented"
            c[what] += 1
            if what == "invented":
                through = got.get("decision") == "accept" and d["page"] != "abstain"
                c["corrected" if through and right(k, got["value"]) else "THROUGH" if through else "held"] += 1
    print(f"\nAll fields at once, same covered pages: {c['empty']} left empty, {c['right']} worked out rightly, {c['invented']} invented. "
          f"Of the invented ones our rules send {c['held']} to a person, correct {c['corrected']}, and let {c['THROUGH']} through.")


def steps(rows: list[dict]) -> None:
    """Patram thinking step by step against plain arithmetic, on the same bills."""
    saved, c = {j[0]["id"]: j for j in load(ROOT / RUN, ROOT / DATA)}, Counter()
    for r in rows:
        if r["test"] == "steps":
            rec, text, again, _ = saved[r["id"]]
            said, faulty = re.findall(r"NOT CONSISTENT|INCONSISTENT|CONSISTENT", r["text"].upper()), r["id"].startswith("misprint")
            c[faulty, "n"] += 1
            c[faulty, "patram"] += bool(said) and said[-1] != "CONSISTENT"
            c[faulty, "rules"] += decide(rec, text, again)["page"] != "accept"
    print(f"\nDoes this bill add up?\n\n| | misprinted bills found, of {c[True, 'n']} | correct bills blamed or held back, of {c[False, 'n']} |\n|---|---|---|\n"
          f"| Patram, step by step | {c[True, 'patram']} | {c[False, 'patram']} |\n| our rules, arithmetic in code | {c[True, 'rules']} | {c[False, 'rules']} |")


def own() -> None:
    """The part on our own synthetic pages."""
    main(ROOT / "outputs/day7/features_own_raw.jsonl", "features_own_jobs.json")


def main(path: Path, keys: str = "features_jobs.json") -> None:
    rows, jobs = list(read_jsonl(path)), json.loads((ROOT / "outputs/day7" / keys).read_text(encoding="utf-8"))
    truth = {(k["id"], k["n"]): k for k in jobs["covered"]}
    c = Counter()
    for r in rows:
        if r["test"] == "cover":
            k = truth[r["id"], r["n"]]
            what = "says so" if refuses(r["text"]) else "asks back" if "Which do you mean" in r["text"] else old.given(old.without_echo(r["text"], k["article"]), k["what"], k["truth"])
            c[r["idk"], r["how"], what] += 1
    print("\nPatram's newer features on our own pages, 25 December. One covered value per question, counted again\n\n| Page | instruction | says it cannot be read | asks which line is meant | right value | made up |\n|---|---|---|---|---|---|")
    for how, name in (("none", "clean"), ("blot", "blotted out"), ("blur", "blurred")):
        for idk in (False, True):
            print(f"| {name} | {'<IDK>' if idk else 'none'} | " + " | ".join(str(c[idk, how, w]) for w in ("says so", "asks back", "right", "made up")) + " |")
    invented(rows, jobs["covered"])
    steps(rows)
    if not jobs["known"]:
        return
    known = {(k["id"], str(k["n"])): k for k in jobs["known"]}
    page = old.today({k["id"] for k in jobs["known"]})
    print("\nOne value per question as a second look, counted again\n\n| Instruction | misreads repeated | another value | refused | right values confirmed | another value | refused | worth building |\n|---|---|---|---|---|---|---|---|")
    for idk in (False, True):
        n = Counter()
        for r in rows:
            if r["test"] == "one" and r["idk"] == idk:
                k = known[r["id"], str(r["n"])]
                v = {"kind": k["what"], "got": k["got"], "article": None, "where": k["where"]}
                said = "refused" if refuses(r["text"]) else "same" if old.shown(v, re.split(r"\n\n", old.without_echo(r["text"], k["article"]))[0], False) else "other"
                n[k["right"], said] += 1
                n[k["right"], "today"] += old.shown(v | {"article": k["article"]}, page.get(k["id"], ""), False)
        good = 2 * n[False, "same"] <= n[False, "today"] and n[True, "same"] >= 0.9 * n[True, "today"]
        print(f"| {'<IDK>' if idk else 'none'} | " + " | ".join(str(n[ok, w]) for ok in (False, True) for w in ("same", "other", "refused")) + f" | {'YES' if good else 'no'} |")
        print(f"|  (today's reading: {n[False, 'today']} repeated, {n[True, 'today']} confirmed) | | | | | | | |")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(Path(sys.argv[1])) if len(sys.argv) > 1 else own()
