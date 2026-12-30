"""Vector-engraved PDFs: read glyph origins (music font) and vector drawings (staff lines, barlines).

Notehead glyph IDs differ per engraving font, so a font map (fontmaps/*.json) names them.
Unknown fonts: run `scoremidi glyphsheet` to get a contact sheet of every glyph id, identify the
noteheads/accidentals by eye, and write a new map.
"""
from __future__ import annotations

import collections
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .. import pdf as pdflib
from ..common import staff_pos
from ..raster.heads import nearest_staff

FONTMAP_DIR = Path(__file__).parent / 'fontmaps'


def load_fontmap(name_or_path) -> dict:
    p = Path(name_or_path)
    if not p.exists():
        p = FONTMAP_DIR / f'{name_or_path}.json'
    return json.loads(p.read_text())


def default_fontmap(glyphs) -> str:
    return 'smufl' if any(g.get('uni') in ('U+E0A2', 'U+E0A3', 'U+E0A4') for g in glyphs) else 'chopin-piano-lib'


def _font_key(font: str) -> str:
    return font.split('+', 1)[1] if '+' in font and len(font.split('+', 1)[0]) == 6 else font


def dump(pdf, page_no):
    glyphs, H, V, _ = pdflib.vector_items(pdf, page_no)
    for g in glyphs:
        g['font'] = _font_key(g['font'])
    return glyphs, H, V, pdflib.page_info(pdf, page_no)['size'][0]


def contact_sheet(pdf, page_no, out_png, fonts=None, per=3):
    glyphs, *_ = dump(pdf, page_no)
    img = Image.fromarray(pdflib.render(pdf, page_no, 300))
    S = 300 / 72
    groups = collections.defaultdict(list)
    for g in glyphs:
        if fonts is None or g['font'] in fonts:
            groups[(g['font'], g['size'], g['gid'])].append(g)
    tiles = []
    for k, v in sorted(groups.items()):
        for g in v[:per]:
            cx, cy = g['x'] * S, g['y'] * S
            t = img.crop((int(cx - 40), int(cy - 70), int(cx + 70), int(cy + 40))).copy()
            d = ImageDraw.Draw(t)
            d.ellipse((38, 68, 42, 72), outline=(255, 0, 0))
            d.text((2, 2), f'{k[0][-4:]}:{k[2]} n{len(v)}', fill=(0, 0, 255))
            tiles.append(t)
    W = 10
    sheet = Image.new('RGB', (110 * W, 110 * ((len(tiles) + W - 1) // W)), 'white')
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % W) * 110, (i // W) * 110))
    sheet.save(out_png)
    return {f'{k[0]}:{k[2]}': len(v) for k, v in sorted(groups.items())}


def join_lines(H, gap=1.0):
    """Staff lines drawn bar by bar (MuseScore) -> one line per staff line."""
    out = []
    for y, a, b in sorted(H, key=lambda h: (round(h[0], 1), h[1])):
        if out and abs(out[-1][0] - y) < 0.15 and a - out[-1][2] <= gap:
            out[-1] = (out[-1][0], out[-1][1], max(out[-1][2], b))
        else:
            out.append((y, a, b))
    return out


def staves_from_lines(H, page_width):
    H = join_lines(H)
    ys = sorted(set(round(y, 1) for y, a, b in H if b - a > 0.3 * page_width))
    staves, i = [], 0
    while i <= len(ys) - 5:
        d = np.diff(ys[i:i + 5])
        if d.min() > 0.85 * d.mean() and d.max() < 1.15 * d.mean() and d.mean() > 2:
            grp = ys[i:i + 5]
            ext = [(a, b) for y, a, b in H if any(abs(y - g) < 0.3 for g in grp) and b - a > 0.3 * page_width]
            staves.append(dict(lines=[[0, 0, 0, float(y)] for y in grp],
                               x0=float(min(a for a, b in ext)), x1=float(max(b for a, b in ext)),
                               sp=float(np.mean(d))))
            i += 5
        else:
            i += 1
    return staves


def systems_and_bars(staves, V, staves_per_system=None, overrides=None):
    def top(s): return s['lines'][0][3]
    def bot(s): return s['lines'][4][3]
    if staves_per_system:
        systems = [list(range(i, min(i + staves_per_system, len(staves)))) for i in range(0, len(staves), staves_per_system)]
    else:
        systems = [[0]] if staves else []
        for i in range(len(staves) - 1):
            a, b = staves[i], staves[i + 1]
            con = any(y0 <= bot(a) + 0.5 and y1 >= top(b) - 0.5 for x, y0, y1 in V)
            if con:
                systems[-1].append(i + 1)
            else:
                systems.append([i + 1])
    out = []
    for si, sysx in enumerate(systems):
        sts = [staves[k] for k in sysx]
        sp = np.mean([s['sp'] for s in sts])
        yt, yb = top(sts[0]), bot(sts[-1])
        xs = set(round(x, 1) for x, y0, y1 in V if y0 <= yt + 1 and y1 >= yb - 1)
        # barlines interrupted between staves (voice | piano): pieces that end on staff edges and together cover every staff
        edges = [e for s in sts for e in (top(s), bot(s))]
        pieces = [(x, y0, y1) for x, y0, y1 in V if all(min(abs(y - e) for e in edges) < 0.6 for y in (y0, y1))]
        for x in {round(p[0], 1) for p in pieces}:
            at = [p for p in pieces if abs(p[0] - x) < 0.3]
            if all(any(y0 <= top(s) + 1 and y1 >= bot(s) - 1 for _, y0, y1 in at) for s in sts):
                xs.add(x)
        xs = sorted(xs)
        bars = []
        for x in xs:
            if bars and x - bars[-1] < 1.2 * sp:
                continue
            bars.append(float(x))
        sx0 = min(s['x0'] for s in sts); sx1 = max(s['x1'] for s in sts)
        if not bars or bars[0] > sx0 + sp:
            bars.insert(0, float(sx0))
        if bars[-1] < sx1 - 1.5 * sp:
            bars.append(float(sx1))
        ov = (overrides or {}).get(si)
        if ov:
            for r in ov.get('remove', []):
                bars = [b for b in bars if abs(b - r) > 0.5 * sp]
            bars = sorted(bars + [float(a) for a in ov.get('add', [])])
        out.append(dict(staves=sysx, bars=bars))
    return out


def heads_and_symbols(glyphs, staves, fontmap):
    fm, smufl = fontmap['fonts'], fontmap.get('smufl', {})
    full = max([g['size'] for g in glyphs if smufl.get(g.get('uni'), '').startswith('head_')], default=0)
    heads, symbols = [], []
    for g in glyphs:
        kind = fm.get(g['font'], {}).get(str(g['gid'])) or smufl.get(g.get('uni'))
        if kind is None:
            continue
        k = nearest_staff(staves, g['x'], g['y'])
        if k is None:
            continue
        rec = dict(x=g['x'], y=g['y'], staff=k, pos=round(staff_pos(staves[k], g['x'], g['y']), 2))
        if kind.startswith('head_') and kind == smufl.get(g.get('uni')) and g['size'] < 0.8 * full:
            rec.update(kind='grace')                    # small heads are not compared
            symbols.append(rec)
        elif kind.startswith('head_'):
            rec.update(n=1, kind='filled' if kind == 'head_filled' else 'hollow', glyph=kind)
            heads.append(rec)
        else:
            rec.update(kind=kind)
            symbols.append(rec)
    return heads, symbols
