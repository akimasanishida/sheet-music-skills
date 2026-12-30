"""Everything that touches the PDF file: page size, rendering and embedded scans (pypdfium2), glyphs and lines (pdfminer.six).

Coordinates are points from the top-left corner of the page as displayed (crop box and rotation applied)."""
from __future__ import annotations

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from pdfminer.pdfdevice import PDFTextDevice
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pdfminer.utils import apply_matrix_pt


def page_count(pdf) -> int:
    with pdfium.PdfDocument(pdf) as doc:
        return len(doc)


def _images(page):
    """[(object, share of the page area)]"""
    area = page.get_width() * page.get_height()
    out = []
    for o in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]):
        x0, y0, x1, y1 = o.get_bounds()
        out.append((o, (x1 - x0) * (y1 - y0) / area))
    return out


def page_info(pdf, page_no: int) -> dict:
    with pdfium.PdfDocument(pdf) as doc:
        pg = doc[page_no - 1]
        im = _images(pg)
        info = dict(size=pg.get_size(), images=len(im), cover=max((c for _, c in im), default=0.0))
        if im:
            info['image_px'] = tuple(im[0][0].get_px_size())
            info['image_bpp'] = im[0][0].get_metadata().bits_per_pixel
        return info


def render(pdf, page_no: int, dpi: int, gray=False) -> np.ndarray:
    with pdfium.PdfDocument(pdf) as doc:
        bm = doc[page_no - 1].render(scale=dpi / 72, grayscale=gray, rev_byteorder=True)
        return _array(bm, gray)


def _array(bitmap, gray) -> np.ndarray:
    im = bitmap.to_pil()
    return np.array(im.convert('L' if gray else 'RGB'))


def full_page_scan(pdf, page_no: int) -> np.ndarray | None:
    """The embedded scan at native resolution (grayscale), if the page is one single full-page image."""
    with pdfium.PdfDocument(pdf) as doc:
        pg = doc[page_no - 1]
        im = _images(pg)
        if len(im) != 1 or im[0][1] <= 0.5 or pg.get_rotation():
            return None
        return _array(im[0][0].get_bitmap(render=False), True)


class _Collector(PDFTextDevice):
    def __init__(self, rsrc):
        super().__init__(rsrc)
        self.glyphs, self.H, self.V, self.n_paths = [], [], [], 0

    def render_char(self, matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate):
        x, y = apply_matrix_pt(matrix, (0, rise))
        size = fontsize * abs(matrix[0] * matrix[3] - matrix[1] * matrix[2]) ** 0.5
        name = font.fontname.decode('latin-1') if isinstance(font.fontname, bytes) else str(font.fontname)
        self.glyphs.append(dict(font=name, size=round(size, 2), gid=cid, uni=_unicode(font, cid), x=round(x, 2), y=round(y, 2)))
        return font.char_width(cid) * fontsize * scaling

    def paint_path(self, graphicstate, stroke, fill, evenodd, path):
        self.n_paths += 1
        subs = []
        for seg in path:
            op, pts = seg[0], [apply_matrix_pt(self.ctm, p) for p in _points(seg)]
            if op == 'm':
                subs.append(dict(pts=[pts[0]], straight=True, closed=False))
            elif op == 'h' and subs:
                subs[-1]['closed'] = True
            elif pts and subs:
                subs[-1]['pts'].append(pts[-1])
                subs[-1]['straight'] &= op == 'l'
        for s in subs:
            self._sub(s, fill)

    def _sub(self, s, fill):
        p = s['pts']
        if not s['straight'] or len(p) < 2:
            return
        x0, x1 = min(a for a, _ in p), max(a for a, _ in p)
        y0, y1 = min(b for _, b in p), max(b for _, b in p)
        corners = {(round(a, 2), round(b, 2)) for a, b in p}
        box = {(round(a, 2), round(b, 2)) for a in (x0, x1) for b in (y0, y1)}
        if len(p) in (4, 5) and corners == box and (s['closed'] or fill):       # rectangle: a thick line
            if y1 - y0 < 1.5 and x1 - x0 > 3:
                self.H.append(((y0 + y1) / 2, x0, x1))
            elif x1 - x0 < 2 and y1 - y0 > 3:
                self.V.append(((x0 + x1) / 2, y0, y1))
            return
        for (ax, ay), (bx, by) in zip(p, p[1:]):
            if abs(ay - by) < 0.3:
                self.H.append((ay, min(ax, bx), max(ax, bx)))
            elif abs(ax - bx) < 0.3:
                self.V.append((ax, min(ay, by), max(ay, by)))


def _unicode(font, cid):
    try:
        u = font.to_unichr(cid)
    except Exception:               # no Unicode table in the font
        return None
    return f'U+{ord(u):04X}' if len(u) == 1 else None


def _points(seg):
    a = seg[1:]
    if a and not isinstance(a[0], (tuple, list)):       # flat coordinates
        a = list(zip(a[::2], a[1::2]))
    return a


def vector_items(pdf, page_no: int):
    """(glyphs, horizontal lines, vertical lines, number of painted paths). A glyph's `gid` is its character id
    (CID, or the character code in simple fonts); its position is the glyph origin."""
    with open(pdf, 'rb') as f:
        pg = next(PDFPage.get_pages(f, pagenos=[page_no - 1], check_extractable=False))
        x0, y0, x1, y1 = pg.cropbox or pg.mediabox
        ctm = {90: (0, 1, 1, 0, -y0, -x0), 180: (-1, 0, 0, 1, x1, -y0),
               270: (0, -1, -1, 0, y1, x1)}.get(pg.rotate % 360, (1, 0, 0, -1, -x0, y1))
        rsrc = PDFResourceManager()
        dev = _Collector(rsrc)
        PDFPageInterpreter(rsrc, dev).render_contents(pg.resources, pg.contents, ctm=ctm)
    return dev.glyphs, dev.H, dev.V, dev.n_paths
