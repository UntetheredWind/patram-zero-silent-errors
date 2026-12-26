"""The judge check with a stand-in for Patram, and pages of odd shapes, colours and files through the own-document command. No GPU, no key.

    python tests/test_smoke.py
"""
import contextlib
import io
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from scripts import check_document  # noqa: E402
from scripts.smoke_test import run  # noqa: E402


def fresh(seed: int) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        return run(Path(tmp), seed, [])


def quiet(argv: list[str], ask) -> tuple[list, str, str]:
    """(results, what was said, why it stopped)"""
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        try:
            return check_document.main(argv, load=lambda _: ask), said.getvalue(), ""
        except SystemExit as e:
            return [], said.getvalue(), str(e)


def odd() -> None:
    noise = lambda w, h: Image.effect_noise((w, h), 60).convert("RGB")  # noqa: E731
    page = noise(300, 400)
    assert check_document.usable(page) is page, "an ordinary page is not touched"
    shapes = {"tall": noise(100, 6000), "wide": noise(6000, 100), "strip": noise(3000, 8), "dot": noise(1, 1), "cmyk": page.convert("CMYK"), "grey16": Image.new("I;16", (300, 400), 40000),
              "clear": Image.new("RGBA", (300, 400), (0, 0, 0, 0)), "bits": page.convert("1")}
    for x in (*shapes.values(), Image.new("RGB", (9000, 7000))):
        w, h = check_document.usable(x.convert("RGB")).size
        assert min(w, h) >= check_document.LEAST and max(w, h) <= check_document.NARROW * min(w, h) and w * h <= check_document.LARGEST, (x.size, w, h)
    sizes = []

    def ask(image, prompt, budget):
        sizes.append(image.size)
        return {"text": "nothing here"}
    with tempfile.TemporaryDirectory() as tmp:
        box, out = Path(tmp) / "in", Path(tmp) / "out"
        box.mkdir()
        for name, x in shapes.items():
            x.save(box / f"{name}.{'jpg' if x.mode == 'CMYK' else 'png'}")
        page.save(box / "many.tif", save_all=True, append_images=[page, page])
        page.save(box / "tall.pdf", save_all=True, append_images=[noise(400, 300)])          # its name is taken by tall.png
        page.save(box / "wide.jpg")
        for kind in ([], ["--kind", "gst"], ["--kind", "receipt"], ["--kind", "slip"], ["--kind", "trade"]):
            results, _, why = quiet([str(box), "--out", str(out), *kind], ask)
            assert not why and len(results) == len(shapes) + 6 and all(r["page"] != "accept" for r in results), (kind, why)
        names = {f.stem for f in out.glob("*.html")}
        assert len(names) == len(shapes) + 6 and {"tall", "tall-page1", "wide", "wide-png", "many-page3"} <= names, names

        # One page that fails does not cost the others, and the command says so.
        calls = iter(range(10**6))

        def fails_first(image, prompt, budget):
            if next(calls) == 0:
                raise RuntimeError("CUDA out of memory. Tried to allocate 2 GiB")
            return {"text": "nothing here"}
        _, said, why = quiet([str(box / "bits.png"), str(box / "many.tif"), "--out", str(out)], fails_first)
        assert "--api" in said and why.strip().startswith("3 pages done, 1 could not be read: bits"), (said, why)
        (box / "old.json").write_text(json.dumps({"no": "reading"}), encoding="utf-8")
        assert "could not be read" in quiet([str(box / "old.json"), "--out", str(out)], ask)[2]


def main() -> None:
    with ProcessPoolExecutor(4) as pool:
        for seed, r in zip(range(16), pool.map(fresh, range(16))):
            assert r["pages"] == 5 and not r["problems"] and not r["wrong"], (seed, r)
            assert r["accepted"] > 0.4 * r["values"], (seed, r)
    odd()
    print("16 fresh sets of bills: every page reported, no planted misread accepted; odd shapes and broken files survived\nok")


if __name__ == "__main__":
    main()
