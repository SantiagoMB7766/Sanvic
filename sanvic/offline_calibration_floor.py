"""Finite-anchor consistency check. No fitting of camera uncertainty or admission."""

from dataclasses import dataclass
from fractions import Fraction
from math import gcd
from typing import Literal

# Recorded millipixels and nominal micrometres, all in one oriented view.
Anchor = tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class CalibrationWitness:
    """One exact map, or multipliers proving impossibility, or neither (unknown)."""

    matrix: tuple[Fraction, ...] = ()
    contradiction: tuple[Fraction, ...] = ()


def _constraints(anchors, error):
    # Rows represent b + a.u >= 0. Normalize h33=1 (positive depth
    # at image origin). Necessary even before checking depth and rank.
    for x, y, X, Y in anchors:
        for i, target in enumerate((X, Y)):
            for sign in (1, -1):
                q = error - sign*target
                row = [0]*8
                row[3*i:3*i+3] = [sign*x, sign*y, sign]
                row[6:] = [q*x, q*y]
                yield (q, *row)


def _feasibility(rows):
    # Dual simplex with zero objective. Each unrestricted coefficient
    # is the difference of two nonnegative variables. The dictionary
    # stores basic = constant + sum(coefficient * nonbasic).
    free = list(range(16))
    basic = list(range(16, 16+len(rows)))
    # Store each row with its own positive denominator. Reduce once
    # per elimination instead of normalizing every scalar operation.
    table = [[b, *a, *(-v for v in a)] for b, *a in rows]
    denominators = [1]*len(rows)
    for _ in range(512):
        # Bland's rule, with an explicit work cap for degenerate inputs.
        i = min((k for k, row in enumerate(table) if row[0] < 0),
                key=basic.__getitem__, default=None)
        if i is None:
            values = [Fraction(0)]*16
            for key, row, den in zip(basic, table, denominators, strict=True):
                if key < 16:
                    values[key] = Fraction(row[0], den)
            return tuple(values[k]-values[k+8] for k in range(8)), ()
        row = table[i]
        j = min((k for k in range(16) if row[k+1] > 0),
                key=free.__getitem__, default=None)
        if j is None:
            weights = [Fraction(0)]*len(rows)
            if basic[i] >= 16:
                weights[basic[i]-16] = Fraction(denominators[i])
            for key, coeff in zip(free, row[1:], strict=True):
                if key >= 16:
                    weights[key-16] = Fraction(-coeff)
            return (), tuple(weights)
        basic[i], free[j] = free[j], basic[i]
        pivot = row[j+1]
        updated = [-v for v in row]
        updated[j+1] = denominators[i]
        denominators[i] = pivot
        table[i] = updated
        for k, other in enumerate(table):
            factor = other[j+1]
            if k != i and factor:
                other[j+1] = 0
                combined = [v*pivot + factor*w for v, w in zip(other, updated, strict=True)]
                den = denominators[k]*pivot
                common = gcd(den, *combined)
                table[k] = [v//common for v in combined]
                denominators[k] = den//common
    return (), ()


def calibration_witness(
    anchors: tuple[Anchor, ...], *, image_max_mpx: tuple[int, int], error_um: int,
    axis: Literal["x", "y"] | None = None,
) -> CalibrationWitness:
    """Test an inclusive, common per-coordinate tolerance on 4..16 anchors.

    Input centres are integer thousandths of pixels. Output maps those units
    to µm. The fixed rectangle starts at (0,0). A contradiction excludes all
    homographies with positive denominator there. A feasible witness only
    covers these recorded centres, never intermediate pixels or other frames.
    For a single axis, matrix contains six entries (one numerator and
    denominator). The two separate fits must not be used as one map.
    A degenerate joint candidate, a pole or budget exhaustion gives unknown.
    """
    if (type(image_max_mpx) is not tuple or len(image_max_mpx) != 2
            or any(type(v) is not int or not 1 <= v <= 10**8 for v in image_max_mpx)
            or type(error_um) is not int or not 0 <= error_um <= 10**9
            or type(anchors) is not tuple or not 4 <= len(anchors) <= 16):
        raise ValueError("Invalid domain, tolerance or anchor count")
    if axis is not None and (type(axis) is not str or axis not in ("x", "y")):
        raise ValueError("Invalid axis")
    width, height = image_max_mpx
    for point in anchors:
        if (type(point) is not tuple or len(point) != 4
                or any(type(v) is not int or abs(v) > 10**9 for v in point)
                or not 0 <= point[0] <= width or not 0 <= point[1] <= height):
            raise ValueError("Invalid anchor")
    rows = tuple(row for i, row in enumerate(_constraints(anchors, error_um))
                 if axis is None or ("x", "y")[(i//2) % 2] == axis)
    solution, proof = _feasibility(rows)
    if proof:
        totals = [sum(w*v for w, v in zip(proof, col, strict=True))
                  for col in zip(*rows, strict=True)]
        if min(proof) < 0 or totals[0] >= 0 or any(totals[1:]):
            raise ArithmeticError("Invalid contradiction")
        return CalibrationWitness(contradiction=proof)
    if solution:
        a, b, c, d, e, f, g, h = solution
        det = a*(e-f*h) - b*(d-f*g) + c*(d*h-e*g)
        if (axis is not None or det) and 1 + min(0, g*width) + min(0, h*height) > 0:
            for x, y, X, Y in anchors:
                depth = g*x+h*y+1
                if ((axis != "y" and abs((a*x+b*y+c)/depth-X) > error_um)
                        or (axis != "x" and abs((d*x+e*y+f)/depth-Y) > error_um)):
                    raise ArithmeticError("Invalid projection witness")
            numerators = {"x": (a, b, c), "y": (d, e, f), None: solution[:6]}
            return CalibrationWitness(matrix=(*numerators[axis], g, h, Fraction(1)))
    return CalibrationWitness()


def line_correction_mpx(centres: tuple[tuple[int, int], ...]) -> Fraction:
    """Smallest common L-infinity radius for a line to hit all centre boxes.

    Coordinates and result are in thousandths of an oriented pixel. Use a
    predeclared nominally collinear group. Neither spacing nor a homography
    is imposed. Separate groups need not admit the same corrected centres.
    """
    if (type(centres) is not tuple or not 3 <= len(centres) <= 16
            or any(type(p) is not tuple or len(p) != 2
                   or any(type(v) is not int or not 0 <= v <= 10**8 for v in p)
                   for p in centres)):
        raise ValueError("Invalid centre group")

    def radius(a: int, b: int) -> Fraction:
        values = [a*x+b*y for x, y in centres]
        return Fraction(max(values)-min(values), 2*(abs(a)+abs(b)))

    # On each edge of |a|+|b|=1 the projected range is piecewise
    # affine. Its minimum occurs at a vertex or a tie of two projections.
    best = min(radius(1, 0), radius(0, 1))
    for i, (x, y) in enumerate(centres):
        for u, v in centres[:i]:
            if (x, y) != (u, v):
                best = min(best, radius(y-v, u-x))
    return best


def image_calibration_witness(
    anchors: tuple[Anchor, ...], *, plane_max_um: tuple[int, int], error_mpx: int,
) -> CalibrationWitness:
    """Test a plane-to-image fit, retaining the original anchor field order.

    Nominal plane coordinates are treated as exact. The returned matrix
    maps micrometres to millipixels. Never invert a forward fit's tolerance.
    """
    if (type(anchors) is not tuple or not 4 <= len(anchors) <= 16
            or any(type(p) is not tuple or len(p) != 4
                   or any(type(v) is not int or not 0 <= v <= 10**8 for v in p)
                   for p in anchors)):
        raise ValueError("Invalid plane-to-image anchors")
    # The rational system is unit independent. Swap inputs and targets
    # together with the domain and output tolerance.
    return calibration_witness(
        tuple((X, Y, x, y) for x, y, X, Y in anchors),
        image_max_mpx=plane_max_um, error_um=error_mpx,
    )


def excludes_circle_or_line(
    centres: tuple[tuple[int, int], ...], *, error_mpx: int,
) -> bool:
    """Prove four closed pixel boxes cannot meet a common circle or line.

    Centres and per-axis radius are integer millipixels. False is inconclusive.
    This necessary condition for a straight row under one-parameter division
    distortion assumes isotropic pixel coordinates. It does not fit a lens.
    """
    if (type(centres) is not tuple or len(centres) != 4
            or any(type(p) is not tuple or len(p) != 2
                   or any(type(v) is not int or not 0 <= v <= 10**8 for v in p)
                   for p in centres)
            or type(error_mpx) is not int or not 0 <= error_mpx <= 10**8):
        raise ValueError("Invalid circle diagnostic")

    def controls(x):
        # Quadratic Bernstein controls of (t, t²) for x-r <= t <= x+r.
        lo, hi = x-error_mpx, x+error_mpx
        return ((lo, lo*lo), (x, lo*hi), (hi, hi*hi))

    def lifted(point):
        return tuple((x, y, xx+yy) for x, xx in controls(point[0])
                     for y, yy in controls(point[1]))

    # A circle or line lifts to a plane in (x,y,x²+y²). The oriented
    # volume is affine in each lifted point, so one strict sign on the
    # control net rules out zero everywhere, including the box edges.
    first, second, third = map(lifted, centres[:3])
    xs, ys = map(controls, centres[3])
    positive = None
    for x, y, z in first:
        for u, v, w in second:
            a, b, c = u-x, v-y, w-z
            for i, j, k in third:
                d, e, f = i-x, j-y, k-z
                nx, ny, nz = b*f-c*e, c*d-a*f, a*e-b*d
                origin = nx*x+ny*y+nz*z
                # Extremize the fourth dot product separately on each axis.
                vx = [nx*t+nz*q for t, q in xs]
                vy = [ny*t+nz*q for t, q in ys]
                low = min(vx)+min(vy)-origin
                high = max(vx)+max(vy)-origin
                if low <= 0 <= high or (positive is not None and positive != (low > 0)):
                    return False
                positive = low > 0
    return True
