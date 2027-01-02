"""Per-player expansion: a2 doubles, solo rests the other player, chords split, `trem` and `u<PITCH>` play right."""
from pathlib import Path

from scoremidi import midi, notation, players
from scoremidi.common import Part, load_score



def _expand(tmp_path, text):
    S = load_score(Path(__file__).with_name('data_players.yaml'))
    f = tmp_path / 't.txt'; f.write_text(text)
    piece = notation.load([f]); assert not piece.errors
    import unittest.mock as um
    table = [dict(m=m, page=1, sys=0) for m in range(1, 4)]
    with um.patch.object(players, 'measure_table', lambda s: table):
        return players.expand(S, piece, log=lambda *_: None)


def _notes(tmp_path, text):
    sc, piece = _expand(tmp_path, text)
    return midi.build(sc, piece)[0]


def test_unison_solo_chord(tmp_path):
    n = _notes(tmp_path, 'm1 players Hn12: 0:a2 2:1\nm1 Hn12: C4:1 E4+G4:1 D4:2\nm2 Hn12: F4:4\nm3 players Hn12: 0:2\nm3 Hn12: A4:4\n')
    assert [x[2] for x in n['Hn1']] == [60, 67, 62, 65]
    assert [x[2] for x in n['Hn2']] == [60, 64, 69]


def test_partial_tie_and_channels(tmp_path):
    sc, piece = _expand(tmp_path, 'm1 Hn12: E4~+G4:4\nm2 Hn12: E4+A4:4\n')
    n = midi.build(sc, piece)[0]
    assert len(n['Hn2']) == 1 and len(n['Hn1']) == 2
    ch = [(p.port, p.channel) for p in sc.parts.values() if p.drum is None]
    assert len(set(ch)) == len(ch) and not any(c == 9 for _, c in ch)


def test_tremolo_and_trill(tmp_path):
    n = _notes(tmp_path, 'm1 Vc: C4:4:trem\nm1 Vn1: G5:4:tr:uAb5\n')
    assert len(n['Vc']) == 32 and {x[2] for x in n['Vn1']} == {79, 80}


def test_mark_in_two_voice_bar_carries_on(tmp_path):
    n = _notes(tmp_path, 'm1 players Hn12: 0:1\nm1 Hn12.1: C5:4\nm1 Hn12.2: C4:4\nm2 Hn12: D4:4\n')
    assert len(n['Hn1']) == 2 and len(n['Hn2']) == 1


def test_closing_notes_inside_the_bar_do_not_delay_the_next_beat(tmp_path):
    n = _notes(tmp_path, 'm1 Vn1: D5:2:tr C5:1/4:g D5:1/4:g F5:2\n')['Vn1']
    f5 = [x for x in n if x[2] == 77]
    c5 = [x for x in n if x[2] == 72]
    assert f5[0][0] == 2 * 480 and c5[0][0] == 2 * 480 - 240


def test_chord_written_in_two_voices(tmp_path):
    n = _notes(tmp_path, 'm1 players Hn12: 0:a2\nm1 Hn12.1: E4:1 F4+D4:1 G4:2\nm1 Hn12.2: C4:1:x r:3\n'
                         'm2 Hn12.1: C5+A4:.5 r:3.5\nm2 Hn12.2: r:2 D4:2\n')
    assert [x[2] for x in n['Hn1']] == [64, 65, 67, 72]
    assert [x[2] for x in n['Hn2']] == [60, 62, 67, 69, 62]


def test_cc1_curve(tmp_path):
    sc, piece = _expand(tmp_path, 'm1 dyn 40->80\nm1 Vn1: C5:4\nm2 dyn 100\nm2 Vn1: C5:2 D5:2:acc\nm3 Vn1: C5:4\n')
    notes, _, order, starts, end, _ = midi.build(sc, piece)
    c = midi.dynamics_cc(piece, order, starts, end, notes['Vn1'])
    at = lambda t: [v for k, v in c if k <= t][-1]
    assert at(0) == 40 and at(960) == 60 and at(1920) == 100          # ramp inside a held note; step before the note
    assert at(1920 + 960) == 118 and at(1920 + 960 + 240) == 100      # accent swell and return


def test_keyswitches(tmp_path):
    sc, piece = _expand(tmp_path, 'm1 tempo 60\nm1 Vn1: C5:1 D5:.125 E5:.125 F5:.75 G5:2:trem\n')
    ks = sc.raw['players']['keyswitch']
    out = midi.write(sc, tmp_path / 'k.mid', piece=piece, ks=ks)[0]
    t = [n for n in midi.note_list(out) if n[1] < 12]
    assert [(n[0], n[1]) for n in t] == [(0, 0), (460, 1), (580, 0), (940, 3)]
    assert sum(n[1] == 79 for n in midi.note_list(out)) == 1                # tremolo held for the Trem patch


def test_layered_strings(tmp_path):
    import mido
    sc, piece = _expand(tmp_path, 'm1 tempo 88\nm1 dyn 96\nm1 Vn1: C5:.5 D5:.5 E5:1 F5:2\nm2 dyn 56\nm2 Vn1: C5:.5 D5:.25 E5:.25 F5:3\n')
    f = mido.MidiFile(players.write_layered(sc, piece, tmp_path / 'l.mid')[0])
    n = {t.name: [m.note for m in t if m.type == 'note_on'] for t in f.tracks[1:]}
    assert n['Violins 1 Long'] == [0, 72, 74, 76, 77, 72, 74, 76, 77]
    assert n['Violins 1 Spiccato'] == [1, 72, 74, 74, 76]              # f eighths and p sixteenths, not the p eighth


def test_dynamics_and_ways_follow_the_players(tmp_path):
    sc, piece = _expand(tmp_path, 'm1 dyn Hn12: 0:40\nm1 way Hn12: 0:stopped\nm1 players Hn12: 0:a2\nm1 Hn12: C4:2:( D4:2:)\n')
    n = midi.build(sc, piece)[0]
    for k in ('Hn1', 'Hn2'):
        assert {x[3] for x in n[k]} == {40} and n[k][0][1] == 960 and notation.ways_at(piece, k, 1, 0) == {'stopped'}


def _split_staves(tmp_path, text, staves):
    """Fl = flutes 1.2 on one staff; Fl2 = flute 2 on pages where it has its own. staves: staff_maps entry of the page"""
    import unittest.mock as um
    S = load_score(Path(__file__).with_name('data_players.yaml'))
    S.parts = {k: Part(name=k, staff=i, program=73) for i, k in enumerate(('Fl', 'Fl2', 'Vn1'))}
    S.raw = {'staff_maps': {'p1': staves}, 'players': {
        'tracks': {k: {} for k in ('Fl1', 'Fl2', 'Vn1')}, 'parts': {'Fl': ['Fl1', 'Fl2'], 'Fl2': [None, 'Fl2'], 'Vn1': ['Vn1']}}}
    f = tmp_path / 't.txt'; f.write_text(text)
    piece = notation.load([f]); assert not piece.errors
    with um.patch.object(players, 'measure_table', lambda s: [dict(m=m, page=1, sys=0) for m in (1, 2)]):
        return players.expand(S, piece, log=lambda *_: None)


def test_dynamics_of_player_1_stay_off_a_partner_with_an_own_staff(tmp_path):
    text = 'm1 dyn Fl2: 0:40\nm1 dyn Fl: 0:90\nm1 way Fl: 0:mute\nm1 Fl: C5:4\nm1 Fl2: A4:4\n'
    sc, piece = _split_staves(tmp_path, text, ['Fl', 'Fl2', 'Vn1'])
    n = midi.build(sc, piece)[0]
    assert n['Fl1'][0][3] == 90 and n['Fl2'][0][3] == 40
    assert notation.ways_at(piece, 'Fl1', 1, 0) == {'mute'} and not notation.ways_at(piece, 'Fl2', 1, 0)


def test_slur_keeps_its_voice_over_the_barline(tmp_path):
    sc, piece = _split_staves(tmp_path, 'm1 Vn1.2: C4:4:(\nm1 Vn1.1: C5:4\nm2 Vn1.1: D5:4\nm2 Vn1.2: D4:4:)\n', ['Fl', 'Vn1'])
    errors = []
    assert len(notation.bound(piece, errors)) == 1 and not errors


def test_slur_of_both_players_that_ends_in_one_voice(tmp_path):
    def slurred(text):
        sc, piece = _expand(tmp_path, text)
        errors = []; b = notation.bound(piece, errors); assert not errors, errors
        assert not any('bound' in e.flags for M in piece.measures.values() for evs in M.voices.values() for e in evs)
        return {k: [e.pitches[0] for m in (1, 2, 3) if m in piece.measures for (p, _), evs in piece.measures[m].voices.items() if p == k for e in evs if id(e) in b] for k in ('Hn1', 'Hn2')}
    a2 = 'm1 players Hn12: 0:a2\n'
    assert slurred(a2 + 'm1 Hn12: C4:2 D4:2:(\nm2 Hn12.1: F4:2 E4:2:)\nm2 Hn12.2: F4:2 D4:2\nm3 Hn12.1: E4:4\nm3 Hn12.2: C4:4\n') == {'Hn1': ['D4', 'F4'], 'Hn2': ['D4']}
    assert slurred('m1 Hn12.1: C5:4:(\nm1 Hn12.2: C4:4\nm2 Hn12: D5+D4:2 E5+E4:2:)\n') == {'Hn1': ['C5', 'D5'], 'Hn2': ['D4']}
    assert slurred('m1 players Hn12: 0:a2 2:1\nm1 Hn12: C4:1:( D4:1 E4:1 F4:1:)\n') == {'Hn1': ['C4', 'D4', 'E4'], 'Hn2': ['C4']}
    assert slurred(a2 + 'm1 Hn12: C4:1:( D4:1:):( E4:2:)\n') == {'Hn1': ['C4', 'D4'], 'Hn2': ['C4', 'D4']}
