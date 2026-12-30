"""Contact sheet: end of measure m | start of m+1 for parts across page breaks. tie_sheet.py <score.yaml> out.png m:Part,Part ..."""
import sys
from PIL import Image, ImageDraw
from scoremidi.analyze import measures
from scoremidi.common import line_ys, load_json, load_score, staff_map
S = load_score(sys.argv[1]); T = {t['m']: t for t in measures(S)}
pg = {}
def crop(m, part, end):
    t = T[m]; p = t['page']; d = S.page_dir(p); k = staff_map(S, p, t['sys']).get(part)
    if k is None: return Image.new('L', (330, 190), 200)
    if p not in pg: pg[p] = (Image.open(d / 'page.png').convert('L'), load_json(d / 'staves.json'))
    im, st = pg[p]; s = st[t['staves'][k]]; x0, x1 = (t['x1'] - 300, t['x1'] + 30) if end else (t['x0'] - 30, t['x0'] + 300)
    ys = line_ys(s, (x0 + x1) / 2); c = (ys[0] + ys[4]) / 2
    return im.crop((int(x0), int(c - 95), int(x1), int(c + 95)))
items = [(int(a.split(':')[0]), q) for a in sys.argv[3:] for q in a.split(':')[1].split(',')]
C = 3; W = 680; H = 206; o = Image.new('L', (C * W, H * -(-len(items) // C)), 255); d = ImageDraw.Draw(o)
for i, (m, q) in enumerate(items):
    x, y = i % C * W, i // C * H; d.text((x + 3, y + 1), f'm{m} {q}', fill=0)
    o.paste(crop(m, q, True), (x, y + 13)); o.paste(crop(m + 1, q, False), (x + 338, y + 13))
o.save(sys.argv[2]); print(o.size)
