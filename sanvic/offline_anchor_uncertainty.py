"""Exact conditional componentwise uncertainty for small anchor systems."""

from fractions import Fraction


Matrix = tuple[tuple[Fraction, ...], ...]
Vector = tuple[Fraction, ...]


def _solve_pair(matrix: Matrix, first: Vector, second: Vector) -> tuple[Vector, Vector]:
    n = len(matrix)
    rows = [list(row) + [first[i], second[i]] for i, row in enumerate(matrix)]
    for i in range(n):
        pivot = next((j for j in range(i, n) if rows[j][i]), None)
        if pivot is None:
            raise ValueError('Uncertifiable anchor perturbation')
        rows[i], rows[pivot] = rows[pivot], rows[i]
        v = rows[i][i]
        rows[i] = [x/v for x in rows[i]]
        for j in range(n):
            if i != j and (v := rows[j][i]):
                rows[j] = [x-v*y for x, y in zip(rows[j], rows[i], strict=True)]
    return tuple(row[n] for row in rows), tuple(row[n+1] for row in rows)


def componentwise_radius(inverse: Matrix, uncertainty: Matrix, nominal: Vector) -> Vector:
    """Bound every solution of (A+D)x=b, given A^-1, x0 and |D|<=E.

    Inputs are exact rational values from a nominal invertible anchor system;
    E is entrywise nonnegative and b is fixed. The caller establishes those
    premises. B=|A^-1|E; a positive witness w with (I-B)w=1 proves rho(B)<1.
    Then |x-x0| <= (I-B)^-1 B|x0|. No physical or statistical certification.
    The fixed-size solve avoids the pessimistic uniform row-sum test.
    """
    n = len(nominal)
    if (type(nominal) is not tuple or not 1 <= n <= 8
            or any(type(v) is not Fraction for v in nominal)):
        raise ValueError('Invalid nominal anchor system')
    for matrix in (inverse, uncertainty):
        if (type(matrix) is not tuple or len(matrix) != n
                or any(type(row) is not tuple or len(row) != n
                       or any(type(v) is not Fraction for v in row) for row in matrix)):
            raise ValueError('Invalid exact anchor matrix')
    if any(v < 0 for row in uncertainty for v in row):
        raise ValueError('Negative anchor uncertainty')
    zero = Fraction(0)
    b = tuple(tuple(sum((abs(inverse[i][k])*uncertainty[k][j] for k in range(n)), zero)
                    for j in range(n)) for i in range(n))
    m = tuple(tuple(Fraction(i == j)-b[i][j] for j in range(n)) for i in range(n))
    z = tuple(sum((v*abs(x) for v, x in zip(row, nominal, strict=True)), zero) for row in b)
    witness, radius = _solve_pair(m, (Fraction(1),)*n, z)
    if min(witness) <= 0 or min(radius) < 0:
        raise ValueError('Uncertifiable anchor perturbation')
    return radius
