"""Bounded affine image registration with held-out residuals, not calibration."""

from dataclasses import dataclass

from math import hypot

import numpy as np


@dataclass(frozen=True, slots=True)
class StaticRegistration:
    """Image-to-image maps and predictions, ordered as the supplied anchors."""

    current_from_reference: tuple[tuple[float, ...], ...]
    reference_from_current: tuple[tuple[float, ...], ...]
    loo_prediction_px: tuple[tuple[float, ...], ...]
    loo_error_px: tuple[float, ...]
    max_leverage: float


def fit_static_registration(reference: np.ndarray, current: np.ndarray) -> StaticRegistration:
    """Fit paired, already observed static anchors (6..32), without tracking.

    Centered, scaled two-dimensional moments supply all leave-one-out
    predictions via the deleted-residual identity. Residuals are descriptive, not bounds on
    unobserved locations, correspondence identity or metric calibration.
    Caller must supply the same static marks in both arrays and handle loss.
    Reject rank-deficient or numerically unstable geometry and inverses.
    """
    a, b = np.asarray(reference, dtype=np.float64), np.asarray(current, dtype=np.float64)
    if (a.ndim != 2 or a.shape[1] != 2 or not 6 <= len(a) <= 32
            or b.shape != a.shape or not np.isfinite(a).all() or not np.isfinite(b).all()
            or np.max(np.abs(a)) > 1e6 or np.max(np.abs(b)) > 1e6
            or len(set(map(tuple, a))) != len(a) or len(set(map(tuple, b))) != len(b)):
        raise ValueError('Invalid static anchor pairs')
    center = a.mean(axis=0)
    delta = a-center
    scale = float(np.max(np.abs(delta)))
    if scale <= 0:
        raise ValueError('Degenerate static anchors')
    x = delta/scale
    g = x.T @ x
    xx, xy, yy = float(g[0, 0]), float(g[0, 1]), float(g[1, 1])
    det = xx*yy-xy*xy
    largest = (xx+yy+hypot(xx-yy, 2*xy))/2
    # Normal equations square the condition number; reject poor geometry.
    if largest <= 0 or det <= 1e-10*largest*largest:
        raise ValueError('Degenerate static anchors')
    gram_inverse = np.array([[yy, -xy], [-xy, xx]])/det
    weighted = x @ gram_inverse
    leverage = 1/len(a)+np.einsum('ij,ij->i', weighted, x)
    denom = 1-leverage
    if np.min(denom) <= 1e-8:
        raise ValueError('Unstable held-out geometry')
    # Fit displacement instead of absolute position to avoid cancellation.
    displacement = b-a
    mean = displacement.mean(axis=0)
    coef = weighted.T @ (displacement-mean)
    deleted = (displacement-mean-x @ coef)/denom[:, None]
    prediction = b-deleted
    change = coef.T/scale
    linear = np.eye(2)+change
    offset = mean-change @ center
    u, v, w, z = linear.ravel()
    determinant = u*z-v*w
    norm = float(np.sum(linear*linear))
    if abs(determinant) <= 1e-8*max(1., norm):
        raise ValueError('Unstable inverse registration')
    inverse_linear = np.array([[z, -v], [-w, u]])/determinant
    matrix = np.eye(3)
    matrix[:2,:2], matrix[:2,2] = linear, offset
    inverse = np.eye(3)
    inverse[:2,:2], inverse[:2,2] = inverse_linear, -inverse_linear @ offset
    if not all(np.isfinite(v).all() for v in (matrix, inverse, prediction, deleted)):
        raise ValueError('Nonfinite static registration')
    return StaticRegistration(
        tuple(map(tuple, matrix.tolist())), tuple(map(tuple, inverse.tolist())),
        tuple(map(tuple, prediction.tolist())), tuple(np.linalg.norm(deleted, axis=1).tolist()),
        float(leverage.max()),
    )
