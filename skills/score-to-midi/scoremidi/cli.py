"""scoremidi command line."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .common import load_score


def _pages(spec):
    if not spec:
        return None
    out = []
    for part in str(spec).split(','):
        a, _, b = part.partition('-')
        out += list(range(int(a), int(b or a) + 1))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog='scoremidi', description='score PDF -> MIDI (hybrid workflow)')
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('classify', help='vector or raster? per page'); a.add_argument('pdf'); a.add_argument('--pages')
    a = sub.add_parser('init', help='create scores/<name>/score.yaml'); a.add_argument('name'); a.add_argument('pdf')
    a.add_argument('--pages', default='1'); a.add_argument('--parts', default='RH:0,LH:1')
    a.add_argument('--root', default='scores')
    a = sub.add_parser('glyphsheet', help='vector PDF: contact sheet of glyph ids'); a.add_argument('pdf'); a.add_argument('--page', type=int, default=1)
    a.add_argument('--out', default='glyphsheet.png')
    a = sub.add_parser('analyze', help='detect staves/bars/heads, write overlays + measure listing'); a.add_argument('score')
    a.add_argument('--no-overlays', action='store_true')
    a.add_argument('--pages', help='re-analyze only these pages (e.g. 3-5); the others must have been analyzed before')
    a = sub.add_parser('overlays', help='(re)draw overlays only'); a.add_argument('score'); a.add_argument('--pages')
    a = sub.add_parser('players', help='MIDI for a DAW: one track per player (a 2 = both tracks)'); a.add_argument('score')
    a.add_argument('--out'); a.add_argument('--measures'); a.add_argument('--tremolo', choices=['notes', 'hold'], default='notes')
    a.add_argument('--keyswitch', action='store_true', help='add articulation keyswitches (players.keyswitch in score.yaml)')
    a.add_argument('--layer', action='store_true', help='only the keyswitch parts: a long track + a short-attack track each')
    a.add_argument('--no-cc', action='store_true', help='leave out the CC1 dynamics curve (and the CC11 = 127 at the start)')
    a = sub.add_parser('zoom', help='crop for visual reading'); a.add_argument('score')
    a.add_argument('--measure', type=int); a.add_argument('--to', type=int); a.add_argument('--staff', type=int)
    a.add_argument('--page', type=int); a.add_argument('--box', help='x0,y0,x1,y1 in page units')
    a.add_argument('--scale', type=float, default=1.0); a.add_argument('--pad', type=float, default=3.0)
    a = sub.add_parser('heads', help='list detected heads near x in a measure'); a.add_argument('score'); a.add_argument('--measure', type=int, required=True)
    a = sub.add_parser('verify', help='check transcription vs detection'); a.add_argument('score'); a.add_argument('--measures')
    a.add_argument('--pages', help='only the measures printed on these pages, e.g. 3 or 1-2')
    a.add_argument('-v', action='store_true')
    a = sub.add_parser('midi', help='write MIDI'); a.add_argument('score'); a.add_argument('--out')
    a.add_argument('--measures', help='only these measures, e.g. 1-14 (a preview of finished pages)')
    a = sub.add_parser('render', help='back-render MIDI with MuseScore'); a.add_argument('score')
    args = ap.parse_args(argv)

    if args.cmd == 'classify':
        from .classify import classify, classify_page
        if args.pages:
            a_, _, b_ = args.pages.partition('-')
            res = [classify_page(args.pdf, p) for p in range(int(a_), int(b_ or a_) + 1)]
        else:
            res = classify(args.pdf)
        for r in res:
            print(json.dumps(r, ensure_ascii=False))
        return 0
    if args.cmd == 'init':
        d = Path(args.root) / args.name; d.mkdir(parents=True, exist_ok=True)
        parts = {}
        for i, spec in enumerate(args.parts.split(',')):
            n, s = spec.split(':')
            parts[n] = dict(staff=int(s), program=0, channel=(i if i < 9 else i + 1) % 16)   # 9 = percussion
        pages = args.pages
        import yaml
        (d / 'score.yaml').write_text(yaml.safe_dump(dict(
            name=args.name, pdf=str(Path(args.pdf).resolve()), pages=pages if '-' in pages else [int(pages)],
            mode='auto', default_clefs=['G', 'F'], tempo=120, parts=parts, clefs=[], ottava=[], bars={},
            transcription=['transcription*.txt']), allow_unicode=True, sort_keys=False))
        (d / 'transcription.txt').touch()
        print(d / 'score.yaml'); return 0
    if args.cmd == 'glyphsheet':
        from .vector.glyphs import contact_sheet
        counts = contact_sheet(args.pdf, args.page, args.out)
        print(args.out); print(counts); return 0

    score = load_score(args.score)
    if args.cmd == 'analyze':
        from .analyze import analyze_page, write_measure_listing, overlays, page_summary
        pages = _pages(args.pages) or score.pages
        for p in pages:
            analyze_page(score, p)
        n = write_measure_listing(score)
        print(f'{n} measures -> {score.work / "measures_detected.txt"}')
        for line in page_summary(score):
            print(line)
        if not args.no_overlays:
            for f in overlays(score, pages=pages):
                print(f)
        return 0
    if args.cmd == 'overlays':
        from .analyze import overlays
        for f in overlays(score, pages=_pages(args.pages)):
            print(f)
        return 0
    if args.cmd == 'zoom':
        from .zoom import zoom
        box = tuple(float(v) for v in args.box.split(',')) if args.box else None
        print(zoom(score, measure=args.measure, to_measure=args.to, staff=args.staff, box=box, page=args.page,
                   scale=args.scale, pad_sp=args.pad))
        return 0
    if args.cmd == 'heads':
        from .analyze import detected
        from .common import dia_name
        for sidx, items in detected(score, kinds=('filled', 'hollow'))[args.measure].items():
            for it in items:
                print(f"staff{sidx} x={it['x']:.0f} {'+'.join(dia_name(d) for d in it['dias'])} "
                      f"{'(hollow)' if it['kind'] == 'hollow' else ''}{'?' if it['unsure'] else ''}")
        return 0
    if args.cmd == 'verify':
        from .verify import run
        rng = args.measures
        if args.pages:
            from .analyze import measures
            pg = set(_pages(args.pages))
            ms = [t['m'] for t in measures(score) if t['page'] in pg]
            rng = f'{min(ms)}-{max(ms)}'
        return 1 if run(score, rng, verbose=args.v) else 0
    if args.cmd == 'midi':
        from .midi import write
        out, counts, length = write(score, args.out, measures=args.measures)
        print(f'{out}  notes {counts}  {length:.1f}s'); return 0
    if args.cmd == 'players':
        from . import notation
        from .midi import write
        from .players import expand
        sc2, piece = expand(score, notation.load(score.transcription))
        out = args.out or str(score.out / f'{score.out_name or score.name}_players.mid')
        if args.layer:
            from .players import write_layered
            out, counts, length = write_layered(sc2, piece, out, cc=None if args.no_cc else 1)
            print(f'{out}  notes {counts}  {length:.1f}s'); return 0
        out, counts, length = write(sc2, out, measures=args.measures, piece=piece, tremolo=args.tremolo,
                                    cc=None if args.no_cc else 1,
                                    ks=score.raw['players']['keyswitch'] if args.keyswitch else None)
        print(f'{out}  {len(counts)} tracks  notes {counts}  {length:.1f}s'); return 0
    if args.cmd == 'render':
        from .midi import write
        from .render import render
        midi = score.out / f'{score.out_name or score.name}.mid'
        write(score, str(midi))          # always render the current transcription, never a stale MIDI
        for f in render(midi, score.out):
            print(f)
        return 0


if __name__ == '__main__':
    sys.exit(main())
