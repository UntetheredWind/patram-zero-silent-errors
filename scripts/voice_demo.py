"""The voice of the demo video: scripts/record_demo.py --voice uses speak().

    uv run --python 3.12 --with kokoro --with pip --with "torch==2.8.*" python scripts/voice_demo.py          # says one line and checks its length

The voice is Kokoro, an open text-to-speech model that runs on this machine; nothing is sent anywhere.
"""
import re
from functools import lru_cache

import numpy as np
from kokoro import KPipeline

VOICE, SPEED, RATE = "bm_george,am_michael", 1.15, 24000
PAUSE, QUIET, EDGE = 0.35, 0.01, 0.03  # seconds between sentences; loudness that counts as silence; seconds of it kept
# Kokoro reads "Patram" as PAT-ram, and "live" as in "to live"; the name is said PUT-rum, and "live" rhymes with "five".
SAY = [(r"Patram's", "[Patram's](/pˈʌtɹəmz/)"), (r"Patram\b(?!')", "[Patram](/pˈʌtɹəm/)"), (r"\blive\b", "[live](/lˈIv/)")]


@lru_cache(maxsize=1)
def pipe():
    return KPipeline(lang_code="a")


def respell(text: str) -> str:
    for a, b in SAY:
        text = re.sub(a, b, text)
    return text


def sentence(text: str) -> np.ndarray:
    """One sentence, without the silence Kokoro leaves at both ends of it."""
    x = np.concatenate([np.asarray(a, dtype=np.float32) for _, _, a in pipe()(respell(text), voice=VOICE, speed=SPEED)])
    loud = np.flatnonzero(np.abs(x) > QUIET)
    assert loud.size, f"nothing was said for: {text}"
    return x[max(loud[0] - int(EDGE * RATE), 0):loud[-1] + int(EDGE * RATE)]


def speak(text: str, marks: list | None = None) -> np.ndarray:
    """The text at 24 kHz, one sentence at a time. `marks`, if given, gets (start, end, sentence) of each one, in seconds."""
    gap, parts, at = np.zeros(int(PAUSE * RATE), dtype=np.float32), [], 0
    for s in re.split(r"(?<=[.!?:])\s+", text.strip()):
        x = sentence(s)
        if marks is not None:
            marks.append((at / RATE, (at + len(x)) / RATE, s))
        parts += [x, gap]
        at += len(x) + len(gap)
    return np.concatenate(parts[:-1])


if __name__ == "__main__":
    line = "Patram reads it live."
    print("phonemes:", [p for _, p, _ in pipe()(respell(line), voice=VOICE, speed=SPEED)])
    marks: list = []
    took = len(speak(f"{line} {line}", marks)) / RATE
    print(f"two sentences: {took:.2f} s")
    assert 1.5 < took < 5 and len(marks) == 2 and abs(marks[1][0] - marks[0][1] - PAUSE) < 0.01, marks
    print("ok")
