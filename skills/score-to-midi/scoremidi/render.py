"""Back-render a MIDI file to score images with MuseScore (for visual comparison with the source)."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def render(midi_path, out_dir, fmt=('png', 'pdf')):
    exe = shutil.which('mscore') or shutil.which('musescore') or shutil.which('mscore4')
    if not exe:
        raise RuntimeError('MuseScore (mscore) not found on PATH')
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    stem = Path(midi_path).stem
    made = []
    for f in fmt:
        target = out_dir / f'{stem}.{f}'
        subprocess.run([exe, '-o', str(target), str(midi_path)], env=env, timeout=300,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        made += sorted(out_dir.glob(f'{stem}*.{f}'))
    return made
