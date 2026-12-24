"""C library behaviour that the output depends on: printf, strtod, wcswidth."""
import math
import re
import sys
import unicodedata

from . import state as S


def _hexfloat(x, spec_flags, width, precision, upper):
    """printf %a, which Python lacks."""
    sign = "-" if math.copysign(1.0, x) < 0 else ("+" if "+" in spec_flags
                                                  else " " if " " in spec_flags else "")
    x = abs(x)
    if not math.isfinite(x):
        body = "inf" if math.isinf(x) else "nan"
        prefix = ""
    else:
        mant, exp = x.hex()[2:].split("p")
        lead, frac = mant.split(".") if "." in mant else (mant, "")
        lead, frac, exp = int(lead), frac.ljust(13, "0"), int(exp)
        if x == 0:
            frac, exp = "0" * 13, 0
        if precision is None:
            frac = frac.rstrip("0")
        elif precision < 13:
            whole = int("%x%s" % (lead, frac), 16)
            shift = 4 * (13 - precision)
            q, r = divmod(whole, 1 << shift)
            half = 1 << (shift - 1)
            if r > half or (r == half and q & 1):
                q += 1
            lead = q >> (4 * precision)
            frac = "%0*x" % (precision, q & ((1 << 4 * precision) - 1)) if precision else ""
        else:
            frac = frac.ljust(precision, "0")
        point = "." if frac or "#" in spec_flags else ""
        prefix, body = "0x", "%x%s%sp%+d" % (lead, point, frac, exp)
    pad = max(0, width - len(sign + prefix + body))
    if "-" in spec_flags:
        res = sign + prefix + body + " " * pad
    elif "0" in spec_flags and math.isfinite(x):
        res = sign + prefix + "0" * pad + body
    else:
        res = " " * pad + sign + prefix + body
    return res.upper() if upper else res


_SPEC = re.compile(r"%([-+# 0']*)(\d*)(?:\.(\d*))?([gGeEfFaA])$")


def cformat(fmt, value):
    """Equivalent of printf(fmt, value) for a single double conversion."""
    m = _SPEC.match(fmt)
    if not m:
        return fmt % value
    flags, width, precision, ctype = m.groups()
    width = int(width) if width else 0
    precision = None if precision is None else int(precision or 0)
    # The C program never sets LC_NUMERIC, so the ' flag groups nothing.
    flags = flags.replace("'", "")
    if ctype in "aA":
        return _hexfloat(value, flags, width, precision, ctype == "A")
    spec = "%" + flags + (str(width) if width else "")
    if precision is not None:
        spec += ".%d" % precision
    if not math.isfinite(value):
        # C never zero-pads inf/nan, and shows the sign of a negative nan
        spec = "%" + flags.replace("0", "").replace("#", "") + (str(width) if width else "") + "s"
        text = "inf" if math.isinf(value) else "nan"
        if math.copysign(1.0, value) < 0:
            text = "-" + text
        elif "+" in flags:
            text = "+" + text
        elif " " in flags:
            text = " " + text
        return spec % (text.upper() if ctype.isupper() else text)
    return (spec + ctype) % value


def fmtnum(value):
    """Format a number with the user's selected output format."""
    return cformat(S.num_format.format, value)


def errnum(value):
    return "%.8g" % value


_STRTOD = re.compile(
    r"[ \t\n\v\f\r]*[+-]?(?:"
    r"(?P<hex>0[xX](?:[0-9a-fA-F]+(?:\.[0-9a-fA-F]*)?|\.[0-9a-fA-F]+)(?:[pP][+-]?\d+)?)"
    r"|(?P<dec>(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)"
    r"|(?P<inf>(?i:infinity|inf))"
    r"|(?P<nan>(?i:nan)(?:\([0-9A-Za-z_]*\))?))", re.ASCII)


def strtod(text, pos=0):
    """Return (value, end, range_error) like C strtod; end == pos if no number."""
    m = _STRTOD.match(text, pos)
    if not m:
        return 0.0, pos, False
    token = m.group(0).strip()
    negative = token.startswith("-")
    erange = False
    if m.group("hex"):
        try:
            value = float.fromhex(token)
        except OverflowError:
            value, erange = math.copysign(math.inf, -1 if negative else 1), True
        mantissa = re.split("[pP]", m.group("hex")[2:])[0]
    elif m.group("dec"):
        value = float(token)
        erange = math.isinf(value)
        mantissa = re.split("[eE]", m.group("dec"))[0]
    elif m.group("inf"):
        return (-math.inf if negative else math.inf), m.end(), False
    else:
        return (-math.nan if negative else math.nan), m.end(), False
    if abs(value) < sys.float_info.min and mantissa.strip("0."):
        erange = True
    return value, m.end(), erange


def charwidth(c):
    o = ord(c)
    if o < 32 or 0x7f <= o < 0xa0 or 0xd800 <= o <= 0xdfff:
        return -1
    if o < 0x300:
        return 1
    if unicodedata.category(c) in ("Mn", "Me", "Cf"):
        return 0
    if unicodedata.east_asian_width(c) in ("W", "F"):
        return 2
    return 1


def strwidth(s):
    """Printed width of s; -1 if it contains invalid or nonprinting characters."""
    if not S.utf8mode:
        return len(s.encode("utf-8", "surrogateescape"))
    if s.isascii() and s.isprintable():
        return len(s)
    total = 0
    for c in s:
        w = charwidth(c)
        if w < 0:
            return -1
        total += w
    return total
