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


def staves_from_lines(H, page_width):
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
        xs = sorted(set(round(x, 1) for x, y0, y1 in V if y0 <= yt + 1 and y1 >= yb - 1))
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
    fm = fontmap['fonts']
    heads, symbols = [], []
    for g in glyphs:
        kind = fm.get(g['font'], {}).get(str(g['gid']))
        if kind is None:
            continue
        k = nearest_staff(staves, g['x'], g['y'])
        if k is None:
            continue
        rec = dict(x=g['x'], y=g['y'], staff=k, pos=round(staff_pos(staves[k], g['x'], g['y']), 2))
        if kind.startswith('head_'):
            rec.update(n=1, kind='filled' if kind == 'head_filled' else 'hollow', glyph=kind)
            heads.append(rec)
        else:
            rec.update(kind=kind)
            symbols.append(rec)
    return heads, symbols
