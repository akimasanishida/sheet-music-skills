from fractions import Fraction

import mido

from scoremidi import notation
from scoremidi.common import Part, Score, dia_of, midi_of
from scoremidi.midi import build


def _score(tmp_path, text, parts=None, **kw):
    f = tmp_path / 't.txt'
    f.write_text(text)
    parts = parts or {'P': Part(name='P', staff=0, legato=1.0)}
    return Score(path=tmp_path / 'score.yaml', raw=kw, name='t', pdf=tmp_path / 'x.pdf', pages=[1], mode='raster',
                 staves_per_system=None, parts=parts, default_clefs=['G'], transcription=[f])


def test_pitch_helpers():
    assert midi_of('C4') == 60 and midi_of('C#4') == 61 and midi_of('Bb3') == 58 and midi_of('A0') == 21
    assert dia_of('C4') == 28 and dia_of('B3') == 27


def test_comment_vs_sharp(tmp_path):
    p = notation.load([_score(tmp_path, 'm1 P: C#5:4  # a comment\n').transcription[0]])
    assert not p.errors and p.measures[1].voices[('P', 1)][0].pitches == ['C#5']


def test_tuplets_grace_voices_time(tmp_path):
    txt = ('time 3/4\n'
           'm1 P.1: C5:1/3 D5:1/3 E5:1/3 F5:1 G5:1\n'
           'm1 P.2: C4:3\n'
           'm2 time 2/4\n'
           'm2 P: B4:1/8:g C5:2\n')
    s = _score(tmp_path, txt)
    piece = notation.load(s.transcription)
    assert not piece.errors
    assert piece.bar_length(1) == 3 and piece.bar_length(2) == 2
    notes, pedal, order, starts, end, _ = build(s, piece)
    on = sorted((n[0], n[2]) for n in notes['P'])
    assert (160, midi_of('D5')) in on                      # triplet eighth = 160 ticks
    g = [n for n in notes['P'] if n[2] == midi_of('B4')][0]
    c = [n for n in notes['P'] if n[2] == midi_of('C5') and n[0] >= 1440][0]
    assert g[0] == 1440 and c[0] == 1440 + 60              # grace steals 1/8 from the next note


def test_tie_across_barline_and_transposition(tmp_path):
    parts = {'Hn': Part(name='Hn', staff=0, transpose=-9, transpose_diatonic=-5, legato=1.0)}
    s = _score(tmp_path, 'm1 Hn: r:3 C5:1:~\nm2 Hn: C5:2 r:2\n', parts=parts)
    notes, *_ = build(s)
    (st, du, p, v, _), = notes['Hn']
    assert st == 3 * 480 and du == 3 * 480 - 1 and p == midi_of('C5')   # transcription is sounding pitch: no transposition in MIDI


def test_trailing_grace_is_nachschlag(tmp_path):
    # A5:4:tr G5:.25:g A5:.25:g  -> trill shortened by 1/2, graces at beats 3.5 and 3.75 of the same bar
    s = _score(tmp_path, 'm1 P: A5:4:tr G5:1/4:g A5:1/4:g\nm2 P: G5:4\n')
    notes, *_ = build(s)
    on = sorted((n[0], n[2]) for n in notes['P'])
    assert (int(3.5 * 480), midi_of('G5')) in on and (int(3.75 * 480), midi_of('A5')) in on
    assert (1920, midi_of('G5')) in on                     # next bar not delayed
    assert max(n[0] + n[1] for n in notes['P'] if n[0] < int(3.5 * 480)) <= int(3.5 * 480)


def test_partial_tie_and_dangling_tie(tmp_path):
    # only A3 is tied into m2; the dangling G4 tie must not swallow the G4 struck later in m2
    s = _score(tmp_path, 'm1 P: A3~+G4:4\nm2 P: A3+F#4:2 G4:2\n')
    notes, *_ = build(s)
    a3 = [n for n in notes['P'] if n[2] == midi_of('A3')]
    g4 = [n for n in notes['P'] if n[2] == midi_of('G4')]
    assert len(a3) == 1 and a3[0][1] >= 6 * 480 - 1
    assert len(g4) == 2 and g4[1][0] == 1920 + 960


def test_ignore_directive_and_drum(tmp_path):
    parts = {'Tri': Part(name='Tri', staff=0, channel=9, drum=81)}
    s = _score(tmp_path, 'm1 Tri: G5:4\nm1 ignore staff0@120 staff2@33.5\n', parts=parts)
    piece = notation.load(s.transcription)
    assert not piece.errors and piece.measures[1].ignore == [(0, 120.0), (2, 33.5)]
    notes, *_ = build(s, piece)
    assert [n[2] for n in notes['Tri']] == [81]
