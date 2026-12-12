"""Independent, discrete contact-mask error; never certifies physical support."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class ContactMaskError:
    status: Literal['compared', 'missing_prediction', 'empty_prediction']
    prediction_to_reference_px: int | None = None
    reference_to_prediction_px: int | None = None

    def __post_init__(self) -> None:
        distances = (self.prediction_to_reference_px, self.reference_to_prediction_px)
        if self.status == 'compared':
            if any(type(x) is not int or not 0 <= x <= 4095 for x in distances):
                raise ValueError('Invalid discrete distances')
        elif self.status not in ('missing_prediction', 'empty_prediction') or any(
            x is not None for x in distances
        ):
            raise ValueError('Invalid omission')

    @property
    def hausdorff_px(self) -> int | None:
        a, b = self.prediction_to_reference_px, self.reference_to_prediction_px
        return None if a is None or b is None else max(a, b)


def _validate(mask: np.ndarray) -> None:
    if (type(mask) is not np.ndarray or mask.ndim != 2 or mask.dtype != np.uint8
            or min(mask.shape) < 1 or max(mask.shape) > 4096 or mask.size > 921600):
        raise ValueError('Invalid contact mask')


def _directed(source: np.ndarray, target: np.ndarray) -> int:
    # DIST_C with a 3x3 chamfer is exact on this integer grid: all eight
    # moves cost one. Float32 represents every possible distance exactly.
    background = np.equal(target, 0).view(np.uint8)
    distance = cv2.distanceTransform(background, cv2.DIST_C, 3)
    _, farthest, _, _ = cv2.minMaxLoc(distance, mask=source)
    return int(farthest)


def compare_contact_masks(
    reference: np.ndarray, prediction: np.ndarray | None,
) -> ContactMaskError:
    """Compare nonzero pixel centres in the same independently frozen frame.

    The reference must describe a nonempty contact set, not a negative or
    an unreviewed frame. None and empty predictions are separate omissions.
    Results do not establish support, physical calibration or future bounds.
    Inputs are never retained or modified.
    """
    _validate(reference)
    rx, ry, rw, rh = cv2.boundingRect(reference)
    if not rw:
        raise ValueError('Expected nonempty independent reference')
    if prediction is None:
        return ContactMaskError('missing_prediction')
    _validate(prediction)
    if prediction.shape != reference.shape:
        raise ValueError('Masks must use the same coordinate system and shape')
    px, py, pw, ph = cv2.boundingRect(prediction)
    if not pw:
        return ContactMaskError('empty_prediction')
    # All sites and query centres lie in this rectangle. Removing the
    # surrounding background cannot change any pairwise distance.
    x, y = min(rx, px), min(ry, py)
    right, bottom = max(rx+rw, px+pw), max(ry+rh, py+ph)
    ref = reference[y:bottom, x:right]
    pred = prediction[y:bottom, x:right]
    return ContactMaskError('compared', _directed(pred, ref), _directed(ref, pred))


@dataclass(frozen=True, slots=True)
class ContactErrorSummary:
    references: int
    compared: int
    missing: int
    empty: int
    within_radius: int
    outside_radius: int
    max_observed_px: int | None


@dataclass(slots=True)
class _Counts:
    compared: int = 0
    missing: int = 0
    empty: int = 0
    within: int = 0
    outside: int = 0
    maximum: int | None = None

    def add(self, error: ContactMaskError, radius: int) -> None:
        value = error.hausdorff_px
        if error.status == 'missing_prediction':
            self.missing += 1
        elif error.status == 'empty_prediction':
            self.empty += 1
        elif value is not None:
            self.compared += 1
            self.within += value <= radius
            self.outside += value > radius
            self.maximum = value if self.maximum is None else max(self.maximum, value)

    def finish(self) -> ContactErrorSummary:
        return ContactErrorSummary(self.compared+self.missing+self.empty, self.compared,
                                   self.missing, self.empty, self.within, self.outside,
                                   self.maximum)


def summarize_contact_errors(
    errors: Iterable[tuple[str, ContactMaskError]], *, radius_px: int,
) -> tuple[ContactErrorSummary, dict[str, ContactErrorSummary]]:
    """One pass over eligible reference opportunities, including omissions.

    Supply one result per predeclared reference and an independently assigned
    group. The caller must enforce alignment, uniqueness and group separation.
    The chosen radius is diagnostic, not an accepted operating threshold.
    No confidence interval or physical bound is inferred from sample maxima.
    """
    if type(radius_px) is not int or not 0 <= radius_px <= 32:
        raise ValueError('Invalid diagnostic radius')
    total = _Counts()
    groups: dict[str, _Counts] = {}
    for group, error in errors:
        if type(group) is not str or not group or type(error) is not ContactMaskError:
            raise ValueError('Expected a group and contact comparison')
        if group not in groups:
            groups[group] = _Counts()
        groups[group].add(error, radius_px)
        total.add(error, radius_px)
    if not groups:
        raise ValueError('Expected at least one independent reference opportunity')
    return total.finish(), {group: counts.finish() for group, counts in groups.items()}
