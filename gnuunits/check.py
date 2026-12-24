"""'units --check': validate every definition in the database."""
import math

from . import state as S
from . import database as db
from .cfmt import errnum
from .display import checkunitlist, unitstr, NOERRMSG
from .evaluate import completereduce, evalfunc, unit2num
from .output import line, out
from .parser import parseunit
from .unit import Unit, compareunits, divunit, expunit, ignore_nothing

MAXPOWERTOCHECK = 4
TESTUNIT = "3 kg K"


def _sign(x):
    return 1 if x > 0 else -1 if x < 0 else 0


def _checkfunc(func, verbose):
    if func.skip_error_check:
        if verbose:
            line("skipped function '%s'" % func.name)
        return
    if verbose:
        line("doing function '%s'" % func.name)
    if func.name in db.prefixes:
        line("Warning: '%s' defined as prefix and function" % func.name)

    if func.table is not None:
        u, code, _, _ = parseunit(func.tableunit)
        if code or completereduce(u):
            line("Table '%s' has invalid units '%s'" % (func.name, func.tableunit))
        table = func.table
        if len(table) <= 1:
            line("Table '%s' has only one data point" % func.name)
            return
        direction = _sign(table[1][1] - table[0][1])
        for i in range(2, len(table)):
            if _sign(table[i][1] - table[i - 1][1]) != direction:
                line("Table '%s' lacks unique inverse around entry %s"
                     % (func.name, errnum(table[i][0])))
                return
        return

    forward = func.forward
    params = ",".join(forward.param)
    count = forward.param_count
    args = []
    dimensionless = True
    for dimen, ival in zip(forward.dimen, forward.domain):
        if dimen is not None:
            dimensionless = False
            u, code, _, _ = parseunit(dimen)
            if code or completereduce(u):
                line("Function '%s' has invalid units '%s'" % (func.name, dimen))
                return
        else:
            u = Unit()
        if math.isfinite(ival.max) and math.isfinite(ival.min):
            u.factor *= (ival.max + ival.min) / 2
        elif math.isfinite(ival.max):
            u.factor *= ival.max - 1
        elif math.isfinite(ival.min):
            u.factor *= ival.min + 1
        else:
            u.factor *= 7
        args.append(u)

    testunit = Unit()
    if not dimensionless:
        testunit = args[0].copy()
        code = evalfunc(args, func, False, True)
        if code:
            out("input: " + unitstr(testunit))
            line("Error in definition %s() as '%s':" % (func.name, forward.define))
            line("      %s" % S.ERRORMSG[code])
            return
    else:
        result = Unit()
        arbitrary, code, _, _ = parseunit(TESTUNIT)
        if code:
            line("Unable to create test unit 'kg K'.  Something is wrong!")
            return
        errors = []
        for i in range(MAXPOWERTOCHECK):
            args[0].assign(arbitrary)
            expunit(args[0], i)
            for j in range(1, count):
                args[j].assign(args[0])
            code = evalfunc(args, func, False, True)
            errors.append(code)
            if not code:
                testunit = arbitrary.copy()
                expunit(testunit, i)
                result = args[0].copy()
        args[0].assign(result)
        failures = sum(1 for e in errors if e)
        indent = None
        if not errors[0] and failures == 3:
            line("Warning: function '%s(%s)' defined as '%s'" % (func.name, params, forward.define))
            line("         appears to require dimensionless arguments; 'units' keyword not given")
            indent = "         "
        elif failures == MAXPOWERTOCHECK:
            line("Error or missing 'units' keyword in definion %s(%s) as '%s'"
                 % (func.name, params, forward.define))
            indent = "      "
        elif failures:
            line("Warning: function '%s(%s)' defined as '%s'" % (func.name, params, forward.define))
            line("         failed for some test inputs:")
            indent = "         "
        for i, code in enumerate(errors):
            if code:
                line("%s%s(%s): %s" % (indent, func.name,
                                       ",".join(["(%s)^%d" % (TESTUNIT, i)] * count),
                                       S.ERRORMSG[code]))

    if completereduce(args[0]):
        line("Definition %s(%s) as '%s' is irreducible" % (func.name, params, forward.define))
        return
    if func.inverse.define is None:
        if count == 1:
            line("Warning: no inverse for function '%s'" % func.name)
        return
    first = [args[0]]
    code = evalfunc(first, func, True, True)
    if code:
        line("Error in inverse ~%s(%s) as '%s':"
             % (func.name, func.inverse.param[0], func.inverse.define))
        line("      %s" % S.ERRORMSG[code])
        return
    divunit(args[0], testunit)
    if unit2num(args[0]) or abs(args[0].factor - 1) > 1e-12:
        line("Inverse is not the inverse for function '%s'" % func.name)


def checkunits(verbose):
    one = Unit()
    for func in db.ordered_functions():
        _checkfunc(func, verbose)

    for alias in db.aliases.values():
        if verbose:
            line("doing unit list '%s'" % alias.name)
        if checkunitlist(alias.definition, NOERRMSG):
            line("Unit list '%s' contains errors" % alias.name)
        if alias.name in db.units:
            line("Unit list '%s' hides a unit definition." % alias.name)
        if alias.name in db.functions:
            line("Unit list '%s' hides a function definition." % alias.name)

    for entry in db.ordered_units():
        if verbose:
            line("doing '%s'" % entry.name)
        if S.PRIMITIVECHAR in entry.value:
            continue
        if entry.name in db.functions:
            line("Unit '%s' hidden by function '%s'" % (entry.name, entry.name))
            continue
        have, code, message, _ = parseunit(entry.value)
        if code:
            line("'%s' defined as '%s': %s" % (entry.name, entry.value, message))
            continue
        code = completereduce(have)
        if code:
            out("'%s' defined as '%s' irreducible: %s" % (entry.name, entry.value, S.ERRORMSG[code]))
            if code == S.E_UNKNOWNUNIT and S.irreducible is not None:
                out(" '%s'" % S.irreducible)
            line()
            continue
        S.parserflags.minusminus = not S.parserflags.minusminus
        second = parseunit(entry.name)[0]
        completereduce(second)
        if compareunits(have, second, ignore_nothing):
            line("'%s': replace '-' with '+-' for subtraction or '*' to multiply" % entry.name)
        S.parserflags.minusminus = not S.parserflags.minusminus

    for prefix in db.ordered_prefixes():
        if verbose:
            line("doing '%s-'" % prefix.name)
        have, code, _, _ = parseunit(prefix.name + "meter")
        if code or completereduce(have) or compareunits(have, one, db.ignore_primitive):
            line("'%s-' defined as '%s' irreducible" % (prefix.name, prefix.value))
            continue
        level = 0
        for c in prefix.value:
            if c == ")":
                level -= 1
            elif c == "(":
                level += 1
            elif level == 0 and c == "/":
                line("'%s-' defined as '%s' contains a bad '/'. (Add parentheses.)"
                     % (prefix.name, prefix.value))
                break
