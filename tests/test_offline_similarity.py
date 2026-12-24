import numpy as np
import pytest

from sanvic.offline_similarity import fit_similarity, _has_duplicate_points


X = np.array([[0., 0.], [20., 0.], [0., 20.], [20., 20.], [10., 8.]])
M = np.array([[.9, -.3, 5.], [.3, .9, -4.]])
Y = X @ M[:, :2].T + M[:, 2]


def fit(x=X, y=Y, **kw):
    return fit_similarity(x, y, **(dict(tolerance_px=1., min_span_px=5.) | kw))


@pytest.mark.parametrize('robust', [True, False])
def test_exact(robust):
    r = fit(robust=robust)
    np.testing.assert_allclose(r.matrix, M, atol=1e-12)
    assert r.inliers == tuple(range(5))
    assert r.rms_px < 1e-12


def test_outlier():
    y = Y.copy()
    y[-1] += [35, -20]
    r = fit(y=y)
    np.testing.assert_allclose(r.matrix, M, atol=1e-12)
    assert r.inliers == (0, 1, 2, 3)
    assert fit(y=y, robust=False).rms_px > 5


def test_insufficient():
    assert fit(X[:2], Y[:2]).reason == 'insufficient_support'
    assert fit(X * .01, Y * .01).reason == 'insufficient_span'


def test_duplicate():
    y = Y.copy()
    y[1] = y[0]
    assert fit(y=y).reason == 'duplicate_points'


def test_two_disjoint_models():
    x = np.concatenate((X[:3], X[:3] + 100))
    y = np.concatenate((Y[:3], Y[:3] + 200))
    assert fit(x, y).matrix is None


@pytest.mark.parametrize('kw', [{'tolerance_px': float('nan')}, {'min_span_px': 0}, {'robust': 1}])
def test_bad_options(kw):
    with pytest.raises(ValueError):
        fit(**kw)


def test_bad_arrays():
    with pytest.raises(ValueError):
        fit(np.zeros((17, 2)), np.zeros((17, 2)))
    y = Y.copy()
    y[0] = np.nan
    with pytest.raises(ValueError):
        fit(y=y)


def test_identical_replacement_is_observationally_indistinguishable():
    assert fit(X, X.copy()).reason == 'visual_fit'


def test_full_support_short_circuit(monkeypatch):
    import sanvic.offline_similarity as module

    original = module._fit
    calls = []

    def counted(x, y):
        calls.append(len(x))
        return original(x, y)

    monkeypatch.setattr(module, '_fit', counted)
    assert fit().inliers == tuple(range(5))
    assert calls == [2, 5]


@pytest.mark.parametrize('robust', [True, False])
def test_pair_span_short_circuit(monkeypatch, robust):
    original = np.linalg.norm
    calls = []

    def counted(a, *args, **kwargs):
        if a.ndim == 1:
            calls.append(1)
        return original(a, *args, **kwargs)

    monkeypatch.setattr(np.linalg, 'norm', counted)
    assert fit(robust=robust).inliers == tuple(range(5))
    assert len(calls) == 1


@pytest.mark.parametrize('robust', [True, False])
def test_first_pair_ineligible(robust):
    x = np.array([[0., 0.], [1., 0.], [20., 0.], [0., 20.]])
    y = x @ M[:, :2].T + M[:, 2]
    result = fit(x, y, robust=robust)
    assert result.inliers == tuple(range(4))
    np.testing.assert_allclose(result.matrix, M, atol=1e-12)


@pytest.mark.parametrize('case, expected, inliers', [
    ('same', 'visual_fit', (0, 1, 2)),
    ('tie', 'ambiguous_consensus', ()),
    ('improved', 'visual_fit', (0, 1, 2, 3)),
])
def test_consensus_tie_and_stronger_replacement(monkeypatch, case, expected, inliers):
    import sanvic.offline_similarity as module

    calls = 0

    def errors(x, y, matrix):
        nonlocal calls
        calls += 1
        if len(x) < 5:  # Final refit, not a hypothesis.
            return np.zeros(len(x))
        if case != 'same' and calls == 2:
            return np.array([0., 0., 2., 0., 2.])
        if case == 'improved' and calls >= 3:
            return np.array([0., 0., 0., 0., 2.])
        return np.array([0., 0., 0., 2., 2.])

    monkeypatch.setattr(module, '_errors', errors)
    result = fit()
    assert result.reason == expected
    assert result.inliers == inliers


@pytest.mark.parametrize('dtype', [np.float16, np.float32, np.float64, np.int32, np.uint32])
@pytest.mark.parametrize('robust', [True, False])
def test_duplicate_after_conversion(dtype, robust):
    x = np.array([[0, 0], [20, 0], [0, 20], [20, 20]], dtype=dtype)
    y = x.copy()
    y[-1] = y[0]
    opts = dict(tolerance_px=1., min_span_px=5., robust=robust)
    assert fit_similarity(x, y, **opts).reason == 'duplicate_points'
    assert fit_similarity(y, x, **opts).reason == 'duplicate_points'
    assert fit_similarity(x, x, **opts).reason == 'visual_fit'


def test_signed_zero_and_distinct_neighbours():
    x = np.array([[0., -0.], [-0., 0.], [1., 1.]])
    assert _has_duplicate_points(x)
    x[1, 0] = np.nextafter(0., 1.)
    assert not _has_duplicate_points(x)


def test_float64_conversion_collision():
    x = np.array([[0., 0.], [0., 0.], [20., 20.]], dtype=np.longdouble)
    x[1, 0] = np.nextafter(np.longdouble(0), np.longdouble(1))
    r = fit_similarity(x, x, tolerance_px=1., min_span_px=5.)
    # longdouble can equal float64 on some hosts.
    expected = 'duplicate_points' if float(x[1, 0]) == 0 else 'visual_fit'
    assert r.reason == expected


def test_array_layout_and_subclass():
    x = np.array([[0., 1.], [2., 3.], [0., 1.], [2., 4.]])
    for a in (np.asfortranarray(x), x[::-1], x.view(type("ArraySubclass", (np.ndarray,), {}))):
        assert _has_duplicate_points(a) == (len(np.unique(a, axis=0)) != len(a))


def _reference_pair_fit(x, y):
    # The original centered fit, including reduction order and signed zeros.
    from math import hypot

    xm, ym = x.mean(axis=0), y.mean(axis=0)
    u, v = x - xm, y - ym
    denom = float(np.sum(u * u))
    if denom < 1e-8:
        return None
    a = float(np.sum(u * v)) / denom
    b = float(np.sum(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0])) / denom
    if not .25 <= hypot(a, b) <= 4:
        return None
    linear = np.array([[a, -b], [b, a]])
    return np.column_stack((linear, ym - linear @ xm))


@pytest.mark.parametrize('layout', ['c', 'f', 'strided', 'subclass'])
@pytest.mark.parametrize('scale', [.25, 1., 4.])
def test_two_point_fit_preserves_original_matrix(layout, scale):
    from sanvic.offline_similarity import _fit

    rng = np.random.default_rng(20261224)
    cases = [np.array([[-0., 0.], [-0., 20.]]),
             np.array([[0., -0.], [20., -0.]]),
             np.array([[np.nextafter(0., 1.), 0.], [0., 20.]]),
             np.array([[0., 0.], [1e-8, 0.]])]
    cases += [rng.uniform(-1e5, 1e5, (2, 2)) for _ in range(40)]
    for x in cases:
        y = x * scale
        if layout == 'f':
            x, y = np.asfortranarray(x), np.asfortranarray(y)
        elif layout == 'strided':
            x, y = x[:, ::-1], y[:, ::-1]
        elif layout == 'subclass':
            class ArraySubclass(np.ndarray):
                pass
            x, y = x.view(ArraySubclass), y.view(ArraySubclass)
        expected, actual = _reference_pair_fit(x, y), _fit(x, y)
        if expected is None:
            assert actual is None
        else:
            assert actual is not None
            assert actual.dtype == expected.dtype and actual.shape == expected.shape
            assert actual.tobytes() == expected.tobytes()


def test_two_point_fit_preserves_underflow_error():
    from sanvic.offline_similarity import _fit

    tiny = np.nextafter(0., 1.)
    x = np.array([[tiny, 0.], [0., 20.]])
    with np.errstate(under='raise'):
        with pytest.raises(FloatingPointError):
            _reference_pair_fit(x, x)
        with pytest.raises(FloatingPointError):
            _fit(x, x)
