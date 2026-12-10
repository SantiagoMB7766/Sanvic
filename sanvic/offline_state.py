"""Offline inanimate-object kinematic diagnostics; estimates are not observations."""

from dataclasses import dataclass
from math import isfinite

import numpy as np


@dataclass(frozen=True, slots=True)
class State:
    mean: np.ndarray
    covariance: np.ndarray
    noise_scale: float = 1.
    lost: bool = False
    gap: int = 0


@dataclass(frozen=True, slots=True)
class StateStep:
    state: State
    observed: tuple[float, float] | None
    estimate: tuple[float, float] | None
    reason: str
    nis: float | None = None
    predicted: tuple[float, float] | None = None


def _scalar(v: float, lo: float, hi: float) -> bool:
    return type(v) in (int, float) and lo <= v <= hi


def _point(p: tuple[float, float]) -> bool:
    return (type(p) is tuple and len(p) == 2
            and all(_scalar(v, -1e6, 1e6) for v in p))


def _state(mean: np.ndarray, covariance: np.ndarray, scale: float = 1.,
           lost: bool = False, gap: int = 0) -> State:
    mean.setflags(write=False)
    covariance.setflags(write=False)
    return State(mean, covariance, scale, lost, gap)


def start_state(point: tuple[float, float], *, measurement_std: float,
                velocity_std: float) -> State:
    """Start only from an independently admitted visual anchor hypothesis."""
    if (not _point(point) or not _scalar(measurement_std, .001, 1000)
            or not _scalar(velocity_std, .001, 1000)):
        raise ValueError('Invalid state initialization')
    return _state(np.array([*point, 0., 0.]),
                  np.diag([measurement_std**2]*2 + [velocity_std**2]*2))


def state_step(state: State, candidate: tuple[float, float] | None, *,
               dt: float, measurement_std: float, acceleration_std: float,
               gate_nis: float, adaptive: bool = False,
               support_ok: bool = True, max_gap: int = 3) -> StateStep:
    """One constant-velocity Kalman step with Joseph covariance update.

    Parameters are experimental, in caller-defined consistent time units.
    A missing/rejected observation permanently terminates observed output for
    this sequence. At most max_gap predictions remain diagnostic. The caller
    must not use estimates, covariance, or NIS as physical identity evidence.
    Adaptive measurement scale uses only prior admitted innovations, not a
    calibrated confidence probability; the current innovation cannot inflate R
    before its own gate.
    """
    if (not isinstance(state, State) or not _scalar(dt, .001, 10)
            or not _scalar(measurement_std, .001, 1000)
            or not _scalar(acceleration_std, .001, 1000)
            or not _scalar(gate_nis, .001, 1000)
            or type(adaptive) is not bool or type(support_ok) is not bool
            or type(max_gap) is not int or not 0 <= max_gap <= 16
            or (candidate is not None and not _point(candidate))
            or not isinstance(state.mean, np.ndarray) or state.mean.shape != (4,)
            or not isinstance(state.covariance, np.ndarray) or state.covariance.shape != (4, 4)
            or state.mean.dtype.kind != 'f' or state.covariance.dtype.kind != 'f'
            or not np.isfinite(state.mean).all() or not np.isfinite(state.covariance).all()
            or np.any(np.abs(state.mean) > 1e9)
            or np.any(np.abs(state.covariance) > 1e15)
            or not _scalar(state.noise_scale, .5, 4.)
            or type(state.lost) is not bool or type(state.gap) is not int
            or not 0 <= state.gap <= 17 or (not state.lost and state.gap != 0)
            or not np.allclose(state.covariance, state.covariance.T, atol=1e-10, rtol=0)
            or np.linalg.eigvalsh(state.covariance).min() < -1e-10):
        raise ValueError('Invalid state step')
    if state.lost and state.gap >= max_gap:
        return StateStep(state, None, None, 'terminal_omission')
    f = np.array(((1., 0., dt, 0.), (0., 1., 0., dt),
                  (0., 0., 1., 0.), (0., 0., 0., 1.)))
    half_dt2 = .5*dt**2
    g = np.array(((half_dt2, 0.), (0., half_dt2), (dt, 0.), (0., dt)))
    mean = f @ state.mean
    cov = f @ state.covariance @ f.T + acceleration_std**2 * (g @ g.T)
    cov = (cov + cov.T)*.5
    predicted = (float(mean[0]), float(mean[1]))
    scale = state.noise_scale if adaptive else 1.
    if state.lost or candidate is None or not support_ok:
        gap = state.gap + 1
        reason = ('terminal_omission' if state.lost else
                  'missing_candidate' if candidate is None else 'insufficient_support')
        return StateStep(_state(mean, cov, scale, True, gap), None,
                         predicted if gap <= max_gap else None, reason,
                         predicted=predicted if gap <= max_gap else None)
    innovation = np.asarray(candidate) - mean[:2]
    measurement_variance = measurement_std**2*scale
    r = np.array(((measurement_variance, 0.), (0., measurement_variance)))
    s = cov[:2, :2] + r
    nis = float(innovation @ np.linalg.solve(s, innovation))
    if not isfinite(nis) or nis > gate_nis:
        return StateStep(_state(mean, cov, scale, True, 1), None,
                         predicted if max_gap else None, 'innovation_rejected', nis,
                         predicted if max_gap else None)
    k = np.linalg.solve(s, cov[:2, :]).T
    mean = mean + k @ innovation
    a = np.eye(4)
    a[:, :2] -= k
    cov = a @ cov @ a.T + k @ r @ k.T
    cov = (cov + cov.T)*.5
    # Updating only for the next gate prevents the current outlier inflating R.
    next_scale = min(4., max(.5, scale*(.9 + .1*nis/2))) if adaptive else 1.
    return StateStep(_state(mean, cov, next_scale), candidate,
                     (float(mean[0]), float(mean[1])), 'visual_candidate', nis, predicted)
