"""Shared helpers: score.yaml loading, pitch spelling, staff geometry, work-dir JSON I/O."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

LET = 'CDEFGAB'
SEMI = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
ACC = {'': 0, '#': 1, 'b': -1, '##': 2, 'bb': -2, 'x': 2, 'n': 0}
# diatonic index of the TOP staff line for each clef (C4 = 28)
CLEF_TOP = {'G': 38, 'F': 26, 'C3': 32, 'C4': 30, 'G8vb': 31, 'F8vb': 19, 'perc': 38}

PITCH_RE = re.compile(r'^([A-G])(##|bb|#|b|x|n)?(-?\d)$')


def parse_pitch(p: str):
    m = PITCH_RE.match(p)
    if not m:
        raise ValueError(f'bad pitch {p!r}')
    return m.group(1), m.group(2) or '', int(m.group(3))


def dia_of(p: str) -> int:
    l, _, o = parse_pitch(p)
    return LET.index(l) + 7 * o


def midi_of(p: str) -> int:
    l, a, o = parse_pitch(p)
    return 12 * (o + 1) + SEMI[l] + ACC[a]


def dia_name(d: int) -> str:
    return LET[d % 7] + str(d // 7)


# ---------------------------------------------------------------- config
@dataclass
class Part:
    name: str
    staff: int                 # staff index inside the system (0 = top)
    program: int = 0
    channel: int = 0
    transpose: int = 0         # written -> sounding, semitones
    transpose_diatonic: int = 0  # written -> sounding, diatonic steps
    transpose_spans: list | None = None  # temporary crook changes for verify, e.g. horn "in C" m34-38:
                                # [{from: 34, to: 38, diatonic: -7}] (transcription stays sounding pitch)
    vel_offset: int = 0
    legato: float = 0.95
    track: str | None = None
    clef: str | None = None     # this part's initial clef; follows the part when staff_maps move it
    port: int = 0               # MIDI port (more than 16 channels: one channel per player)
    drum: int | None = None     # percussion: every note of this part plays this MIDI key (GM drum map),
                                # the transcription keeps the printed pitch so verify can compare it
    double: dict | None = None  # extra MIDI track doubling this part, e.g. {program: 43, channel: 7,
                                # transpose: -12, track: Contrabass, vel_offset: -6} (Vc e B. -> Cb 8vb)


def transpose_dia_at(P: 'Part', m: int) -> int:
    for sp in P.transpose_spans or []:
        if sp['from'] <= m <= sp['to']:
            return int(sp['diatonic'])
    return P.transpose_diatonic


@dataclass
class Score:
    path: Path
    raw: dict
    name: str
    pdf: Path
    pages: list[int]
    mode: str                  # vector | raster | auto
    staves_per_system: int | None
    parts: dict[str, Part]
    default_clefs: list[str]
    clefs: list[dict] = field(default_factory=list)
    ottava: list[dict] = field(default_factory=list)
    bars: dict = field(default_factory=dict)
    transcription: list[Path] = field(default_factory=list)
    first_measure: int = 1
    tempo: float = 120
    time: str = '4/4'
    dpi: int = 400
    verify_hollow: bool | None = None
    skip_sp: float | dict | None = None  # skip zone after the system start (clef/key), in staff spaces;
                                        # a dict {default: 5, p1: 8.5} sets it per page
    fontmap: str | None = None
    out_name: str | None = None

    @property
    def dir(self) -> Path:
        return self.path.parent

    @property
    def work(self) -> Path:
        return self.dir / 'work'

    @property
    def out(self) -> Path:
        return self.dir / 'out'

    def skip_for(self, page: int, mode: str) -> float:
        v = self.skip_sp
        if isinstance(v, dict):
            v = v.get(f'p{page}', v.get('default'))
        return v if v is not None else (4.8 if mode == 'raster' else 0)

    def page_dir(self, page: int) -> Path:
        d = self.work / f'p{page}'
        d.mkdir(parents=True, exist_ok=True)
        return d


def load_score(path) -> Score:
    path = Path(path).resolve()
    raw = yaml.safe_load(path.read_text())
    pdf = Path(raw['pdf'])
    if not pdf.is_absolute():
        pdf = (path.parent / pdf).resolve()
    pages = raw.get('pages', [1])
    if isinstance(pages, str):  # "1-3"
        a, b = pages.split('-')
        pages = list(range(int(a), int(b) + 1))
    parts = {}
    for name, p in raw.get('parts', {}).items():
        parts[name] = Part(name=name, **p)
    tr = raw.get('transcription', ['transcription.txt'])
    if isinstance(tr, str):
        tr = [tr]
    files = []
    for t in tr:
        files += sorted(path.parent.glob(t)) if any(c in t for c in '*?[') else [path.parent / t]
    # Extra clef-change entries kept beside the page transcriptions (one file per page worker,
    # so parallel workers never edit score.yaml): YAML list of {page, system, part|staff, x, clef}.
    clefs = list(raw.get('clefs', []) or [])
    for f in sorted(path.parent.glob(raw.get('clef_files', 'pages/*.clefs.yaml'))):
        clefs += yaml.safe_load(f.read_text()) or []
    return Score(
        path=path, raw=raw, name=raw.get('name', path.parent.name), pdf=pdf, pages=pages,
        mode=raw.get('mode', 'auto'), staves_per_system=raw.get('staves_per_system'),
        parts=parts, default_clefs=raw.get('default_clefs', ['G', 'F']),
        clefs=clefs, ottava=raw.get('ottava', []) or [],
        bars=raw.get('bars', {}) or {}, transcription=files,
        first_measure=raw.get('first_measure', 1), tempo=raw.get('tempo', 120),
        time=raw.get('time', '4/4'), dpi=raw.get('dpi', 400),
        verify_hollow=raw.get('verify_hollow'), skip_sp=raw.get('skip_sp'),
        fontmap=raw.get('fontmap'), out_name=raw.get('out_name'),
    )


# ---------------------------------------------------------------- json io
def save_json(obj, path):
    Path(path).write_text(json.dumps(obj, indent=1, default=float))


def load_json(path):
    return json.loads(Path(path).read_text())


# ---------------------------------------------------------------- staff geometry
def line_ys(staff: dict, x: float) -> np.ndarray:
    return np.array([np.polyval(c, x) for c in staff['lines']])


def staff_pos(staff: dict, x: float, y: float) -> float:
    """Staff position in half-spaces from the top line (0 = top line, 8 = bottom line, + is down).
    Piecewise-linear between the fitted lines; extrapolated with the local spacing outside."""
    ys = line_ys(staff, x)
    if y <= ys[0]:
        sp = ys[1] - ys[0]
        return (y - ys[0]) / (sp / 2)
    if y >= ys[4]:
        sp = ys[4] - ys[3]
        return 8 + (y - ys[4]) / (sp / 2)
    for i in range(4):
        if ys[i] <= y <= ys[i + 1]:
            return 2 * i + (y - ys[i]) / ((ys[i + 1] - ys[i]) / 2)
    return 0.0


def spacing(staff: dict, x: float | None = None) -> float:
    if x is None:
        x = (staff['x0'] + staff['x1']) / 2
    ys = line_ys(staff, x)
    return float((ys[4] - ys[0]) / 4)


def staff_map(score: Score, page: int, system: int) -> dict:
    """{part: staff index in the system or None (not printed)} for one system.
    score.yaml `staff_maps` keys: `p<page>s<system>` or `p<page>` (all systems of the page). Value: a dict
    {part: idx|null} (parts left out keep their `staff`) or a list in staff order, one item per printed
    staff, `A+B` for two parts sharing a staff; parts missing from a list are not printed."""
    maps = score.raw.get('staff_maps') or {}
    m = maps.get(f'p{page}s{system}', maps.get(f'p{page}'))
    if m is None:
        return {n: P.staff for n, P in score.parts.items()}
    if isinstance(m, list):
        out = {n: None for n in score.parts}
        for i, item in enumerate(m):
            for n in str(item).split('+'):
                n = n.strip()
                if n and n != '-':
                    out[n] = i
        return out
    return {n: m.get(n, P.staff) for n, P in score.parts.items()}


def clef_at(score: Score, page: int, system: int, staff_idx: int, x: float, systems_order) -> str:
    """Clef in force at (page, system, staff, x). Clef entries persist forward across systems/pages.
    systems_order: list of (page, system) in reading order.
    Part-based clefs (parts.<p>.clef + clef entries with `part:`) follow the part through staff_maps;
    otherwise default_clefs / entries with `staff:` are by staff index."""
    key = systems_order.index((page, system))
    part = None
    if any(P.clef for P in score.parts.values()):
        sm = staff_map(score, page, system)
        part = next((n for n, i in sm.items() if i == staff_idx and score.parts[n].clef), None)
    if part is not None:
        clef = score.parts[part].clef
        ents = [c for c in score.clefs if c.get('part') == part]
    else:
        clef = score.default_clefs[staff_idx] if staff_idx < len(score.default_clefs) else 'G'
        ents = [c for c in score.clefs if 'part' not in c and c.get('staff') == staff_idx]
    best = None
    for c in ents:
        ck = systems_order.index((c.get('page', score.pages[0]), c.get('system', 0)))
        cx = c.get('x', 0)
        if (ck, cx) <= (key, x) and (best is None or (ck, cx) >= best[0]):
            best = ((ck, cx), c['clef'])
    return best[1] if best else clef


def ottava_shift(score: Score, page: int, system: int, staff_idx: int, x: float) -> int:
    for o in score.ottava:
        if (o.get('page', score.pages[0]) == page and o.get('system', 0) == system
                and o['staff'] == staff_idx and o['x0'] - 2 <= x <= o['x1'] + 2):
            return int(o.get('octaves', 1))
    return 0
