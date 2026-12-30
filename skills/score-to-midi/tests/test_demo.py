"""The demo of the repository (not part of an installed skill): reading its PDF again gives 0 problems and the same MIDI."""
import shutil
from pathlib import Path

import pytest

from scoremidi import verify
from scoremidi.analyze import analyze_page
from scoremidi.common import load_score
from scoremidi.midi import note_list, write

DEMO = Path(__file__).resolve().parents[3] / 'demo'


@pytest.mark.skipif(not DEMO.exists(), reason='demo/ is only in the repository')
def test_demo(tmp_path):
    d = shutil.copytree(DEMO / 'wandrers_nachtlied', tmp_path / 'd', ignore=shutil.ignore_patterns('work', 'out'))
    s = load_score(d / 'score.yaml')
    for p in s.pages:
        analyze_page(s, p, log=lambda *a: None)
    msgs = []
    assert verify.run(s, log=msgs.append) == 0, '\n'.join(msgs)
    out, *_ = write(s, tmp_path / 'x.mid')
    assert note_list(out) == note_list(d / 'Wandrers_Nachtlied.mid')
