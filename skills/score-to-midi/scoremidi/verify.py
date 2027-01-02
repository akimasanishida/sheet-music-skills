"""Cross-check a transcription against the page analysis.

Checks per measure:
  1. every voice sums to the bar length (grace notes excluded)
  2. per staff: written pitch sequence of the transcription (grouped by onset, all parts/voices on that
     staff, sounding->written via transposition) == detected noteheads (grouped by x, clef + 8va applied)
  3. rhythm: onset must increase with x, and equal onsets on different staves must be vertically aligned
"""
from __future__ import annotations

from fractions import Fraction

import numpy as np

from . import notation
from .analyze import detected, measures, systems_order
from .common import Score, dia_name, dia_of, staff_map, transpose_dia_at


def _range(spec):
    if not spec:
        return None
    a, _, b = spec.partition('-')
    return int(a), int(b or a)


def transcribed_by_staff(score: Score, piece, M, compare_hollow, smap=None):
    """{staff_idx: [(onset, [written dias])]} for comparable notes."""
    groups = {}
    for (part, voice), evs in M.voices.items():
        P = score.parts.get(part)
        if P is None:
            continue
        for e in evs:
            if e.rest or e.grace or 'x' in e.flags:
                continue
            hollow = e.dur >= 2
            if hollow and not compare_hollow:
                continue
            base = (smap or {}).get(part, P.staff)
            if base is None:          # part not printed in this system (condensed score)
                continue
            st = e.staff_override if e.staff_override is not None else base
            dias = [dia_of(p) - transpose_dia_at(P, M.m) for p in e.pitches]
            groups.setdefault(st, {}).setdefault(e.onset, []).extend(dias)
    return {st: sorted((on, sorted(set(d))) for on, d in g.items()) for st, g in groups.items()}


def _second(a, b):
    return any(abs(u - v) == 1 for u in a for v in b)


def group_detected(items, dense=False, near=0.6):
    """Heads at (nearly) the same x form one chord. A second inside a chord is engraved with one head
    on each side of the stem (~1 head width apart): an item <= 1.35 sp right of the previous group and
    a second away from one of its heads joins that group.
    near: heads closer than this (staff spaces) sound together. Vector pages have exact positions: seconds and heads of
    a second voice lie up to 1.26 sp apart, different onsets at least 1.45 sp."""
    out = []
    for it in items:
        if out and (it['x'] - out[-1][0] < near * it['sp']
                    or (dense and it['x'] - out[-1][3] < 1.35 * it['sp'] and _second(it['dias'], out[-1][1])
                        and not out[-1][4])):
            out[-1][4] = out[-1][4] or it['x'] - out[-1][0] >= near * it['sp']
            out[-1][3] = it['x']
            out[-1][1].extend(it['dias'])
        else:
            out.append([it['x'], list(it['dias']), it['sp'], it['x'], False])
    return [(x, sorted(set(d)), sp) for x, d, sp, _, _ in out]


def run(score: Score, rng=None, log=print, verbose=False):
    piece = notation.load(score.transcription)
    table = measures(score)
    order = systems_order(score)
    meta_modes = {t['page']: None for t in table}
    dense = {}
    from .common import load_json
    for p in meta_modes:
        mt = load_json(score.page_dir(p) / 'meta.json')
        meta_modes[p] = mt['mode']; dense[p] = mt.get('dense', False)
    r = _range(rng)
    problems = 0
    warnings = 0
    printed = {t['m'] for t in table}
    for e in piece.errors:
        if piece.cut_slurs.get(e) in printed: continue      # slur from or to a page that is not transcribed yet
        log('PARSE ' + e); problems += 1
    det_f = detected(score, kinds=('filled',), table=table, order=order)
    det_fh = detected(score, kinds=('filled', 'hollow'), table=table, order=order)
    for m, M in sorted(piece.measures.items()):
        for word, names in (('dyn', M.part_dyn), ('way', M.ways)):
            for name in names:
                if name not in score.parts:
                    log(f'm{m} {word}: unknown part {name!r} (declare it in score.yaml parts)'); problems += 1
    for T in table:
        m = T['m']
        if r and not (r[0] <= m <= r[1]):
            continue
        M = piece.measures.get(m)
        if M is None or not M.voices:
            log(f'm{m}: not transcribed'); problems += 1; continue
        L = piece.bar_length(m)
        for key, evs in M.voices.items():
            tot = sum((e.dur for e in evs if not e.grace), Fraction(0))
            if tot != L:
                log(f'm{m} {key[0]}.{key[1]}: length {tot} != {L}'); problems += 1
            if key[0] not in score.parts:
                log(f'm{m}: unknown part {key[0]!r} (declare it in score.yaml parts)'); problems += 1
        compare_hollow = score.verify_hollow if score.verify_hollow is not None else meta_modes[T['page']] == 'vector'
        det = det_fh[m] if compare_hollow else det_f[m]
        smap = staff_map(score, T['page'], T['sys'])
        trans = transcribed_by_staff(score, piece, M, compare_hollow, smap)
        pts = []
        for sidx in range(len(T['staves'])):
            a = trans.get(sidx, [])
            items = [it for it in det.get(sidx, [])
                     if not any(st == sidx and abs(it['x'] - X) <= 0.5 * it['sp'] for st, X in M.ignore)]
            b = group_detected(items, dense[T['page']], 1.3 if meta_modes[T['page']] == 'vector' else 0.6)
            if [d for _, d in a] != [d for _, d, _ in b]:
                problems += 1
                k = next((i for i, (u, v) in enumerate(zip(a, b)) if u[1] != v[1]), min(len(a), len(b)))
                log(f'm{m} staff{sidx}: PITCH MISMATCH at item {k} (transcribed {len(a)} groups, detected {len(b)})')
                log('   transcribed: ' + ' '.join('+'.join(dia_name(d) for d in g) for _, g in a))
                log('   detected   : ' + ' '.join('+'.join(dia_name(d) for d in g) + f'@{int(x)}' for x, g, _ in b))
            else:
                pts += [(on, x, sidx, sp) for (on, _), (x, _, sp) in zip(a, b)]
        pts.sort()
        for (o1, x1, s1, sp), (o2, x2, s2, _) in zip(pts, pts[1:]):
            if o2 > o1 and x2 <= x1 + 0.1 * sp:
                log(f'm{m}: RHYTHM onset {o1}(staff{s1})@{int(x1)} -> {o2}(staff{s2})@{int(x2)}: x does not increase'); problems += 1
            if o2 == o1 and abs(x2 - x1) > (1.3 if meta_modes[T['page']] == 'vector' else 0.75) * sp:
                log(f'm{m}: RHYTHM onset {o1} misaligned staff{s1}@{int(x1)} vs staff{s2}@{int(x2)}'); problems += 1
        if len(pts) >= 4 and len(set(p[0] for p in pts)) >= 3:
            o = np.array([float(p[0]) for p in pts]); x = np.array([p[1] for p in pts])
            c = np.polyfit(o, x, 1)
            res = x - np.polyval(c, o)
            bad = [(str(pts[i][0]), int(pts[i][1])) for i in range(len(pts)) if c[0] > 0 and abs(res[i]) > 0.5 * c[0]]
            if bad and verbose:
                log(f'm{m}: note: spacing outliers (onset, x) {bad}'); warnings += 1
    log(f'problems: {problems}')
    return problems
