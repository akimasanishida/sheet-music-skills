"""slurs, ways of playing, dynamics of single parts"""
import mido

from scoremidi import notation
from scoremidi.common import Part, midi_of
from scoremidi.midi import build, write
from scoremidi.players import expand
from test_notation import _score


def _piece(tmp_path, text, **kw):
    s = _score(tmp_path, text, **kw)
    return s, notation.load(s.transcription)


def test_slur_joins_across_the_bar(tmp_path):
    s, p = _piece(tmp_path, 'm1 P: C5:2 D5:2:(\nm2 P: E5:2 F5:1:) G5:1\n', parts={'P': Part(name='P', staff=0, legato=.9)})
    assert not p.errors
    n = {k: (a, d) for a, d, k, *_ in build(s, p)[0]['P']}
    assert n[midi_of('D5')] == (960, 960) and n[midi_of('E5')] == (1920, 960)        # up to the next note
    assert n[midi_of('C5')][1] == 864 and n[midi_of('F5')][1] == 432                 # before the slur, and its last note


def test_slur_end_and_start_on_one_note(tmp_path):
    _, p = _piece(tmp_path, 'm1 P: C5:1:( D5:1:):( E5:1:) F5:1\n')
    b = notation.bound(p)
    assert not p.errors and [id(e) in b for e in p.measures[1].voices['P', 1]] == [True, True, False, False]


def test_slur_errors(tmp_path):
    for text, word in (('m1 P: C5:2:( D5:2\n', 'never ends'), ('m1 P: C5:2 D5:2:)\n', 'without'), ('m1 P: C5:1:( r:1 D5:2\n', 'rest inside'), ('m1 P: C5:1:( D5:1:( E5:2:)\n', 'inside the slur'),
                       ('m1 P: C5:4:(\nm2 Q: C5:4\nm3 P: D5:4:)\n', 'nothing written')):
        assert any(word in e for e in _piece(tmp_path, text)[1].errors), text


def test_staccato_under_a_slur_stays_short(tmp_path):
    s, p = _piece(tmp_path, 'm1 P: C5:1:(:st D5:1:):st E5:1:stst F5:1:sf\n')
    n = build(s, p)[0]['P']
    assert not p.errors and [x[1] for x in n] == [240, 240, 144, 479] and n[3][3] == 98


def test_dynamics_of_one_part(tmp_path):
    parts = {k: Part(name=k, staff=i, channel=i, legato=1.) for i, k in enumerate('AB')}
    s, p = _piece(tmp_path, 'm1 dyn 50\nm1 dyn A: 2:60->100\nm1 A: C5:1 C5:1 C5:1 C5:1\nm1 B: C5:1 C5:1 C5:1 C5:1\nm2 dyn A: 0:100 2:all\nm2 A: C5:2 C5:2\nm2 B: C5:4\n', parts=parts)
    n = build(s, p)[0]
    assert not p.errors and [x[3] for x in n['A']] == [50, 50, 60, 80, 100, 50] and {x[3] for x in n['B']} == {50}


def test_ways_hold_until_ended(tmp_path):
    s, p = _piece(tmp_path, 'm1 way P: 0:pizz 1:mute 2:arco\nm1 P: C5:4\nm2 P: C5:4\nm3 way P: 1:open\nm3 P: C5:4\n', parts={'P': Part(name='P', staff=0, program=40)})
    at = lambda m, b: notation.ways_at(p, 'P', m, b)
    assert not p.errors and at(1, 0) == {'pizz'} and at(1, 1) == {'pizz', 'mute'} and at(2, 0) == {'mute'} and at(3, 1) == set()
    s.out.mkdir(parents=True, exist_ok=True)
    f, *_ = write(s, tmp_path / 'x.mid', piece=p)
    assert [m.program for m in mido.MidiFile(f).tracks[0] if m.type == 'program_change'] == [40, 45, 40]


def test_pizzicato_comes_back_with_the_repeat(tmp_path):
    s, p = _piece(tmp_path, 'm1 way P: 0:pizz\nm1 P: C5:4\nm2 way P: 0:arco\nm2 P: D5:4\nm2 repeat_end\n', parts={'P': Part(name='P', staff=0, program=40)}, expand_repeats=True)
    s.out.mkdir(parents=True, exist_ok=True)
    f, *_ = write(s, tmp_path / 'x.mid', piece=p)
    assert [m.program for m in mido.MidiFile(f).tracks[0] if m.type == 'program_change'] == [40, 45, 40, 45, 40]


def test_bad_items_are_reported(tmp_path):
    _, p = _piece(tmp_path, 'm1 dyn P 0:56\nm1 dyn P: 0:loud\nm1 way P: 0:shout\nm1 P: C5:4:zz\n')
    assert len(p.errors) == 4
