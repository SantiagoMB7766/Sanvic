"""Fit an experimental proposal ranker in memory on a frozen integer TRAIN grid.

The host authenticates the plan and protects the feature provider. This module
does not grant access, load models, persist parameters or change a detector.
"""

from collections.abc import Callable
from dataclasses import dataclass
import math

import numpy as np

from tools.bottle_pixels import supervise_pixels
from tools.bottle_supervision import TrainingFrame


@dataclass(frozen=True, slots=True)
class Features:
    """Values in [-1, 1], bound to a view key and a zero-based proposal index."""

    view: int
    proposal: int
    values: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class ProposalFit:
    """Logit parameters and training diagnostics, without operating thresholds."""

    coefficients: tuple[float, ...]
    intercept: float
    positives: int
    negatives: int
    omitted: int
    steps: int
    objective: float
    gradient_inf: float


def _check(active: Callable[[], bool]) -> None:
    if active() is not True:
        raise PermissionError("Inactive training scope")


def _loss(
    margins: np.ndarray, weights: np.ndarray, theta: np.ndarray, penalty: float,
) -> float:
    return float(weights @ np.logaddexp(0.0, -margins) + penalty * (theta @ theta) / 2)


def _solve(
    signed: np.ndarray, weights: np.ndarray, penalty: float, active: Callable[[], bool],
) -> tuple[np.ndarray, int, float, float]:
    # signed[i] = y_i * (x_i, 1). Regularize the intercept too so that the
    # Hessian is positive definite even for duplicate or constant features.
    theta = np.zeros(signed.shape[1])
    ridge = penalty * np.eye(len(theta))
    for step in range(33):
        _check(active)
        margins = signed @ theta
        loss = _loss(margins, weights, theta, penalty)
        probability = np.exp(-np.logaddexp(0.0, margins))
        gradient = penalty * theta - signed.T @ (weights * probability)
        residual = float(np.max(np.abs(gradient)))
        if residual <= 1e-9 and math.isfinite(loss):
            return theta, step, loss, residual
        if step == 32:
            break
        curvature = weights * probability * (1 - probability)
        hessian = signed.T @ (signed * curvature[:, None]) + ridge
        direction = np.linalg.solve(hessian, gradient)
        decrease = float(gradient @ direction)
        if not math.isfinite(decrease) or decrease <= 0:
            raise ArithmeticError("Invalid training direction")
        for reduction in range(21):
            _check(active)
            rate = 0.5**reduction
            trial = theta - rate * direction
            candidate = _loss(signed @ trial, weights, trial, penalty)
            # The predicted final decrease can be smaller than one loss ulp.
            if candidate <= loss - 1e-4 * rate * decrease + 4 * math.ulp(loss):
                theta = trial
                break
        else:
            raise ArithmeticError("Training line search failed")
    raise ArithmeticError("Training did not converge")


def fit_pixels(
    frames: tuple[TrainingFrame, ...],
    sizes: tuple[tuple[int, int], ...],
    *,
    dimensions: int,
    penalty: float,
    features: Callable[[int, int], Features],
    active: Callable[[], bool],
) -> ProposalFit:
    """Fit weighted logistic regression with L2 penalty on all parameters.

    Supply the whole fit in one call. ``active`` must confirm the same
    externally authorized scope throughout; the host checks inside any
    potentially long operation as well. ``features`` is called once per
    positive-weight row, never for ignored or unresolved proposals.
    """
    if (type(dimensions) is not int or not 1 <= dimensions <= 96
            or type(penalty) is not float or not 1e-4 <= penalty <= 1.0
            or not callable(features) or not callable(active)):
        raise ValueError("Invalid training configuration")
    _check(active)
    audit = supervise_pixels(frames, sizes)
    _check(active)
    if audit.targets is None:
        raise ValueError("Pixel supervision conflict")
    positives = sum(row.kind == "positive" for rows in audit.targets for row in rows)
    negatives = sum(row.kind == "negative" for rows in audit.targets for row in rows)
    count = positives + negatives
    if not positives or not negatives:
        raise ValueError("Both signs are required")
    if count > 65_536 or count * (dimensions + 1) > 1_048_576:
        raise ValueError("Training matrix exceeds budget")

    signed = np.empty((count, dimensions + 1), dtype=np.float64)
    weights = np.empty(count, dtype=np.float64)
    i = 0
    for frame, rows in zip(frames, audit.targets, strict=True):
        for j, row in enumerate(rows):
            if row.weight == 0:
                continue
            _check(active)
            sample = features(frame.view, j)
            _check(active)
            if (type(sample) is not Features
                    or type(sample.view) is not int or sample.view != frame.view
                    or type(sample.proposal) is not int or sample.proposal != j
                    or type(sample.values) is not tuple or len(sample.values) != dimensions
                    or any(type(x) is not float or not -1 <= x <= 1 for x in sample.values)):
                raise ValueError("Invalid or misaligned proposal features")
            sign = 1 if row.kind == "positive" else -1
            signed[i, :-1] = sample.values
            signed[i, -1] = 1
            signed[i] *= sign
            weights[i] = row.weight
            i += 1
    if i != count:
        raise ValueError("Inconsistent supervision support")
    theta, steps, loss, residual = _solve(signed, weights, penalty, active)
    result = ProposalFit(
        tuple(map(float, theta[:-1])), float(theta[-1]), positives, negatives,
        sum(map(len, audit.targets)) - count, steps, loss, residual,
    )
    _check(active)
    return result
