from threading import Event
import weakref

import numpy as np
import pytest

from tools import generated_stream as camera
from tools.mvp16_bench import hypotheses, joint_interval, scene


class Clock(Event):
    now = 0

    def wait(self, timeout):
        self.now += round(timeout * 1e9)
        return self.is_set()

    def read(self):
        return self.now


def test_stall_seams_and_bounded_ownership():
    clock = Clock()
    previous = None
    starts = []
    initial = None

    def consume(sample):
        nonlocal previous, initial
        if previous:
            assert previous() is None
        previous = weakref.ref(sample.bgr)
        assert sample.pts_ns == sample.index * 40_000_000
        assert sample.bgr.shape == (320, 180, 3) and sample.bgr.dtype == np.uint8
        if sample.start:
            starts.append((sample.segment, sample.index))
        if not sample.index:
            initial = sample.bgr.copy()
        if sample.index == 600:
            assert np.array_equal(initial, sample.bgr)
        if sample.index in (255, 599):
            clock.now += 130_000_000

    result = camera.stream(1201, consume, clock, clock=clock.read)
    assert previous() is None
    assert starts == list(enumerate([0, 256, 512, 600, 856, 1112, 1200]))
    assert result.status == "finished" and result.delivered == result.generated == 1201
    assert result.slow_callbacks == 2 and result.max_callback_ns == 130_000_000
    assert result.min_interval_ns == 40_000_000 and result.max_interval_ns == 130_000_000


def test_cancel_consumer_error_and_retry():
    clock = Clock()
    stats = camera.Stats()

    def consume(frame):
        if frame.index == 2:
            raise RuntimeError("downstream stopped")

    with pytest.raises(RuntimeError):
        camera.stream(600, consume, clock, clock=clock.read, stats=stats)
    assert (stats.status, stats.delivered, stats.generated) == ("failed", 2, 3)
    with pytest.raises(ValueError):
        camera.stream(600, consume, clock, stats=stats)
    retry = camera.stream(600, lambda _: clock.set(), clock, clock=clock.read)
    assert retry.status == "cancelled" and retry.delivered == retry.generated == 1


def test_wait_is_interruptible():
    class Cancel(Clock):
        def wait(self, timeout):
            self.set()
            return True

    stop = Cancel()
    stats = camera.stream(600, lambda _: None, stop, clock=stop.read)
    assert stats.status == "cancelled" and stats.delivered == 1


@pytest.mark.parametrize("count", [0, -1, 4353, True, 1.5])
def test_budget(count):
    with pytest.raises(ValueError):
        next(camera.samples(count, Event()))


def test_clock_discontinuity(monkeypatch):
    pixels = np.zeros((320, 180, 3), dtype=np.uint8)
    bad = camera.Sample(0, 40_000_000, 0, True, 0, pixels)
    monkeypatch.setattr(camera, "samples", lambda *a, **k: iter([bad]))
    with pytest.raises(ValueError, match="Discontinuous"):
        camera.stream(1, lambda _: pytest.fail("unvalidated frame"), Event())


def test_joint_rejection_never_assigns_identity():
    # Both x=0 and v=2 pass the marginal bounds ±3 and ±2.
    assert joint_interval(2, 1, 2) == (3, 3)
    assert joint_interval(2, 1, -2) == (-3, -3)
    assert joint_interval(2, 1, 3) is None
    assert joint_interval(0, 1, 0) == joint_interval(3, 0, 0) == (0, 0)
    assert joint_interval(3, 0, 1) is None
    result = hypotheses(0, 0, 2, 1, [(0, 2), (3, 2)])
    assert result["visible"] == [(3, 2)]
    assert result["association"] is None and result["require_new_block"]
    assert result["alternatives"] == ("hidden", "substitution")
    assert hypotheses(20, -3, 2, 1, [(17, -1), (14, -1)])["visible"] == [(17, -1)]


def test_existing_rail_after_full_occlusion():
    rail = list(scene("symmetric", 8))
    # Positions on either side of the gap are fixture truth, not estimator input.
    x0 = rail[31][1]
    v0 = x0 - rail[30][1]
    x = rail[40][1]
    v = rail[41][1] - x
    assert np.array_equal(rail[40][0][160:200, x-20:x+20],
                          rail[40][0][160:200, 230-x-20:230-x+20])
    result = hypotheses(x0, v0, 9, 1, [(x, v), (230-x, -v)])
    assert result["visible"] == [(x, v)] and result["association"] is None


def test_distinct_and_identical_distractors_cross_the_target():
    def at(kind, index):
        return next(v for i, v in enumerate(scene(kind, 0)) if i == index)

    rest, x = at("rest", 80)
    assert x == 90 and np.array_equal(rest, at("rest", 0)[0])
    # At t=60 the two centers differ by one pixel.
    crossed, x = at("crossing", 60)
    assert x == 70
    assert np.array_equal(crossed[160:200, 51:91], rest[160:200, 70:110])
    assert not np.array_equal(crossed, at("distinct", 60)[0])
