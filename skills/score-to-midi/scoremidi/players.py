"""Shared wind staves -> one part per player, for DAW use (unison `a 2` sounds from both players' tracks).

score.yaml:  players:
               tracks: {Fl1: {program: 73, track: Flute 1}, ...}            # output order; unlisted options = defaults
               parts:  {Fl: [Fl1, Fl2], Fl2: [null, Fl2], Vn1: [Vn1], ...}  # printed part -> its player 1 / player 2
Who plays a note of a two-player part:
  voices `Part.1` / `Part.2` -> player 1 / 2;  chord -> top note 1, the rest 2;
  single line -> the `players` directive in force (`m60 players Hn12: 0:a2 2:1`; it ends with the page);
  a part whose partner has its own staff on that page -> its own player only. No directive: both play (reported).
"""
from __future__ import annotations

import copy
from dataclasses import replace
from fractions import Fraction

from .analyze import measures as measure_table
from .common import Part, Score, midi_of, staff_map
from .notation import Event, bound


def _merge_split_chords(v1, v2):
    """A voice that only holds `x` notes (one head of a chord written apart because the detector missed it) is
    folded back into the other voice when each of its notes starts and ends together with a note there. None = no."""
    for a, b in ((v1, v2), (v2, v1)):
        extra = [e for e in b if not e.rest]
        if not extra or any('x' not in e.flags or e.grace for e in extra): continue
        at = {e.onset: i for i, e in enumerate(a) if not e.rest and not e.grace}
        if all(e.onset in at and a[at[e.onset]].dur == e.dur for e in extra):
            out = list(a)
            for e in extra:
                h = out[at[e.onset]]
                out[at[e.onset]] = replace(h, pitches=h.pitches + e.pitches, pitch_ties=h.ties + e.ties, flags=set(h.flags) - {'~'})
            return out
    return None


def _split_lone_chords(v1, v2):
    """Chord in one voice while the other rests: top note = player 1, the rest = player 2."""
    out = [list(v1), list(v2)]
    for k in (0, 1):
        for i, e in enumerate(out[k]):
            if len(e.pitches) < 2 or e.grace: continue
            o = out[1 - k]
            if any(not r.rest and r.onset < e.onset + e.dur and e.onset < r.onset + r.dur for r in o): continue
            q = sorted(range(len(e.pitches)), key=lambda j: -midi_of(e.pitches[j]))
            part = [replace(e, pitches=[e.pitches[j] for j in ix], flags=set(e.flags) - {'~'}, pitch_ties=[e.ties[j] for j in ix]) for ix in (q[:1], q[1:])]
            out[k][i] = part[k]
            new = []
            for r in o:                                  # cut the other voice's rests around the note
                a, b = r.onset, r.onset + r.dur; x, y = e.onset, e.onset + e.dur
                if not r.rest or r.grace or b <= x or y <= a: new.append(r); continue
                if a < x: new.append(replace(r, dur=x - a))
                if b > y: new.append(replace(r, onset=y, dur=b - y))
            out[1 - k] = sorted(new + [part[1 - k]], key=lambda r: r.onset)
    return out


def _slurs_per_player(new, players):
    """Write the slurs anew for the players of shared staves: a slur of both players may end in one printed voice only, and would stay
    open for the other player. Notes marked `bound` (slurred into the next one in the print) stay so while the player has a next note."""
    last, before = {}, None                        # player -> [(voice's events, index)] of the notes waiting for their next one
    def close(evs, i):                             # nothing follows: the slur ends here
        f = evs[i].flags
        evs[i] = replace(evs[i], flags=f - {'('} if '(' in f else f | {')'})
    for m in sorted(k for k, M in new.measures.items() if M.voices):
        voices = new.measures[m].voices
        for player in players:
            here = sorted(k for k in voices if k[0] == player)
            was = last.pop(player, {})
            if before != m - 1 or not here:
                for w in was.values(): close(*w)
                was = {}
            for k in [k for k in was if k not in here]:       # the voice is not written here: another one takes over
                to = next((h for h in here if h not in was and not voices[h][0].rest), None)
                if to: was[to] = was.pop(k)
                else: close(*was.pop(k))
            for k in here:
                evs, on = voices[k], was.get(k)
                for i, e in enumerate(evs):
                    if e.rest:
                        if on: close(*on)
                        on = None; continue
                    go = 'bound' in e.flags
                    f = set(e.flags) - {'(', ')', 'bound'}
                    if on and (not go or '(' in e.flags): f.add(')')
                    if go and (not on or '(' in e.flags): f.add('(')
                    evs[i] = replace(e, flags=f); on = (evs, i) if go else None
                if on: last.setdefault(player, {})[k] = on
        before = m
    for was in last.values():
        for w in was.values(): close(*w)


def expand(score: Score, piece, log=print):
    cfg = score.raw['players']
    parts, ch, port = {}, 0, 0
    for name, opt in cfg['tracks'].items():
        o = dict(opt)
        if o.get('drum') is not None:
            o['channel'], o['port'] = 9, 0
        else:
            if ch == 9: ch += 1
            if ch > 15: ch, port = 0, port + 1
            o['channel'], o['port'] = ch, port; ch += 1
        parts[name] = Part(name=name, staff=0, **o)
    new = copy.deepcopy(piece)
    slurred = bound(new)
    for M in new.measures.values():
        for evs in M.voices.values():
            for e in evs:
                if id(e) in slurred: e.flags.add('bound')
    pos = {t['m']: (t['page'], t['sys']) for t in measure_table(score)}
    state, page, assumed = {}, None, []
    for m in sorted(new.measures):
        M = new.measures[m]; old = M.voices; M.voices = {}
        if m not in pos: continue
        if pos[m][0] != page: page, state = pos[m][0], {}
        printed = {p for p, i in staff_map(score, *pos[m]).items() if i is not None}
        def add(player, evs, v=1):                 # a staff of one player keeps its voice numbers: slurs follow them over the barline
            while (player, v) in M.voices: v += 1
            M.voices[(player, v)] = evs
        def partner_printed(who):                  # player 2 has an own staff on this page
            return any(len(w) == 2 and w[0] is None and w[1] == who[1] and q in printed for q, w in cfg['parts'].items())
        for part, w in cfg['parts'].items():
            if len(w) == 2 and w[0] and {v for p, v in old if p == part} == {1, 2}:
                one = _merge_split_chords(old[part, 1], old[part, 2])
                if one: old[part, 1] = one; del old[part, 2]
                else: old[part, 1], old[part, 2] = _split_lone_chords(old[part, 1], old[part, 2])
        for (part, voice), evs in old.items():
            who = cfg['parts'].get(part)
            if who is None: raise SystemExit(f'players.parts: {part} missing')
            if len(who) == 1: add(who[0], evs, voice); continue
            if who[0] is None: add(who[1], evs, voice); continue
            if partner_printed(who): add(who[0], evs, voice); continue
            both = len({v for p, v in old if p == part}) > 1
            if both or voice > 1:                       # separate voices
                # voices 1/2 = players 1/2; a chord inside a voice stays with that player
                add(who[min(voice, 2) - 1], evs); continue
            marks = sorted(M.players.get(part, []))
            out = ([], [])
            for e in evs:
                for b, w in marks:
                    if b <= e.onset: state[part] = w
                r = Event([], e.dur, set(), e.onset, e.line)
                if e.rest: sel = (e, e)
                elif len(e.pitches) > 1:
                    o = sorted(range(len(e.pitches)), key=lambda i: -midi_of(e.pitches[i]))
                    pick = lambda ix: replace(e, pitches=[e.pitches[i] for i in ix], flags=set(e.flags) - {'~'}, pitch_ties=[e.ties[i] for i in ix])
                    sel = (pick(o[:1]), pick(o[1:]))
                else:
                    if part not in state:
                        state[part] = 'a2'; assumed.append(f'm{m} {part}')
                    w = state[part]
                    sel = (e if w != '2' else r, e if w != '1' else r)
                    if e.grace: sel = tuple(x for x in sel)
                for k in (0, 1):
                    if not (e.grace and sel[k].rest): out[k].append(sel[k])
            for k in (0, 1): add(who[k], out[k])
        for table in (M.part_dyn, M.ways):         # printed part -> its players
            old_table = dict(table); table.clear()
            for part, marks in old_table.items():
                to = cfg['parts'].get(part, [])
                if len(to) == 2 and to[0] and partner_printed(to): to = to[:1]
                for who in to:
                    if who: table.setdefault(who, []).extend(marks)
        for part, marks in M.players.items():      # also in bars where the part rests or has two voices
            for _, w in sorted(marks): state[part] = w
    if slurred:
        shared = {w for who in cfg['parts'].values() if len(who) == 2 and who[0] for w in who}
        _slurs_per_player(new, [p for p in parts if p in shared])
        for M in new.measures.values():
            for evs in M.voices.values():
                for e in evs: e.flags.discard('bound')
    if assumed: log(f'no `players` mark, assumed a2 ({len(assumed)}): ' + ', '.join(assumed))
    return replace(score, parts=parts), new


def write_layered(score: Score, piece, out, cc=1):
    """Only the `players.keyswitch` parts, two tracks each: every note with the long patch, plus the fast notes again with
    the short patch for a clear attack. Fast = under `below` s; at a velocity >= `loud` (detached f/ff) under `below_loud` s."""
    import mido
    from .midi import TPQ, write
    ks = score.raw['players']['keyswitch']
    write(score, out, piece=piece, cc=cc, ks={**ks, 'below': 0})      # long (and held tremolo) only
    src = mido.MidiFile(out)
    names = {score.parts[n].track or n: k for n, k in ks['tracks'].items()}
    tempos, t = [], 0
    for m in src.tracks[0]:
        t += m.time
        if m.type == 'set_tempo': tempos.append((t, m.tempo))
    dst = mido.MidiFile(ticks_per_beat=TPQ)
    conductor = mido.MidiTrack(); dst.tracks.append(conductor); last = t = 0
    for m in src.tracks[0]:
        t += m.time
        if m.type in ('set_tempo', 'time_signature'): conductor.append(m.copy(time=t - last)); last = t
    channels = iter([c for c in range(16) if c != 9])
    for tr in src.tracks:
        if tr.name not in names: continue
        keys = names[tr.name]; t = 0; ev = []; on = {}; notes = []
        for m in tr:
            t += m.time
            if m.type in ('note_on', 'note_off') and m.note >= 12:
                if m.type == 'note_on': on[m.note] = (t, m.velocity)
                else: s, v = on.pop(m.note); notes.append((s, t - s, m.note, v))
            ev.append((t, m))
        long_ch, short_ch = next(channels), next(channels)
        def put(name, events, ch):
            new = mido.MidiTrack([mido.MetaMessage('track_name', name=name)]); dst.tracks.append(new); last = 0
            for t, m in events:
                if m.is_meta: continue
                new.append(m.copy(time=t - last, channel=ch)); last = t
        put(f'{tr.name} Long', ev, long_ch)
        sh = [(0, 0, mido.Message('note_on', note=keys['short'], velocity=100)),
              (15, 0, mido.Message('note_off', note=keys['short'], velocity=0))]
        sh += [(t, 1, m) for t, m in ev if m.type in ('program_change', 'control_change')]
        for s, d, p, v in notes:
            sec = d / TPQ * [q for a, q in tempos if a <= s][-1] / 1e6
            if sec < (ks.get('below_loud', ks['below']) if v >= ks.get('loud', 128) else ks['below']):
                at = max(s, 20)                       # after the first keyswitch
                sh += [(at, 2, mido.Message('note_on', note=p, velocity=v)),
                       (max(s + d, at + 10), 0, mido.Message('note_off', note=p, velocity=0))]
        put(f'{tr.name} Spiccato', [(t, m) for t, _, m in sorted(sh, key=lambda e: e[:2])], short_ch)
    dst.save(out)
    return out, {tr.name: sum(m.type == 'note_on' and m.note >= 12 for m in tr) for tr in dst.tracks[1:]}, dst.length
