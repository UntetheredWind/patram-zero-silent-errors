"""docs/writeup.tex -> docs/writeup.pdf. Fails if it is longer than the two pages the organisers allow.

    python scripts/make_writeup.py            # needs one of: tectonic, latexmk, pdflatex (on the PATH, or its path in the variable TEX)

Without LaTeX on this computer: upload docs/writeup.tex, docs/tradeoff.png, docs/demo.png and docs/demo_slip.png to overleaf.com and save the PDF as docs/writeup.pdf.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pypdfium2

DOCS = Path(__file__).resolve().parents[1] / "docs"
HOW = {"tectonic": ["--outdir"], "latexmk": ["-pdf", "-interaction=nonstopmode", "-halt-on-error", "-outdir"], "pdflatex": ["-interaction=nonstopmode", "-halt-on-error", "-output-directory"]}

if __name__ == "__main__":
    tool = os.environ.get("TEX") or next(filter(None, map(shutil.which, HOW)), None)
    if not tool:
        sys.exit(__doc__)
    with tempfile.TemporaryDirectory() as tmp:
        for _ in range(2 if Path(tool).stem == "pdflatex" else 1):
            r = subprocess.run([tool, *HOW[Path(tool).stem.lower()], tmp, "writeup.tex"], cwd=DOCS, capture_output=True, encoding="utf-8", errors="replace")
        if r.returncode:
            sys.exit((r.stdout + r.stderr)[-3000:])
        pdf = pypdfium2.PdfDocument(Path(tmp) / "writeup.pdf")
        pages = len(pdf)
        pdf.close()
        if pages <= 2:
            shutil.copyfile(Path(tmp) / "writeup.pdf", DOCS / "writeup.pdf")
    text = (DOCS / "writeup.tex").read_text(encoding="utf-8")
    left = len(re.findall(r"\\open\{", re.sub(r"(?m)%.*$", "", text)))
    print(f"{pages} pages, {left} gaps still marked" + ("" if pages <= 2 else ". Too long: docs/writeup.pdf was not changed"))
    raise SystemExit(pages > 2)
