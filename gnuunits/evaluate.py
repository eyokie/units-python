"""Reduction of units to primitive units, powers, roots and nonlinear units."""
import math

from . import state as S
from .database import lookupunit, ignore_dimless
from .mathfns import cpow, cdiv
from .parser import parseunit
from .unit import (Unit, multunit, divunit, sortunit, cancelunit, expunit,
                   invertunit, compareunits, ignore_nothing)

MAXPRODUCTREDUCTIONS = 1000

_DIDREDUCTION, _NOREDUCTION, _REDUCTIONERROR, _CIRCULARDEF = 1, 2, 4, 8


def _reduceproduct(u, flip):
    product = u.den if flip else u.num
    result = _NOREDUCTION
    iterations = 0
    i = 0
    while i < len(product):
        while True:
            name = product[i]
            if not name:
                break
            iterations += 1
            if iterations > MAXPRODUCTREDUCTIONS:
                return _CIRCULARDEF
            definition = lookupunit(name, 1)
            if definition is None:
                if S.irreducible is None:
                    S.irreducible = name
                return _REDUCTIONERROR
            if S.PRIMITIVECHAR in definition:
                break
            result = _DIDREDUCTION
            product[i] = ""
            new, code, _, _ = parseunit(definition)
            if code:
                return _REDUCTIONERROR
            if (divunit if flip else multunit)(u, new):
                return _REDUCTIONERROR
        i += 1
    return result


def reduceunit(u):
    S.irreducible = None
    ret = _DIDREDUCTION
    while ret & _DIDREDUCTION:
        ret = _reduceproduct(u, False)
        if not ret & _REDUCTIONERROR:
            ret |= _reduceproduct(u, True)
        if ret & _REDUCTIONERROR:
            return S.E_UNKNOWNUNIT if S.irreducible is not None else S.E_REDUCE
        elif ret & _CIRCULARDEF:
            return S.E_CIRCULARDEF
    return 0


def completereduce(u):
    code = reduceunit(u)
    if code:
        return code
    sortunit(u)
    cancelunit(u)
    return 0


def unit2num(u):
    code = completereduce(u)
    if code:
        return code
    if compareunits(u, Unit(), ignore_nothing):
        return S.E_NOTANUMBER
    u.clear()
    return 0


def _unitdimless(u):
    if compareunits(u, Unit(), ignore_dimless):
        return False
    u.clear()
    return True


def _subunitroot(n, current, out):
    names = [x for x in current if x]
    pos = 0
    count = 0
    while pos < len(names):
        head = names[pos]
        while pos < len(names) and names[pos] == head:
            count += 1
            pos += 1
        if count % n != 0:
            # as in the original, the count carries over past dimensionless units
            if not ignore_dimless(head):
                return S.E_NOTROOT
        else:
            out.extend([head] * (count // n))
            count = 0
    return 0


def rootunit(u, n):
    code = completereduce(u)
    if code:
        return code
    if u.factor < 0:
        return S.E_NOTROOT
    out = Unit(cpow(u.factor, 1.0 / n))
    code = _subunitroot(n, u.num, out.num) or _subunitroot(n, u.den, out.den)
    if code:
        return code
    u.reset()
    return multunit(u, out)


def _float2rat(y):
    """Continued-fraction approximation; returns (is_rational, p, q)."""
    if not abs(y) < 2147483647:
        return False, 0, 1
    coef = []
    x = y
    while True:
        a = math.floor(x) if abs(x) < 2147483647 else -2147483648
        coef.append(a)
        fracpart = x - a
        if fracpart < .001 or len(coef) == 20:
            break
        x = 1 / fracpart
    p, q = 0, 1
    for a in reversed(coef[1:]):
        p, q = q, a * q + p
    p += q * coef[0]
    return q < S.MAXSUBUNITS and abs(p / q - y) < S.DBL_EPSILON, p, q


def unitpower(base, exponent):
    code = unit2num(exponent)
    if code == S.E_NOTANUMBER:
        return S.E_DIMEXPONENT
    if code:
        return code
    code = unit2num(base)
    if not code:
        base.factor = cpow(base.factor, exponent.factor)
        if S.errno:
            return S.E_FUNC
    elif code == S.E_NOTANUMBER:
        rational, p, q = _float2rat(exponent.factor)
        if not rational:
            if not _unitdimless(base):
                return S.E_IRRATIONAL_EXPONENT
            base.factor = cpow(base.factor, exponent.factor)
            if S.errno:
                return S.E_FUNC
        else:
            if q != 1:
                code = rootunit(base, q)
                if code == S.E_NOTROOT:
                    return S.E_BASE_NOTROOT
                if code:
                    return code
            code = expunit(base, abs(p))
            if code:
                return code
            if p < 0:
                invertunit(base)
    else:
        return code
    return 0


def addunit(a, b):
    code = completereduce(a) or completereduce(b)
    if code:
        return code
    if compareunits(a, b, ignore_nothing):
        return S.E_BADSUM
    a.factor += b.factor
    b.clear()
    return 0


def _interp(a, b, aval, bval, c):
    lam = cdiv(b - c, b - a)
    return lam * aval + (1 - lam) * bval


def _table_eval(args, func, inverse):
    if len(args) > 1:
        return S.E_TOOMANYARGS
    result, code, _, _ = parseunit(func.tableunit)
    if code:
        return S.E_BADFUNCDIMEN
    table = func.table
    arg = args[0]
    eps = S.DBL_EPSILON
    if inverse:
        code = divunit(arg, result)
        if code:
            return code
        code = unit2num(arg)
        if code == S.E_NOTANUMBER:
            return S.E_BADFUNCARG
        if code:
            return code
        value = arg.factor
        found = False
        d = 1 if table[-1][1] > table[0][1] else -1
        if d * value >= d * table[-1][1] and d * value < d * table[-1][1] + eps:
            value = table[-1][0]
            found = True
        if d * value <= d * table[0][1] and d * value > d * table[0][1] - eps:
            value = table[0][0]
            found = True
        if not found:
            for (x0, y0), (x1, y1) in zip(table, table[1:]):
                if d * y0 <= d * value and d * value <= d * y1:
                    value = _interp(y0, y1, x0, x1, value)
                    found = True
                    break
        if not found:
            return S.E_NOTINDOMAIN
        arg.clear()
        arg.factor = value
        return 0
    code = unit2num(arg)
    if code:
        return code
    value = arg.factor
    found = False
    if table[-1][0] <= value < table[-1][0] + eps:
        value = table[-1][1]
        found = True
    if value <= table[0][0] and value > table[0][0] - eps:
        value = table[0][1]
        found = True
    if not found:
        for (x0, y0), (x1, y1) in zip(table, table[1:]):
            if x0 <= value <= x1:
                value = _interp(x0, x1, y0, y1, value)
                found = True
                break
    if not found:
        return S.E_NOTINDOMAIN
    result.factor *= value
    arg.reset()
    multunit(arg, result)
    return 0


def evalfunc(args, func, inverse, allerrors):
    """Apply a nonlinear unit (or its inverse) to args[0] in place."""
    if func.table is not None:
        return _table_eval(args, func, inverse)
    if inverse:
        ft = func.inverse
        if ft.define is None:
            return S.E_NOINVERSE
    else:
        ft = func.forward
    n = len(args)
    if ft.param_count > n:
        return S.E_TOOFEWARGS
    if ft.param_count < n:
        return S.E_TOOMANYARGS
    for arg in args:
        code = completereduce(arg)
        if code:
            return code
    for arg, dimen, domain in zip(args, ft.dimen, ft.domain):
        if dimen is not None:
            want, code, _, _ = parseunit(dimen)
            if code or completereduce(want):
                return S.E_BADFUNCDIMEN
            if compareunits(want, arg, ignore_nothing):
                return S.E_BADFUNCARG
            value = cdiv(arg.factor, want.factor)
        else:
            value = arg.factor
        if value > domain.max or (domain.max_open and value == domain.max):
            return S.E_NOTINDOMAIN
        if value < domain.min or (domain.min_open and value == domain.min):
            return S.E_NOTINDOMAIN
    saved = S.function_parameters
    params = {}
    for name, arg in zip(ft.param, args):
        params.setdefault(name, arg)
    S.function_parameters = params
    try:
        result, code, _, _ = parseunit(ft.define)
    finally:
        S.function_parameters = saved
    if code and (allerrors or code in (S.E_PARSEMEM, S.E_PRODOVERFLOW,
                                       S.E_NOTROOT, S.E_BADFUNCTYPE)):
        return code
    if code:
        return S.E_FUNARGDEF
    args[0].reset()
    multunit(args[0], result)
    return 0
