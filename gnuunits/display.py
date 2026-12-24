"""Processing of user expressions and printing of results."""
import math

from . import state as S
from .cfmt import fmtnum, strtod, strwidth
from .database import (aliases, fnlookup, ignore_dimless, ignore_primitive,
                       isdecimal, lookupunit, newunit, removespaces, units,
                       DIGITS)
from .evaluate import completereduce, evalfunc, unit2num
from .output import line, log, out
from .parser import parseunit
from .unit import Unit, compareunits, ignore_nothing

PRINTNUM, NOPRINTNUM = True, False
NOPOINT, NOERRMSG = -1, -2


def unitstr(u):
    """showunit()/buildunitstr(): render a sorted unit."""
    parts = [fmtnum(u.factor)]
    for names, is_den in ((u.num, False), (u.den, True)):
        counter = 1
        slash = False
        previous = None
        for name in names:
            if name and name == previous:
                counter += 1
            else:
                if counter > 1:
                    parts.append("%s%d" % (S.powerstring, counter))
                if name:
                    if is_den and not slash:
                        parts.append(" /")
                        slash = True
                    parts.append(" " + name)
                counter = 1
            previous = name
        if counter > 1:
            parts.append("%s%d" % (S.powerstring, counter))
    return "".join(parts)


def showunit(u):
    log(unitstr(u))


def tight(text):
    """Collapse runs of spaces."""
    while "  " in text:
        text = text.replace("  ", " ")
    return text


def _strwcmp(a, b):
    i = j = 0
    while i < len(a) and j < len(b):
        while i < len(a) and a[i] in " \t\n\v\f\r":
            i += 1
        while j < len(b) and b[j] in " \t\n\v\f\r":
            j += 1
        if i >= len(a) or j >= len(b) or a[i] != b[j]:
            break
        i += 1
        j += 1
    return a[i:i + 1] != b[j:j + 1]


def showdefinition(text, u):
    log(S.deftext)
    shown = unitstr(u)
    buf = ""
    name = text
    seen = 0
    while True:
        name = lookupunit(name, 1)
        if (name is None or all(c in DIGITS for c in name)
                or S.PRIMITIVECHAR in name or seen > 1000):
            break
        seen += 1
        buf = tight(name)
        log(buf)
        if _strwcmp(buf, shown):
            log(" = ")
    if _strwcmp(buf, shown):
        log(shown)
    log("\n")


def _showfunction(ft):
    if ft.define is None:
        log(" is undefined")
        return
    log("(%s) = %s" % (",".join(ft.param), ft.define))
    for j in range(ft.param_count):
        dimen = ft.dimen[j]
        domain = ft.domain[j]
        dimensional = False
        factor = 1.0
        if dimen is not None:
            u = parseunit(dimen)[0]
            dimensional = unit2num(u) != 0
            factor = u.factor
        show_dim = dimen is not None and (dimensional or factor != 1)

        def units_suffix():
            if show_dim:
                if isdecimal(dimen[:1]):
                    log(" *")
                log(" " + dimen)

        finite_min, finite_max = math.isfinite(domain.min), math.isfinite(domain.max)
        if finite_min or finite_max:
            log("\n" + " " * strwidth(S.deftext) + "defined for ")
            if finite_min and finite_max:
                log(fmtnum(domain.min))
                units_suffix()
                log(" < " if domain.min_open else " <= ")
            log(ft.param[j])
            if finite_max:
                log(" < " if domain.max_open else " <= ")
                log(fmtnum(domain.max))
            else:
                log(" > " if domain.min_open else " >= ")
                log(fmtnum(domain.min))
            units_suffix()
            if dimen is None:
                log(" (any units)")
        elif dimen is not None:
            log("\n" + " " * strwidth(S.deftext))
            if dimensional:
                log("%s has units %s" % (ft.param[j], dimen))
            else:
                log("%s is dimensionless" % ft.param[j])
    log("\n")


def _showtable(func, inverse):
    log("%sinterpolated table with points\n" % S.deftext)
    table = func.table
    unit = func.tableunit
    star = " *" if isdecimal(unit[:1]) else ""
    if inverse and table[0][1] > table[-1][1]:
        table = table[::-1]
    for location, value in table:
        if S.flags.verbose > 0:
            log("\t\t    ")
        if inverse:
            log("~%s(%s%s %s) = %s\n" % (func.name, fmtnum(value), star, unit,
                                         fmtnum(location)))
        else:
            log("%s(%s) = %s%s %s\n" % (func.name, fmtnum(location),
                                        fmtnum(value), star, unit))


def showfuncdefinition(func, inverse):
    if func.table is not None:
        _showtable(func, inverse)
    else:
        log("%s%s%s" % (S.deftext, "~" if inverse else "", func.name))
        _showfunction(func.inverse if inverse else func.forward)


def showunitlistdef(alias):
    log("%sunit list, %s\n" % (S.deftext, tight(alias.definition)))


def showfunc(havestr, have, func):
    """Conversion to a nonlinear unit: apply its inverse to have."""
    args = [have]
    code = evalfunc(args, func, True, False)
    if not code:
        code = completereduce(have)
    if code:
        if code == S.E_BADFUNCARG:
            log("conformability error")
            dimen = func.tableunit if func.table is not None else func.inverse.dimen[0]
            if dimen is None:
                log("\n")
            else:
                if not dimen:
                    dimen = "1"
                log(": conversion requires dimensions of '%s'\n" % dimen)
                if S.flags.verbose == 2:
                    log("\t%s = " % havestr)
                elif S.flags.verbose == 1:
                    log("\t")
                showunit(have)
                if S.flags.verbose == 2:
                    log("\n\t%s = " % dimen)
                elif S.flags.verbose == 1:
                    log("\n\t")
                else:
                    log("\n")
                want = parseunit(dimen)[0]
                completereduce(want)
                showunit(want)
                log("\n")
        elif code == S.E_NOTINDOMAIN:
            log("Value '%s' is not in the function's range\n" % havestr)
        elif code == S.E_NOINVERSE:
            log("Inverse of the function '%s' is not defined\n" % func.name)
        else:
            log("Function evaluation error (bad function definition)\n")
        return 1
    if S.flags.verbose == 2:
        log("\t%s = %s(" % (havestr, func.name))
    elif S.flags.verbose == 1:
        log("\t")
    showunit(have)
    if S.flags.verbose == 2:
        log(")")
    log("\n")
    return 0


def showconformabilityerr(havestr, have, wantstr, want):
    log("conformability error\n")
    if S.flags.verbose == 2:
        log("\t%s = " % havestr)
    elif S.flags.verbose == 1:
        log("\t")
    showunit(have)
    if S.flags.verbose == 2:
        log("\n\t%s = " % wantstr)
    elif S.flags.verbose == 1:
        log("\n\t")
    else:
        log("\n")
    showunit(want)
    log("\n")


def _isfract(text):
    i = 0
    while i < len(text) and text[i] in "0123456789":
        i += 1
    if text[i:i + 1] != "|":
        return False
    i += 1
    end = strtod(text, i)[1]
    j = i
    while j < len(text) and text[j] == " ":
        j += 1
    if text[j:j + 1] in ("+", "-"):
        j += 1
    k = j
    while k < len(text) and text[k] in "0123456789":
        k += 1
    return end == (k if k > j else i)


def displays_as(reference, value):
    """Return (displays equal to reference, output has non-digit characters)."""
    if not math.isfinite(value):
        return False, True
    text = fmtnum(value)
    nondigits = any(c not in "1234567890" for c in text)
    return strtod(text)[0] == reference, nondigits


def showunitname(value, name, printnum):
    is_one, nondigits = displays_as(1, value)
    if printnum and not (is_one and isdecimal(name[:1])):
        log(fmtnum(value))
    if "+" in name or "-" in name:
        log(" (%s)" % name)
    elif (printnum and not S.flags.showfactor and name.startswith("1|")
          and _isfract(name) and not is_one and not nondigits):
        log(name[1:])
    elif is_one and isdecimal(name[:1]):
        log(name)
    elif isdecimal(name[:1]):
        log(" * " + name)
    else:
        log(" " + name)


def showanswer(havestr, have, wantstr, want):
    from .mathfns import cdiv
    reciprocal = False
    if compareunits(have, want, ignore_dimless):
        inverse = Unit(cdiv(1, have.factor))
        inverse.den = list(have.num)
        inverse.num = list(have.den)
        if S.flags.strictconvert or compareunits(inverse, want, ignore_dimless):
            showconformabilityerr(havestr, have, wantstr, want)
            return -1
        if S.flags.verbose > 0:
            log("\t")
        log("reciprocal conversion\n")
        have = inverse
        reciprocal = True
    left = right = ""
    if S.flags.verbose == 2 and reciprocal:
        if "/" in havestr:
            left, right = "1 / (", ")"
        else:
            left = "1 / "
    if S.flags.verbose == 2:
        log("\t%s%s%s = " % (left, havestr, right))
    elif S.flags.verbose == 1:
        log("\t* ")
    ratio = cdiv(have.factor, want.factor)
    if S.flags.verbose == 2:
        showunitname(ratio, wantstr, PRINTNUM)
    else:
        log(fmtnum(ratio))
    if not S.flags.oneline:
        if S.flags.verbose == 2:
            log("\n\t%s%s%s = (1 / " % (left, havestr, right))
        elif S.flags.verbose == 1:
            log("\n\t/ ")
        else:
            log("\n")
        log(fmtnum(cdiv(want.factor, have.factor)))
        if S.flags.verbose == 2:
            log(")")
            showunitname(0, wantstr, NOPRINTNUM)
    log("\n")
    return 0


def showpointer(position):
    if position >= 0:
        line(" " * position + "^")


def processunit(text, promptlen):
    """Parse and reduce text, printing any error.  Returns the unit or None."""
    if S.flags.unitlists and S.UNITSEPCHAR in text:
        line("Unit list not allowed")
        return None
    u, code, message, location = parseunit(text)
    if code:
        if promptlen >= 0:
            if code != S.E_UNKNOWNUNIT or S.irreducible is None:
                if location > 0:
                    showpointer(promptlen + strwidth(text[:location]) - 1)
                else:
                    showpointer(promptlen)
        else:
            out("Error in '%s': " % text)
        out(message)
        if code == S.E_UNKNOWNUNIT and S.irreducible is not None:
            out(" '%s'" % S.irreducible)
        line()
        return None
    code = completereduce(u)
    if code:
        out(S.ERRORMSG[code])
        if code == S.E_UNKNOWNUNIT:
            out(" '%s'" % S.irreducible)
        line()
        return None
    return u


def definevariable(text, promptlen):
    """Handle '_name = value'.  Returns False if text is not an assignment."""
    eq = text.find("=")
    if eq < 0:
        return False
    if eq > 0 and text[eq - 1] in "<>":
        return False
    if text[eq + 1:eq + 2] == "=":
        return False
    name, value = text[:eq], text[eq + 1:]
    u = processunit(value, promptlen + eq + 1)
    if u is None:
        return True
    frozen = name.endswith(":")
    old = None
    if frozen:
        name = name[:-1]
        value = "%.17g " % u.factor
        for names in (u.num, u.den):
            if names is u.den and any(u.den):
                value += "/ "
            i = 0
            names = [x for x in names if x]
            while i < len(names):
                j = i
                while j < len(names) and names[j] == names[i]:
                    j += 1
                value += names[i]
                if j - i > 1:
                    value += "%s%d" % (S.powerstring, j - i)
                value += " "
                i = j
        name = removespaces(name)
    else:
        name = removespaces(name)
        if name in units:
            old = units[name].value
    value = removespaces(value)
    failed = (not name.startswith("_")
              or newunit(name, value, [0], 0, None, None, True, True))
    if failed:
        line("Invalid variable name: %s" % name)
    elif not frozen and processunit(name, NOPOINT) is None:
        if old is not None:
            units[name].value = old
        failed = True
    if not failed and S.logfile:
        S.logfile.write("Var:  %s\n" % text)
    return True


def checkunitlist(text, promptlen):
    """Check a ';' separated unit list; returns 0 if valid."""
    printerror = promptlen != NOERRMSG
    items = text.split(S.UNITSEPCHAR)
    first = None
    for index, item in enumerate(items):
        if not item.strip(" "):
            if index == len(items) - 1:
                return 0
            if printerror:
                showpointer(promptlen)
                line("Error: blank unit not allowed")
            return 1
        if printerror:
            u = processunit(item, promptlen)
        else:
            u, code, _, _ = parseunit(item)
            if code or completereduce(u) or compareunits(u, Unit(), ignore_primitive):
                u = None
        if u is None:
            if printerror:
                line("Error in unit list entry: %s" % item)
            return 1
        if first is None:
            first = u
        elif compareunits(first, u, ignore_dimless):
            if printerror:
                verbose, logfile = S.flags.verbose, S.logfile
                S.logfile = None
                S.flags.verbose = 2
                showpointer(promptlen)
                showconformabilityerr(removespaces(items[0]), first,
                                      removespaces(item), u)
                S.flags.verbose, S.logfile = verbose, logfile
            return 1
        if promptlen >= 0:
            promptlen += strwidth(item) + 1
    return 0


def processwant(text, promptlen):
    """Returns (failed, unit)."""
    if S.flags.unitlists and S.UNITSEPCHAR in text:
        return bool(checkunitlist(text, promptlen)), None
    u = processunit(text, promptlen)
    return u is None, u


def replacealias(text):
    """Returns (stripped-and-expanded text, failed)."""
    if not text:
        return text, False
    text = removespaces(text)
    alias = aliases.get(text)
    if alias:
        if checkunitlist(alias.definition, NOERRMSG):
            line("Unit list definition contains errors.")
            return text, True
        return alias.definition, False
    return text, False


# ---- unit list conversion --------------------------------------------------

def _getsigdigits(original, remainder, base):
    maxdigits = 53 if base == 2 else 53 * math.log10(2.0)
    if original == 0:
        return int(math.floor(maxdigits))
    if remainder == 0:
        return 0
    ratio = abs(original / remainder)
    if not ratio < math.inf:
        return 0
    if ratio == 0:
        return 0
    logf = math.log2 if base == 2 else math.log10
    return max(0, int(math.floor(maxdigits - logf(ratio))))


def _round_digits(value, digits, base):
    from .mathfns import c_round, cpow, cdiv
    if digits == 0:
        return 0.0
    if value != 0 and math.isfinite(value):
        logf = math.log2 if base == 2 else math.log10
        digits -= int(math.ceil(logf(abs(value))))
    mult = cpow(float(base), digits)
    return cdiv(c_round(value * mult), mult)


def showunitlist(havestr, have, wantstr):
    from .mathfns import c_round, cdiv
    remainder = abs(have.factor)
    sign = "-" if have.factor < 0 else "+"
    value_shown = False
    round_dir = 0
    lastunit = ""
    lastwant = None
    if S.flags.round:
        if wantstr.endswith(S.UNITSEPCHAR):
            wantstr = wantstr[:-1]
        if S.UNITSEPCHAR in wantstr:
            lastwant = wantstr.rsplit(S.UNITSEPCHAR, 1)[1]
    items = wantstr.split(S.UNITSEPCHAR)
    for index, item in enumerate(items):
        more = index < len(items) - 1
        item = removespaces(item)
        if not item:            # trailing ';' repeats the last unit
            item = lastunit
        want = processunit(item, NOPOINT)
        if want is None:
            return 1
        if index == 0:
            if compareunits(have, want, ignore_dimless):
                showconformabilityerr(havestr, have, item, want)
                return 1
            if S.flags.round:
                value = remainder
                step = want.factor
                if lastwant:
                    other = processunit(removespaces(lastwant), NOPOINT)
                    if other is None:
                        return 1
                    step = other.factor
                remainder = c_round(cdiv(remainder, step)) * step
                round_dir = remainder - value
            if S.flags.verbose == 2:
                log("\t%s = " % removespaces(havestr))
            elif S.flags.verbose == 1:
                log("\t")
        sigdigits = _getsigdigits(have.factor, remainder, 10)
        if sigdigits == 0:
            break
        remainder = _round_digits(remainder,
                                  _getsigdigits(have.factor, remainder, 2), 2)
        if more:
            fraction, value = math.modf(cdiv(remainder, want.factor))
            remainder = want.factor * fraction
            ratio = cdiv(remainder, want.factor)
            rounded = _round_digits(ratio, _getsigdigits(have.factor, ratio, 10), 10)
            if displays_as(1, rounded)[0]:
                value += 1
                remainder = 0
        else:
            value = cdiv(remainder, want.factor)
        value = _round_digits(value, sigdigits, 10)
        if not more and displays_as(0, value)[0]:
            value = 0
        if not S.flags.verbose:
            if index:
                log(S.UNITSEPCHAR)
            log(fmtnum(value))
            value_shown = True
        elif value != 0:
            if value_shown:
                log(" %s " % sign)
            elif sign == "-":
                log("-")
            showunitname(value, item, PRINTNUM)
            if value > 0 and math.isfinite(value) and \
                    sigdigits <= math.floor(math.log10(value)) + 1:
                log(" (at %d-digit precision limit)" % S.MAXPRECISION)
            value_shown = True
        lastunit = item
    if not value_shown:
        log("0 ")
        if isdecimal(lastunit[:1]):
            log("* ")
        log(lastunit)
    if round_dir != 0:
        if S.flags.verbose:
            log(" (rounded %s to nearest %s) "
                % ("up" if round_dir > 0 else "down", lastunit))
        else:
            log("%s%s" % (S.UNITSEPCHAR, "-" if round_dir > 0 else "+"))
    log("\n")
    return 0
