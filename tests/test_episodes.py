from dataclasses import asdict
import json

import pytest

from sanvic.episodes import EpisodeSegmenter, EpisodeSettings
from sanvic.evaluation import Interval, evaluate_events


def test_quiet_closes_once_and_preserves_peak():
    segmenter = EpisodeSegmenter(EpisodeSettings(motion_threshold=0.1, quiet_seconds=1))
    assert segmenter.update(0, 0) is None
    assert segmenter.update(0.5, 0.1) is None
    assert segmenter.update(1, 0.3) is None
    assert segmenter.update(1.5, 0) is None
    episode = segmenter.update(2, 0)
    assert episode.interval == Interval(0.5, 2)
    assert episode.peak_motion == 0.3
    assert episode.motion_observations == 2
    assert episode.end_reason == 'quiet'
    assert segmenter.finish() is None


def test_quiet_period_bridges_short_pauses():
    segmenter = EpisodeSegmenter(EpisodeSettings(quiet_seconds=1))
    for now, motion in [(0, 0.2), (0.25, 0), (0.5, 0.4), (1, 0), (1.25, 0.5)]:
        assert segmenter.update(now, motion) is None
    episode = segmenter.finish()
    assert episode.interval == Interval(0, 1.25)
    assert episode.motion_observations == 3


def test_observation_gap_cuts_old_episode_and_starts_new_one():
    segmenter = EpisodeSegmenter()
    segmenter.update(0, 0.2)
    segmenter.update(0.5, 0.4)
    first = segmenter.update(10, 0.3)
    assert first.interval == Interval(0, 0.5)
    assert first.end_reason == 'observation_gap'
    segmenter.update(10.5, 0.5)
    second = segmenter.finish()
    assert second.interval == Interval(10, 10.5)
    assert second.motion_observations == 2
    assert second.end_reason == 'stream_end'


def test_gap_equal_to_limit_does_not_cut():
    segmenter = EpisodeSegmenter()
    segmenter.update(0, 0.2)
    assert segmenter.update(1, 0.2) is None
    assert segmenter.finish().interval == Interval(0, 1)


def test_isolated_observation_and_empty_stream_are_filtered():
    segmenter = EpisodeSegmenter(EpisodeSettings(quiet_seconds=0.5))
    segmenter.update(0, 0.2)
    assert segmenter.update(0.5, 0) is None
    assert segmenter.finish() is None
    assert EpisodeSegmenter().finish() is None


def test_duplicate_time_does_not_inflate_evidence():
    segmenter = EpisodeSegmenter(EpisodeSettings(quiet_seconds=0.5))
    segmenter.update(0, 0.2)
    for _ in range(10):
        assert segmenter.update(0, 0.9) is None
    assert segmenter.update(0.5, 0) is None


def test_finish_does_not_extrapolate_or_repeat():
    segmenter = EpisodeSegmenter()
    segmenter.update(10, 0.2)
    segmenter.update(10.25, 0.3)
    episode = segmenter.finish()
    assert episode.interval == Interval(10, 10.25)
    assert segmenter.finish() is None
    with pytest.raises(RuntimeError):
        segmenter.update(11, 0)


def test_zero_length_candidate_is_never_an_interval():
    segmenter = EpisodeSegmenter(EpisodeSettings(min_motion_observations=1))
    segmenter.update(0, 0.2)
    assert segmenter.finish() is None


@pytest.mark.parametrize('now,motion', [
    (-1, 0.2), (float('nan'), 0.2), (float('inf'), 0.2),
    (1, -0.1), (1, 1.1), (1, float('nan')), (1, float('inf')),
])
def test_invalid_observation_does_not_modify_candidate(now, motion):
    segmenter = EpisodeSegmenter()
    segmenter.update(0, 0.2)
    with pytest.raises(ValueError):
        segmenter.update(now, motion)
    segmenter.update(0.25, 0.3)
    assert segmenter.finish().motion_observations == 2


def test_time_reversal_rejected_without_state_change():
    segmenter = EpisodeSegmenter()
    segmenter.update(1, 0.2)
    with pytest.raises(ValueError):
        segmenter.update(0.5, 0.3)
    segmenter.update(1.5, 0.3)
    assert segmenter.finish().interval == Interval(1, 1.5)


@pytest.mark.parametrize('kwargs', [
    {'motion_threshold': 0}, {'motion_threshold': 1.1}, {'motion_threshold': float('nan')},
    {'quiet_seconds': -1}, {'quiet_seconds': float('inf')},
    {'max_gap_seconds': 0}, {'max_gap_seconds': float('nan')},
    {'min_motion_observations': 0}, {'min_motion_observations': 1.5},
    {'min_motion_observations': True},
])
def test_invalid_settings(kwargs):
    with pytest.raises(ValueError):
        EpisodeSettings(**kwargs)


def test_episodes_are_json_serializable_and_evaluable():
    segmenter = EpisodeSegmenter()
    segmenter.update(0, 0.2)
    segmenter.update(0.5, 0.3)
    episode = segmenter.finish()
    json.dumps(asdict(episode), allow_nan=False)
    metrics = evaluate_events([Interval(0, 0.5)], [episode.interval], 1)
    assert metrics.true_positives == 1


def test_many_episodes_emitted_without_retaining_history():
    segmenter = EpisodeSegmenter(EpisodeSettings(quiet_seconds=0.25))
    emitted = 0
    for index in range(5000):
        now = index * 0.75
        assert segmenter.update(now, 0.2) is None
        assert segmenter.update(now + 0.25, 0.3) is None
        episode = segmenter.update(now + 0.5, 0)
        emitted += episode is not None
    assert emitted == 5000
    assert segmenter.finish() is None
