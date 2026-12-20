from fractions import Fraction as Q

import numpy as np
import pytest

from sanvic.offline_virtual_lab import Scene, fixtures, observations
from tools.virtual_passage import SECOND, decide, experiment

DIMS = (Q(1, 5), Q(2), Q(1, 5))
TIMES = tuple(Q(i, 10) for i in range(11))


def run(frames, aligned=True, persistent=True):
    return decide(frames, dimensions=DIMS, aligned=aligned, persistent=persistent)


def test_ffv1_full_campaign_and_independent_intervals():
    report = experiment()
    assert (report["frames"], report["clips"], report["groups"]) == (114, 12, 7)
    assert (report["decided"], report["wrong"], report["extra"]) == (5, 0, 0)
    assert (report["expected"], report["missed"]) == (7, 3)
    assert report["by_group"]["time_pair"]["missed"] == 2
    assert report["by_group"]["occlusion"]["missed"] == 1
    rows = {(r["scene"], r["fps"]): r for r in report["rows"]}
    assert len(rows) == 12
    for name, direction in (("translation", 1), ("reverse", -1)):
        (sign, start, end), = rows[name, 10]["passages"]
        assert sign == direction
        # The two extreme material points cross at 3/8 and 5/8 s.
        assert 0 < start <= 3*SECOND//8 < 5*SECOND//8 <= end < SECOND
    first, second = rows["hidden_excursion", 10]["passages"]
    assert (first[0], second[0]) == (1, -1)
    assert 0 < first[1] < first[2] < SECOND//2 < second[1] < second[2] < SECOND
    for _, start, end in (first, second):
        # x=0.6+4t(1-t), so full contact runs from 0.9 to 1.1 or vice versa.
        xs = [Q(3, 5)+4*Q(t*(SECOND-t), SECOND**2) for t in (start, end)]
        assert min(xs) <= Q(9, 10) and max(xs) >= Q(11, 10)
    for name, status in (
        ("scaled_no_gate", "no_contact"), ("still", "no_contact"),
        ("occluded_translation", "missing"), ("camera_motion", "registration"),
        ("tilt", "unsupported"), ("yaw", "unsupported"), ("partial", "ambiguous"),
    ):
        assert rows[name, 10]["status"] == status
    for name in ("still", "hidden_excursion"):
        assert rows[name, 1]["status"] == "clock"


@pytest.mark.parametrize("fault", ["gap", "duplicate", "reversed", "early_eof", "late_start"])
def test_bad_clock_never_keeps_a_partial_decision(fault):
    frames = list(observations(fixtures()[0], TIMES))
    if fault == "gap":
        frames.pop(5)
    elif fault == "duplicate":
        frames.insert(8, frames[8])
    elif fault == "reversed":
        frames[8], frames[9] = frames[9], frames[8]
    elif fault == "early_eof":
        frames.pop()
    else:
        frames.pop(0)
    assert run(frames).status == "clock"


def test_reject_second_object_lost_identity_and_changed_image():
    frames = list(observations(fixtures()[0], TIMES))
    assert run(frames, persistent=False).status == "unsupported"
    assert run(frames, aligned=False).status == "unsupported"
    frames[-1][1][20:40, 30:35] = (0, 220, 0)
    assert run(frames).status == "association"
    assert run([(0, np.zeros((128, 160), np.uint8))]).status == "format"


def test_excess_speed_is_not_a_negative():
    a, b = fixtures()[0], Scene("far", "generated", x=Q(2))
    frames = list(observations(a, TIMES))
    frames[-1] = next(observations(b, (Q(1),)))
    assert run(frames).status == "inconsistent"


def test_luma_retains_return_without_exact_colors():
    frames = list(observations(fixtures()[5], TIMES))
    baseline = run(frames)
    assert len(baseline.passages) == 2
    for _, pixels in frames:
        pixels[pixels[:, :, 1] == 220] = (20, 198, 24)
        pixels[pixels[:, :, 1] == 100] = (94, 95, 98)
    assert run(frames).status == "registration"
    options = dict(dimensions=DIMS, aligned=True, persistent=True, luma=True)
    assert decide(frames, **options) == baseline
    frames[-1][1][94:, :] = 0
    assert decide(frames, **options).status == "registration"


def test_midpoints_and_unavailable_transport(monkeypatch):
    from tools import virtual_passage as lab

    image = np.zeros((128, 160, 3), np.uint8)
    image[90, :2] = [[64]*3, [65]*3]
    image[91, :2] = [[50]*3, [51]*3]
    line, mask = lab._masks(image, True)
    assert np.argwhere(line).tolist() == [[91, 1]]
    assert np.argwhere(mask).tolist() == [[90, 1]]
    with pytest.raises(ValueError):
        lab.experiment("unknown")

    class Closed:
        def isOpened(self):
            return False

        def release(self):
            self.closed = True

    writer = Closed()
    monkeypatch.setattr(lab.cv2, "VideoWriter", lambda *args: writer)
    with pytest.raises(RuntimeError, match="encoder unavailable"):
        lab.experiment("MJPG")
    assert writer.closed
