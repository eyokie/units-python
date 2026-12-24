"""Lexer and parser for unit expressions (parse.y).

The parser is a small LALR driver running the very same tables Bison generates
for GNU Units, so precedence, error detection and error positions match.
"""
from . import parsetables as T
from . import state as S
from .cfmt import strtod
from .database import fnlookup, hassubscript
from .mathfns import (ANGLEIN, ANGLEOUT, DIMENSIONLESS, NATURAL, REALFUNCTIONS,
                      c_log, c_log2, c_log10, cdiv, strerror)
from .unit import Unit, multunit, divunit, invertunit, expunit

MAXMEM = 100            # live units before "Parser memory overflow"
YYMAXDEPTH = 10000
MAX_FUNC_PARAMS = 20

_unitcount = 0

_OPTABLE = {"*": T.MULTIPLY, "/": T.DIVIDE, "|": T.NUMDIV, "+": T.ADD,
            "(": ord("("), ")": ord(")"), ",": ord(","), "^": T.EXPONENT,
            "~": T.FUNCINV}
_STRTABLE = {"sqrt": T.SQRT, "cuberoot": T.CUBEROOT, "per": T.DIVIDE}
_NONUNITCHARS = frozenset(",~;+-*/|\t\n^ ()\0")
_NUMBER_START = frozenset(".0123456789")


class _Abort(Exception):
    def __init__(self, code=S.E_PARSE):
        self.code = code


def _newunit():
    """getnewunit(): returns None when the parser's memory limit is hit."""
    global _unitcount
    if _unitcount >= MAXMEM:
        return None
    _unitcount += 1
    return Unit()


def _destroy():
    global _unitcount
    _unitcount -= 1


class _Lexer:
    def __init__(self, data):
        self.data = data
        self.location = 0

    def next(self):
        """Return (token, value)."""
        if self.location == -1:
            return 0, None
        data = self.data
        n = len(data)
        pos = self.location
        while pos < n and data[pos] == " ":
            pos += 1
        self.location = pos
        if pos >= n:
            self.location = -1
            return T.EOL, None
        c = data[pos]
        if data.startswith("**", pos):
            self.location += 2
            return T.EXPONENT, None
        if c == "-":
            self.location += 1
            return (T.MINUS if S.parserflags.minusminus else T.MULTMINUS), None
        if c == "*":
            self.location += 1
            return (T.MULTIPLY if S.parserflags.oldstar else T.MULTSTAR), None
        if c in _OPTABLE:
            self.location += 1
            return _OPTABLE[c], None
        if c in _NUMBER_START:
            value, end, erange = strtod(data, pos)
            if end != pos:
                self.location = end
                if end < n and data[end] in _NUMBER_START:
                    return T.BADNUMBER, None
                if erange:
                    if abs(value) == float("inf"):
                        return T.NUMOVERFLOW, None
                    return T.NUMUNDERFLOW, None
                return T.REAL, value

        end = pos
        while end < n and data[end] not in _NONUNITCHARS:
            end += 1
        length = end - pos
        if not length:
            print("skipping invalid: '%s'" % c)
            self.location += 1
            return 0, None

        # the "last result" symbol, with an optional exponent digit
        if c == "_" and (length == 1 or (length == 2 and data[pos + 1] in "23456789")):
            self.location += 1
            if S.lastunit is None:
                return T.LASTUNSET, None
            output = _newunit()
            if output is None:
                return T.MEMERROR, None
            output.assign(S.lastunit)
            if length == 2:
                expunit(output, int(data[pos + 1]))
                self.location += 1
            return T.UNIT, output

        if c in ".,":
            self.location += 1
            return 0, None
        if data[end - 1] in ".,_":
            self.location += length
            return 0, None

        name = data[pos:end]
        token = _STRTABLE.get(name)
        if token:
            self.location += length
            return token, None
        if name in REALFUNCTIONS:
            self.location += length
            return T.REALFUNC, REALFUNCTIONS[name]
        if name.startswith("log"):
            digits = name[3:]
            if digits and all(d in "1234567890" for d in digits) and int(digits) > 1:
                self.location += length
                return T.LOG, int(digits)
        param = S.function_parameters.get(name)
        if param is not None:
            output = _newunit()
            if output is None:
                return T.MEMERROR, None
            output.assign(param)
            self.location += length
            return T.UNIT, output
        func = fnlookup(name)
        if func:
            self.location += length
            return T.UNITFUNC, func

        self.location += length
        count = 1
        if name[-1] in "23456789" and not hassubscript(name):
            count = int(name[-1])
            name = name[:-1]
            if name and name[-1] in _NUMBER_START:
                return T.UNITEND, None
        output = _newunit()
        if output is None:
            return T.MEMERROR, None
        output.num = [name] * count
        return T.UNIT, output


def _check(code):
    if code:
        raise _Abort(code)


def _onearg(array, strict):
    """Return (first unit, error code); discard the others."""
    error = 0
    if strict and len(array) != 1:
        error = S.E_TOOMANYARGS if strict == 1 else S.E_ARGSNOFUNC
    for _ in array[1:]:
        _destroy()
    return array[0], error


def _funcunit(u, fun):
    from .evaluate import unit2num
    fn, ftype = fun
    if ftype == ANGLEIN:
        code = unit2num(u)
        if code == S.E_NOTANUMBER:
            angle = Unit()
            angle.den = ["radian"]
            code = multunit(u, angle) or unit2num(u)
        if code:
            return code
    elif ftype in (ANGLEOUT, DIMENSIONLESS, NATURAL):
        code = unit2num(u)
        if code:
            return code
        if ftype == NATURAL:
            f = u.factor
            if f < 0 or (f != float("inf") and not f.is_integer()):
                return S.E_NOTINDOMAIN
    else:
        return S.E_BADFUNCTYPE
    S.errno = 0
    u.factor = fn(u.factor)
    if S.errno:
        return S.E_FUNC
    if ftype == ANGLEOUT:
        u.num = ["radian"]
    return 0


def _logunit(u, base):
    from .evaluate import unit2num
    code = unit2num(u)
    if code:
        return code
    if base == 2:
        u.factor = c_log2(u.factor)
    elif base == 10:
        u.factor = c_log10(u.factor)
    else:
        u.factor = cdiv(c_log(u.factor), c_log(float(base)))
    return S.E_FUNC if S.errno else 0


def _reduce_rule(rule, v):
    """Semantic actions; v holds the right-hand side values."""
    from .evaluate import addunit, rootunit, unitpower, evalfunc
    if rule == 2:                                   # EOL
        u = _newunit()
        _check(0 if u else S.E_PARSEMEM)
        return u
    if rule in (3, 5, 6, 9, 23):
        return v[0]
    if rule == 4:
        raise _Abort()
    if rule == 7:                                   # DIVIDE list
        invertunit(v[1])
        return v[1]
    if rule in (8, 15, 16, 26):                     # multiplication
        a, b = v[0], v[-1]
        code = multunit(a, b)
        _destroy()
        _check(code)
        return a
    if rule in (10, 11):                            # unary minus
        v[1].factor *= -1
        return v[1]
    if rule in (12, 13):                            # sum and difference
        a, b = v[0], v[2]
        if rule == 13:
            b.factor *= -1
        code = addunit(a, b)
        _destroy()
        _check(code)
        return a
    if rule in (14, 25):
        a, b = v[0], v[2]
        code = (divunit if rule == 14 else multunit)(a, b)
        _destroy()
        _check(code)
        return a
    if rule == 17:
        return v[0]
    if rule == 18:
        return cdiv(v[0], v[2])
    if rule == 19:
        return [v[0]]
    if rule == 20:
        array = v[0]
        if len(array) >= MAX_FUNC_PARAMS:
            raise _Abort()
        array.append(v[2])
        return array
    if rule == 21:
        return v[1]
    if rule == 22:
        u = _newunit()
        _check(0 if u else S.E_PARSEMEM)
        u.factor = v[0]
        return u
    if rule in (24, 34, 35):                        # exponentiation
        a, b = v[0], v[-1]
        if rule != 24:
            b.factor *= -1
        code = unitpower(a, b)
        _destroy()
        _check(code)
        return a
    if rule == 27:
        u, code = _onearg(v[0], 2)
        _check(code)
        return u
    if rule in (28, 29):                            # sqrt, cuberoot
        u, code = _onearg(v[1], 1)
        _check(code or rootunit(u, 2 if rule == 28 else 3))
        return u
    if rule == 30:
        u, code = _onearg(v[1], 1)
        _check(code or _funcunit(u, v[0]))
        return u
    if rule == 31:
        u, code = _onearg(v[1], 1)
        _check(code or _logunit(u, v[0]))
        return u
    if rule in (32, 33):                            # nonlinear units
        array, func = v[-1], v[-2]
        code = evalfunc(array, func, rule == 33, False)
        u, _ = _onearg(array, 0)
        _check(code)
        return u
    errors = {36: S.E_BADNUM, 37: S.E_OVERFLOW, 38: S.E_UNDERFLOW,
              39: S.E_PARSEMEM, 40: S.E_UNITEND, 41: S.E_LASTUNSET,
              42: S.E_NOTAFUNC}
    raise _Abort(errors[rule])


def _run(lexer):
    """The LALR(1) driver loop."""
    states = [0]
    values = [None]
    token = None
    value = None
    state = 0
    while True:
        if state == T.YYFINAL:
            return result
        n = T.YYPACT[state]
        rule = None
        if n != T.YYPACT_NINF:
            if token is None:
                token, value = lexer.next()
            symbol = 0 if token <= 0 else (T.YYTRANSLATE[token] if token <= T.YYMAXUTOK else 2)
            n += symbol
            if 0 <= n <= T.YYLAST and T.YYCHECK[n] == symbol:
                entry = T.YYTABLE[n]
                if entry <= 0:
                    rule = -entry
                    if not rule:
                        raise _Abort()
                else:               # shift
                    state = entry
                    states.append(state)
                    values.append(value)
                    token = None
                    if len(states) > YYMAXDEPTH:
                        raise _Abort()
                    continue
        if rule is None:
            rule = T.YYDEFACT[state]
            if not rule:
                raise _Abort()
        length = T.YYR2[rule]
        args = values[len(values) - length:] if length else []
        if length:
            del states[-length:]
            del values[-length:]
        reduced = _reduce_rule(rule, args)
        if rule in (2, 3):
            result = reduced
        lhs = T.YYR1[rule] - T.YYNTOKENS
        top = states[-1]
        n = T.YYPGOTO[lhs] + top
        if 0 <= n <= T.YYLAST and T.YYCHECK[n] == top:
            state = T.YYTABLE[n]
        else:
            state = T.YYDEFGOTO[lhs]
        states.append(state)
        values.append(reduced)
        if rule in (2, 3):
            return result


def parseunit(text):
    """Parse text.  Returns (unit, error code, error message, error location)."""
    global _unitcount
    saved = _unitcount
    lexer = _Lexer(text)
    output = Unit()
    S.errno = 0
    code = 0
    result = None
    try:
        result = _run(lexer)
    except _Abort as e:
        code = e.code
    except RecursionError:
        code = S.E_PARSEMEM
    finally:
        _unitcount = saved
    if code or S.errno:
        location = lexer.location if lexer.location != -1 else len(text)
        if code == S.E_FUNC or S.errno:
            message = strerror(S.errno)
        else:
            message = S.ERRORMSG[code]
        # the C code returns the error code of the grammar, 0 if only errno set
        return output, code or S.E_PARSE, message, location
    multunit(output, result)
    return output, 0, None, 0
