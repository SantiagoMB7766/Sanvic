"""Conservative metric projection of externally established plane extrema."""

from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite, nextafter

from .offline_physical_decision import FootprintEnvelope


Rect = tuple[float, float, float, float]


def _ratio(value: float) -> Fraction:
    if type(value) not in (int, float):
        raise ValueError('Invalid projection number')
    try:
        finite = isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError('Invalid projection number')
    return Fraction(value)


def _rect(rect: Rect) -> tuple[Fraction, ...]:
    if type(rect) is not tuple or len(rect) != 4:
        raise ValueError('Invalid plane rectangle')
    x0, y0, x1, y1 = map(_ratio, rect)
    if not 0 <= x0 <= x1 or not 0 <= y0 <= y1:
        raise ValueError('Invalid plane rectangle')
    return x0, y0, x1, y1


def _corners(rect: tuple[Fraction, ...]):
    x0, y0, x1, y1 = rect
    return ((x0, y0), (x0, y1), (x1, y0), (x1, y1))


def _outward(value: Fraction, *, lower: bool) -> float:
    result = float(value)
    if (lower and Fraction(result) > value) or (not lower and Fraction(result) < value):
        result = nextafter(result, -float('inf') if lower else float('inf'))
    if not isfinite(result):
        raise ValueError('Unrepresentable metric bound')
    return result


@dataclass(frozen=True, slots=True)
class PlaneProjection:
    """Signed metric distance (a*x+b*y+c)/(d*x+e*y+f), in millimetres.

    Parameters and a uniform absolute error bound must come from an external
    calibrated plane and remain valid throughout the declared pixel domain.
    No fitting, certification, silhouette mapping, or statistical calibration.
    The denominator must be positive everywhere in the closed domain.
    """

    coefficients: tuple[float, float, float, float, float, float]
    domain: Rect
    error_mm: float
    _coeff: tuple[int, ...] = field(init=False, repr=False)
    _domain: tuple[Fraction, ...] = field(init=False, repr=False)
    _error: Fraction = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if type(self.coefficients) is not tuple or len(self.coefficients) != 6:
            raise ValueError('Invalid projection coefficients')
        coeff = tuple(map(_ratio, self.coefficients))
        domain = _rect(self.domain)
        error = _ratio(self.error_mm)
        if error < 0 or domain[0] == domain[2] or domain[1] == domain[3]:
            raise ValueError('Invalid projection domain or error')
        d, e, f = coeff[3:]
        if any(d*x + e*y + f <= 0 for x, y in _corners(domain)):
            raise ValueError('Projection pole or nonpositive denominator')
        # int/float inputs are dyadic rationals, so their denominators divide
        # the largest denominator. A common positive scale cancels in P/Q.
        scale = max(v.denominator for v in coeff)
        scaled = tuple(v.numerator * (scale // v.denominator) for v in coeff)
        object.__setattr__(self, '_coeff', scaled)
        object.__setattr__(self, '_domain', domain)
        object.__setattr__(self, '_error', error)

    def project_interval(self, rect: Rect) -> tuple[float, float] | None:
        """Exact corner extrema for a linear-fractional function, then widen.

        Return None outside the calibrated domain; no extrapolation/clipping.
        Rational operations interpret stored binary floats exactly. Outward
        conversion and the external error bound preserve interval containment.
        """
        return self._project_region(_rect(rect))

    def project_resized_interval(
        self, rect: Rect, *, native_size: tuple[int, int],
        resized_size: tuple[int, int],
    ) -> tuple[float, float] | None:
        """Project a rectangle in a downsampled, already oriented view.

        Sizes are (width, height). Pixel centres follow
        native = (resized + 1/2) * native_size / resized_size - 1/2.
        This only changes coordinates; the original external metric bound
        still applies. The caller must bound localization/interpolation
        error in rect and establish the physical validity of the scene.
        """
        grid = self._resize_grid(native_size, resized_size)
        return self._project_resized_region(rect, grid)

    @staticmethod
    def _resize_grid(
        native_size: tuple[int, int], resized_size: tuple[int, int],
    ) -> tuple[int, int, Fraction, Fraction, Fraction, Fraction]:
        for size in (native_size, resized_size):
            if (type(size) is not tuple or len(size) != 2
                    or any(type(v) is not int or not 1 <= v <= 1_000_000 for v in size)):
                raise ValueError('Invalid pixel grid size')
        nw, nh = native_size
        rw, rh = resized_size
        if rw > nw or rh > nh:
            raise ValueError('Expected downsampled pixel grid')
        sx, sy = Fraction(nw, rw), Fraction(nh, rh)
        return rw, rh, sx, sy, (sx - 1) / 2, (sy - 1) / 2

    def _project_resized_region(
        self, rect: Rect, grid: tuple[int, int, Fraction, Fraction, Fraction, Fraction],
    ) -> tuple[float, float] | None:
        rw, rh, sx, sy, ox, oy = grid
        x0, y0, x1, y1 = _rect(rect)
        if x1 > rw - 1 or y1 > rh - 1:
            return None
        return self._project_region((
            sx*x0 + ox, sy*y0 + oy, sx*x1 + ox, sy*y1 + oy,
        ))

    def footprint_from_resized_extrema(
        self, lower: Rect, upper: Rect, *, native_size: tuple[int, int],
        resized_size: tuple[int, int],
    ) -> FootprintEnvelope | None:
        """Map two independently established plane extrema from one reduced view.

        Validate the common pixel grid once and use exact coordinate conversion
        for both regions. This does not establish support, localization error,
        or identity. Abstain on extrapolation or uncertain signed order.
        """
        grid = self._resize_grid(native_size, resized_size)
        lo = self._project_resized_region(lower, grid)
        hi = self._project_resized_region(upper, grid)
        return self._footprint(lo, hi)

    def _project_region(self, region: tuple[Fraction, ...]) -> tuple[float, float] | None:
        x0, y0, x1, y1 = region
        u0, v0, u1, v1 = self._domain
        if not (u0 <= x0 <= x1 <= u1 and v0 <= y0 <= y1 <= v1):
            return None
        a, b, c, d, e, f = self._coeff
        # Clear the pixel-coordinate denominators before evaluating each
        # ratio. Only the final four quotients need Fraction normalization.
        values = []
        for x, y in _corners(region):
            sx = x.numerator * y.denominator
            sy = y.numerator * x.denominator
            unit = x.denominator * y.denominator
            values.append(Fraction(a*sx+b*sy+c*unit, d*sx+e*sy+f*unit))
        try:
            return (_outward(min(values)-self._error, lower=True),
                    _outward(max(values)+self._error, lower=False))
        except (OverflowError, ValueError):
            return None

    def footprint_from_extrema(self, lower: Rect, upper: Rect) -> FootprintEnvelope | None:
        """Map independently localized physical min/max extrema, not a box.

        Each region must contain the corresponding actual extremum on the
        support plane. This function does not verify that evidence. If their
        signed order is not guaranteed, abstain instead of swapping endpoints.
        """
        lo = self.project_interval(lower)
        hi = self.project_interval(upper)
        return self._footprint(lo, hi)


    def footprint_from_contact_witnesses(
        self, witnesses: tuple[Rect, ...], diameter_upper_mm: float,
    ) -> FootprintEnvelope | None:
        """Bound extrema using actual contact witnesses, not necessarily extrema.

        Each region must contain a corroborated point of the same connected
        physical footprint on the plane. An externally established upper bound
        on its Euclidean diameter bounds signed distances along a unit normal.
        Neither a nominal bottle diameter nor a visual rim proves this premise.
        Regions use native oriented pixels. No extrapolation or clipping.
        """
        diameter = _ratio(diameter_upper_mm)
        if (not 0 < diameter <= 1_000_000 or type(witnesses) is not tuple
                or not 1 <= len(witnesses) <= 16):
            raise ValueError('Invalid physical contact witness profile')
        intervals = tuple(self.project_interval(rect) for rect in witnesses)
        if any(interval is None for interval in intervals):
            return None
        bounds = tuple((Fraction(lo), Fraction(hi)) for lo, hi in intervals)
        # Every contact point is within diameter of every witness along the
        # unit normal. Each witness also bounds the corresponding true extremum.
        b = min(hi for _, hi in bounds)
        c = max(lo for lo, _ in bounds)
        a, d = c-diameter, b+diameter
        if c-b > diameter:
            return None
        try:
            return FootprintEnvelope(
                _outward(a, lower=True), _outward(b, lower=False),
                _outward(c, lower=True), _outward(d, lower=False),
            )
        except (OverflowError, ValueError):
            return None

    def footprint_from_outer_region(
        self, outer: Rect, witnesses: tuple[Rect, ...], *,
        diameter_upper_mm: float | None = None,
    ) -> FootprintEnvelope | None:
        """Combine a certified outer enclosure with corroborated contact points.

        Outer encloses every projected support point, including invisible ones;
        it is not assumed to be occupied. All regions use native image pixels.
        The caller separately verifies nonempty support, connected projection,
        continuity, calibration and the enclosure. No diameter is inferred.
        Without witnesses only a strictly separated side is admissible.
        """
        if type(witnesses) is not tuple or len(witnesses) > 16:
            raise ValueError('Invalid outer contact witness profile')
        diameter = None if diameter_upper_mm is None else _ratio(diameter_upper_mm)
        if diameter is not None and not 0 < diameter <= 1_000_000:
            raise ValueError('Invalid physical diameter')
        box = _rect(outer)
        enclosure = self._project_region(box)
        if enclosure is None:
            return None
        a, d = map(Fraction, enclosure)
        if not witnesses:
            if a <= 0 <= d:
                return None
            return FootprintEnvelope(enclosure[0], enclosure[1], enclosure[0], enclosure[1])

        b, c = d, a
        u0, v0, u1, v1 = self._domain
        for witness in witnesses:
            x0, y0, x1, y1 = _rect(witness)
            if not (u0 <= x0 <= x1 <= u1 and v0 <= y0 <= y1 <= v1):
                return None
            # The actual point must belong to both independently justified
            # regions. Their intersection is evidence fusion, not extrapolation.
            overlap = (max(box[0], x0), max(box[1], y0),
                       min(box[2], x1), min(box[3], y1))
            if overlap[0] > overlap[2] or overlap[1] > overlap[3]:
                return None
            interval = self._project_region(overlap)
            if interval is None:
                return None
            lo, hi = map(Fraction, interval)
            b, c = min(b, hi), max(c, lo)
        if diameter is not None:
            if c-b > diameter:
                return None
            a, d = max(a, c-diameter), min(d, b+diameter)
        try:
            return FootprintEnvelope(
                _outward(a, lower=True), _outward(b, lower=False),
                _outward(c, lower=True), _outward(d, lower=False),
            )
        except (OverflowError, ValueError):
            return None

    @staticmethod
    def _footprint(
        lo: tuple[float, float] | None, hi: tuple[float, float] | None,
    ) -> FootprintEnvelope | None:
        if lo is None or hi is None or lo[1] > hi[0]:
            return None
        return FootprintEnvelope(lo[0], lo[1], hi[0], hi[1])


def nominal_strip_coefficients(
    corners: tuple[tuple[float, float], ...], width_mm: float, domain: Rect,
) -> tuple[float, float, float, float, float, float]:
    """Fit nominal transverse distance to four ordered strip intersections.

    Corners: left/top, right/top, right/bottom, left/bottom. Both strip
    edges and the two transverse lines must be coplanar parallel pairs in
    the physical scene; they need not be orthogonal. Width is perpendicular
    distance between the strip edges. The unknown longitudinal spacing is
    an arbitrary auxiliary unit, not a tile measurement. This is a fit,
    not verified calibration. A separate error bound for PlaneProjection
    must include measurement, distortion, model and coefficient rounding.
    Reject singular geometry or a projective pole anywhere in domain.
    """
    region = _rect(domain)
    u0, v0, u1, v1 = region
    width = _ratio(width_mm)
    if (not 1 <= width <= 1_000_000 or u0 == u1 or v0 == v1
            or max(region) > 1_000_000 or type(corners) is not tuple or len(corners) != 4):
        raise ValueError('Invalid strip calibration input')
    points = []
    for point in corners:
        if type(point) is not tuple or len(point) != 2:
            raise ValueError('Invalid strip intersection')
        x, y = map(_ratio, point)
        if not (u0 <= x <= u1 and v0 <= y <= v1):
            raise ValueError('Intersection outside domain')
        points.append((x, y))
    turns = []
    for i in range(4):
        x, y = points[i]
        a, b = points[(i+1) % 4]
        c, d = points[(i+2) % 4]
        turns.append((a-x)*(d-b)-(b-y)*(c-a))
    if not (all(t > 0 for t in turns) or all(t < 0 for t in turns)):
        raise ValueError('Strip intersections must form an ordered convex quadrilateral')

    # Homography with h33=1: eight equations in eight unknowns. Solve once
    # per proposed calibration, not per frame. Use exact input rationals.
    zero = Fraction(0)
    one = Fraction(1)
    half = width / 2
    targets = ((-half, zero), (half, zero), (half, one), (-half, one))
    matrix = []
    for (x, y), (s, t) in zip(points, targets, strict=True):
        matrix.append([x, y, one, zero, zero, zero, -s*x, -s*y, s])
        matrix.append([zero, zero, zero, x, y, one, -t*x, -t*y, t])
    for i in range(8):
        pivot = next((j for j in range(i, 8) if matrix[j][i]), None)
        if pivot is None:
            raise ValueError('Singular strip calibration')
        matrix[i], matrix[pivot] = matrix[pivot], matrix[i]
        divisor = matrix[i][i]
        matrix[i] = [v/divisor for v in matrix[i]]
        for j in range(8):
            if j != i and (factor := matrix[j][i]):
                matrix[j] = [v-factor*w for v, w in zip(matrix[j], matrix[i], strict=True)]
    a, b, c, _, _, _, d, e = (row[-1] for row in matrix)
    denominators = [d*x+e*y+1 for x, y in _corners(region)]
    if all(v < 0 for v in denominators):
        a, b, c, d, e, one = -a, -b, -c, -d, -e, -one
    elif not all(v > 0 for v in denominators):
        raise ValueError('Strip calibration pole in domain')
    try:
        coeff = tuple(float(v) for v in (a, b, c, d, e, one))
    except OverflowError as error:
        raise ValueError('Unrepresentable strip calibration') from error
    exact = tuple(map(_ratio, coeff))
    if any(exact[3]*x+exact[4]*y+exact[5] <= 0 for x, y in _corners(region)):
        raise ValueError('Rounded strip calibration pole in domain')
    # Reject a fit whose rounded coefficients no longer represent the anchors.
    a, b, c, d, e, f = exact
    for (x, y), (target, _) in zip(points, targets, strict=True):
        residual = abs((a*x+b*y+c)/(d*x+e*y+f)-target)
        if residual > width / 1_000_000_000:
            raise ValueError('Rounded strip calibration loses anchor fit')
    return coeff
