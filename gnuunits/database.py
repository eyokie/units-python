"""The units database: tables of units, prefixes, functions and unit lists,
and the reader for units data files."""
import math
import os

from . import state as S
from .cfmt import strtod, strwidth, errnum
from .output import err as eprint, log

MAXINCLUDE = 5
MAX_FUNC_PARAMS = 20
FNKEYWORDS = ("units=", "domain=", "range=", S.NOERROR_KEYWORD)
DIGITS = "0123456789.,"


class Entry:
    """A unit or prefix definition."""
    __slots__ = ("name", "value", "linenumber", "file", "seq")

    def __init__(self, name, value, linenumber, file, seq=0):
        self.name, self.value = name, value
        self.linenumber, self.file, self.seq = linenumber, file, seq


class Interval:
    __slots__ = ("min", "max", "min_open", "max_open")

    def __init__(self):
        self.min, self.max = -math.inf, math.inf
        self.min_open = self.max_open = True


class FuncType:
    def __init__(self, params=(), definition=None, dimen=(), domain=()):
        self.param = list(params)
        self.define = definition
        self.dimen = list(dimen)
        self.domain = list(domain)

    @property
    def param_count(self):
        return len(self.domain)


class Func:
    def __init__(self, name, seq):
        self.name = name
        self.seq = seq
        self.forward = self.inverse = None
        self.table = None           # list of (location, value) for tables
        self.tableunit = None
        self.skip_error_check = False
        self.linenumber = 0
        self.file = None


class Alias:
    def __init__(self, name):
        self.name = name
        self.definition = ""
        self.linenumber = 0
        self.file = None


units = {}
prefixes = {}
functions = {}
aliases = {}
_maxprefix = 0
_seq = 0


def _nextseq():
    global _seq
    _seq += 1
    return _seq


# ---- the C hash tables' iteration order (visible in -c and completion) -----

def _bytes(s):
    return s.encode("utf-8", "surrogateescape")


def _uhash(name):
    h = 0
    for b in _bytes(name):
        h = (31 * h + (b - 256 if b > 127 else b)) & 0xffffffff
    return h % 101


def _simplehash(name):
    return _bytes(name)[0] & 127 if name else 0


def ordered_units():
    return sorted(units.values(), key=lambda e: (_uhash(e.name), -e.seq))


def ordered_prefixes():
    return sorted(prefixes.values(), key=lambda e: (_simplehash(e.name), -e.seq))


def ordered_functions():
    return sorted(functions.values(), key=lambda f: (_simplehash(f.name), -f.seq))


# ---- lookups ---------------------------------------------------------------

def plookup(name):
    """Longest prefix that matches the start of name."""
    for length in range(min(_maxprefix, len(name)), 0, -1):
        p = prefixes.get(name[:length])
        if p:
            return p
    return None


def fnlookup(name):
    return functions.get(name)


def removespaces(s):
    return s.strip(" ")


def invfnlookup(text):
    """Look up '~name'; returns the function or None."""
    if not text.startswith("~"):
        return None
    return functions.get(removespaces(text[1:]))


def lookupunit(unit, prefixok):
    """Definition of unit, handling plurals and prefixes; None if unknown."""
    entry = units.get(unit)
    if entry:
        return entry.value
    if unit.endswith("s") and strwidth(unit) > 2:
        copy = unit[:-1]
        if lookupunit(copy, prefixok) is not None:
            return copy
        if len(copy) > 2 and copy.endswith("e"):
            copy = copy[:-1]
            if lookupunit(copy, prefixok) is not None:
                return copy
        if len(copy) > 2 and copy.endswith("i"):
            copy = copy[:-1] + "y"
            if lookupunit(copy, prefixok) is not None:
                return copy
    if prefixok:
        p = plookup(unit)
        if p:
            rest = unit[len(p.name):]
            if not rest or lookupunit(rest, 0) is not None:
                return p.value + " " + rest
    return None


def ignore_dimless(name):
    e = units.get(name)
    return e is not None and e.value == S.NODIM


def ignore_primitive(name):
    e = units.get(name)
    return e is not None and S.PRIMITIVECHAR in e.value


def hassubscript(s):
    """True if s ends with '_' followed only by digits (or . ,)."""
    i = len(s) - 1
    while i > 0:
        if s[i] not in DIGITS:
            return False
        i -= 1
        if s[i] == "_":
            return True
    return False


def isdecimal(c):
    # strchr() also matches the terminating NUL of an empty string
    return c == "" or c in DIGITS


# ---- input cleanup ---------------------------------------------------------

_OPERATORS = (
    ("\u2012", "-"), ("\u2013", "-"), ("\u2212", "-"), ("\u00d7", "*"),
    ("\u2a09", "*"), ("\u00b7", "*"), ("\u22c5", "*"), ("\u00f7", "/"),
    ("\u2215", "/"), ("\u2044", "|"), ("\u00a0", " "), ("\u1680", " "),
) + tuple((chr(c), " ") for c in range(0x2000, 0x200b)) + (
    ("\u202f", " "), ("\u205f", " "), ("\u3000", " "),
    ("\u200b", ""), ("\u200c", ""),
)


def replace_operators(s):
    if s.isascii():
        return s
    for old, new in _OPERATORS:
        s = s.replace(old, new)
    return s


_CTRL = {c: " " for c in list(range(32)) + [127]}


def replacectrlchars(s):
    return s.translate(_CTRL)


def strip_comment(line):
    """Return (text, comment or None)."""
    head, sep, tail = line.partition(S.COMMENTCHAR)
    return head, (tail if sep else None)


def splitline(line):
    """(first word, rest of line or None)."""
    line = line.lstrip(" ")
    if not line:
        return None, None
    first, _, second = line.partition(" ")
    return first, (second.strip(" ") or None)


# ---- definitions -----------------------------------------------------------

def checkunitname(name, linenum, file, warn):
    for c in name:
        if c in ",~;+-*/|^)":
            warn("%s: unit '%s' in units file '%s' on line %d ignored.  It contains invalid character '%s'\n"
                 % (S.progname, name, file, linenum, c))
            return True
    if name == "" or name[0] in DIGITS:
        warn("%s: unit '%s' in units file '%s' on line %d ignored.  It starts with a digit\n"
             % (S.progname, name, file, linenum))
        return True
    if name in S.BUILTINS:
        warn("%s: redefinition of built-in function '%s' in file '%s' on line %d ignored.\n"
             % (S.progname, name, file, linenum))
        return True
    if name in S.ALL_COMMANDS:
        warn("%s: unit name '%s' in file '%s' on line %d may be hidden by command with the same name.\n"
             % (S.progname, name, file, linenum))
    return False


def _silent(_):
    pass


def newunit(name, definition, count, linenum, file, warn, redefine, userunit):
    """Add a unit.  count is a list [units added].  Returns an error code."""
    say = warn or _silent
    if (name.startswith("_") and not userunit) or name.endswith("_"):
        say("%s: unit '%s' on line %d of '%s' ignored.  It starts or ends with '_'\n"
            % (S.progname, name, linenum, file))
        return S.E_BADFILE
    if name[-1:] in ".,23456789" and not hassubscript(name):
        say("%s: unit '%s' on line %d of '%s' ignored.  %s\n"
            % (S.progname, name, linenum, file, S.ERRORMSG[S.E_UNITEND]))
        return S.E_BADFILE
    if checkunitname(name, linenum, file, say):
        return S.E_BADFILE
    entry = units.get(name)
    if entry:
        if S.flags.unitcheck and warn and not redefine:
            say("%s: unit '%s' defined on line %d of '%s' is redefined on line %d of '%s'.\n"
                % (S.progname, name, entry.linenumber, entry.file, linenum, file))
        entry.value, entry.linenumber, entry.file = definition, linenum, file
    else:
        units[name] = Entry(name, definition, linenum, file, _nextseq())
        count[0] += 1
    return 0


def newprefix(name, definition, count, linenum, file, warn, redefine):
    global _maxprefix
    name = name[:-1]
    if checkunitname(name, linenum, file, warn):
        return S.E_BADFILE
    entry = prefixes.get(name)
    if entry:
        if S.flags.unitcheck and not redefine:
            warn("%s: prefix '%s-' defined on line %d of '%s' is redefined on line %d of '%s'.\n"
                 % (S.progname, name, entry.linenumber, entry.file, linenum, file))
        entry.value, entry.linenumber, entry.file = definition, linenum, file
    else:
        prefixes[name] = Entry(name, definition, linenum, file, _nextseq())
        _maxprefix = max(_maxprefix, len(name))
        count[0] += 1
    return 0


def _find_first(s, chars):
    for i, c in enumerate(s):
        if c in chars:
            return i
    return -1


def parseinterval(text, ival, name, linenum, file, warn, errors, keyword):
    """Parse an interval at the start of text; return the remaining text."""
    start = _find_first(text, "[(")
    if start < 0:
        warn("%s: expecting '[' or '(' after '%s' in definition of '%s' in '%s' line %d\n"
             % (S.progname, keyword, name, file, linenum))
        errors[0] += 1
        return text
    ival.min_open = text[start] == "("
    before = removespaces(text[:start])
    if before:
        warn("%s: unexpected characters (%s) before '%s' in definition of '%s' in '%s' line %d\n"
             % (S.progname, before, "(" if ival.min_open else "[", name, file, linenum))
        errors[0] += 1
    rest = text[start + 1:]
    end = _find_first(rest, "])")
    if end < 0:
        warn("%s: expecting ']' or ')' after '%s' in definition of '%s' in '%s' line %d\n"
             % (S.progname, keyword, name, file, linenum))
        errors[0] += 1
        return rest
    ival.max_open = rest[end] == ")"
    body, after = rest[:end], rest[end + 1:]
    if "," not in body:
        warn("%s: interval missing its comma in definition of '%s' in '%s' line %d\n"
             % (S.progname, name, file, linenum))
        errors[0] += 1
        return after
    first, second = (removespaces(x) for x in body.split(",", 1))
    bad = []
    for attr, value_text, default in (("min", first, -math.inf), ("max", second, math.inf)):
        if not value_text:
            setattr(ival, attr, default)
            continue
        value, stop, _ = strtod(value_text)
        setattr(ival, attr, value)
        if stop != len(value_text):
            bad.append(value_text)
    if bad:
        for value_text in bad:
            warn("%s: malformed number '%s' in interval after '%s' in definition of '%s' in '%s' line %d\n"
                 % (S.progname, value_text, keyword, name, file, linenum))
        errors[0] += 1
    if not errors[0] and ival.max <= ival.min:
        warn("%s: second endpoint for interval must be greater than the first\n"
             "       in definition of '%s' in '%s' line %d\n"
             % (S.progname, name, file, linenum))
        errors[0] += 1
    return after


def parse_func_units(param_count, text, name, linenum, file, warn):
    """Parse 'units=[...]'.  Returns (rest, forward_dims, inverse_dim) or None."""
    start = text.find("[")
    if start < 0:
        warn("%s: expecting '[' in definition of '%s' in '%s' line %d\n"
             % (S.progname, name, file, linenum))
        return None
    before = removespaces(text[:start])
    if before:
        warn("%s: unexpected characters (%s) before [ in definition of '%s' in '%s' line %d\n"
             % (S.progname, before, name, file, linenum))
        return None
    end = text.find("]", start + 1)
    if end < 0:
        warn("%s: expecting ']' in definition of '%s' in '%s' line %d\n"
             % (S.progname, name, file, linenum))
        return None
    body = text[start + 1:end]
    inverse_dim = None
    if ";" in body:
        body, inverse = body.split(";", 1)
        if "," in inverse:
            warn("%s: definition of units for output of function '%s' has too many entries in '%s' line %d\n"
                 % (S.progname, name, file, linenum))
            return None
        if inverse != "*":
            inverse_dim = inverse
    dims = body.split(",")
    if len(dims) > 1 and dims[-1] == "":
        warn("%s: bad function definition of '%s' in '%s' line %d\n"
             % (S.progname, name, file, linenum))
        return None
    if len(dims) > param_count:
        warn("%s: definition of function '%s' has too many units in '%s' line %d\n"
             % (S.progname, name, file, linenum))
        return None
    forward = [None] * param_count
    for i, d in enumerate(dims):
        d = removespaces(d)
        forward[i] = None if d == "*" else d
    return text[end + 1:], forward, inverse_dim


def copyfunction(name, source_name, count, linenum, file, warn):
    if checkunitname(name, linenum, file, warn):
        return S.E_BADFILE
    source_name = removespaces(source_name)
    if len(source_name) > 2 and source_name.endswith("()"):
        source_name = source_name[:-2]
    source = functions.get(source_name)
    if not source:
        if not any(c in " ;][()+*/-^" for c in source_name):
            warn("%s: bad definition for '%s' in '%s' line %d, function '%s' not defined\n"
                 % (S.progname, name, file, linenum, source_name))
        else:
            warn("%s: bad function definition of '%s' in '%s' line %d\n"
                 % (S.progname, name, file, linenum))
        return S.E_BADFILE
    func = functions.get(name)
    if func:
        if S.flags.unitcheck:
            warn("%s: function '%s' defined on line %d of '%s' is redefined on line %d of '%s'.\n"
                 % (S.progname, name, func.linenumber, func.file, linenum, file))
    else:
        func = functions[name] = Func(name, _nextseq())
        count[0] += 1
    func.linenumber, func.file = linenum, file
    func.skip_error_check = source.skip_error_check
    func.table, func.tableunit = source.table, source.tableunit
    func.forward, func.inverse = source.forward, source.inverse
    return 0


def newfunction(name, definition, count, linenum, file, warn, redefine):
    if name.startswith("("):
        warn("%s: unit '%s' on line %d of '%s' ignored.  It starts with a '('\n"
             % (S.progname, name, linenum, file))
        return S.E_BADFILE
    name, start = name.split("(", 1)
    if checkunitname(name, linenum, file, warn):
        return S.E_BADFILE
    extra = None
    if ")" in start:
        start, tail = start.split(")", 1)
        if tail:
            extra = tail
    else:
        end = definition.find(")")
        if end < 0:
            warn("%s: no ')' character after parameters for function definition of '%s' in '%s' line %d\n"
                 % (S.progname, name, file, linenum))
            return S.E_BADFILE
        if definition[end + 1:end + 2] != " ":
            extra = definition[end + 1:]
        else:
            start = removespaces(start + " " + definition[:end])
            definition = definition[end + 1:]
    if extra is not None:
        warn("%s: extra characters '%s' after parameter list in function definition of '%s' in '%s' line %d\n"
             % (S.progname, extra, name, file, linenum))
        return S.E_BADFILE
    if not start:
        return copyfunction(name, definition.lstrip(" "), count, linenum, file, warn)
    definition = definition.lstrip(" ")

    params = start.split(",")
    if len(params) > 1 and params[-1] == "":
        warn("%s: bad function definition of '%s' in '%s' line %d\n"
             % (S.progname, name, file, linenum))
        return S.E_BADFILE
    if len(params) > MAX_FUNC_PARAMS:
        warn("%s: definition of function '%s' has too many parameters in '%s' line %d\n"
             % (S.progname, name, file, linenum))
        return S.E_BADFILE
    params = [removespaces(p) for p in params]
    for p in params:
        if " " in p:
            warn("%s: function '%s' has a parameter '%s' whose name contains white space in '%s' line %d\n"
                 % (S.progname, name, p, file, linenum))
            return S.E_BADFILE
        if not p:
            warn("%s: missing parameter in function definition of '%s' in '%s' line %d\n"
                 % (S.progname, name, file, linenum))
            return S.E_BADFILE
    nparam = len(params)
    forward_dim = [None] * nparam
    inverse_dim = None
    domain = [Interval() for _ in range(nparam)]
    rng = Interval()
    noerror = False
    seen = set()
    errors = [0]
    looking = True
    while looking:
        looking = False
        for keyword in FNKEYWORDS:
            if not definition.startswith(keyword):
                continue
            looking = True
            definition = definition[len(keyword):]
            if keyword == S.NOERROR_KEYWORD:
                noerror = True
                definition = definition.lstrip(" ")
                continue
            if keyword in seen:
                warn("%s: keyword '%s' repeated in definition of '%s' on line %d of '%s'.\n"
                     % (S.progname, keyword, name, linenum, file))
                return S.E_BADFILE
            seen.add(keyword)
            if keyword == "units=":
                parsed = parse_func_units(nparam, definition, name, linenum, file, warn)
                if parsed is None:
                    return S.E_BADFILE
                definition, forward_dim, inverse_dim = parsed
                if inverse_dim is not None and nparam > 1:
                    warn("%s: 'units=' specification for multivariate function '%s' has inverse dimensions on line %d of '%s'.\n"
                         % (S.progname, name, linenum, file))
                    return S.E_BADFILE
            elif keyword == "range=":
                if nparam > 1:
                    warn("%s: range given in definition of multivariate function '%s' on line %d of '%s'.\n"
                         % (S.progname, name, linenum, file))
                    return S.E_BADFILE
                definition = parseinterval(definition, rng, name, linenum, file,
                                           warn, errors, keyword)
            else:
                definition = parseinterval(definition, domain[0], name, linenum,
                                           file, warn, errors, keyword)
                index = 1
                while definition and definition[0] in ",[(":
                    if definition[0] == ",":
                        definition = definition[1:]
                    if index >= nparam:
                        warn("%s: definition of function '%s' has too many intervals in domain in '%s' line %d\n"
                             % (S.progname, name, file, linenum))
                        return S.E_BADFILE
                    definition = parseinterval(definition, domain[index], name,
                                               linenum, file, warn, errors, keyword)
                    index += 1
            if definition[:1] != " ":
                warn("%s: unexpected character '%s' after '%s' specification given in\n"
                     "       definition of '%s' on line %d of '%s'.\n"
                     % (S.progname, definition[:1], keyword, name, linenum, file))
                return S.E_BADFILE
            definition = definition.lstrip(" ")
    if errors[0]:
        return S.E_BADFILE
    if not definition:
        warn("%s: function '%s' lacks a definition at line %d of '%s'\n"
             % (S.progname, name, linenum, file))
        return S.E_BADFILE
    if definition.startswith("["):
        warn("%s: function '%s' missing keyword before '[' on line %d of '%s'\n"
             % (S.progname, name, linenum, file))
        return S.E_BADFILE

    def nonzero(x):
        return math.isfinite(x) and x != 0

    for dim, d in zip(forward_dim, domain):
        if dim is None and (nonzero(d.min) or nonzero(d.max)):
            warn("%s: function '%s' defined on line %d of '%s' has domain interval without corresponding units.\n"
                 % (S.progname, name, linenum, file))
            return S.E_BADFILE
    if inverse_dim is None and (nonzero(rng.min) or nonzero(rng.max)):
        warn("%s: function '%s' defined on line %d of '%s' has range with no units.\n"
             % (S.progname, name, linenum, file))
        return S.E_BADFILE
    inverse = None
    if ";" in definition:
        if nparam > 1:
            warn("%s: multivariate function '%s' has an inverse on line %d of '%s'.\n"
                 % (S.progname, name, linenum, file))
            return S.E_BADFILE
        definition, inverse = definition.split(";", 1)

    func = functions.get(name)
    if func:
        if S.flags.unitcheck and not redefine:
            warn("%s: function '%s' defined on line %d of '%s' is redefined on line %d of '%s'.\n"
                 % (S.progname, name, func.linenumber, func.file, linenum, file))
    else:
        func = functions[name] = Func(name, _nextseq())
        count[0] += 1
    func.table = func.tableunit = None
    func.skip_error_check = noerror
    func.forward = FuncType(params, removespaces(definition), forward_dim, domain)
    if inverse is not None:
        func.inverse = FuncType([name], removespaces(inverse), [inverse_dim], [rng])
    else:
        func.inverse = FuncType([], None, [inverse_dim], [rng])
    func.linenumber, func.file = linenum, file
    return 0


def newtable(name, definition, count, linenum, file, warn, redefine):
    name, tableunit = name.split("[", 1)
    if checkunitname(name, linenum, file, warn):
        return S.E_BADFILE
    if "]" not in tableunit:
        warn("%s: missing ']' in units file '%s' line %d\n" % (S.progname, file, linenum))
        return S.E_BADFILE
    tableunit, tail = tableunit.split("]", 1)
    if tail:
        warn("%s: unexpected characters after ']' in units file '%s' line %d\n"
             % (S.progname, file, linenum))
        return S.E_BADFILE
    noerror = False
    text = definition
    if text.startswith(S.NOERROR_KEYWORD):
        noerror = True
        text = removespaces(text[len(S.NOERROR_KEYWORD):])
    table = []
    pos = 0
    size = len(text)
    while True:
        location, end, _ = strtod(text, pos)
        if end == pos or (end < size and text[end] != " "):
            if pos < size:
                warn("%s: cannot parse table definition %s at '%s' on line %d of '%s'\n"
                     % (S.progname, name, text[pos:pos + 15], linenum, file))
                return S.E_BADFILE
            break
        if table and location <= table[-1][0]:
            warn("%s: points don't increase (%s to %s) in units file '%s' line %d\n"
                 % (S.progname, errnum(table[-1][0]), errnum(location), file, linenum))
            return S.E_BADFILE
        pos = end
        while pos < size and text[pos] == " ":
            pos += 1
        value, end, _ = strtod(text, pos)
        if end == pos:
            warn("%s: missing value after %s in units file '%s' line %d\n"
                 % (S.progname, errnum(location), file, linenum))
            return S.E_BADFILE
        table.append((location, value))
        pos = end
        while pos < size and text[pos] in " ,":
            pos += 1
    if not table:       # the C program reads uninitialised memory here
        warn("%s: cannot parse table definition %s at '' on line %d of '%s'\n"
             % (S.progname, name, linenum, file))
        return S.E_BADFILE
    func = functions.get(name)
    if func:
        if S.flags.unitcheck and not redefine:
            warn("%s: unit '%s' defined on line %d of '%s' is redefined on line %d of '%s'.\n"
                 % (S.progname, name, func.linenumber, func.file, linenum, file))
    else:
        func = functions[name] = Func(name, _nextseq())
        count[0] += 1
    func.tableunit, func.table = tableunit, table
    func.forward = func.inverse = None
    func.skip_error_check = noerror
    func.linenumber, func.file = linenum, file
    return 0


def newalias(name, definition, linenum, file, warn):
    if S.UNITSEPCHAR not in definition:
        warn("%s: unit list missing '%s' on line %d of '%s'\n"
             % (S.progname, S.UNITSEPCHAR, linenum, file))
        return S.E_BADFILE
    alias = aliases.get(name)
    if alias:
        if S.flags.unitcheck:
            warn("%s: unit list '%s' defined on line %d of '%s' is redefined on line %d of '%s'.\n"
                 % (S.progname, name, alias.linenumber, alias.file, linenum, file))
    else:
        alias = aliases[name] = Alias(name)
    alias.definition, alias.linenumber, alias.file = definition, linenum, file
    return 0


# ---- reading files ---------------------------------------------------------

def isfullpath(path):
    return os.path.isabs(path) or path.startswith("/")


def _logical_lines(data):
    """Yield (last physical line number, text), joining backslash continuations."""
    number = 0
    pending = []
    physical = data.split("\n")
    last = physical.pop()
    for raw in physical:
        number += 1
        if raw.endswith("\r"):
            raw = raw[:-1]
        if raw.endswith("\\"):
            pending.append(raw[:-1])
            continue
        pending.append(raw)
        yield number, "".join(pending)
        pending = []
    if last:
        number += 1
        pending.append(last)
    if pending:
        yield number, "".join(pending)


def readunits(file, errfile, counts, depth=0):
    """Read a units file.

    errfile: False to suppress error messages.
    counts:  dict of lists {"unit": [n], "prefix": [n], "func": [n]}.
    Returns 0, E_FILE or E_BADFILE.
    """
    warn = eprint if errfile else _silent
    try:
        if os.path.isdir(file):
            raise IsADirectoryError(21, "Is a directory")
        with open(file, "rb") as f:
            data = f.read().decode("utf-8", "surrogateescape")
    except OSError as e:
        warn("%s: Unable to read units file '%s': %s\n" % (S.progname, file, e.strerror))
        return S.E_FILE

    goterr = False
    wronglocale = inlocale = in_utf8 = invar = wrongvar = False

    def readerror(message):
        nonlocal goterr
        goterr = True
        warn(message)

    for linenum, line in _logical_lines(data):
        if linenum == 1 and line.startswith("\ufeff"):
            line = line[1:]
        line = replacectrlchars(line + "\n")
        line, _ = strip_comment(line)
        if S.utf8mode and strwidth(line) == -1:
            readerror("%s: %s on line %d of '%s'\n" % (S.progname, S.INVALID_UTF8, linenum, file))
            continue
        line = replace_operators(line)
        vague = "%s: error in units file '%s' line %d\n" % (S.progname, file, linenum)

        if line.startswith("!"):
            command, _, rest = line[1:].lstrip(" ").partition(" ")
            if not command:
                readerror(vague)
                continue
            words = rest.split()
            if command in ("var", "varnot"):
                varname, _, values = rest.lstrip(" ").partition(" ")
                if not varname:
                    readerror("%s: no variable name specified on line %d of '%s'\n"
                              % (S.progname, linenum, file))
                elif not values:
                    readerror("%s: no value specified on line %d of '%s'\n"
                              % (S.progname, linenum, file))
                elif invar:
                    readerror("%s: nested var statements not allowed, line %d of '%s'\n"
                              % (S.progname, linenum, file))
                else:
                    invar = True
                    value = os.environ.get(varname)
                    if value is None:
                        readerror("%s: environment variable %s not set at line %d of '%s'\n"
                                  % (S.progname, varname, linenum, file))
                        wrongvar = True
                    elif not ((command == "varnot") ^ (value in values.split())):
                        wrongvar = True
                continue
            if command == "endvar":
                if not invar:
                    readerror("%s: unmatched !endvar on line %d of '%s'\n" % (S.progname, linenum, file))
                wrongvar = invar = False
                continue
            if command == "locale":
                if not words:
                    readerror("%s: no locale specified on line %d of '%s'\n" % (S.progname, linenum, file))
                elif inlocale:
                    readerror("%s: nested locales not allowed, line %d of '%s'\n" % (S.progname, linenum, file))
                else:
                    inlocale = True
                    if words[0] != S.mylocale:
                        wronglocale = True
                continue
            if command == "endlocale":
                if not inlocale:
                    readerror("%s: unmatched !endlocale on line %d of '%s'\n" % (S.progname, linenum, file))
                wronglocale = inlocale = False
                continue
            if command == "utf8":
                if in_utf8:
                    readerror("%s: nested utf8 not allowed, line %d of '%s'\n" % (S.progname, linenum, file))
                else:
                    in_utf8 = True
                continue
            if command == "endutf8":
                if not in_utf8:
                    readerror("%s: unmatched !endutf8 on line %d of '%s'\n" % (S.progname, linenum, file))
                in_utf8 = False
                continue
            if (in_utf8 and not S.utf8mode) or wronglocale or wrongvar:
                continue
            if command == "prompt":
                S.promptprefix = rest or None
            elif command == "message":
                if not S.flags.quiet:
                    log(rest + "\n")
            elif command == "set":
                if not words:
                    readerror("%s: no variable name specified on line %d of '%s'\n" % (S.progname, linenum, file))
                elif len(words) < 2:
                    readerror("%s: no value specified on line %d of '%s'\n" % (S.progname, linenum, file))
                else:
                    os.environ.setdefault(words[0], words[1])
            elif command == "unitlist":
                name, value = splitline(rest)
                if not name or not value:
                    readerror(vague)
                elif newalias(name, value, linenum, file, warn):
                    goterr = True
            elif command == "include":
                if depth > MAXINCLUDE:
                    readerror("%s: max include depth of %d exceeded in file '%s' line %d\n"
                              % (S.progname, MAXINCLUDE, file, linenum))
                elif not words:
                    readerror("%s: missing include filename on line %d of '%s'\n" % (S.progname, linenum, file))
                else:
                    target = words[0]
                    if not isfullpath(target):
                        target = file[:max(file.rfind("/"), file.rfind(os.sep)) + 1] + target
                    result = readunits(target, errfile, counts, depth + 1)
                    if result == S.E_FILE:
                        readerror("%s:   file was included at line %d of file '%s'\n"
                                  % (S.progname, linenum, file))
                    if result:
                        goterr = True
            else:
                readerror(vague)
            continue

        if (in_utf8 and not S.utf8mode) or wronglocale or wrongvar:
            continue
        name, definition = splitline(line)
        if not name:
            continue
        redefinition = False
        if name.startswith("+"):
            name = name[1:]
            redefinition = True
            if not name:
                readerror("%s: expecting name of unit to redefine after '+' at line %d of '%s'\n"
                          % (S.progname, linenum, file))
                continue
        if name == "-":
            readerror("%s: expecting prefix name before '-' at line %d of '%s'\n"
                      % (S.progname, linenum, file))
            continue
        if definition is None:
            readerror("%s: unit '%s' lacks a definition at line %d of '%s'\n"
                      % (S.progname, name, linenum, file))
            continue
        if name.endswith("-"):
            result = newprefix(name, definition, counts["prefix"], linenum, file, warn, redefinition)
        elif "[" in name:
            result = newtable(name, definition, counts["func"], linenum, file, warn, redefinition)
        elif "(" in name:
            result = newfunction(name, definition, counts["func"], linenum, file, warn, redefinition)
        else:
            result = newunit(name, definition, counts["unit"], linenum, file,
                             warn if errfile else None, redefinition, False)
        if result:
            goterr = True
    return S.E_BADFILE if goterr else 0
