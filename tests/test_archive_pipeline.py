from threading import Event, get_ident

import cv2
import pytest

from test_visual_crossing_execute import Frame, fixture, opener
from test_visual_crossing_lab import bottle
from tools.archive_cost import instrument, summarize
from tools.visual_crossing_execute import run_archive


@pytest.fixture
def serial_cv():
    previous = cv2.getNumThreads()
    cv2.setNumThreads(0)
    try:
        yield
    finally:
        cv2.setNumThreads(previous)


def test_one_ahead_no_speculative_inference(tmp_path, serial_cv):
    _, profile = fixture(tmp_path)
    read_ahead = Event()
    reads, calls, observed, events = [], [], [], []

    def frames():
        for i in range(3):
            reads.append((i, get_ident()))
            if i == 1:
                read_ahead.set()
            yield Frame(i * 4, i * 24)

    class Detector:
        def detect(self, frame):
            assert not frame.flags.writeable
            assert len(observed) == len(calls)
            calls.append(get_ident())
            if len(calls) == 1:
                assert read_ahead.wait(5)
                assert len(reads) == 2
            return (bottle(0),)

    with instrument() as trace:
        result = run_archive(tmp_path, profile, Detector(), opener(frames(), events),
                             overlap_permitted=lambda: True,
                             observe=lambda ref, *_: observed.append(ref.frame_index))
    assert summarize(trace.events)["frame"]["wall_ns"]["n"] == 3
    assert events == ["verified", "opened", "closed"]
    assert observed == [0, 1, 2] and len(calls) == 3
    assert len(set(calls)) == len({t for _, t in reads}) == 1
    assert len({calls[0], reads[0][1], get_ident()}) == 3
    assert result["timing"]["detector_wait"]["calls"] == 3


@pytest.mark.parametrize("failure", ["observer", "read", "inference", "trailing"])
def test_workers_drained_on_failure(tmp_path, serial_cv, failure):
    _, profile = fixture(tmp_path)
    events, calls = [], []

    def frames():
        for i in range(4):
            if failure == "read" and i == 1:
                raise ValueError(failure)
            yield Frame(0, i * 24)

    class Detector:
        def detect(self, frame):
            calls.append(1)
            if failure == "inference":
                raise ValueError(failure)
            return (bottle(0),)

    def observe(*_):
        if failure == "observer":
            raise ValueError(failure)

    with pytest.raises(ValueError, match="PTS" if failure == "trailing" else failure):
        run_archive(tmp_path, profile, Detector(), opener(frames(), events),
                    observe=observe, overlap_permitted=lambda: True)
    assert events == ["verified", "opened", "closed"]
    assert len(calls) == (3 if failure == "trailing" else 1)
