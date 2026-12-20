"""Sensitivity of the existing offline material certificate, not error estimation."""

from dataclasses import dataclass
from typing import Literal

from .offline_material_support import material_support
from .offline_motion_envelope import _MAX_UM, _NS, MotionSample


@dataclass(frozen=True, slots=True)
class ObservationMargins:
    status: Literal["bounded", "unobserved", "inconsistent"]
    direction: Literal[-1, 1] | None = None
    joint_loss_um: int | None = None
    individual_loss_um: tuple[int | None, ...] = ()


def observation_margins(
    normal: tuple[MotionSample, ...],
    tangent: tuple[MotionSample, ...],
    *,
    segment_um: tuple[int, int],
    normal_speed_um_s: int,
    tangent_speed_um_s: int,
    max_gap_ns: int,
    radii_um: tuple[int, int],
    limit_um: int,
) -> ObservationMargins:
    """First integer widening that loses a previously certified direction.

    Expand both coordinate bands symmetrically by the same amount, either
    at all rows or only at one row (input order). Keep times, speeds, segment
    and material radii fixed. None means no loss through the inclusive limit
    when direction is present. Without a baseline certificate no search is
    made. Individual margins cannot be spent simultaneously. O(n) time/space.
    """
    if type(limit_um) is not int or not 0 <= limit_um <= _MAX_UM:
        raise ValueError("Invalid widening limit")
    base = material_support(
        normal, tangent, segment_um=segment_um, normal_speed_um_s=normal_speed_um_s,
        tangent_speed_um_s=tangent_speed_um_s, max_gap_ns=max_gap_ns, radii_um=radii_um,
    )
    if base.forced_direction is None:
        return ObservationMargins(base.status)
    for axis in (normal, tangent):
        for row in axis:
            assert row.bounds_um is not None
            if max(map(abs, row.bounds_um)) + limit_um > _MAX_UM:
                raise ValueError("Widening exceeds motion range")

    rx, ry = radii_um
    vx, vy = normal_speed_um_s, tangent_speed_um_s
    times = [row.timestamp_ns for row in normal]
    n = len(times)
    loss = [limit_um + 1] * n
    for i in (0, n-1):
        bounds = normal[i].bounds_um
        assert bounds is not None
        loss[i] = min(map(abs, bounds)) - rx
    joint = min(loss[0], loss[-1])

    normal_distances = []
    for row in normal:
        assert row.bounds_um is not None
        lo, hi = row.bounds_um
        normal_distances.append(max(0, lo-rx, -rx-hi))

    # The normal target is inevitable by continuity. At zero tangent
    # speed, reaching a closed exterior requires every row to admit it.
    for sign, edge in ((-1, segment_um[0]+ry), (1, segment_um[1]-ry)):
        distances = []
        for row in tangent:
            assert row.bounds_um is not None
            lo, hi = row.bounds_um
            distances.append(max(0, lo-edge if sign < 0 else edge-hi))
        if vy == 0:
            joint = min(joint, max(distances))
            blockers = [i for i, d in enumerate(distances) if d]
            if len(blockers) == 1:
                i = blockers[0]
                loss[i] = min(loss[i], distances[i])
            continue

        # A forced change of side implies vx > 0. Scale time by vx*vy.
        # Each past row imposes a lower time bound, each future row an
        # upper one (stored negated). Widening subtracts step*delta.
        scale = vx * vy
        steps = (_NS * vy, _NS * vx)
        def sweep(indices: range, orientation: int):
            # Two largest per axis suffice: after relaxing one row the
            # largest unchanged constraint is still represented.
            best = [[], []]
            for i in indices:
                origin = orientation * times[i] * scale
                for axis, d in enumerate((normal_distances[i], distances[i])):
                    top = best[axis]
                    top.append((origin + steps[axis]*d, steps[axis], i))
                    top.sort(reverse=True)
                    del top[2:]
                # The gap boundary itself never moves.
                yield [(origin, 0, None), *best[0], *best[1]]

        future = list(sweep(range(n-1, 0, -1), -1))
        for past in sweep(range(n-1), 1):
            # The gap admits an unsafe contact iff every lower <= every
            # upper. One row must repair ALL initially violated pairs.
            needed = 0
            candidates = None
            upcoming = future.pop()
            for lower, ls, li in past:
                for neg_upper, us, ui in upcoming:
                    excess = lower + neg_upper
                    if excess <= 0:
                        continue
                    needed = max(needed, (excess + ls + us - 1) // (ls + us))
                    if candidates is not None and not candidates:
                        continue
                    repair = {}
                    for index, step in ((li, ls), (ui, us)):
                        if index is not None and (candidates is None or index in candidates):
                            previous = 0 if candidates is None else candidates[index]
                            repair[index] = max(previous, (excess + step - 1) // step)
                    candidates = repair
            joint = min(joint, needed)
            assert candidates is not None
            for i, amount in candidates.items():
                loss[i] = min(loss[i], amount)

    return ObservationMargins(
        base.status, base.forced_direction, joint if joint <= limit_um else None,
        tuple(d if d <= limit_um else None for d in loss),
    )
