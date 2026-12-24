"""libm functions with C's errno reporting."""
import math

from . import state as S

EDOM_MSG = "Numerical argument out of domain"
ERANGE_MSG = "Numerical result out of range"
EDOM, ERANGE = 33, 34


def strerror(code):
    return {EDOM: EDOM_MSG, ERANGE: ERANGE_MSG}.get(code, "Unknown error %d" % code)


def _domain():
    S.errno = EDOM
    return math.nan


def _range(value=math.inf):
    S.errno = ERANGE
    return value


def cdiv(a, b):
    """IEEE division (C semantics: no ZeroDivisionError)."""
    if b != 0:
        return a / b
    if a != a:
        return a
    if a == 0:
        return b if b != b else -math.nan      # x86 default NaN is negative
    return math.copysign(math.inf, a) * math.copysign(1.0, b)


def cpow(x, y):
    try:
        r = math.pow(x, y)
    except OverflowError:
        odd = y == math.floor(y) and math.fmod(y, 2) != 0
        return _range(-math.inf if x < 0 and odd else math.inf)
    except ValueError:
        if x == 0:          # pole error
            odd = y == math.floor(y) and math.fmod(y, 2) != 0
            return _range(math.copysign(math.inf, x) if odd else math.inf)
        return _domain()
    if r == 0 and x != 0 and math.isfinite(x) and math.isfinite(y):
        S.errno = ERANGE
    return r


def _log(fn):
    def wrapper(x):
        if x == 0:
            return _range(-math.inf)
        if x < 0:
            return _domain()
        return fn(x)
    return wrapper


c_log, c_log10, c_log2 = _log(math.log), _log(math.log10), _log(math.log2)


def _guard(fn, overflow=None):
    def wrapper(x):
        try:
            return fn(x)
        except ValueError:
            return _domain()
        except OverflowError:
            return _range(overflow(x) if overflow else math.inf)
    return wrapper


def _signed(x):
    return math.copysign(math.inf, x)


def c_exp(x):
    try:
        r = math.exp(x)
    except OverflowError:
        return _range()
    if r == 0 and math.isfinite(x):
        S.errno = ERANGE
    return r


c_sin = _guard(math.sin)
c_cos = _guard(math.cos)
c_tan = _guard(math.tan)
c_asin = _guard(math.asin)
c_acos = _guard(math.acos)
c_atan = math.atan
c_sinh = _guard(math.sinh, _signed)
c_cosh = _guard(math.cosh)
c_tanh = math.tanh
c_asinh = math.asinh
c_acosh = _guard(math.acosh)


def c_atanh(x):
    if x == 1 or x == -1:
        return _range(math.copysign(math.inf, x))
    return _guard(math.atanh)(x)


c_erf = math.erf
c_erfc = math.erfc


def c_tgamma(x):
    if x == 0:
        return _range(math.copysign(math.inf, x))
    try:
        r = math.gamma(x)
    except ValueError:
        return _domain()
    except OverflowError:
        return _range()
    if r == 0:
        S.errno = ERANGE
    return r


def c_lgamma(x):
    try:
        return math.lgamma(x)
    except ValueError:      # pole at zero and the negative integers
        return _range()
    except OverflowError:
        return _range()


def _keepsign(fn):
    def wrapper(x):
        if not math.isfinite(x):
            return x
        return math.copysign(float(fn(x)), x)
    return wrapper


def _round_half_away(x):
    a = abs(x)
    f = math.floor(a)
    if a - f >= 0.5:
        f += 1
    return math.copysign(float(f), x)


def c_round(x):
    return _round_half_away(x) if math.isfinite(x) else x


c_floor = _keepsign(math.floor)
c_ceil = _keepsign(math.ceil)


def c_factorial(x):
    return c_tgamma(x + 1)


def csch(x):
    return cdiv(1.0, c_sinh(x))


def sech(x):
    return cdiv(1.0, c_cosh(x))


def coth(x):
    return cdiv(1.0, c_tanh(x))


def acsch(x):
    xinv = cdiv(1.0, x)
    return c_log(xinv + math.sqrt(xinv * xinv + 1.0))


def asech(x):
    xinv = cdiv(1.0, x)
    t = xinv * xinv - 1.0
    return c_log(xinv + math.sqrt(t)) if t >= 0 else _domain()


def acoth(x):
    return c_log(x + 1.0) / 2 - c_log(x - 1.0) / 2


def cot(x):
    return cdiv(c_cos(x), c_sin(x))


def secant(x):
    return cdiv(1.0, c_cos(x))


def csc(x):
    return cdiv(1.0, c_sin(x))


def acot(x):
    return c_atan(cdiv(1, x))


def asecant(x):
    return c_acos(cdiv(1, x))


def acsc(x):
    return c_asin(cdiv(1, x))


DIMENSIONLESS, ANGLEIN, ANGLEOUT, NATURAL = range(4)

REALFUNCTIONS = {
    "sin": (c_sin, ANGLEIN), "cos": (c_cos, ANGLEIN), "tan": (c_tan, ANGLEIN),
    "secant": (secant, ANGLEIN), "csc": (csc, ANGLEIN), "cot": (cot, ANGLEIN),
    "ln": (c_log, DIMENSIONLESS), "log": (c_log10, DIMENSIONLESS),
    "exp": (c_exp, DIMENSIONLESS),
    "acos": (c_acos, ANGLEOUT), "atan": (c_atan, ANGLEOUT),
    "asin": (c_asin, ANGLEOUT), "asecant": (asecant, ANGLEOUT),
    "acot": (acot, ANGLEOUT), "acsc": (acsc, ANGLEOUT),
}
for _name, _fn in (("sinh", c_sinh), ("cosh", c_cosh), ("tanh", c_tanh),
                   ("asinh", c_asinh), ("acosh", c_acosh), ("atanh", c_atanh),
                   ("csch", csch), ("sech", sech), ("coth", coth),
                   ("acsch", acsch), ("asech", asech), ("acoth", acoth),
                   ("round", c_round), ("floor", c_floor), ("ceil", c_ceil),
                   ("erf", c_erf), ("erfc", c_erfc), ("Gamma", c_tgamma),
                   ("lnGamma", c_lgamma)):
    REALFUNCTIONS[_name] = (_fn, DIMENSIONLESS)
REALFUNCTIONS["factorial"] = (c_factorial, NATURAL)
