"""Raster: page image extraction and staff-line detection (strip tracking, handles skew/curvature)."""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from .. import pdf as pdflib


def page_image(pdf, page_no: int, dpi: int, out_png) -> np.ndarray:
    """Return a boolean ink array for the page. Uses the embedded scan at native resolution when the
    page is a single full-page image, otherwise renders at `dpi`."""
    arr = pdflib.full_page_scan(pdf, page_no)
    if arr is None:
        arr = pdflib.render(pdf, page_no, dpi, gray=True)
    if arr.mean() < 128:  # inverted (1-bit images with ImageMask semantics)
        arr = 255 - arr
    Image.fromarray(arr).save(out_png)
    return arr < 128


def long_horizontal(ink: np.ndarray, minlen: int) -> np.ndarray:
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (minlen, 1))
    return cv2.morphologyEx(ink.astype(np.uint8), cv2.MORPH_OPEN, k).astype(bool)


def _row_groups(mask_rows: np.ndarray):
    idx = np.where(mask_rows)[0]
    if len(idx) == 0:
        return []
    groups, g = [], [idx[0]]
    for i in idx[1:]:
        if i - g[-1] <= 2:
            g.append(i)
        else:
            groups.append(g); g = [i]
    groups.append(g)
    return [float(np.mean(g)) for g in groups]


def estimate_spacing(lh: np.ndarray) -> float:
    H, W = lh.shape
    diffs = []
    for x0 in np.linspace(W * 0.15, W * 0.8, 8).astype(int):
        ys = _row_groups(lh[:, x0:x0 + 100].mean(1) > 0.5)
        diffs += list(np.diff(ys))
    diffs = np.array([d for d in diffs if 6 < d < 200])
    hist = np.bincount(np.round(diffs).astype(int))
    mode = int(np.argmax(hist))
    near = diffs[np.abs(diffs - mode) <= 3]
    return float(near.mean())


def _repair_lines(fits, sp, W):
    """A line whose fit wanders away from its neighbours (tracking lost on dense orchestral pages)
    is replaced by the median of the other lines, shifted by its nominal offset."""
    xs = np.linspace(W * 0.08, W * 0.92, 15)
    Y = np.array([[np.polyval(c, x) for x in xs] for c in fits])   # 5 x n
    k = np.arange(5)[:, None]
    # this staff's own spacing (robust to one bad line), not the page estimate
    sp = float(np.median(np.median(np.diff(Y, axis=0), axis=0)))
    base = np.median(Y - k * sp, axis=0)                           # implied top line per x
    # 0.2 sp: a bottom line tracked 10 px (0.24 sp) too high turned K.545 m72 G2 into F2
    bad = [i for i in range(5) if np.abs(Y[i] - (base + i * sp)).max() > 0.2 * sp]
    if not bad or len(bad) > 2:
        return fits
    good = [i for i in range(5) if i not in bad]
    out = list(fits)
    for i in bad:
        j = min(good, key=lambda g: abs(g - i))
        c = list(fits[j]); c[-1] += float(np.median(base + i * sp - Y[j]))
        out[i] = c
    return out


def _support(c, lh, xs):
    H = lh.shape[0]
    hit = 0
    for x in xs:
        y = int(round(np.polyval(c, x)))
        if 2 <= y < H - 3 and lh[y - 2:y + 3, int(x)].any():
            hit += 1
    return hit / len(xs)


def _best_window(fits, lh, sp, W):
    """The 5 tracked lines may be shifted by one line (a long beam or a neighbour's line taken as
    the top/bottom line). Compare the ink support of the lines one space above/below and shift."""
    xs = np.linspace(W * 0.1, W * 0.9, 40)
    shift = lambda c, d: list(c[:-1]) + [c[-1] + d]
    ext = [shift(fits[0], -sp)] + list(fits) + [shift(fits[4], sp)]
    sup = [_support(c, lh, xs) for c in ext]
    best = max(range(3), key=lambda k: (sum(sup[k:k + 5]), k == 1))
    if best == 1 or sum(sup[best:best + 5]) < sum(sup[1:6]) + 0.6:
        return fits
    return ext[best:best + 5]


def detect_staves(ink: np.ndarray) -> list[dict]:
    H, W = ink.shape
    lh = long_horizontal(ink, max(40, W // 80))
    sp = estimate_spacing(lh)
    tol_lo, tol_hi = 0.85 * sp, 1.15 * sp
    SW = max(50, int(2.4 * sp))
    win = max(4, int(0.15 * sp))

    def seeds(sx):
        ys = _row_groups(lh[:, sx:sx + SW].mean(1) > 0.5)
        out, i = [], 0
        while i < len(ys) - 4:
            d = np.diff(ys[i:i + 5])
            if all(tol_lo < v < tol_hi for v in d):
                out.append([(sx, y) for y in ys[i:i + 5]]); i += 5
            else:
                i += 1
        return out

    allst = []
    for sx in np.linspace(W * 0.12, W * 0.88, 12).astype(int):
        for s in seeds(sx):
            if all(abs(s[0][1] - o[0][1]) > 3 * sp for o in allst):
                allst.append(s)
    allst.sort(key=lambda s: s[0][1])
    staves = []
    for s in allst:
        fits = []
        for sx, y0 in s:
            pts = {sx + SW / 2: y0}
            for direction in (-1, 1):
                y, x = y0, sx
                while True:
                    x += direction * SW
                    if x < 0 or x + SW > W:
                        break
                    w = lh[int(y - win):int(y + win + 1), x:x + SW].mean(1)
                    if len(w) == 0 or w.max() < 0.3:
                        continue
                    cand = np.where(w >= w.max() * 0.7)[0]
                    y = int(y - win) + cand.mean()
                    pts[x + SW / 2] = y
            p = np.array(sorted(pts.items()))
            deg = 3 if len(p) > 6 else 1
            fits.append(np.polyfit(p[:, 0], p[:, 1], deg).tolist())
        fits = _repair_lines(fits, sp, W)
        fits = _best_window(fits, lh, sp, W)
        cols = []
        for x in range(0, W, 10):
            hit = 0
            for c in fits:
                y = int(round(np.polyval(c, x)))
                if 2 <= y < H - 3 and lh[y - 2:y + 3, x].any():
                    hit += 1
            if hit >= 4:
                cols.append(x)
        if not cols:
            continue
        cols = np.array(cols)
        # longest contiguous run of columns (staff extent)
        br = np.where(np.diff(cols) > 6 * sp)[0]
        segs = np.split(cols, br + 1)
        seg = max(segs, key=len)
        st = dict(lines=fits, x0=int(seg.min()), x1=int(seg.max()))
        ys = [np.polyval(c, (st['x0'] + st['x1']) / 2) for c in fits]
        st['sp'] = float((ys[4] - ys[0]) / 4)
        staves.append(st)
    if staves:  # drop spurious short 'staves' (hairpins, beams over 5 parallel lines)
        wmax = max(s['x1'] - s['x0'] for s in staves)
        staves = [s for s in staves if s['x1'] - s['x0'] >= 0.15 * wmax]
        keep = []  # overlapping duplicates (a set shifted by 1-2 lines): keep the widest
        for st in sorted(staves, key=lambda s: -(s['x1'] - s['x0'])):
            y = np.polyval(st['lines'][0], (st['x0'] + st['x1']) / 2)
            if all(abs(y - np.polyval(o['lines'][0], (st['x0'] + st['x1']) / 2)) > 4.5 * sp for o in keep):
                keep.append(st)
        staves = sorted(keep, key=lambda s: np.polyval(s['lines'][0], (s['x0'] + s['x1']) / 2))
    return staves
