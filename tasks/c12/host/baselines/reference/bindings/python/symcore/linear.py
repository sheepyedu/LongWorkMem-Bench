import _algebra as native
from _symcore import Integer


class Ratio:
    def __init__(self, numerator, denominator):
        self.numerator = numerator
        self.denominator = denominator

    def as_numer_denom(self):
        return self.numerator, self.denominator

    def subs(self, *args):
        n, d = (v.subs(*args) for v in self.as_numer_denom())
        try:
            return n / d
        except ValueError:
            return Ratio(n, d)


native.set_ratio(Ratio)


class Poly:
    def __init__(self, expr, *generators, domain=None):
        self.expr = Integer(expr) if isinstance(expr, int) else expr
        self.generators = generators
        self.domain = domain

    def as_expr(self):
        return self.expr

    def rem(self, other):
        return Poly(native.divrem(self.expr, other.expr)[1], *self.generators, domain=self.domain)

    def quo(self, other):
        return Poly(native.divrem(self.expr, other.expr)[0], *self.generators, domain=self.domain)

    def terms(self):
        return native.terms(self.expr, self.generators)


class Characteristic:
    def __init__(self, coefficients):
        self.coefficients = coefficients

    def all_coeffs(self):
        return list(self.coefficients)


class Matrix:
    def __init__(self, rows):
        self.data = native.matrix(rows)

    @classmethod
    def _wrap(cls, data):
        result = cls.__new__(cls)
        result.data = data
        return result

    @property
    def shape(self):
        return native.op(self.data, "shape")

    @property
    def rows(self):
        return self.shape[0]

    @property
    def cols(self):
        return self.shape[1]

    @property
    def T(self):
        return self._wrap(native.op(self.data, "T"))

    def __getitem__(self, pos):
        return native.entry(self.data, *pos)

    def __iter__(self):
        rows, cols = self.shape
        return (self[i, j] for i in range(rows) for j in range(cols))

    def __mul__(self, other):
        return self._wrap(native.op(self.data, "product", other.data))

    def copy(self):
        return self._wrap(native.op(self.data, "copy"))

    def row_swap(self, i, j):
        native.op(self.data, "swap", (i, j))

    @classmethod
    def hstack(cls, *columns):
        if not columns:
            return cls([])
        if any(c.rows != columns[0].rows for c in columns):
            raise ValueError("unequal matrix heights")
        return cls([[c[i, j] for c in columns for j in range(c.cols)] for i in range(columns[0].rows)])

    def det(self, method="bareiss"):
        return native.op(self.data, "det")

    def inv(self):
        return self._wrap(native.op(self.data, "inv"))

    def rref(self):
        reduced, pivots = native.op(self.data, "rref")
        return self._wrap(reduced), pivots

    def LUdecomposition(self):
        lower, upper, swaps = native.op(self.data, "lu")
        return self._wrap(lower), self._wrap(upper), swaps

    def charpoly(self):
        return Characteristic(native.op(self.data, "charpoly"))

    def nullspace(self):
        return [self._wrap(v) for v in native.op(self.data, "nullspace")]
