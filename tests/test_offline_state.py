import numpy as np
import pytest

from sanvic.offline_state import start_state, state_step


def init():
    return start_state((0., 0.), measurement_std=.5, velocity_std=2.)


def step(s, p, **kw):
    return state_step(s, p, **(dict(dt=1., measurement_std=.5,
                                   acceleration_std=.2, gate_nis=9.21) | kw))


def test_constant_velocity():
    s = init()
    for i in range(1, 21):
        r = step(s, (float(i), 0.))
        assert r.observed == (float(i), 0.)
        assert r.reason == 'visual_candidate'
        s = r.state
    assert r.estimate == pytest.approx((20., 0.), abs=.05)
    assert np.linalg.eigvalsh(s.covariance).min() > 0
    assert not s.mean.flags.writeable


def test_missing_is_terminal_and_bounded():
    r = step(init(), None, max_gap=2)
    assert r.observed is None and r.estimate is not None
    r = step(r.state, (0., 0.), max_gap=2)
    assert r.observed is None and r.estimate is not None
    r = step(r.state, (0., 0.), max_gap=2)
    assert r.observed is None and r.estimate is None
    assert r.reason == 'terminal_omission'


def test_reject_outlier_and_no_adaptation():
    r = step(init(), (100., 100.), adaptive=True)
    assert r.reason == 'innovation_rejected'
    assert r.observed is None and r.state.noise_scale == 1.
    assert r.nis > 9.21


def test_adaptation_only_after_gate():
    r = step(init(), (0., 0.), adaptive=True)
    assert r.nis == 0 and r.state.noise_scale == .9
    assert step(r.state, (0., 0.), adaptive=False).state.noise_scale == 1.


def test_support_failure():
    r = step(init(), (0., 0.), support_ok=False)
    assert r.reason == 'insufficient_support' and r.observed is None


def test_zero_gap():
    r = step(init(), None, max_gap=0)
    assert r.estimate is None and r.predicted is None


def test_coherent_false_motion_cannot_be_distinguished():
    r = step(init(), (.1, 0.))
    assert r.reason == 'visual_candidate'  # same pixels could be a distractor


@pytest.mark.parametrize('kw', [{'dt': 0}, {'gate_nis': float('nan')},
                                {'measurement_std': True}, {'max_gap': 17},
                                {'adaptive': 1}, {'acceleration_std': 0}])
def test_invalid_options(kw):
    with pytest.raises(ValueError):
        step(init(), (0., 0.), **kw)


def test_nonfinite_point():
    with pytest.raises(ValueError):
        step(init(), (float('inf'), 0.))


def test_invalid_covariance():
    from dataclasses import replace

    s = init()
    cov = s.covariance.copy()
    cov[0, 0] = -1.
    with pytest.raises(ValueError):
        step(replace(s, covariance=cov), (0., 0.))


def test_covariance_grows_during_gap():
    s = init()
    a = step(s, None)
    b = step(a.state, None)
    assert np.trace(b.state.covariance[:2, :2]) > np.trace(a.state.covariance[:2, :2])
    assert b.observed is None


def test_noise_scale_floor():
    s = init()
    for _ in range(30):
        r = step(s, (0., 0.), adaptive=True)
        s = r.state
    assert s.noise_scale == .5


@pytest.mark.parametrize('dt', [.001, .4, 1, 10.])
@pytest.mark.parametrize('adaptive', [False, True])
def test_structured_matrices_against_reference(dt, adaptive):
    from sanvic.offline_state import State

    # Non-diagonal covariance: preserve cross-axis and velocity terms.
    z = np.array([[1., 2., 0., 1.], [2., 0., 1., 1.],
                  [0., 1., 1., 2.], [1., 2., 1., 0.]])
    state = State(np.array([2., 3., .2, -.1]), z @ z.T + np.eye(4), 1.7)
    p = (2.5, 2.9)
    f = np.eye(4)
    f[:2, 2:] = np.eye(2)*dt
    g = np.vstack((np.eye(2)*(.5*dt**2), np.eye(2)*dt))
    mean = f @ state.mean
    cov = f @ state.covariance @ f.T + .2**2 * (g @ g.T)
    cov = (cov + cov.T)*.5
    innovation = np.asarray(p) - mean[:2]
    scale = state.noise_scale if adaptive else 1.
    r = np.eye(2)*.5**2*scale
    s = cov[:2, :2] + r
    nis = float(innovation @ np.linalg.solve(s, innovation))
    k = np.linalg.solve(s, cov[:2, :]).T
    expected_mean = mean + k @ innovation
    a = np.eye(4)
    a[:, :2] -= k
    expected_cov = a @ cov @ a.T + k @ r @ k.T
    expected_cov = (expected_cov + expected_cov.T)*.5
    result = step(state, p, dt=dt, adaptive=adaptive)
    assert result.nis == nis
    np.testing.assert_array_equal(result.state.mean, expected_mean)
    np.testing.assert_array_equal(result.state.covariance, expected_cov)
    assert not result.state.mean.flags.writeable
    assert not result.state.covariance.flags.writeable


def test_gate_boundary_preserved():
    p = (1., 2.)
    accepted = step(init(), p)
    assert accepted.nis is not None
    assert step(init(), p, gate_nis=accepted.nis).reason == 'visual_candidate'
    assert step(init(), p, gate_nis=float(np.nextafter(accepted.nis, 0))).reason == 'innovation_rejected'
