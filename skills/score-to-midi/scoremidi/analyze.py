"""Page analysis driver: staves, systems/barlines, noteheads -> work/p<N>/*.json, overlays, measure table."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import pdf as pdflib
from .classify import classify_page
from .common import (CLEF_TOP, Score, clef_at, dia_name, line_ys, load_json, ottava_shift, save_json)


# ------------------------------------------------------------------ analysis
def analyze_page(score: Score, page: int, log=print):
    d = score.page_dir(page)
    mode = score.mode if score.mode != 'auto' else classify_page(score.pdf, page)['kind']
    ov = {int(k.split('s')[1]): v for k, v in score.bars.items() if k.startswith(f'p{page}s')}
    if mode == 'raster':
        from .raster.staff import page_image, detect_staves
        from .raster.bars import group_systems, detect_bars
        from .raster.heads import detect_heads, detect_hollow
        ink = page_image(score.pdf, page, score.dpi, d / 'page.png')
        staves = detect_staves(ink)
        groups = group_systems(ink, staves, score.staves_per_system)
        systems = []
        for i, g in enumerate(groups):
            info = {}
            b = detect_bars(ink, staves, g, ov.get(i), info)
            systems.append(dict(staves=g, bars=b, **info))
        sp_med = float(np.median([s['sp'] for s in staves])) if staves else 0
        dense = bool(score.raw.get('dense', sp_med < 28))
        heads, clean = detect_heads(ink, staves, dense)
        heads += detect_hollow(clean, staves, heads, dense)
        symbols = []
        scale = 1.0
    else:
        dense = False
        from .vector.glyphs import dump, staves_from_lines, systems_and_bars, heads_and_symbols, load_fontmap, default_fontmap
        glyphs, H, V, width = dump(score.pdf, page)
        staves = staves_from_lines(H, width)
        systems = systems_and_bars(staves, V, score.staves_per_system, ov)
        fm = load_fontmap(score.fontmap or default_fontmap(glyphs))
        heads, symbols = heads_and_symbols(glyphs, staves, fm)
        Image.fromarray(pdflib.render(score.pdf, page, 300)).save(d / 'page.png')
        scale = 300 / 72
    for h in heads:  # system / staff-in-system index; xd = x corrected for page skew (barline slant)
        for si, s in enumerate(systems):
            if h['staff'] in s['staves']:
                h['sys'] = si; h['sidx'] = s['staves'].index(h['staff'])
                if s.get('skews'):
                    k = float(np.interp(h['x'], s['bars'], s['skews']))
                    h['xd'] = round(h['x'] - k * (h['y'] - s['yref']), 1)
    save_json(dict(mode=mode, scale=scale, n_staves=len(staves), dense=dense), d / 'meta.json')
    save_json(staves, d / 'staves.json')
    save_json(systems, d / 'systems.json')
    save_json(heads, d / 'heads.json')
    save_json(symbols, d / 'symbols.json')
    log(f'page {page}: {mode}, {len(staves)} staves, {len(systems)} systems '
        f'({[len(s["staves"]) for s in systems]} staves each), bars per system {[len(s["bars"]) - 1 for s in systems]}, '
        f'{sum(h["kind"] == "filled" for h in heads)} filled / {sum(h["kind"] == "hollow" for h in heads)} hollow heads')


def systems_order(score: Score):
    out = []
    for p in score.pages:
        for si, _ in enumerate(load_json(score.page_dir(p) / 'systems.json')):
            out.append((p, si))
    return out


def measures(score: Score):
    """Global measure table, numbered continuously over the pages."""
    out, m = [], score.first_measure
    for p in score.pages:
        systems = load_json(score.page_dir(p) / 'systems.json')
        for si, s in enumerate(systems):
            b = s['bars']
            for i in range(len(b) - 1):
                out.append(dict(m=m, page=p, sys=si, x0=b[i], x1=b[i + 1], first=(i == 0), staves=s['staves']))
                m += 1
    return out


def page_summary(score: Score):
    """One line per page: measure range, bars per system, staves per system."""
    table = measures(score)
    out = []
    for p in score.pages:
        ms = [t for t in table if t['page'] == p]
        if not ms:
            out.append(f'p{p}: no measures'); continue
        systems = load_json(score.page_dir(p) / 'systems.json')
        out.append(f"p{p}: m{ms[0]['m']}-m{ms[-1]['m']} ({len(ms)} bars; per system "
                   f"{[sum(t['sys'] == i for t in ms) for i in range(len(systems))]}; staves {[len(s['staves']) for s in systems]})")
    return out


def detected(score: Score, kinds=('filled',), table=None, order=None):
    """{measure: {staff_idx_in_system: [ {x, dias:[written diatonic], flags} ...] sorted by x}}"""
    table = table or measures(score)
    order = order or systems_order(score)
    meta = {p: load_json(score.page_dir(p) / 'meta.json') for p in score.pages}
    heads = {p: load_json(score.page_dir(p) / 'heads.json') for p in score.pages}
    staves = {p: load_json(score.page_dir(p) / 'staves.json') for p in score.pages}
    out = {}
    for M in table:
        p = M['page']
        st0 = staves[p][M['staves'][0]]
        sp = st0['sp']
        skip = score.skip_for(p, meta[p]['mode'])
        xmin = M['x0'] + (skip * sp if M['first'] else 0.35 * sp)
        res = {}
        for sidx, k in enumerate(M['staves']):
            X = lambda h: h.get('xd', h['x'])
            hs = [h for h in heads[p] if h['staff'] == k and h['kind'] in kinds and xmin < X(h) < M['x1'] - 0.1 * sp
                  and -14 < h['pos'] < 22]
            items = []
            for h in sorted(hs, key=X):
                clef = clef_at(score, p, M['sys'], sidx, X(h), order)
                top = CLEF_TOP[clef]
                n = h.get('n', 1)
                ps = [h['pos'] + 2 * (j - (n - 1) / 2) for j in range(n)]
                sh = ottava_shift(score, p, M['sys'], sidx, X(h))
                dias = [top - round(q) + 7 * sh for q in ps]
                frac = abs(h['pos'] - round(h['pos'])) if n == 1 else abs((h['pos'] + (n - 1)) - round(h['pos'] + (n - 1)))
                items.append(dict(x=X(h), dias=dias, unsure=frac > 0.3, n=n, kind=h['kind'], sp=sp))
            res[sidx] = items
        out[M['m']] = res
    return out


def write_measure_listing(score: Score):
    det = detected(score, kinds=('filled', 'hollow'))
    lines = []
    for m, res in det.items():
        for sidx, items in res.items():
            toks = []
            for it in items:
                nm = '+'.join(dia_name(d) for d in it['dias'])
                toks.append(f"{nm}@{int(it['x'])}{'?' if it['unsure'] else ''}{'(o)' if it['kind'] == 'hollow' else ''}")
            lines.append(f'm{m} staff{sidx}: ' + ' '.join(toks))
    (score.work / 'measures_detected.txt').write_text('\n'.join(lines) + '\n')
    return len(det)


# ------------------------------------------------------------------ overlays
def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def overlays(score: Score, max_width_sp=70, out_width=1600, pages=None):
    table = measures(score)
    order = systems_order(score)
    det_all = detected(score, kinds=('filled', 'hollow'), table=table, order=order)
    files = []
    for p in (pages or score.pages):
        d = score.page_dir(p)
        meta = load_json(d / 'meta.json'); sc = meta['scale']
        staves = load_json(d / 'staves.json'); systems = load_json(d / 'systems.json')
        img = Image.open(d / 'page.png').convert('RGB')
        draw = ImageDraw.Draw(img)
        sp_px = staves[0]['sp'] * sc
        f = _font(max(12, int(0.55 * sp_px)))
        fbig = _font(max(16, int(1.0 * sp_px)))
        for M in [t for t in table if t['page'] == p]:
            ys = line_ys(staves[M['staves'][0]], M['x0'])
            draw.line([(M['x0'] * sc, (ys[0] - 3 * staves[0]['sp']) * sc), (M['x0'] * sc, (line_ys(staves[M['staves'][-1]], M['x0'])[4] + 2 * staves[0]['sp']) * sc)],
                      fill=(0, 150, 255), width=max(2, int(sp_px / 10)))
            draw.text((M['x0'] * sc + 4, (ys[0] - 3.2 * staves[0]['sp']) * sc), f"m{M['m']}", fill=(0, 90, 255), font=fbig)
        heads = load_json(d / 'heads.json')
        for h in heads:
            if 'sys' not in h:
                continue
            hx = h.get('xd', h['x'])
            M = next((t for t in table if t['page'] == p and t['sys'] == h['sys'] and t['x0'] <= hx < t['x1']), None)
            if M is None:
                continue
            item = next((it for it in det_all[M['m']].get(h['sidx'], []) if abs(it['x'] - hx) < 0.01), None)
            r = 0.65 * sp_px
            col = (0, 160, 0) if h['kind'] == 'hollow' else ((200, 0, 200) if h.get('n', 1) > 1 else (255, 0, 0))
            x, y = h['x'] * sc, h['y'] * sc
            draw.ellipse((x - r, y - r * h.get('n', 1), x + r, y + r * h.get('n', 1)), outline=col, width=max(2, int(sp_px / 12)))
            if item:
                label = '+'.join(dia_name(v) for v in item['dias']) + ('?' if item['unsure'] else '')
                draw.text((x - r, y + r * h.get('n', 1) + 2), label, fill=(0, 0, 200) if not item['unsure'] else (255, 120, 0), font=f)
        for si, s in enumerate(systems):
            sts = [staves[k] for k in s['staves']]
            sp = sts[0]['sp']
            y0 = min(line_ys(sts[0], x)[0] for x in (sts[0]['x0'], sts[0]['x1'])) - 4 * sp
            y1 = max(line_ys(sts[-1], x)[4] for x in (sts[-1]['x0'], sts[-1]['x1'])) + 3.5 * sp
            bars = s['bars']
            # chunk by measures so each crop spans <= max_width_sp spaces
            chunks, start = [], 0
            for i in range(1, len(bars)):
                if bars[i] - bars[start] > max_width_sp * sp and i - 1 > start:
                    chunks.append((start, i - 1)); start = i - 1
            chunks.append((start, len(bars) - 1))
            for ci, (a, b) in enumerate(chunks):
                xa, xb = bars[a] - 2 * sp, bars[b] + 2 * sp
                if a == 0:
                    xa = bars[0] - 4 * sp
                box = tuple(int(v * sc) for v in (xa, y0, xb, y1))
                crop = img.crop(box)
                k = min(1.0, out_width / crop.width)
                crop = crop.resize((int(crop.width * k), int(crop.height * k)), Image.LANCZOS)
                mfirst = next(t['m'] for t in table if t['page'] == p and t['sys'] == si and t['x0'] == bars[a])
                mlast = next(t['m'] for t in table if t['page'] == p and t['sys'] == si and t['x1'] == bars[b])
                fn = score.work / 'overlays' / f'p{p}_s{si}_m{mfirst}-{mlast}.png'
                fn.parent.mkdir(exist_ok=True)
                crop.save(fn)
                files.append(fn)
    return files
