"""Raster: notehead detection.

Filled heads: remove staff lines (thin pixels on long horizontal runs), distance transform, take blob
cores with depth >= 0.21*spacing. Vertically touching heads (thirds) give tall cores -> split.
Positions come from the fitted staff lines; heads outside the staff are re-measured against the
nearest ledger line found locally (fixes the systematic bias of extrapolated line fits).
Hollow heads (half/whole): fill holes of the line-free image; components gaining fill are hollow.
"""
from __future__ import annotations

import cv2
import numpy as np
from scipy import ndimage as ndi

from ..common import line_ys, staff_pos


def remove_staff_lines(ink: np.ndarray, sp: float, dense: bool = False) -> np.ndarray:
    """Erase staff lines (horizontal runs >= 3 sp, thinner than 0.3 sp) except where they cross something
    tall (a head). dense mode also erases ledger lines (runs >= 1.4 sp): thick ledgers otherwise merge with
    the head into one core too tall for a head (Meistersinger tuba B1/A1, 19 px spacing, 5 px ledgers)."""
    u8 = ink.astype(np.uint8)
    lh = cv2.morphologyEx(u8, cv2.MORPH_OPEN,
                          cv2.getStructuringElement(cv2.MORPH_RECT, (int((1.4 if dense else 3) * sp), 1))).astype(bool)
    tall = cv2.morphologyEx(u8, cv2.MORPH_OPEN,
                            cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(3, int((0.38 if dense else 0.3) * sp))))).astype(bool)
    return ink & ~(lh & ~tall)


def nearest_staff(staves, x, y):
    best = None
    for k, s in enumerate(staves):
        if not (s['x0'] - 3 * s['sp'] <= x <= s['x1'] + 3 * s['sp']):
            continue
        ys = line_ys(s, x)
        d = abs(y - ys[2])
        if best is None or d < best[0]:
            best = (d, k)
    return None if best is None else best[1]


def ledger_correct(ink, staff, x, y, pos):
    """Re-measure a head outside the staff relative to the nearest local ledger line."""
    sp = staff['sp']
    if -1.5 <= pos <= 9.5:
        return pos, None
    ys = line_ys(staff, x)
    x0, x1 = int(x - 0.85 * sp), int(x + 0.85 * sp)
    if pos < 0:
        ya, yb = int(y - 1.3 * sp), int(ys[0] - 0.2 * sp)
    else:
        ya, yb = int(ys[4] + 0.2 * sp), int(y + 1.3 * sp)
    ya, yb = max(ya, 0), min(yb, ink.shape[0])
    if yb <= ya:
        return pos, None
    rows = ink[ya:yb, max(x0, 0):x1].mean(1) > 0.85
    groups, g = [], []
    for i, r in enumerate(rows):
        if r:
            g.append(i)
        elif g:
            groups.append(g); g = []
    if g:
        groups.append(g)
    led = [ya + float(np.mean(g)) for g in groups if len(g) <= max(2, 0.25 * sp)]
    if not led:
        return pos, None
    yl = min(led, key=lambda v: abs(v - y))
    if abs(yl - y) > 1.3 * sp:
        return pos, None
    lpos = staff_pos(staff, x, yl)
    lpos_even = 2 * round(lpos / 2)
    off = (y - yl) / sp
    # discrete decision relative to the local ledger line: through it -> on it; touching -> one step
    # beyond. Robust against oversized/smudged heads whose centroid drifts.
    if abs(off) < 0.3:
        return float(lpos_even), lpos_even
    if abs(off) < 0.85:
        return float(lpos_even + (1 if off > 0 else -1)), lpos_even
    return lpos_even + (y - yl) / (sp / 2), lpos_even


def stroke_columns(clean, cx, cy, sp):
    """Vertical ink run length (in spaces) through the centre rows of a candidate, per column over
    +-0.8 sp, window +-2 sp."""
    H, W = clean.shape
    x0, x1 = max(0, int(cx - 0.8 * sp)), min(W, int(cx + 0.8 * sp) + 1)
    y0, y1 = max(0, int(cy - 2.0 * sp)), min(H, int(cy + 2.0 * sp) + 1)
    box = clean[y0:y1, x0:x1]
    c = int(cy) - y0
    out = []
    for j in range(box.shape[1]):
        col = box[:, j]
        seg = col[max(0, c - 2):c + 3]
        if not seg.any():
            out.append(0.0); continue
        k = max(0, c - 2) + int(np.argmax(seg))
        a = b = k
        while a > 0 and col[a - 1]:
            a -= 1
        while b < len(col) - 1 and col[b + 1]:
            b += 1
        out.append((b - a + 1) / sp)
    return np.array(out), x0


def is_accidental(clean, cx, cy, sp):
    """Sharps and naturals: two vertical strokes (runs >= 1.7 sp through the candidate's centre rows)
    0.3-0.85 sp apart. Their thick crossbars give head-sized cores (Meistersinger, 19 px spacing); a
    notehead has at most one stem column (also in a second, where both heads share the stem)."""
    runs, _ = stroke_columns(clean, cx, cy, sp)
    idx = np.where(runs >= 1.7)[0]
    if len(idx) < 2:
        return False
    groups = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
    groups = [g for g in groups if len(g) <= max(2, 0.4 * sp)]
    cs = [float(g.mean()) for g in groups]
    for a, b in zip(cs, cs[1:]):
        if 0.3 * sp <= b - a <= 0.85 * sp:
            mid = runs[int(a) + 1:int(b)]
            if len(mid) and np.median(mid) < 1.1:
                return True
    return False


def head_holes(clean, cx, cy, sp, n=1):
    """Enclosed white areas (>= 0.05 sp^2, >= 0.3 sp wide) inside the head area around a core: the hole of a half/whole
    note. At small spacing (19 px) the outline of a hollow head is thick enough to give a head-sized core,
    so the hole decides filled vs hollow. Returns hole centroids [(x, y, area)]."""
    H, W = clean.shape
    hy = (0.75 + 0.5 * (n - 1)) * sp
    x0, x1 = max(0, int(cx - 0.9 * sp)), min(W, int(cx + 0.9 * sp) + 1)
    y0, y1 = max(0, int(cy - hy)), min(H, int(cy + hy) + 1)
    win = clean[y0:y1, x0:x1]
    holes = ndi.binary_fill_holes(win) & ~win
    lab, k = ndi.label(holes)
    out = []
    for j, sl in enumerate(ndi.find_objects(lab)):
        m = lab[sl] == j + 1
        a = int(m.sum())
        hw, hh = sl[1].stop - sl[1].start, sl[0].stop - sl[0].start
        # a hole is a slanted ellipse, wider than tall; white specks where a stem meets a filled head
        # are narrow (5x7 px at 19 px spacing)
        if a < 0.05 * sp * sp or hw < 0.3 * sp or hw < 0.9 * hh:
            continue
        yy, xx = ndi.center_of_mass(m)
        X, Y = xx + sl[1].start + x0, yy + sl[0].start + y0
        if abs(X - cx) < 0.55 * sp and abs(Y - cy) < hy - 0.2 * sp:
            out.append((float(X), float(Y), a))
    return out


def detect_heads(ink: np.ndarray, staves: list[dict], dense: bool = False) -> tuple[list[dict], np.ndarray]:
    """dense: small staff spacing (< 28 px, dense orchestral scans) -- ledger-line removal, accidental
    rejection, hole test for hollow heads with thick outlines. Off for the large-spacing scans
    (K.545 at 42 px), whose regression results it would change."""
    sp = float(np.median([s['sp'] for s in staves]))
    clean = remove_staff_lines(ink, sp, dense)
    dt = ndi.distance_transform_edt(clean)
    core = dt >= 0.21 * sp
    lab, n = ndi.label(core)
    heads = []
    for i, sl in enumerate(ndi.find_objects(lab)):
        m = lab[sl] == i + 1
        oy, ox = sl[0].start, sl[1].start
        if dense:
            # trim thin spurs (a thick ledger line, slur or beam fused with the head): keep the columns
            # where the core is >= 0.22 sp tall and the rows where it is >= 0.22 sp wide
            cols = np.where(m.sum(0) >= 0.22 * sp)[0]
            if len(cols) == 0:
                continue
            m = m[:, cols[0]:cols[-1] + 1]; ox += cols[0]
            rows = np.where(m.sum(1) >= 0.22 * sp)[0]
            if len(rows) == 0:
                continue
            m = m[rows[0]:rows[-1] + 1]; oy += rows[0]
        h, w = m.shape
        cy, cx = ndi.center_of_mass(m)
        cy += oy; cx += ox
        rw, rh = w / sp, h / sp
        nh = int(round(rh + 0.05))
        lo = 0.62 if dense else 0.7   # dense prints: small heads, the staff-line crossing eats the core
        if rh >= lo and nh < 1:
            nh = 1
        if not (lo <= rw <= 1.32) or nh < 1:
            continue
        k = nearest_staff(staves, cx, cy)
        if k is None:
            continue
        pos = staff_pos(staves[k], cx, cy)
        # outside the staff a thick ledger line touching the head adds ~0.25 sp to the core height
        hmax = 1.12 if (-1 <= pos <= 9 or not dense) else 1.3
        if rh > 1.12 and rh <= hmax:
            nh = 1
        if nh == 1 and not (lo <= rh <= hmax):
            continue
        if nh >= 2 and not (abs(rh - (nh - 0.1)) <= 0.35):
            continue
        if nh > 4:
            continue
        kind = 'acc' if dense and nh <= 2 and is_accidental(clean, cx, cy, sp) else 'filled'
        if kind == 'filled' and dense:
            holes = head_holes(clean, cx, cy, sp, nh)
            if holes:   # hollow head(s) with a thick outline: one hollow head per hole
                for X, Y, a in holes:
                    kk = nearest_staff(staves, X, Y)
                    if kk is None:
                        continue
                    pp = staff_pos(staves[kk], X, Y)
                    pp2, ll = ledger_correct(ink, staves[kk], X, Y, pp)
                    heads.append(dict(x=round(X, 1), y=round(Y, 1), staff=kk, pos=round(float(pp2), 2),
                                      pos_fit=round(float(pp), 2), ledger=ll, n=1, w=int(w), h=int(h),
                                      kind='hollow', src='hole'))
                continue
        pos2, led = ledger_correct(ink, staves[k], cx, cy, pos)
        heads.append(dict(x=round(float(cx), 1), y=round(float(cy), 1), staff=k, pos=round(float(pos2), 2),
                          pos_fit=round(float(pos), 2), ledger=led, n=nh, w=int(w), h=int(h),
                          kind=kind))
    return heads, clean


def detect_hollow(clean: np.ndarray, staves: list[dict], filled: list[dict], dense: bool = False) -> list[dict]:
    sp = float(np.median([s['sp'] for s in staves]))
    filled_img = ndi.binary_fill_holes(clean)
    newink = filled_img & ~clean
    dt = ndi.distance_transform_edt(filled_img)
    lab, n = ndi.label(dt >= 0.21 * sp)
    out = []
    for i, sl in enumerate(ndi.find_objects(lab)):
        if newink[sl].sum() < 0.02 * sp * sp:
            continue
        m = lab[sl] == i + 1
        h = sl[0].stop - sl[0].start; w = sl[1].stop - sl[1].start
        if not ((0.85 if dense else 0.4) <= w / sp <= 1.6 and (0.5 if dense else 0.4) <= h / sp <= 2.4):
            continue   # dense: text letters (e, a, o) are narrower than a head
        cy, cx = ndi.center_of_mass(m)
        cy += sl[0].start; cx += sl[1].start
        if any(abs(f['x'] - cx) < 0.5 * sp and abs(f['y'] - cy) < 0.5 * sp for f in filled):
            continue
        if dense and is_accidental(clean, cx, cy, sp) or dense and any(
                f['kind'] == 'acc' and abs(f['x'] - cx) < 0.5 * sp and abs(f['y'] - cy) < 1.5 * sp for f in filled):
            continue   # the enclosed centre of a sharp
        k = nearest_staff(staves, cx, cy)
        if k is None:
            continue
        pos = staff_pos(staves[k], cx, cy)
        out.append(dict(x=round(float(cx), 1), y=round(float(cy), 1), staff=k, pos=round(float(pos), 2),
                        n=int(round(h / sp + 0.05)) if h / sp > 1.5 else 1, w=int(w), h=int(h), kind='hollow'))
    return out
