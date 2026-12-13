"""Recover exact channel amplitudes from an ill-conditioned calibration matrix."""
MODULE = "matrices"


def check(s):
    h = s.Matrix([[s.Rational(1, 1+i+j) for j in range(7)] for i in range(7)])
    amplitude = s.Matrix([(-1)**i*(i+1) for i in range(7)])
    recovered = h.inv()*(h*amplitude)
    return h.det() != 0 and recovered == amplitude
