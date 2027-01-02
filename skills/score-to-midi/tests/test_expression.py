"""slurs, ways of playing, dynamics of single parts"""
import mido

from scoremidi import notation
from scoremidi.common import Part, midi_of
from scoremidi.midi import build, write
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
                       ('m1 P: C5:4:(\nm2 Q: C5:4\nm3 P: D5:4:)\n', 'does not go on')):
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


def test_bad_directives_do_not_crash(tmp_path):
    for line in ('way', 'way P:', 'way P 0:pizz', 'way P:0:pizz', 'way 0:pizz', 'way P: 1/0:pizz', 'dyn P:', 'dyn P: 1/2/3:50', 'dyn P 56', 'dyn P: 5:50', 'way P: 9:arco'):
        _, p = _piece(tmp_path, f'm1 {line}\nm1 P: C5:4\n')
        assert len(p.errors) == 1 and p.measures[1].dyn is None, line


def test_slur_over_an_untranscribed_page(tmp_path):
    _, p = _piece(tmp_path, 'm1 P: C5:4:(\nm3 P: D5:2 E5:1:) F5:1:(\nm4 P: G5:4:)\nm6 P: C5:1 r:1 D5:2:)\n')
    assert len(p.errors) == 3 and sorted(p.cut_slurs.values()) == [2, 2]         # the `)` after the rest is a real error


def test_slurred_triplets_and_septuplets_meet(tmp_path):
    s, p = _piece(tmp_path, 'm1 P: C5:4/7:( D5:4/7 E5:4/7 F5:4/7 G5:4/7 A5:4/7 B5:4/7:)\n')
    n = build(s, p)[0]['P']
    assert all(a[0] + a[1] == b[0] for a, b in zip(n, n[1:]))


def test_doubling_track_follows_its_part(tmp_path):
    parts = {'Vc': Part(name='Vc', staff=0, program=48, channel=0, double=dict(program=43, channel=1, transpose=-12))}
    s, p = _piece(tmp_path, 'm1 dyn 90\nm1 dyn Vc: 0:40\nm1 way Vc: 0:pizz\nm1 Vc: C3:4\nm2 way Vc: 0:arco\nm2 Vc: C3:4\n', parts=parts)
    s.out.mkdir(parents=True, exist_ok=True)
    f, *_ = write(s, tmp_path / 'x.mid', piece=p, cc=1)
    for t, prog in zip(mido.MidiFile(f).tracks, (48, 43)):
        assert [m.program for m in t if m.type == 'program_change'] == [prog, 45, prog]
        assert {m.value for m in t if m.type == 'control_change' and m.control == 1} == {40}


def test_slur_into_another_voice_of_the_part(tmp_path):
    for text, n in (('m1 P: C5+E5:4:(\nm2 P.1: F5:4:)\nm2 P.2: D5:4:)\n', 1),              # chord, then two voices
                    ('m1 P.1: C5:4\nm1 P.2: C4:4:(\nm2 P: D5:4:)\n', 1),
                    ('m1 P.1: C5:4:(\nm1 P.2: C4:4:(\nm2 P: D5+D4:4:)\n', 2),             # two voices, then a chord
                    ('m1 P.1: C5:4\nm1 P.2: C4:4:(\nm2 P: D5:4\nm3 P: E5:4:)\n', 2)):
        _, p = _piece(tmp_path, text)
        assert not p.errors and len(notation.bound(p)) == n, text
    _, p = _piece(tmp_path, 'm1 P.1: C5:4\nm1 P.2: C4:4:(\nm2 P.1: D5:4:)\nm2 P.2: D4:4\n')   # `)` in the wrong voice
    assert p.errors


def test_part_dynamics_end_with_the_page(tmp_path):
    s, p = _piece(tmp_path, 'm1 dyn 50\nm1 dyn P: 0:60->100 4:all\nm1 P: C5:2 C5:2\nm2 P: C5:4\n')
    assert not p.errors and [x[3] for x in build(s, p)[0]['P']] == [60, 80, 50]
