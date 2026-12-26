"""Put the handwritten and the Gemini-made mandi slips into one set with one answer key.

    python scripts/make_slip_set.py      # -> data/slips/set/{images,labels.jsonl,manifest.jsonl} + the two upload files

`on_paper` is what the paper says, right or wrong. `sums_give` is what the arithmetic would give.
"""
from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SLIPS = ROOT / "data/slips"
# The photo saved as slip_02 shows slip 4 of the guide and the other way round.
PHOTO_OF = {"real_02": "slip_04", "real_04": "slip_02"}
WRITER = {"real_01": "A", "real_02": "A", "real_03": "A", "real_04": "A",
          "real_05": "B", "real_06": "B", "real_07": "B", "real_08": "B"}
# Checked by eye against the photos. The writer of slip 3 wrote the net weight as 6800 while correcting it (1860 - 60 = 1800).
WRITTEN = {"real_03": {"net_kg": 6800}}
NOTES = {"real_03": "photo is sideways; net weight miswritten as 6800 next to a crossed-out number",
         "real_04": "rate is overwritten: meant as 5900, can be taken for 5100",
         "real_07": "gross weight 433 crossed out, 432 beside it"}
CHARGE = {"तुलाई": "weighing", "मजदूरी": "labour", "आढ़त": "commission", "धर्मादा": "charity"}
NUMBERS = ["gross_kg", "bags_kg", "net_kg", "rate_per_quintal", "amount", "paid"]


def lines(k: dict) -> dict:
    """The names as written in Hindi, from the text the slip was copied from."""
    t = [x for x in k["hindi"].splitlines() if x.strip()]
    get = lambda w: next(x.split(":", 1)[1].strip() for x in t if x.startswith(w + ":"))  # noqa: E731
    return {"trader": t[0], "farmer": get("किसान"), "crop": get("फसल")}


def rows():
    for k in json.loads((SLIPS / "real/key.json").read_text(encoding="utf-8")):
        paper = {**k["on_paper"], **lines(k), **WRITTEN.get(k["id"], {})}
        photo = SLIPS / "real" / f"{PHOTO_OF.get(k['id'], k['id'].replace('real', 'slip'))}.jpg"
        yield photo, {"id": k["id"], "source": "real handwriting", "writer": WRITER[k["id"]],
                      "digits": "devanagari" if "१" in k["digits"] else "latin", "note": NOTES.get(k["id"], ""),
                      "on_paper": paper, "sums_give": k["sums_give"]}
    for k in json.loads((SLIPS / "gemini/key.json").read_text(encoding="utf-8")):
        n = int(k["id"][-2:])
        photo = next(p for p in SLIPS.glob("gemini/slip *.png") if int(p.stem.split()[1]) == n)
        p = k["printed"]
        paper = {**p, "charges": {CHARGE.get(c, c.lower()): v for c, v in p["charges"].items()}}
        for name in NUMBERS:
            paper.setdefault(name, None)
        yield photo, {"id": f"gemini_{n:02d}", "source": "synthetic handwriting (Gemini)", "writer": "Gemini",
                      "digits": k["digits"], "note": k["trap"], "on_paper": paper, "sums_give": k["sums_give"]}


if __name__ == "__main__":
    out = SLIPS / "set"
    (out / "images").mkdir(parents=True, exist_ok=True)
    labels, manifest = [], []
    for photo, row in rows():
        target = out / "images" / f"{row['id']}.jpg"
        if photo.suffix == ".jpg":
            shutil.copyfile(photo, target)
        else:
            image = Image.open(photo).convert("RGB")
            image.thumbnail((1600, 1600))   # 2048 px PNG, 8 MB each
            image.save(target, quality=88)
        labels.append(row)
        manifest.append({"id": row["id"], "template": "slip", "image": f"images/{row['id']}.jpg"})
        if row["id"] == "real_03":   # the same photo turned upright, to see what the sideways photo costs
            Image.open(photo).rotate(-90, expand=True).save(out / "images/real_03_upright.jpg", quality=88)
            labels.append({**row, "id": "real_03_upright", "note": "slip 3 turned upright", "copy_of": "real_03"})
            manifest.append({"id": "real_03_upright", "template": "slip", "image": "images/real_03_upright.jpg"})
    for name, data in (("labels", labels), ("manifest", manifest)):
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data), encoding="utf-8")
    up = ROOT / "outputs/day4/upload_slips"
    up.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(up / "patram_slips.zip", "w") as z:   # images only: the answer key stays here
        for m in manifest:
            z.write(out / m["image"], m["image"])
        z.write(out / "manifest.jsonl", "manifest.jsonl")
    print(len(manifest), "slips,", round((up / "patram_slips.zip").stat().st_size / 1e6, 1), "MB")
