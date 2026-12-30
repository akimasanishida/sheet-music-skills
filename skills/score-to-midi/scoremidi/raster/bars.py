"""Raster: group staves into systems and detect barlines."""
from __future__ import annotations

import numpy as np


def _col_fraction(ink, x, y0, y1, slope):
    ys = np.arange(int(y0), int(y1) + 1)
    xs = np.clip((x + (ys - y0) * slope).astype(int), 0, ink.shape[1] - 1)
    ys = np.clip(ys, 0, ink.shape[0] - 1)
    # allow +-1 px horizontally
    a = ink[ys, xs] | ink[ys, np.clip(xs - 1, 0, None)] | ink[ys, np.clip(xs + 1, None, ink.shape[1] - 1)]
    return a.mean()


def staff_full_columns(ink, staff, xs, slopes=(-0.012, -0.006, 0, 0.006, 0.012)):
    top, bot = staff['lines'][0], staff['lines'][4]
    out = np.zeros(len(xs))
    for i, x in enumerate(xs):
        y0, y1 = np.polyval(top, x), np.polyval(bot, x)
        f = _col_fraction(ink, x, y0, y1, 0)
        if f > 0.5:  # cheap prefilter, then search a small slant range (scan rotation)
            f = max([f] + [_col_fraction(ink, x, y0, y1, s) for s in slopes if s])
        out[i] = f
    return out


def group_systems(ink, staves, staves_per_system=None):
    if staves_per_system:
        n = staves_per_system
        return [list(range(i, min(i + n, len(staves)))) for i in range(0, len(staves), n)]
    systems = [[0]] if staves else []
    for i in range(len(staves) - 1):
        a, b = staves[i], staves[i + 1]
        sp = (a['sp'] + b['sp']) / 2
        x0 = min(a['x0'], b['x0'])
        connected = False
        for x in range(int(x0 - 1.0 * sp), int(x0 + 1.5 * sp)):
            y0, y1 = np.polyval(a['lines'][4], x), np.polyval(b['lines'][0], x)
            if _col_fraction(ink, x, y0, y1, 0) > 0.9:
                connected = True; break
        if connected:
            systems[-1].append(i + 1)
        else:
            systems.append([i + 1])
    return systems


def _run_width(ink, x, y, reach=12):
    row = ink[int(y), max(0, int(x) - reach):int(x) + reach + 1]
    if not row.any():
        return 0
    c0 = min(reach, int(x))
    c = int(np.argmin(np.where(row, np.abs(np.arange(len(row)) - c0), 10 ** 6)))
    a = b = c
    while a > 0 and row[a - 1]:
        a -= 1
    while b < len(row) - 1 and row[b + 1]:
        b += 1
    return b - a + 1


def _thick(ink, sts, xk, sp):
    """75th percentile of the horizontal ink run width across the staves at a barline candidate:
    stacked time-signature digits (4/4) fill the staff height like a barline but are much wider."""
    ws = []
    for s, x in zip(sts, xk):
        ys = [np.polyval(c, x) for c in s['lines']]
        for y in np.linspace(ys[0] + 0.15 * sp, ys[4] - 0.15 * sp, 24):
            ws.append(_run_width(ink, x, y))
    return float(np.percentile(ws, 75)) if ws else 0.0


def _shift(a, d):
    """a shifted right by d samples (zeros fill)."""
    if d == 0:
        return a
    out = np.zeros_like(a)
    if d > 0:
        out[d:] = a[:-d]
    else:
        out[:d] = a[-d:]
    return out


def detect_bars(ink, staves, system, override=None, info=None):
    sts = [staves[k] for k in system]
    sp = float(np.mean([s['sp'] for s in sts]))
    x0 = int(min(s['x0'] for s in sts)) - 3
    x1 = int(max(s['x1'] for s in sts)) + 3
    xs = np.arange(x0, x1 + 1)
    F = [staff_full_columns(ink, s, xs) for s in sts]
    hits = [f > 0.9 for f in F]
    ymid = [float(np.polyval(s['lines'][2], (s['x0'] + s['x1']) / 2)) for s in sts]
    yref = float(np.mean(ymid))
    if len(sts) > 2:
        # skewed/curved scans: a barline drifts by up to ~1.5 spaces from the top to the bottom staff of
        # a tall system, and the drift differs from barline to barline (Meistersinger p1: 13 px at the
        # first barline, 32 px at the last). For every candidate skew (dx/dy) shift each staff's hits,
        # widen by 2 px and intersect (one weaker staff tolerated with 5+ staves, > 0.6); each barline
        # keeps the skew that lines up most columns.
        need = len(sts) - (1 if len(sts) >= 5 else 0)
        wid = lambda m: np.convolve(m, np.ones(5), mode='same') > 0
        WH = [wid(h).astype(int) for h in hits]
        WF = [wid(f > 0.6) for f in F]
        cands = []   # (x_ref, skew, n_ok)
        for sk in np.arange(-0.025, 0.02501, 0.001):
            sh = [-int(round(sk * (y - yref))) for y in ymid]
            strong = sum(_shift(h, d) for h, d in zip(WH, sh))
            weak = np.all([_shift(f, d) for f, d in zip(WF, sh)], axis=0)
            ok = (strong >= need) & weak
            if not ok.any():
                continue
            idx = np.where(ok)[0]
            for g in np.split(idx, np.where(np.diff(idx) > 3)[0] + 1):
                cands.append((float(xs[g].mean()), float(sk), len(g), int(strong[g].max())))
        cands.sort()
        groups = []
        for c in cands:
            if groups and c[0] - groups[-1][-1][0] <= 0.6 * sp:
                groups[-1].append(c)
            else:
                groups.append([c])
        bars, skews = [], []
        for g in groups:
            best = max(g, key=lambda c: (c[3], c[2], -abs(c[1])))
            sk = best[1]
            # barline x in the reference frame: mean of the actual per-staff hit positions
            pos = []
            for h, y in zip(hits, ymid):
                xk = best[0] + sk * (y - yref)
                lo, hi = int(xk - 3 - xs[0]), int(xk + 4 - xs[0])
                seg = h[max(lo, 0):max(hi, 0)]
                if seg.any():
                    pos.append(float(np.mean(xs[max(lo, 0):max(hi, 0)][seg])) - sk * (y - yref))
            bars.append(float(np.mean(pos)) if pos else best[0]); skews.append(sk)
    else:
        ok = np.all(hits, axis=0)
        cand = xs[ok]
        bars = []
        for x in cand:
            if bars and x - bars[-1][-1] <= 3:
                bars[-1].append(x)
            else:
                bars.append([x])
        bars = [float(np.mean(b)) for b in bars]
        skews = [0.0] * len(bars)
    sx0 = min(s['x0'] for s in sts); sx1 = max(s['x1'] for s in sts)
    keep = [i for i, b in enumerate(bars) if len(sts) <= 2 or b < sx0 + 1.0 * sp or b > sx1 - 1.0 * sp
            # reject time-signature digit columns (stacked 4/4 fill the staff but are too wide)
            or _thick(ink, sts, [b + skews[i] * (y - yref) for y in ymid], sp) <= 0.65 * sp]
    merged, msk = [], []
    for i in keep:  # double / thick barlines -> one
        if merged and bars[i] - merged[-1] < 1.2 * sp:
            continue
        merged.append(bars[i]); msk.append(skews[i])
    if not merged or merged[0] > sx0 + 1.0 * sp:
        merged.insert(0, float(sx0)); msk.insert(0, msk[0] if msk else 0.0)
    # orchestral: a courtesy key/clef change after the final barline extends the staff lines ~5.5 sp
    if merged[-1] < sx1 - (8.0 if len(sts) > 2 else 1.5) * sp:
        merged.append(float(sx1)); msk.append(msk[-1])
    if override:
        for r in override.get('remove', []):
            msk = [k for b, k in zip(merged, msk) if abs(b - r) > 0.5 * sp]
            merged = [b for b in merged if abs(b - r) > 0.5 * sp]
        for a in override.get('add', []):
            k = float(np.interp(a, merged, msk)) if len(msk) > 1 else 0.0
            merged.append(float(a)); msk.append(k)
        o = np.argsort(merged); merged = [merged[i] for i in o]; msk = [msk[i] for i in o]
    if info is not None and len(sts) > 2:
        info['skews'] = [round(k, 4) for k in msk]; info['yref'] = round(yref, 1)
    return [round(b, 1) for b in merged]
