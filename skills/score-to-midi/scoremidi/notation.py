"""Transcription text format (see .claude/skills/score-to-midi/NOTATION.md).

    # comment
    tempo 132                 global default (or score.yaml)
    time 4/4                  global default
    m1 RH: C5:2 E5:1 G5:1     part RH, voice 1
    m1 LH.2: r:1/4 C3:1/4 ... part LH, voice 2
    m5 time 3/4               from m5 on
    m9 tempo 120
    m9 dyn 64                 velocity from m9 on
    m9 dyn 64->96             crescendo from m9 to the next dyn directive
    m9 dyn Vn1: 0:56 2:64->96 the same for one part, at beat offsets; holds until the part's next entry (`all` = back to the line above)
    m9 way Vn1: 0:pizz 2:arco how a part plays from there on (WAYS)
    m1 pedal 0:down 3.75:up   sustain pedal at beat offsets (quarters) inside the bar
    m1 repeat_start / m8 repeat_end

Token: PITCH[+PITCH...]:DUR[:flag...]   PITCH sounding, e.g. C#5, Bb3; DUR in quarters (1, .5, 1.5, 1/3)
       r:DUR rest.   flags: tr (trill from upper note), trl (trill from the note), st (staccato),
       acc (accent), ~ (tie to next same pitch, also across bars; `A3~+F4:1` ties only A3), g (grace: takes no bar time,
       steals DUR from the following note), s<N> (head printed on system staff N, for cross-staff
       notes), ten (tenuto/full length), x (not checked against detection),
       ( and ) (first and last note of a slur), stst (staccatissimo), marc (marcato), sf (sforzando), fp (fortepiano).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from .common import parse_pitch

KNOWN_FLAGS = {'tr', 'trl', 'trem', 'st', 'acc', '~', 'g', 'ten', 'x', 'fermata', '(', ')', 'stst', 'marc', 'sf', 'fp'}
# lasting instructions, each ended by the ones after it in its row
WAYS = (('pizz', 'arco'), ('mute', 'open'), ('pont', 'tasto', 'ord'), ('stopped', 'natural'))
UPPER_RE = re.compile(r'u([A-G](?:##|bb|#|b)?-?\d)')   # `Gb5:4:tr:uAb5` = trill with Ab5


@dataclass
class Event:
    pitches: list[str]
    dur: Fraction
    flags: set = field(default_factory=set)
    onset: Fraction = Fraction(0)
    line: int = 0
    pitch_ties: list = field(default_factory=list)   # per-pitch tie marks (`A3~+F4:1`)

    @property
    def ties(self):
        """Tie flag per pitch: the token flag `~` ties every pitch, a `~` after a pitch only that one."""
        if '~' in self.flags:
            return [True] * len(self.pitches)
        return list(self.pitch_ties) or [False] * len(self.pitches)

    @property
    def rest(self):
        return not self.pitches

    @property
    def grace(self):
        return 'g' in self.flags

    @property
    def trill_upper(self):
        return next((m[1] for f in self.flags if (m := UPPER_RE.fullmatch(f))), None)

    @property
    def staff_override(self):
        for f in self.flags:
            if re.fullmatch(r's\d+', f):
                return int(f[1:])
        return None


@dataclass
class Measure:
    m: int
    voices: dict = field(default_factory=dict)  # (part, voice) -> [Event]
    time: tuple | None = None
    tempo: float | None = None
    dyn: tuple | None = None      # (v0, v1)  v1 None = steady
    pedal: list = field(default_factory=list)  # [(beat Fraction, 'down'|'up')]
    repeat_start: bool = False
    repeat_end: bool = False
    players: dict = field(default_factory=dict)  # part -> [(beat, 'a2'|'1'|'2')] who plays a shared staff
    part_dyn: dict = field(default_factory=dict)  # part -> [(beat, (v0, v1) | None)]  None = back to the general dyn
    ways: dict = field(default_factory=dict)     # part -> [(beat, word of WAYS)]
    ignore: list = field(default_factory=list)  # [(staff_idx, x)] detected heads that are not notes


@dataclass
class Piece:
    measures: dict[int, Measure]
    tempo: float | None = None
    time: tuple = (4, 4)
    errors: list = field(default_factory=list)

    def bar_length(self, m: int) -> Fraction:
        t = self.time
        for k in sorted(self.measures):
            if k > m:
                break
            if self.measures[k].time:
                t = self.measures[k].time
        return Fraction(4 * t[0], t[1])


def bound(piece: Piece, errors=None) -> set:
    """ids of the events slurred into the next note of their voice. A rest ends a slur (and is an error)."""
    out, state = set(), {}
    say = (errors if errors is not None else []).append
    for m in sorted(piece.measures):
        for key, on in state.items():
            if on and key not in piece.measures[m].voices:
                say(f'm{m} {key[0]}: nothing written inside the slur that starts in m{on}')
                state[key] = None
        for key, evs in piece.measures[m].voices.items():
            for e in evs:
                on = state.get(key)
                if e.rest:
                    if on: say(f'm{m} {key[0]}: a rest inside the slur that starts in m{on}')
                    state[key] = None
                    continue
                if ')' in e.flags:
                    if not on: say(f'm{m} {key[0]}: `)` without `(`')
                    on = None
                if '(' in e.flags:
                    if on: say(f'm{m} {key[0]}: `(` inside the slur that starts in m{on}')
                    on = m
                state[key] = on
                if on: out.add(id(e))
    for (part, _), on in state.items():
        if on: say(f'm{on} {part}: this slur never ends')
    return out


def ways_at(piece: Piece, part: str, m: int, beat) -> set:
    """the lasting instructions (WAYS) in force for a part at a beat; the plain ones (arco, open, ...) are left out"""
    now = {}
    for k in sorted(piece.measures):
        if k > m: break
        for b, w in sorted(piece.measures[k].ways.get(part, []), key=lambda x: x[0]):
            if k == m and b > beat: break
            row = next(r for r in WAYS if w in r)
            now[row] = w
    return {w for r, w in now.items() if w != r[-1]}


def _dyn(spec):
    a, _, b = spec.partition('->')
    return int(a), int(b) if b else None


LINE_RE = re.compile(r'^m(\d+)\s+(.*)$')
COMMENT_RE = re.compile(r'(^|\s)#.*$')


def parse_tokens(s: str, lineno=0, errors=None):
    ev = []
    for tok in s.split():
        parts = tok.split(':')
        if len(parts) < 2:
            (errors if errors is not None else []).append(f'line {lineno}: bad token {tok!r}')
            continue
        raw = [] if parts[0] == 'r' else parts[0].split('+')
        pitches = [p.rstrip('~') for p in raw]
        pties = [p.endswith('~') for p in raw]
        for p in pitches:
            try:
                parse_pitch(p)
            except ValueError:
                (errors if errors is not None else []).append(f'line {lineno}: bad pitch {p!r} in {tok!r}')
        try:
            d = Fraction(parts[1])
        except (ValueError, ZeroDivisionError):
            (errors if errors is not None else []).append(f'line {lineno}: bad duration in {tok!r}')
            d = Fraction(0)
        flags = set(parts[2:])
        for f in flags:
            if f not in KNOWN_FLAGS and not re.fullmatch(r's\d+', f) and not UPPER_RE.fullmatch(f):
                (errors if errors is not None else []).append(f'line {lineno}: unknown flag {f!r} in {tok!r}')
        ev.append(Event(pitches, d, flags, line=lineno, pitch_ties=pties))
    return ev


def parse_time(s):
    a, b = s.split('/')
    return int(a), int(b)


def load(files) -> Piece:
    piece = Piece(measures={})
    for f in files:
        for i, raw in enumerate(Path(f).read_text().splitlines(), 1):
            line = COMMENT_RE.sub('', raw).strip()   # '#' starts a comment only after whitespace
            if not line:
                continue
            lid = f'{Path(f).name}:{i}'
            if line.startswith('tempo '):
                piece.tempo = float(line.split()[1]); continue
            if line.startswith('time '):
                piece.time = parse_time(line.split()[1]); continue
            mm = LINE_RE.match(line)
            if not mm:
                piece.errors.append(f'{lid}: cannot parse {raw!r}'); continue
            m = int(mm.group(1)); rest = mm.group(2)
            M = piece.measures.setdefault(m, Measure(m))
            word = rest.split()[0]
            if word == 'time':
                M.time = parse_time(rest.split()[1])
            elif word == 'tempo':
                M.tempo = float(rest.split()[1])
            elif word == 'dyn':
                words = rest.split()[1:]
                if words and words[0].endswith(':'):   # m9 dyn Vn1: 0:56 2:64->96
                    for tok in words[1:]:
                        b, _, spec = tok.partition(':')
                        if not re.fullmatch(r'[\d./]+', b) or not re.fullmatch(r'\d+(->\d+)?|all', spec):
                            piece.errors.append(f'{lid}: bad dyn item {tok!r} (want BEAT:V, BEAT:V->V or BEAT:all)'); continue
                        M.part_dyn.setdefault(words[0][:-1], []).append((Fraction(b), None if spec == 'all' else _dyn(spec)))
                elif not words or not re.fullmatch(r'\d+(->\d+)?', words[-1]):
                    piece.errors.append(f'{lid}: bad dyn {rest!r} (want `dyn V`, `dyn V->V` or `dyn PART: BEAT:V`)')
                else:
                    M.dyn = _dyn(words[-1])
            elif word == 'way':   # m9 way Vn1: 0:pizz 2:arco
                part, *toks = rest.split()[1:]
                for tok in toks:
                    b, _, w = tok.partition(':')
                    if not re.fullmatch(r'[\d./]+', b) or not any(w in r for r in WAYS):
                        piece.errors.append(f'{lid}: bad way item {tok!r} (want BEAT:{"|".join(x for r in WAYS for x in r)})'); continue
                    M.ways.setdefault(part.rstrip(':'), []).append((Fraction(b), w))
            elif word == 'pedal':
                for tok in rest.split()[1:]:
                    b, what = tok.split(':')
                    M.pedal.append((Fraction(b), what))
            elif word == 'ignore':   # m13 ignore staff14@3338 [staff3@120 ...]  (detector false positives)
                for tok in rest.split()[1:]:
                    mm2 = re.fullmatch(r'staff(\d+)@(\d+(?:\.\d+)?)', tok)
                    if not mm2:
                        piece.errors.append(f'{lid}: bad ignore item {tok!r} (want staffN@X)'); continue
                    M.ignore.append((int(mm2.group(1)), float(mm2.group(2))))
            elif word == 'players':   # m60 players Hn12: 0:a2 2:1
                part, *toks = rest.split()[1:]
                for tok in toks:
                    b, _, who = tok.partition(':')
                    if who not in ('a2', '1', '2') or not re.fullmatch(r'[\d./]+', b):
                        piece.errors.append(f'{lid}: bad players item {tok!r} (want BEAT:a2|1|2)'); continue
                    M.players.setdefault(part.rstrip(':'), []).append((Fraction(b), who))
            elif word == 'repeat_start':
                M.repeat_start = True
            elif word == 'repeat_end':
                M.repeat_end = True
            elif ':' in word and word.endswith(':'):
                key = word[:-1]
                part, _, voice = key.partition('.')
                voice = int(voice) if voice else 1
                if (part, voice) in M.voices:
                    piece.errors.append(f'{lid}: duplicate m{m} {key}')
                evs = parse_tokens(rest[len(word):], lid, piece.errors)
                t = Fraction(0)
                for e in evs:
                    e.onset = t
                    if not e.grace:
                        t += e.dur
                M.voices[(part, voice)] = evs
            else:
                piece.errors.append(f'{lid}: unknown directive {word!r}')
    bound(piece, piece.errors)
    return piece
