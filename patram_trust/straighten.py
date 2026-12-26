"""Turn a crooked scan upright before Patram reads it. On pages turned by 10 degrees it mixes up the rows of a table.

The angle is the one at which the ink falls into the clearest rows. A page that is straight already comes back untouched.
"""
from __future__ import annotations

LIMIT, LEAST = 15.0, 0.4         # degrees looked at to either side; anything smaller is left alone


def angle(image) -> float:
    """Degrees the page has to be turned (counter-clockwise) to be level."""
    import cv2
    import numpy as np
    grey = np.asarray(image.convert("L"))
    scale = 800 / max(grey.shape)
    small = cv2.resize(grey, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ink = cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 15)
    h, w = ink.shape

    def clear(a: float) -> float:
        turned = cv2.warpAffine(ink, cv2.getRotationMatrix2D((w / 2, h / 2), a, 1), (w, h), flags=cv2.INTER_NEAREST)
        rows = turned.sum(axis=1, dtype=np.float64)
        return float(((rows[1:] - rows[:-1]) ** 2).sum())
    best = max(np.arange(-LIMIT, LIMIT + 0.1, 1.0), key=clear)
    return float(max(np.arange(best - 1, best + 1.01, 0.1), key=clear))


def straighten(image):
    """(the page upright, the angle it was turned by)"""
    a = angle(image)
    if abs(a) < LEAST:
        return image, 0.0
    return image.rotate(a, resample=3, expand=True, fillcolor="white"), round(a, 1)
