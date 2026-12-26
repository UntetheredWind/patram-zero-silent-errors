"""Damage a clean page image the way real copies and photos do. Same page, same strength and same seed: same result."""
from __future__ import annotations

import cv2
import numpy as np

BLUR = {"light": 1.2, "medium": 2.0, "strong": 3.0}         # Gaussian sigma in pixels, on a page about 1190 px wide
SKEW = {"light": 2.0, "medium": 5.0, "strong": 10.0}        # degrees
COPY = {"light": 1, "strong": 3}                            # times copied


def blur(img: np.ndarray, strength: str, rng: np.random.Generator) -> np.ndarray:
    return cv2.GaussianBlur(img, (0, 0), BLUR[strength])


def skew(img: np.ndarray, strength: str, rng: np.random.Generator) -> np.ndarray:
    """Turned either way, on a white page large enough to lose nothing."""
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), SKEW[strength] * rng.choice([-1, 1]), 1.0)
    c, s = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * s + w * c), int(h * c + w * s)
    m[:, 2] += [(nw - w) / 2, (nh - h) / 2]
    return cv2.warpAffine(img, m, (nw, nh), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


def photocopy(img: np.ndarray, strength: str, rng: np.random.Generator) -> np.ndarray:
    """Each copy: grey, a little soft, harder contrast, faded bands where toner ran low, specks, and a dark edge."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    h, w = g.shape
    for _ in range(COPY[strength]):
        g = cv2.GaussianBlur(g, (0, 0), 0.7)
        g = 255 / (1 + np.exp(-(g - 140) / 28))                                     # contrast
        fade = np.interp(np.arange(w), np.linspace(0, w, 7), rng.uniform(0.0, 0.30, 7)).astype(np.float32)
        g = g + (255 - g) * fade[None, :]
        g += cv2.GaussianBlur(rng.normal(0, 14, (h, w)).astype(np.float32), (0, 0), 0.6)
        for value, n in ((30, h * w // 9000), (245, h * w // 6000)):                # toner specks and drop-outs
            ys, xs = rng.integers(0, h, n), rng.integers(0, w, n)
            for y, x, r in zip(ys, xs, rng.integers(0, 2, n)):
                cv2.circle(g, (int(x), int(y)), int(r), float(value), -1)
        edge = int(w * 0.012)
        g[:, :edge] = np.minimum(g[:, :edge], np.linspace(70, 235, edge, dtype=np.float32)[None, :])
        g = np.clip(g, 0, 255)
    return cv2.cvtColor(g.astype(np.uint8), cv2.COLOR_GRAY2BGR)


KINDS = {"blur": blur, "skew": skew, "photocopy": photocopy}


def damage(img: np.ndarray, kind: str, strength: str, seed: int) -> np.ndarray:
    return KINDS[kind](img, strength, np.random.default_rng(seed))
