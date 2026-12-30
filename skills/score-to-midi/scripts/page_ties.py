"""page_ties.py <score.yaml> [Hn2=Hn12 ...]: list page breaks where the last note of a part is repeated as the first note of the next page: tied or not?
Also ties that lead nowhere anywhere in the piece.
Part2=Part: a part printed on a staff of its own on some pages and on the staff of Part on others."""
import sys
from scoremidi import notation
from scoremidi.analyze import measures
from scoremidi.common import load_score, midi_of
S = load_score(sys.argv[1]); P = notation.load(S.transcription)
T = {t['m']: (t['page'], t['sys']) for t in measures(S)}
def ev(m, part):
    return [e for (p, v), es in (P.measures[m].voices if m in P.measures else {}).items() if p == part for e in es if not e.grace]
U = dict(a.split('=') for a in sys.argv[2:])
open_, dangling = [], []
for m in sorted(P.measures):
    for (part, v), es in P.measures[m].voices.items():
        for e in es:
            if e.rest or e.grace: continue
            end = e.onset + e.dur; L = P.bar_length(m)
            nx = [x for q in {part, U.get(part, part)} | {k for k, w in U.items() if w == part} for x in ev(m + (end == L), q) if x.onset == end % L]
            for p, t in zip(e.pitches, e.ties):
                hit = any(midi_of(p) == midi_of(q) for x in nx for q in x.pitches)
                if t and not hit and m + 1 in P.measures: dangling.append((T[m][0], m, part, p))
                if not t and hit and end == L and T.get(m + 1, T[m]) != T[m]: open_.append((T[m][0], m, part, p))
print('page break, same note, NOT tied:'); [print('  p%d m%d %s %s' % x) for x in open_]
print('tie without continuation:'); [print('  p%d m%d %s %s' % x) for x in dangling]
