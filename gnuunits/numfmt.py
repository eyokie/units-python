"""The numeric output format: -d, -e, -o and 'set format'."""
from . import state as S
from .output import err

FORMAT_TYPES = "gGeEfFaA"


def setnumformat():
    nf = S.num_format
    width = "%d" % nf.width if nf.width > 0 else ""
    nf.format = "%%%s%s.%d%c" % (nf.flags, width, nf.precision, nf.type)


def checksigdigits(arg):
    nf = S.num_format
    if arg == "max":
        nf.precision = S.MAXPRECISION
        return 0
    try:
        value = int(arg.lstrip()) if arg else 0
        if arg != arg.rstrip() or "_" in arg:
            raise ValueError
    except ValueError:
        err("%s: invalid significant digits (%s)--integer value or 'max' required\n"
            % (S.progname, arg))
        return -1
    if value <= 0:
        err("%s: number of significant digits must be positive\n" % S.progname)
        return -1
    if nf.type in "EeGg" and value > S.MAXPRECISION:
        err("%s: too many significant digits (%d) for '%c' format--using maximum value (%d)\n"
            % (S.progname, value, nf.type, S.MAXPRECISION))
        value = S.MAXPRECISION
    nf.precision = value
    return 0


def _digits(text, pos):
    end = pos
    while end < len(text) and text[end] in "0123456789":
        end += 1
    return int(text[pos:end] or 0), end


def parsenumformat():
    """Validate num_format.format and extract its parts; nonzero if invalid."""
    nf = S.num_format
    fmt = nf.format
    errors = []

    def fail(message):
        errors.append(message)
        err("%s: %s\n" % (S.progname, message))

    def invalid():
        err("%s: invalid number format specification (%s)\n" % (S.progname, fmt))
        err("%s: valid specification is %%[flags][width][.precision]type\n" % S.progname)
        return -1

    if not fmt.startswith("%"):
        fail("number format specification must start with '%'")
    elif fmt.count("%") > 1:
        fail("only one '%' allowed in number format specification")
    if fmt.count(".") > 1:
        fail("only one '.' allowed in number format specification")
    pos = 1
    while pos < len(fmt) and fmt[pos] in "+-# 0'":
        pos += 1
    nf.flags = fmt[1:pos]
    for modifier in ("hh", "ll"):
        if modifier in fmt:
            fail("type length modifier (%s) not supported" % modifier)
            break
    else:
        for c in fmt:
            if c in "hjLltz":
                fail("type length modifier (%c) not supported" % c)
                break
    valid = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.0123456789"
    for c in fmt[pos:]:
        if c not in valid:
            fail("invalid character (%c) in width, precision, or type" % c)
            break
    if errors:
        return invalid()
    nf.width, pos = _digits(fmt, pos)
    if fmt[pos:pos + 1] == ".":
        nf.precision, pos = _digits(fmt, pos + 1)
    else:
        nf.precision = 6
    kind = fmt[pos:]
    if not kind:
        fail("missing format type")
    elif kind[0] not in FORMAT_TYPES:
        fail("invalid format type (%c)--valid types are [%s]" % (kind[0], FORMAT_TYPES))
    elif len(kind) > 1:
        fail("invalid character(s) (%s) after format type" % kind[1:])
    else:
        nf.type = kind
    if nf.precision == 0 and nf.type in "Gg":
        nf.precision = 1
    return invalid() if errors else 0
