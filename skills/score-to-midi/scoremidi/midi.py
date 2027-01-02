"""Transcription -> MIDI (one track per part)."""
from __future__ import annotations

import bisect
from fractions import Fraction

import mido

from . import notation
from .common import LET, Part, Score, midi_of, parse_pitch

TPQ = 480
STRINGS = {40, 41, 42, 43, 44, 48, 49}      # GM programs of bowed strings, solo and ensemble


def _upper(p):
    l, a, o = parse_pitch(p)
    j = (LET.index(l) + 1) % 7
    return f'{LET[j]}{o + (1 if j == 0 else 0)}'


def measure_order(piece, expand_repeats):
    ms = sorted(piece.measures)
    if not expand_repeats:
        return ms
    out, start = [], ms[0] if ms else 0
    for m in ms:
        out.append(m)
        if piece.measures[m].repeat_start:
            start = m
        if piece.measures[m].repeat_end:
            out += [k for k in ms if start <= k <= m]
    return out


def velocity_fn(piece, order, starts, part=None):
    """(measure, beat) -> velocity from the `dyn` directives; with `part`, its own (`dyn Vn1: ...`) go first"""
    anchors = [(m, piece.measures[m].dyn) for m in sorted(piece.measures) if piece.measures[m].dyn]

    def vel(m, beat):
        prev = [a for a in anchors if a[0] <= m]
        if not prev:
            return 80
        am, (v0, v1) = prev[-1]
        if v1 is None:
            return v0
        nxt = [a for a in anchors if a[0] > am]
        end = nxt[0][0] if nxt else max(piece.measures) + 1
        span = sum(piece.bar_length(k) for k in range(am, end) if k in piece.measures) or Fraction(1)
        pos = sum(piece.bar_length(k) for k in range(am, m) if k in piece.measures) + beat
        return int(round(v0 + (v1 - v0) * float(pos / span)))
    own = [(m, b, d) for m in sorted(piece.measures) for b, d in sorted(piece.measures[m].part_dyn.get(part, []), key=lambda x: x[0])]
    if not own:
        return vel
    at, t = {}, Fraction(0)              # where each measure starts, as written (quarters)
    for m in sorted(piece.measures):
        at[m] = t; t += piece.bar_length(m)
    marks = [(at[m] + b, d) for m, b, d in own]

    def part_vel(m, beat):
        x = at[m] + beat
        i = bisect.bisect_right([p for p, _ in marks], x) - 1
        if i < 0 or marks[i][1] is None:
            return vel(m, beat)
        (v0, v1), a = marks[i][1], marks[i][0]
        if v1 is None:
            return v0
        b = marks[i + 1][0] if i + 1 < len(marks) else t
        return int(round(v0 + (v1 - v0) * float((x - a) / (b - a or 1))))
    return part_vel


def build(score: Score, piece=None, measures=None, tremolo='notes', hold_parts=()):
    piece = piece or notation.load(score.transcription)
    order = measure_order(piece, score.raw.get('expand_repeats', False))
    if measures:
        a, _, b = str(measures).partition('-')
        order = [m for m in order if int(a) <= m <= int(b or a)]
    starts, t = [], 0
    for m in order:
        starts.append(t)
        t += int(round(piece.bar_length(m) * TPQ))
    end = t
    vels = {name: velocity_fn(piece, order, starts, name) for name in score.parts}
    slurred = notation.bound(piece)
    notes = {name: [] for name in score.parts}
    pedal = []
    for m, t0 in zip(order, starts):
        M = piece.measures[m]
        for (part, voice), evs in M.voices.items():
            P = score.parts.get(part)
            if P is None:
                continue
            steal = Fraction(0); vel = vels[part]
            # trailing grace notes (Nachschlag, e.g. a trill ending G5 A5 after A5:4:tr) are taken
            # from the end of the preceding note instead of delaying the next bar
            last = max((i for i, e in enumerate(evs) if not e.grace), default=-1)
            tail = sum((e.dur for e in evs[last + 1:]), Fraction(0)) \
                if 0 <= last < len(evs) - 1 and not evs[last].rest else Fraction(0)
            tail_on = evs[last].onset + evs[last].dur - tail if tail else None
            # closing notes of a trill inside the bar are likewise taken from the end of the trill
            close = {}      # index of the trill -> its closing grace notes
            for i, e in enumerate(evs):
                if e.flags & {'tr', 'trl'} and i != last:
                    k = i + 1
                    while k < len(evs) and evs[k].grace: k += 1
                    if k - i - 1 >= 2: close[i] = range(i + 1, k)
            closing = {j: i for i, r in close.items() for j in r}
            for i, e in enumerate(evs):
                if e.rest:
                    steal = Fraction(0); continue
                on, du = e.onset, e.dur
                if tail and i == last:
                    du = e.dur - tail
                if i in close:
                    du = e.dur - min(sum((evs[j].dur for j in close[i]), Fraction(0)), e.dur / 2)
                if i in closing:
                    r = close[closing[i]]; h = evs[closing[i]]; g = sum((evs[j].dur for j in r), Fraction(0))
                    q = min(Fraction(1), h.dur / 2 / g); du = e.dur * q      # never more than half of the trill
                    on = h.onset + h.dur - sum((evs[j].dur for j in r if j >= i), Fraction(0)) * q
                elif tail and i > last:
                    on = tail_on; tail_on += e.dur
                elif e.grace:
                    on = e.onset + steal; steal += e.dur
                elif steal:
                    on, du = e.onset + steal, du - steal; steal = Fraction(0)
                st = t0 + int(round(on * TPQ)); dt = int(round(du * TPQ))
                v = vel(m, e.onset) + P.vel_offset + (18 if e.flags & {'acc', 'marc', 'sf', 'fp'} else 0)
                v = max(1, min(127, v))
                if 'tr' in e.flags or 'trl' in e.flags:
                    p = e.pitches[0]; up = e.trill_upper or _upper(p)
                    n = max(2, int(round(du / Fraction(1, 8))))
                    step = dt // n
                    seq = [up, p] if 'tr' in e.flags else [p, up]
                    for k in range(n):
                        notes[part].append([st + k * step, step - 5, midi_of(seq[k % 2]), v, False, st + (k + 1) * step])
                    if '~' in e.flags:   # tied trill: the following tied note continues the trill's pitch
                        notes[part][-1][4] = True
                    continue
                if 'trem' in e.flags and tremolo == 'notes' and part not in hold_parts:   # unmeasured tremolo / drum roll: repeated 32nds
                    n = max(2, int(round(du / Fraction(1, 8)))); step = dt // n
                    for k in range(n):
                        for p, tie in zip(e.pitches, e.ties):
                            notes[part].append([st + k * step, step - 5, P.drum if P.drum is not None else midi_of(p), v,
                                                tie and k == n - 1, st + (k + 1) * step])
                    continue
                factor = 0.5 if 'st' in e.flags else (1.0 if 'ten' in e.flags else P.legato)
                factor = .3 if 'stst' in e.flags else factor
                length = dt - 1 if factor >= 1 else max(1, int(dt * factor))
                if id(e) in slurred and not e.flags & {'st', 'stst'}: length = t0 + int(round((on + du) * TPQ)) - st      # touches the next note
                for p, tie in zip(e.pitches, e.ties):
                    notes[part].append([st, length, P.drum if P.drum is not None else midi_of(p), v,
                                        tie, st + dt])
        for b, what in M.pedal:
            tt = t0 + int(round(b * TPQ))
            pedal.append((tt + 20, 127) if what == 'down' else (tt, 0))
    # ties: a note flagged ~ absorbs the next note of the same pitch in the same part that starts where
    # the tied note ends (a dangling tie never swallows a later re-struck note)
    for part in notes:
        out, pending = [], {}
        for n in sorted(notes[part], key=lambda n: n[0]):
            prev = pending.get(n[2])
            if prev is not None and n[0] > prev[5] + 10:
                del pending[n[2]]; prev = None
            if prev is not None:
                del pending[n[2]]
                prev[1] = n[0] + n[1] - prev[0]
                prev[5] = n[5]
                if n[4]:
                    pending[n[2]] = prev
                continue
            out.append(n)
            if n[4]:
                pending[n[2]] = n
        notes[part] = [n[:5] for n in out]
    # re-strike: same pitch on the same channel starting while the previous still sounds
    by_ch = {}
    for part, ns in notes.items():
        for n in ns:
            by_ch.setdefault((score.parts[part].port, score.parts[part].channel), []).append(n)
    for ns in by_ch.values():
        ns.sort(key=lambda n: (n[2], n[0]))
        for a, b in zip(ns, ns[1:]):
            if a[2] == b[2] and b[0] < a[0] + a[1]:
                a[1] = max(b[0] - a[0] - 10, 10)
    return notes, pedal, order, starts, end, piece


def dynamics_cc(piece, order, starts, end, part_notes, lead=20, part=None):
    """[(tick, value)] for a dynamics controller (CC1): the `dyn` curve sampled every 1/16, set `lead` ticks early so
    that a note starting there already has it, plus a short swell (one 1/8) on accented notes."""
    vel = velocity_fn(piece, order, starts, part)
    step = TPQ // 4
    grid = {}
    for m, t0 in zip(order, starts):
        n = int(round(piece.bar_length(m) * TPQ))
        for k in range(0, n, step):
            grid[t0 + k] = vel(m, Fraction(k, TPQ))
    ticks = sorted(grid)
    base = lambda t: grid[ticks[max(0, bisect.bisect_right(ticks, t) - 1)]]
    pts = {max(0, t - lead): v for t, v in grid.items()}
    for st, du, _, v, *_ in part_notes:
        if v - base(st) >= 10:                      # accent
            stop = st + min(du, TPQ // 2)
            for t in [t for t in pts if st - lead <= t < stop - lead]: pts[t] = max(pts[t], v)
            pts[max(0, st - lead)] = v
            pts.setdefault(max(0, stop - lead), base(stop))
    out = []
    for t in sorted(pts):
        if t < end and (not out or out[-1][1] != pts[t]): out.append((t, max(1, min(127, pts[t]))))
    return out


def keyswitches(cfg, name, piece, order, starts, part_notes, trem_at=(), tempo=120, lead=20):
    """[(tick, key)] articulation switches for a sampler: notes sounding shorter than `below` seconds -> `short` key, others
    -> `long`, held tremolo -> `trem`. Written only when the articulation changes, `lead` ticks before the note.
    cfg = {below: .24, tracks: {Vn1: {long: 0, short: 1, trem: 3}}}"""
    keys = cfg['tracks'][name]
    tl = []
    for m, t0 in zip(order, starts):
        tempo = piece.measures[m].tempo or tempo
        tl.append((t0, tempo))
    bars = [t for t, _ in tl]
    longest = {}
    for st, du, *_ in part_notes: longest[st] = max(du, longest.get(st, 0))
    out = []
    for st in sorted(longest):
        bpm = tl[bisect.bisect_right(bars, st) - 1][1]
        kind = 'trem' if st in trem_at and 'trem' in keys else \
            'short' if longest[st] / TPQ * 60 / bpm < cfg.get('below', .24) else 'long'
        if not out or out[-1][1] != keys[kind]: out.append((max(0, st - lead), keys[kind]))
    return out


def write(score: Score, out_path=None, measures=None, piece=None, tremolo='notes', cc=None, ks=None):
    held = {n for n, k in ks['tracks'].items() if 'trem' in k} if ks else set()     # parts with a real tremolo patch
    notes, pedal, order, starts, end, piece = build(score, piece, measures, tremolo, held)
    mid = mido.MidiFile(ticks_per_beat=TPQ)
    tempo0 = piece.tempo or score.tempo
    pedal_part = score.raw.get('pedal_part', next(iter(score.parts)))
    tracks = []
    for name, P in score.parts.items():
        tracks.append((name, P, notes[name], name))
        if P.double:  # doubling instrument (e.g. contrabass an octave below the cello line)
            D = P.double
            dP = Part(name=f'{name}_double', staff=P.staff, program=D.get('program', P.program),
                      channel=D['channel'], track=D.get('track', f'{P.track or name} (double)'))
            dn = [[st, du, p + D.get('transpose', 0), max(1, min(127, v + D.get('vel_offset', 0))), t]
                  for st, du, p, v, t in notes[name]]
            tracks.append((dP.name, dP, dn, name))      # follows the dynamics and ways of its part
    for i, (name, P, part_notes, src) in enumerate(tracks):
        tr = mido.MidiTrack(); mid.tracks.append(tr)
        ev = []
        tr.append(mido.MetaMessage('track_name', name=P.track or name))
        if any(Q.port for _, Q, *_ in tracks):
            tr.append(mido.MetaMessage('midi_port', port=P.port))
        if i == 0:
            ev.append((0, 0, mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(tempo0))))
            ts = piece.time
            ev.append((0, 0, mido.MetaMessage('time_signature', numerator=ts[0], denominator=ts[1])))
            for m, t0 in zip(order, starts):
                M = piece.measures[m]
                if M.tempo and t0 > 0:
                    ev.append((t0, 0, mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(M.tempo))))
                elif M.tempo:
                    ev[0] = (0, 0, mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(M.tempo)))
                if M.time and t0 == 0:
                    ev[1] = (0, 0, mido.MetaMessage('time_signature', numerator=M.time[0], denominator=M.time[1]))
                elif M.time:
                    ev.append((t0, 0, mido.MetaMessage('time_signature', numerator=M.time[0], denominator=M.time[1])))
        ev.append((0, 0, mido.Message('program_change', program=P.program, channel=P.channel)))
        if P.program in STRINGS and sum(Q.channel == P.channel and Q.port == P.port for _, Q, *_ in tracks) == 1:      # pizzicato = GM program 45
            now = P.program
            for m, t0 in zip(order, starts):          # looked up in every bar: after a repeat the earlier way is back
                for b in sorted({Fraction(0), *(b for b, _ in piece.measures[m].ways.get(src, []))}):
                    want = 45 if 'pizz' in notation.ways_at(piece, src, m, b) else P.program
                    if want != now: ev.append((t0 + int(round(b * TPQ)), .5, mido.Message('program_change', program=want, channel=P.channel))); now = want
        for st, du, p, v, _ in part_notes:
            ev.append((st, 1, mido.Message('note_on', note=p, velocity=v, channel=P.channel)))
            ev.append((st + du, 0, mido.Message('note_off', note=p, velocity=0, channel=P.channel)))
        if ks and name in ks['tracks']:
            trem_at = {t0 + int(round(e.onset * TPQ)) for m, t0 in zip(order, starts)
                       for (part, _), evs in piece.measures[m].voices.items() if part == name
                       for e in evs if 'trem' in e.flags}
            for t, key in keyswitches(ks, name, piece, order, starts, part_notes, trem_at, tempo0):
                ev.append((t, .5, mido.Message('note_on', note=key, velocity=100, channel=P.channel)))
                ev.append((t + 15, 0, mido.Message('note_off', note=key, velocity=0, channel=P.channel)))
        if cc is not None:
            ev.append((0, 0, mido.Message('control_change', control=11, value=127, channel=P.channel)))
            for t, val in dynamics_cc(piece, order, starts, end, part_notes, part=src):
                ev.append((t, 0, mido.Message('control_change', control=cc, value=val, channel=P.channel)))
        if name == pedal_part and pedal:
            for t, val in pedal:
                ev.append((t, 2 if val else 0, mido.Message('control_change', control=64, value=val, channel=P.channel)))
            ev.append((end, 0, mido.Message('control_change', control=64, value=0, channel=P.channel)))
        ev.sort(key=lambda e: (e[0], e[1]))
        last = 0
        for t, _, msg in ev:
            tr.append(msg.copy(time=t - last)); last = t
    score.out.mkdir(parents=True, exist_ok=True)
    out = out_path or score.out / f'{score.out_name or score.name}.mid'
    mid.save(out)
    return out, {k: len(v) for k, v in notes.items()}, mid.length


def note_list(path):
    """[(onset_tick, pitch, duration_ticks, channel)] sorted, for regression comparison."""
    mid = mido.MidiFile(path)
    out = []
    for tr in mid.tracks:
        t = 0; on = {}
        for msg in tr:
            t += msg.time
            if msg.type == 'note_on' and msg.velocity > 0:
                on.setdefault((msg.channel, msg.note), []).append(t)
            elif msg.type in ('note_off', 'note_on'):
                lst = on.get((msg.channel, msg.note))
                if lst:
                    s = lst.pop(0); out.append((s, msg.note, t - s, msg.channel))
    return sorted(out)
