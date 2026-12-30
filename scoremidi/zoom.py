"""Crop helper for visual reading: by measure (optionally one staff) or by box, in page coordinates."""
from __future__ import annotations

from PIL import Image

from .analyze import measures
from .common import Score, line_ys, load_json


def zoom(score: Score, measure=None, staff=None, box=None, page=None, scale=1.0, pad_sp=3.0, out=None,
         to_measure=None):
    if measure is not None:
        table = measures(score)
        ms = [t for t in table if measure <= t['m'] <= (to_measure or measure)]
        if not ms:
            raise SystemExit(f'measure {measure} not found')
        T = ms[0]
        if len({(t['page'], t['sys']) for t in ms}) > 1:
            ms = [t for t in ms if (t['page'], t['sys']) == (T['page'], T['sys'])]
        page = T['page']
        d = score.page_dir(page)
        staves = load_json(d / 'staves.json')
        idx = T['staves'] if staff is None else [T['staves'][staff]]
        sp = staves[idx[0]]['sp']
        x0, x1 = ms[0]['x0'] - 1.0 * sp, ms[-1]['x1'] + 1.0 * sp
        y0 = min(line_ys(staves[k], x)[0] for k in idx for x in (x0, x1)) - pad_sp * sp
        y1 = max(line_ys(staves[k], x)[4] for k in idx for x in (x0, x1)) + pad_sp * sp
        box = (x0, y0, x1, y1)
        name = f'zoom_m{measure}' + (f'-{to_measure}' if to_measure else '') + (f'_s{staff}' if staff is not None else '')
    else:
        name = f'zoom_p{page}_' + '_'.join(str(int(v)) for v in box)
    d = score.page_dir(page)
    sc = load_json(d / 'meta.json')['scale']
    img = Image.open(d / 'page.png')
    crop = img.crop(tuple(int(v * sc) for v in box))
    if scale != 1.0:
        crop = crop.resize((max(1, int(crop.width * scale)), max(1, int(crop.height * scale))), Image.LANCZOS)
    outp = out or score.work / 'zoom' / f'{name}.png'
    outp.parent.mkdir(parents=True, exist_ok=True)
    crop.save(outp)
    return outp
