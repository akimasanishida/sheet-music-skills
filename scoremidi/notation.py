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
    m1 pedal 0:down 3.75:up   sustain pedal at beat offsets (quarters) inside the bar
    m1 repeat_start / m8 repeat_end

Token: PITCH[+PITCH...]:DUR[:flag...]   PITCH sounding, e.g. C#5, Bb3; DUR in quarters (1, .5, 1.5, 1/3)
       r:DUR rest.   flags: tr (trill from upper note), trl (trill from the note), st (staccato),
       acc (accent), ~ (tie to next same pitch, also across bars; `A3~+F4:1` ties only A3), g (grace: takes no bar time,
       steals DUR from the following note), s<N> (head printed on system staff N, for cross-staff
       notes), ten (tenuto/full length), x (not checked against detection).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from .common import parse_pitch

KNOWN_FLAGS = {'tr', 'trl', 'trem', 'st', 'acc', '~', 'g', 'ten', 'x', 'fermata'}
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
                spec = rest.split()[-1]
                if '->' in spec:
                    a, b = spec.split('->'); M.dyn = (int(a), int(b))
                else:
                    M.dyn = (int(spec), None)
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
    return piece
