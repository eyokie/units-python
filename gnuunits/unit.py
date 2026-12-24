"""The unit data type: a factor times lists of numerator/denominator names.

An empty string in a list marks a cancelled slot (NULLUNIT in the C source).
The slot handling is kept identical to the original because it determines the
order in which definitions are multiplied, and so the last bits of results.
"""
from . import state as S
from .mathfns import cdiv


class Unit:
    __slots__ = ("factor", "num", "den")

    def __init__(self, factor=1.0):
        self.factor = factor
        self.num = []
        self.den = []

    def clear(self):
        """freeunit(): drop the unit names, keeping the factor."""
        self.num = []
        self.den = []

    def reset(self):
        self.factor = 1.0
        self.clear()

    def assign(self, other):
        """unitcopy()."""
        self.factor = other.factor
        self.num = list(other.num)
        self.den = list(other.den)

    def copy(self):
        u = Unit()
        u.assign(self)
        return u


def moveproduct(dest, src):
    d = 0
    for i, name in enumerate(src):
        if name == "":
            continue
        while d < len(dest) and dest[d] != "":
            d += 1
        if d >= S.MAXSUBUNITS - 1:
            return S.E_PRODOVERFLOW
        if d == len(dest):
            dest.append(name)
        else:
            dest[d] = name
        src[i] = ""
    return 0


def multunit(left, right):
    left.factor *= right.factor
    return moveproduct(left.num, right.num) or moveproduct(left.den, right.den)


def divunit(left, right):
    left.factor = cdiv(left.factor, right.factor)
    return moveproduct(left.num, right.den) or moveproduct(left.den, right.num)


def invertunit(u):
    u.factor = cdiv(1.0, u.factor)
    u.num, u.den = u.den, u.num


def sortunit(u):
    u.num.sort()
    u.den.sort()


def cancelunit(u):
    num, den = u.num, u.den
    i = j = 0
    while j < len(num) and i < len(den):
        if den[i] == num[j]:
            den[i] = num[j] = ""
            i += 1
            j += 1
        elif den[i] < num[j]:
            i += 1
        else:
            j += 1


def expunit(u, power):
    if power == 0:
        u.reset()
        return 0
    base_num = list(u.num)
    base_den = list(u.den)
    factor = u.factor
    if not any(base_num) and not any(base_den):
        for _ in range(1, min(power, 100000)):
            u.factor *= factor
        return 0
    for _ in range(1, power):
        u.factor *= factor
        for name in base_num:
            if name:
                if len(u.num) >= S.MAXSUBUNITS - 1:
                    return S.E_PRODOVERFLOW
                u.num.append(name)
        for name in base_den:
            if name:
                u.den.append(name)
                if len(u.den) >= S.MAXSUBUNITS - 1:
                    return S.E_PRODOVERFLOW
    return 0


def compareproducts(one, two, isdimless):
    """Return True if the two product lists differ."""
    i = j = 0
    n1, n2 = len(one), len(two)
    while i < n1 or j < n2:
        a = one[i] if i < n1 else None
        b = two[j] if j < n2 else None
        oneblank = a == "" or (a is not None and isdimless(a))
        twoblank = b == "" or (b is not None and isdimless(b))
        if a is None and not twoblank:
            return True
        if b is None and not oneblank:
            return True
        if oneblank:
            i += 1
        elif twoblank:
            j += 1
        elif a != b:
            return True
        else:
            i += 1
            j += 1
    return False


def compareunits(first, second, isdimless):
    """Return True if the (reduced, sorted, cancelled) units are incompatible."""
    return (compareproducts(first.num, second.num, isdimless)
            or compareproducts(first.den, second.den, isdimless))


def ignore_nothing(name):
    return False
