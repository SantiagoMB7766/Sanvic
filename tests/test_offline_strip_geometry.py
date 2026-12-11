import pytest

from sanvic.offline_strip_geometry import StripEnvelope


STRIP = StripEnvelope(10, 12, 28, 30, 160)


@pytest.mark.parametrize('bounds,expected', [
    ((0, 9), 'left'), ((31, 40), 'right'), ((13, 27), 'inside'),
    ((0, 10), 'unknown'), ((12, 27), 'unknown'), ((13, 28), 'unknown'),
    ((30, 40), 'unknown'), ((5, 35), 'unknown'), (None, 'unknown'),
])
def test_conservative_classification(bounds, expected):
    assert STRIP.classify(bounds) == expected


def test_nominal_scale_not_a_calibration():
    assert STRIP.apparent_scale() == (8, 10)
    assert not hasattr(STRIP, 'footprint')
    assert not hasattr(STRIP, 'event')


@pytest.mark.parametrize('args', [
    (12, 10, 28, 30, 160), (10, 28, 28, 30, 160),
    (10, 12, 28, 30, 0), (False, 12, 28, 30, 160),
    (10, 12, 12.5, 30, 160), (10, 12, 28, 30, .5),
    (10, 12, 28, 30, float('nan')), (10, 12, 28, 30, 10**400),
])
def test_invalid_strip(args):
    with pytest.raises(ValueError):
        StripEnvelope(*args)


@pytest.mark.parametrize('bounds', [(2, 1), (-1, 2), (0, float('inf')), (True, 2), [1, 2]])
def test_invalid_projection(bounds):
    with pytest.raises(ValueError):
        STRIP.classify(bounds)
