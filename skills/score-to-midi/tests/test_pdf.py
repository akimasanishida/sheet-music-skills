"""The whole chain on pages drawn by the test itself: PDF -> analyze -> verify -> MIDI, for a scan and for a vector page."""
import numpy as np
import pytest
import yaml
from PIL import Image, ImageDraw

from scoremidi import classify, midi, notation, pdf, verify
from scoremidi.analyze import analyze_page
from scoremidi.common import CLEF_TOP, dia_of, load_score

SP = 32                                       # staff spacing in pixels
W, H, X0, X1 = 3000, 1900, 200, 2800
TOPS = {'RH': (400, 'G'), 'LH': (900, 'F')}   # y of the top line, clef
MUSIC = {'RH': [['E4', 'G4', 'B4', 'D5'], ['F5', 'D5', 'A4', 'F4'], ['C5', 'E5', 'G5', 'A4']],
         'LH': [['G2', 'B2', 'D3', 'F3'], ['A3', 'F3', 'C3', 'A2'], ['E3', 'C3', 'B2', 'G2']]}
BARS = [X0, 1100, 1950, X1]


def onsets(bar):
    a = BARS[bar] + (260 if bar == 0 else 110)     # room for the clef in the first bar
    return np.linspace(a, BARS[bar + 1] - 120, 4)


def draw_scan(path):
    im = Image.new('L', (W, H), 255)
    d = ImageDraw.Draw(im)
    for part, (top, clef) in TOPS.items():
        for i in range(5):
            d.rectangle((X0, top + i * SP - 1, X1, top + i * SP + 1), fill=0)
        for b, notes in enumerate(MUSIC[part]):
            for x, n in zip(onsets(b), notes):
                pos = CLEF_TOP[clef] - dia_of(n)
                y = top + pos * SP / 2
                d.ellipse((x - 0.70 * SP, y - 0.58 * SP, x + 0.70 * SP, y + 0.58 * SP), fill=0)
                if pos >= 4:
                    d.rectangle((x + 0.60 * SP, y - 2.6 * SP, x + 0.70 * SP, y), fill=0)
                else:
                    d.rectangle((x - 0.70 * SP, y, x - 0.60 * SP, y + 2.6 * SP), fill=0)
    for x in BARS:
        d.rectangle((x - 2, TOPS['RH'][0], x + 2, TOPS['LH'][0] + 4 * SP), fill=0)
    im.point(lambda v: 255 * (v > 128)).convert('1').save(path, resolution=300)


@pytest.fixture(scope='module')
def score(tmp_path_factory):
    d = tmp_path_factory.mktemp('score')
    draw_scan(d / 'scan.pdf')
    (d / 'score.yaml').write_text(yaml.safe_dump(dict(
        name='drawn', pdf='scan.pdf', pages=[1], default_clefs=['G', 'F'], tempo=100,
        parts=dict(RH=dict(staff=0), LH=dict(staff=1, channel=1)))))
    (d / 'transcription.txt').write_text('\n'.join(
        f'm{b + 1} {p}: ' + ' '.join(f'{n}:1' for n in bar) for p, bars in MUSIC.items() for b, bar in enumerate(bars)) + '\n')
    s = load_score(d / 'score.yaml')
    analyze_page(s, 1, log=lambda *a: None)
    return s


def test_scan_is_read_at_native_resolution(score):
    info = classify.classify_page(score.pdf, 1)
    assert info['kind'] == 'raster' and info['image_px'] == (W, H) and info['image_dpi'] == 300
    assert pdf.full_page_scan(score.pdf, 1).shape == (H, W)


def test_verify_accepts_the_right_notes_only(score, tmp_path):
    assert verify.run(score, log=lambda *a: None) == 0
    good = score.transcription[0].read_text()
    try:
        score.transcription[0].write_text(good.replace('m2 RH: F5', 'm2 RH: G5'))
        assert verify.run(score, log=lambda *a: None) > 0
    finally:
        score.transcription[0].write_text(good)


def test_midi(score, tmp_path):
    out, counts, length = midi.write(score, tmp_path / 'x.mid')
    assert len(midi.note_list(out)) == 24
    assert notation.load(score.transcription).errors == []


def make_vector_pdf(path, rotate=0, crop=(0, 0, 400, 300)):
    """Lines, a thin rectangle and three characters, written as a bare PDF."""
    body = b'1 w 50 200 m 350 200 l S 50 100 299 1 re f 100 100 m 100 200 l S BT /F1 20 Tf 60 150 Td (abc) Tj ET'
    objs = [b'<</Type/Catalog/Pages 2 0 R>>', b'<</Type/Pages/Kids[3 0 R]/Count 1>>',
            b'<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 300]/CropBox[%d %d %d %d]/Rotate %d/Contents 4 0 R'
            b'/Resources<</Font<</F1 5 0 R>>>>>>' % (*crop, rotate),
            b'<</Length %d>>stream\n%s\nendstream' % (len(body), body),
            b'<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>']
    out, at = b'%PDF-1.4\n', []
    for i, o in enumerate(objs, 1):
        at.append(len(out)); out += b'%d 0 obj\n%s\nendobj\n' % (i, o)
    x = len(out)
    out += b'xref\n0 6\n0000000000 65535 f \n' + b''.join(b'%010d 00000 n \n' % a for a in at)
    path.write_bytes(out + b'trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF' % x)


def test_vector_items(tmp_path):
    f = tmp_path / 'v.pdf'
    make_vector_pdf(f)
    glyphs, hor, ver, n = pdf.vector_items(f, 1)
    assert [(g['gid'], g['font']) for g in glyphs] == [(97, 'Helvetica'), (98, 'Helvetica'), (99, 'Helvetica')]
    assert (glyphs[0]['x'], glyphs[0]['y']) == (60, 150) and glyphs[1]['x'] == pytest.approx(60 + 0.556 * 20, abs=.01)
    assert sorted(hor) == [(100, 50, 350), (199.5, 50, 349)] and ver == [(100, 100, 200)] and n == 3
    assert classify.classify_page(f, 1)['kind'] == 'vector'


@pytest.mark.parametrize('rotate', [0, 90, 180, 270])
def test_coordinates_match_the_rendered_page(tmp_path, rotate):
    """Cropped and rotated pages: the lines read from the file lie on the ink of the picture."""
    f = tmp_path / 'v.pdf'
    make_vector_pdf(f, rotate, crop=(20, 10, 390, 280))
    _, hor, ver, _ = pdf.vector_items(f, 1)
    ink = pdf.render(f, 1, 144, gray=True) < 160
    assert ink.shape == ((540, 740) if rotate % 180 == 0 else (740, 540))
    for y, a, b in hor:
        assert ink[int(y * 2) - 1:int(y * 2) + 2, int((a + b))].any()
    for x, a, b in ver:
        assert ink[int(a + b), int(x * 2) - 1:int(x * 2) + 2].any()
    assert len(hor) + len(ver) == 3
