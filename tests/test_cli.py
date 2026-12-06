import json
import sys
from contextlib import contextmanager
from unittest.mock import patch

import numpy as np
import pytest

from sanvic.cli import main
from sanvic.sources import VideoSource


def test_cli_report_contains_bounded_episode_metadata(monkeypatch, capsys, tmp_path):
    report = tmp_path / 'metrics.json'
    monkeypatch.setattr(sys, 'argv', [
        'sanvic', '--seconds', '24', '--max-episodes', '1', '--report', str(report)])
    main()
    result = json.loads(capsys.readouterr().out)
    assert json.loads(report.read_text()) == result
    activity = result['visual_activity']
    assert activity['classification'] is None
    assert activity['completed_episodes'] == 2
    assert activity['retained_episodes'] == activity['evicted_episodes'] == 1
    assert len(activity['episodes']) == 1
    episode = activity['episodes'][0]
    assert 16 <= episode['interval']['start'] < episode['interval']['end'] < 24
    assert episode['end_reason'] == 'quiet'
    assert str(tmp_path) not in report.read_text()
    assert result['input_frames'] == 600


def test_early_eof_closes_at_last_frame_and_releases_source(monkeypatch, capsys):
    released = []

    @contextmanager
    def early_source(source, seconds):
        try:
            data = [(index * 0.2, np.full((32, 32, 3), 255 * (index % 2), dtype=np.uint8))
                    for index in range(4)]
            yield VideoSource('local_file', iter(data))
        finally:
            released.append(True)

    monkeypatch.setattr(sys, 'argv', ['sanvic', '--seconds', '60'])
    with patch('sanvic.cli.open_source', early_source):
        main()
    episode = json.loads(capsys.readouterr().out)['visual_activity']['episodes'][0]
    assert episode['interval'] == {'start': 0.2, 'end': pytest.approx(0.6)}
    assert episode['end_reason'] == 'stream_end'
    assert released == [True]


@pytest.mark.parametrize('limit', ['0', '-1', '4097'])
def test_invalid_episode_limit_fails_before_capture(monkeypatch, capsys, limit):
    monkeypatch.setattr(sys, 'argv', ['sanvic', '--max-episodes', limit])
    with patch('sanvic.cli.open_source') as open_source:
        with pytest.raises(SystemExit) as exc:
            main()
    assert exc.value.code == 1
    open_source.assert_not_called()
    assert '--max-episodes' in capsys.readouterr().err
