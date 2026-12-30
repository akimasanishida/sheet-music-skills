"""Decide whether a PDF page is vector-engraved (glyphs + drawings) or a raster scan."""
from __future__ import annotations

from . import pdf as pdflib


def classify_page(pdf, page_no: int) -> dict:
    pg = pdflib.page_info(pdf, page_no)
    glyphs, _, _, ndraw = pdflib.vector_items(pdf, page_no)
    w, h = pg['size']
    kind = 'raster' if pg['cover'] > 0.5 and ndraw < 50 else 'vector'
    info = dict(page=page_no, kind=kind, image_cover=round(pg['cover'], 2), images=pg['images'],
                glyphs=len(glyphs), drawings=ndraw, size_pt=(round(w, 1), round(h, 1)))
    if pg['images']:
        info['image_px'] = pg['image_px']
        info['image_bpp'] = pg['image_bpp']
        info['image_dpi'] = round(pg['image_px'][0] / (w / 72))
    return info


def classify(pdf) -> list[dict]:
    return [classify_page(pdf, i + 1) for i in range(pdflib.page_count(pdf))]
