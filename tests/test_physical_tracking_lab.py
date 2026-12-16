import numpy as np
import pytest

from sanvic.temporal import ObservationRef, SessionClock
from tools.physical_tracking_lab import run_tracking_lab


def clock():
    return SessionClock('lab', 'generated', 'video_position', 'reported', 40_000_000)


def image():
    a = np.full((120, 180), 80, np.uint8)
    a[40:70, 50:90] = np.random.default_rng(16).integers(0, 256, (30, 40), np.uint8)
    return a


def test_equivalent_partitions_preserve_global_rows_and_abstention():
    times = tuple(i*40_000_000 for i in range(277))
    def run(blocks):
        frames = ((ObservationRef('generated', t, i), None if i == 270 else image())
                  for i, t in enumerate(times))
        return run_tracking_lab(clock(), frames, seed_box=(50, 40, 90, 70), expected_blocks=blocks)
    a, b = run((times[:256], times[256:])), run((times[:254], times[254:]))
    assert a.physical == b.physical
    assert a.tracks == b.tracks
    assert a.physical.complete and a.physical.observations == 277
    assert a.physical.abstentions == 277 and a.physical.candidate is None
    assert not a.physical.verified_coverage
    assert [a.tracks[i].segment for i in (254, 255, 256, 269, 270, 271)] == [1, 1, 1, 1, None, 2]
    assert a.update_wall_ns['p99'] is not None


@pytest.mark.parametrize('mode', ['short', 'error', 'cancelled', 'tail'])
def test_source_failure_cancel_and_tail_never_emit_and_close(mode):
    closed = []
    def source():
        try:
            yield ObservationRef('generated', 0, 0), image()
            if mode == 'error':
                raise OSError('generated source error')
            if mode != 'short':
                yield ObservationRef('generated', 40_000_000, 1), image()
            if mode == 'tail':
                yield ObservationRef('generated', 80_000_000, 2), image()
        finally:
            closed.append(True)
    r = run_tracking_lab(clock(), source(), seed_box=(50, 40, 90, 70),
                         expected_blocks=((0, 40_000_000),),
                         close_reason='cancelled' if mode == 'cancelled' else 'source_closed')
    assert r.physical.candidate is None and not r.physical.complete
    assert closed == [True]


def test_invalid_schedule_never_opens_source_and_closes_tracker():
    opened = []
    def source():
        opened.append(True)
        yield ObservationRef('generated', 0, 0), image()
    with pytest.raises(ValueError):
        run_tracking_lab(clock(), source(), seed_box=(50, 40, 90, 70), expected_blocks=((1,),))
    assert not opened
