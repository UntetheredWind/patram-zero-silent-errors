"""Patram's redaction, tried on the handwritten mandi slips: is the farmer's name gone, and are the numbers still there?

    python scripts/score_redaction.py          # scores the saved answers; no key, no GPU
    python scripts/score_redaction.py --ask    # first reads the 18 pages through BharatGen's API (needs PATRAM_API_KEY; one question a page)
    python scripts/score_redaction.py --probe  # 8 more questions: two other wordings on four pages, looked at afterwards

Why: a trader who shares a slip (with an accountant, a helper, another AI) should not have to share whose slip it is. BharatGen's playground shows
redaction under "OCR 3.0 > What to hide": the usual question plus "but redact every piece of personal information"; the model decides by meaning what is
personal. We ask exactly that:

    Parse this document to Markdown, but redact every piece of personal information.

WRITTEN BEFORE ANY ANSWER WAS SEEN (27 December 2026). Each page is compared with the plain reading of the same page that we saved earlier
(outputs/day4/slips, the same model, on a GPU) and with the answer key:

    name left      the farmer's name of the key, or the name the plain reading had, is still in the answer
    numbers        of the numbers, slip number and date that the plain page text showed: kept, lost (no longer found) or changed (another value)
    trader         the trader's name is a business, not a person: we count whether it was hidden, and judge nothing
    checks         the slip rules run on the redacted text in place of the plain page text: how many values do they still accept, and are any wrong?

Our own masking, to compare with: the plain page text, with the farmer's name as Patram's JSON answer gave it replaced by [REDACTED]. It needs no new
question, and it leaves a name only where the page text spells it differently from the JSON answer.

We would offer Patram's redaction for sharing a slip only if on these pages no farmer's name is left and no number that the plain reading showed is lost
or changed. Every name on these slips is invented.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.extract import MARKDOWN_PROMPT, parse_json_answer  # noqa: E402
from patram_trust.memory import plain_name  # noqa: E402
from patram_trust.slip import CODES, NUMBERS, decide_slip, from_json, from_text  # noqa: E402
from scripts.score_slips import same, truth_of  # noqa: E402

PROMPT = MARKDOWN_PROMPT.rstrip(".") + ", but redact every piece of personal information."
RUN, SLIPS, SET = ROOT / "outputs/day11/redaction_raw.jsonl", ROOT / "outputs/day4/slips", ROOT / "data/slips/set"
MARK = "[REDACTED]"
# Looked at AFTER the answers, and no part of the rule above: is it the wording? Four pages, two other wordings. The first is the playground's own
# example ("Read ... as HTML, but redact every piece of personal information"), the second names what to hide.
PROBE = ROOT / "outputs/day11/redaction_probe_raw.jsonl"
PAGES = ["real_01", "real_06", "gemini_03", "gemini_09"]
OTHER = {"as HTML": "Read this slip as HTML, but redact every piece of personal information.",
         "names named": "Parse this document to Markdown. Replace the name of every person with [REDACTED]."}


def ask_all(probe: bool = False) -> None:
    """One question a page; an answer already saved is not asked for again."""
    from PIL import Image

    from patram_trust import api
    secret = api.key()
    if not secret:
        raise SystemExit("No key: put PATRAM_API_KEY=... into .env")
    run = PROBE if probe else RUN
    done = {(r["id"], r["prompt"]) for r in read_jsonl(run)} if run.exists() else set()
    run.parent.mkdir(parents=True, exist_ok=True)
    ask = api.reader(secret)
    with run.open("a", encoding="utf-8") as out:
        for row in read_jsonl(SET / "manifest.jsonl"):
            for prompt in (OTHER.values() if probe else [PROMPT]):
                if (row["id"], prompt) in done or probe and row["id"] not in PAGES:
                    continue
                a = ask(Image.open(SET / row["image"]), prompt, 2500)
                out.write(json.dumps({"id": row["id"], "prompt": prompt} | a, ensure_ascii=False) + "\n")
                out.flush()
                print(f"  {row['id']}: {a['seconds']} s", flush=True)
    print(f"{ask.state['calls']} calls to the API")


def has(text: str, name) -> bool:
    return bool(plain_name(name)) and plain_name(name) in plain_name(text)


def numbers(text: str) -> dict:
    """What from_text finds, with slip number and date as the slip rules find them in a page text."""
    found = from_text(text)
    d = decide_slip({"slip": "", "slip_copy": ""}, text)["fields"]
    return {k: found.get(k) for k in NUMBERS} | {k: d.get(k, {}).get("read") for k in CODES}


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if "--ask" in argv:
        ask_all()
    if "--probe" in argv:
        ask_all(probe=True)
    if not RUN.exists():
        print("Patram's redaction on the slips: not read yet (python scripts/score_redaction.py --ask)")
        return
    red = {r["id"]: r["text"] for r in read_jsonl(RUN)}
    got = {p: {r["id"]: r["text"] for r in read_jsonl(SLIPS / f"{p}_raw.jsonl")} for p in ("slip", "slip_copy", "markdown")}
    c, notes, names = Counter(), [], {}
    for row in read_jsonl(SET / "labels.jsonl"):
        i, t = row["id"], truth_of(row)
        if i not in red or i not in got["markdown"]:
            continue
        plain, new = got["markdown"][i], red[i]
        c["pages"] += 1
        c["marked"] += MARK.lower() in new.lower()
        answers = {p: got[p].get(i, "") for p in ("slip", "slip_copy")}
        read_names = [from_json(parse_json_answer(a)).get("farmer_name") for a in answers.values()]
        farmer = [t["farmer_name"], *read_names]
        names[i] = farmer
        left = [n for n in farmer if has(new, n)]
        c["name left"] += bool(left)
        c["trader hidden"] += not has(new, t["trader_name"]) and has(plain, t["trader_name"])
        c["trader shown before"] += has(plain, t["trader_name"])
        masked = plain
        for n in dict.fromkeys(x for x in read_names if x):
            masked = masked.replace(str(n), MARK)
        c["own masking: name left"] += any(has(masked, n) for n in farmer)
        c["plain: name there"] += any(has(plain, n) for n in farmer)
        before, after = numbers(plain), numbers(new)
        for k, v in before.items():
            if v is None:
                continue
            what = "kept" if after[k] == v or k in CODES and str(after[k]) == str(v) else "lost" if after[k] is None else "changed"
            c["numbers", what] += 1
            if what != "kept":
                notes.append(f"{i} {k}: plain reading {v}, redacted {after[k]}, on paper {t.get(k)}")
        for name, page in (("plain", plain), ("redacted", new)):
            d = decide_slip(answers, page)
            for k, f in d["fields"].items():
                if k in NUMBERS + CODES and f["decision"] == "accept":
                    ok = f["value"] is not None and t[k] is not None and same(k, f["value"], t[k])
                    c["accepted", name, ok] += 1
        if left:
            notes.append(f"{i}: the farmer's name is still there ({left[0]})")
    n, total = c["pages"], sum(v for k, v in c.items() if isinstance(k, tuple) and k[0] == "numbers")
    print(f"Patram's redaction on the handwritten mandi slips ({n} pages; asked: \"{PROMPT}\")\n")
    print("| | Patram's redaction | our own masking of the plain reading |\n|---|---|---|")
    print(f"| pages with the farmer's name still readable (it was readable on {c['plain: name there']} before) | **{c['name left']}** | {c['own masking: name left']} |")
    print(f"| numbers, slip numbers and dates the plain reading showed ({total}): kept / lost / changed | {c['numbers', 'kept']} / **{c['numbers', 'lost']}** / **{c['numbers', 'changed']}** | {total} / 0 / 0 |")
    print(f"| values our slip rules accept with this text as the page text, and wrong among them | {c['accepted', 'redacted', True] + c['accepted', 'redacted', False]}, {c['accepted', 'redacted', False]} wrong | "
          f"{c['accepted', 'plain', True] + c['accepted', 'plain', False]}, {c['accepted', 'plain', False]} wrong |")
    print(f"\nPages where Patram wrote {MARK} at all: {c['marked']} of {n}. The trader's name, a business: hidden on {c['trader hidden']} of the {c['trader shown before']} pages that showed it.")
    passed = not c["name left"] and not c["numbers", "lost"] and not c["numbers", "changed"]
    print("Rule fixed beforehand (no name left, no number lost or changed): " + ("passed." if passed else "NOT passed, so we do not offer it for sharing a slip."))
    if PROBE.exists():
        print("\nLooked at afterwards, no part of the rule: the same request in other words, on 4 of the pages.")
        for prompt in OTHER.values():
            rows = [r for r in read_jsonl(PROBE) if r["prompt"] == prompt]
            named = sum(any(has(r["text"], n) for n in names[r["id"]]) for r in rows)
            marked = sum(MARK.lower() in r["text"].lower() for r in rows)
            cut = sum(bool(r["truncated"]) for r in rows)
            print(f"  \"{prompt}\": {MARK} written on {marked} of {len(rows)}, the farmer's name still readable on {named}" + (f", {cut} answer never reached the slip's text" if cut else ""))
    if "-v" in argv:
        print("\n".join(notes))


if __name__ == "__main__":
    main()
