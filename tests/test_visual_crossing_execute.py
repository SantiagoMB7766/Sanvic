from dataclasses import replace
from fractions import Fraction
import hashlib
import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from test_offline_visual_roi import camera, projection
from test_visual_crossing_lab import BOX, FixtureDetector, bottle, scene
from tools.visual_crossing_execute import (
    ArchiveProfile, _ARCHIVES, _decoded_frames, read_archive_profile, run_archive,
)


def test_archive_profile_uses_native_agenda_and_fixed_seed(tmp_path):
    name = 'T02_A_CRUCE.MOV'
    digest = 'a' * 64
    meta = dict(
        bytes=3, sha256=digest, stream=dict(width=1330, height=2160,
            time_base='1/600', side_data_list=[dict(rotation=-90)]),
        candidate_working_bgr_shape_hw3=[739, 1200, 3],
        native_pts=[0, 23, 48], pts_ns_nearest_even=[0, 38333333, 80000000],
        decoded_frame_count=3, all_frame_pts_equal_best_effort=True,
        strictly_increasing=True,
    )
    receipt = dict(timeline={name: meta}, files=[
        dict(name=name, size_bytes=3, sha256=digest, drive_sha256=digest, match=True)
    ], nominal_geometry={'A': dict(size_oriented_px=[2160, 1330],
                                  H_px_to_nominal_mm=camera().tolist())})
    tracking = dict(profile=dict(seeds_preview_900={'A': [101, 199, 186, 239]}),
                    clips={'A': 'not consumed'})
    multi = dict(views={'A': dict(fit_all_H=camera().tolist())})
    for (filename, _), value in zip(_ARCHIVES, (receipt, tracking, multi)):
        (tmp_path / filename).write_text(json.dumps(value), encoding='utf-8')
    profile = read_archive_profile(tmp_path, 'A')
    assert profile.expected_ns == (0, 38333333, 80000000)
    assert profile.projection.grid_size == (600, 370)
    assert profile.seed_box == (67, 133, 124, 160)
    assert len(profile.archive_hashes) == 3
    meta['pts_ns_nearest_even'][1] += 1
    (tmp_path / _ARCHIVES[0][0]).write_text(json.dumps(receipt), encoding='utf-8')
    with pytest.raises(ValueError, match='native agenda'):
        read_archive_profile(tmp_path, 'A')


class Frame:
    def __init__(self, shift, pts):
        original = cv2.warpAffine(scene(), np.float32([[1, 0, shift], [0, 1, 0]]),
                                  (240, 180), borderValue=80)
        self.pixels = cv2.rotate(cv2.cvtColor(original, cv2.COLOR_GRAY2BGR),
                                 cv2.ROTATE_90_COUNTERCLOCKWISE)
        self.width, self.height = 180, 240
        self.pts = pts
        self.time_base = Fraction(1, 600)

    def to_ndarray(self, *, format):
        assert format == 'bgr24'
        return self.pixels


def fixture(tmp_path, n=3):
    path = tmp_path / 'fixture.mov'
    payload = b'fixture bytes, not a media file'
    path.write_bytes(payload)
    profile = ArchiveProfile(
        'lab', path.name, len(payload), hashlib.sha256(payload).hexdigest(),
        (180, 240), -90, (240, 180), tuple(24*i for i in range(n)),
        tuple(40_000_000*i for i in range(n)), Fraction(1, 600),
        BOX, projection(), ('a'*64, 'b'*64, 'c'*64),
    )
    return path, profile


def opener(frames, events):
    class Container:
        streams = SimpleNamespace(video=[SimpleNamespace(time_base=Fraction(1, 600))])

        def __enter__(self):
            events.append('opened')
            return self

        def __exit__(self, *_):
            events.append('closed')

        def decode(self, stream):
            assert stream is self.streams.video[0]
            yield from frames

    def open_video(handle):
        assert handle.tell() == 0
        events.append('verified')
        return Container()

    return open_video


def test_decode_preserves_native_pts_orientation_and_close(tmp_path):
    path, profile = fixture(tmp_path)
    events = []
    status = {'closed': False}
    frames = list(_decoded_frames(path, profile,
                  opener([Frame(i*4, i*24) for i in range(3)], events), status))
    assert tuple(ref.timestamp_ns for ref, _ in frames) == profile.expected_ns
    assert np.array_equal(frames[0][1], cv2.cvtColor(scene(), cv2.COLOR_GRAY2BGR))
    assert events == ['verified', 'opened', 'closed']
    assert status['closed'] is True


@pytest.mark.parametrize('ticks', [(0, 25, 48), (0, 24), (0, 24, 48, 72)])
def test_bad_native_schedule_never_reports_closed(tmp_path, ticks):
    path, profile = fixture(tmp_path)
    events = []
    status = {'closed': False}
    with pytest.raises(ValueError, match='[Nn]ative'):
        list(_decoded_frames(path, profile, opener([Frame(0, t) for t in ticks], events), status))
    assert events[-1] == 'closed' and status['closed'] is False


def test_digest_failure_precedes_decoder(tmp_path):
    path, profile = fixture(tmp_path)
    events = []
    status = {'closed': False}
    with pytest.raises(ValueError, match='digest'):
        list(_decoded_frames(path, replace(profile, sha256='0'*64), opener([], events), status))
    assert events == [] and status['closed'] is False


def test_archive_connects_decoded_frames_to_existing_comparator(tmp_path):
    _, profile = fixture(tmp_path)
    events = []
    detector = FixtureDetector([(bottle(i*4),) for i in range(3)])
    result = run_archive(tmp_path, profile, detector,
                         opener([Frame(i*4, i*24) for i in range(3)], events))
    assert result['baseline']['observed'] == result['hybrid']['observed'] == 3
    assert result['observation_pairs']['both_observed'] == 3
    assert result['native_pts_verified'] is True
    assert result['historical_pixel_equivalence_validated'] is False
    assert result['physical_event_emitted'] is False
    assert result['reference_used'] is False
    assert events[-1] == 'closed'
