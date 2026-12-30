from scoremidi import cli
from scoremidi.common import load_score


def test_init_gives_every_part_its_own_channel(tmp_path):
    cli.main(['init', 'x', str(tmp_path / 'a.pdf'), '--root', str(tmp_path), '--parts', ','.join(f'P{i}:{i}' for i in range(12))])
    ch = [p.channel for p in load_score(tmp_path / 'x/score.yaml').parts.values()]
    assert len(set(ch)) == 12 and 9 not in ch
