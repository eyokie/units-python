#!/usr/bin/env python3
"""Differential test: run the original C units and this port on the same input.

Usage: compare.py /path/to/compiled/units
"""
import difflib
import os
import random
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gnuunits import database as db, state as S  # noqa: E402

C_UNITS = os.path.abspath(sys.argv[1])
PY_UNITS = [sys.executable, os.path.join(ROOT, "units.py")]
DATA = os.path.join(ROOT, "definitions.units")
ENV = dict(os.environ, LC_ALL="C.UTF-8", LANG="C.UTF-8", PAGER="cat", HOME="/nonexistent")
COMMON = ["-f", DATA, "-l", "en_US"]
failures = total = 0


def run(cmd, args, stdin):
    p = subprocess.run(cmd + COMMON + args, input=stdin.encode(), env=ENV,
                       capture_output=True, timeout=600, cwd="/tmp")
    out = p.stdout.decode(errors="replace").replace(" (Python port)", "")
    # the C binary only mentions a data file it finds in its install directory
    out = out.replace("To learn about the available units look in '%s'\n\n" % DATA, "")
    err = p.stderr.decode(errors="replace").replace(C_UNITS + ":", "units:")
    return out, err, p.returncode


def check(label, args, stdin=""):
    global failures, total
    total += 1
    c, p = run([C_UNITS], args, stdin), run(PY_UNITS, args, stdin)
    if c != p:
        failures += 1
        print("DIFF [%s] %r" % (label, args))
        for i, name in enumerate(("stdout", "stderr")):
            if c[i] != p[i]:
                d = list(difflib.unified_diff(c[i].splitlines(), p[i].splitlines(),
                                              "C", "python", n=2, lineterm=""))
                print(name, "(%d diff lines)" % len(d))
                print("\n".join(d[:30]))
        if c[2] != p[2]:
            print("exit status", c[2], p[2])


ONE_SHOT = """
6 ft|m
tempF(212)|tempC
tempF(212)
2 m + 3 ft|ft;in
m|ft
Hz|s
60 Hz|s
5 kg|m
m/s|
1|2 cup|tbsp
3|8 in|
100 mi/hr|furlong/fortnight
sin(30 deg)|
asin(.5)|deg
atan2|
sqrt(acre)|ft
cuberoot(bushel)|
(1|2)^2|
2^0.5 m|
m^0.5|
(4 m^2)^0.5|
8^1|3|
-2^2|
-3 - -2|
2^3^2|
2**3**2|
1/2 m|
1|2 m|
m per s s|
3 4 5|
2*3/4*5|
log(100)|
log2(8)|
log17(289)|
ln(-1)|
ln(0)|
exp(1000)|
exp(-1000)|
asin(2)|
1e400|
1e-400|
1e308 * 1e10|
1/0|
0/0|
sqrt(-1)|
(-8)^(1|3)|
0^-1|
factorial(5)|
factorial(2.5)|
factorial(-1)|
Gamma(0)|
lnGamma(.5)|
acosh(0)|
floor(-0.5)|
round(2.5)|
ceil(1.2)|
0x1F|
1.2.3|
3 meter2|
meter_2|
x2y|
m.|
m )|
(m|
m + s|
2 +|
^2|
per s|
/s|
~tempF|
tempF|
~circlearea|
circlearea|
gasmark|
~gasmark|
zincgauge|
circlearea(2m)|
circlearea(2)|
m^2|circlearea
m|circlearea
tempC(100)|tempF
300 K|tempF
m|tempF
gasmark(5)|tempF
tempF(400)|gasmark
pH(3)|
windchill(10 mph, tempF(20))|tempF
windchill(10 mph)|
heatindex|
wiregauge(10)|mm
mm|wiregauge
dB(3)|
musicalfifth|
10 hr|time
3.5 hr|hms
2 m|usvolume
12 ft|uswt
1 day|yr;day;hr
-12.5 in|ft;in
100 in|ft;in;1|8 in
100 in|ft;;
100 in|ft;kg
100 in|;ft
100 in|ft;in;
1 m|ft;in;1|16 in
1.5 lb|lb;oz
1e20 m|m;mm
_|
$|
1 dollar|euro
7 USdollar_1970|
|
    |
kilo|
micro|
µm|nm
2 µ|
m²|
3 ½ ft|
a − b|
5 × 3|
10 ÷ 4|
ångström|m
°C|
degF|
brix(20)|
π|
"km"|
help|
meters|feet
inches|cm
flies|
kilometers|miles
1000000 dozen|gross
"""

FLAGS = [["-t"], ["-v"], ["--compact"], ["-1"], ["-s"], ["-p"], ["--oldstar"],
         ["-r"], ["-S"], ["-n"], ["-d", "max"], ["-d", "3"], ["-e"],
         ["-o", "%.12f"], ["-o", "%10.3E"], ["-o", "%.6a"], ["-o", "%#.4g"],
         ["-u", "gauss"], ["-u", "natural"], ["-u", "si"], ["-q"]]

for case in ONE_SHOT.strip().split("\n"):
    have, _, want = case.rpartition("|")
    # '|' is also the fraction operator, so allow only one split
    if case.endswith("|"):
        have, want = case[:-1], ""
    args = ["--", have] + ([want] if want else [])
    check("oneshot", args)

for flags in FLAGS:
    for have, want in (("100 in", "ft;in;1|8 in"), ("3 kg m/s^2", "lbf"),
                       ("60 Hz", "s"), ("2 m - 3 m", None), ("3*4/5*6", None),
                       ("m*s/kg*A", None), ("17 in", "1|4 in"), ("abampere", None),
                       ("tempF(70)", "tempC"), ("1234567 m", "km;m;cm")):
        check("flags", flags + ["--", have] + ([want] if want else []))

for args in (["--conformable", "m"], ["--conformable", "tempF(0)"],
             ["--conformable", "W"], ["--list-units"], ["--check"],
             ["--check-verbose"], ["-d", "0", "m"], ["-o", "%d", "m"],
             ["-d", "99", "m"], ["a", "b", "c"], ["--bogus"], ["-Z"], ["--digits"], ["-f"],
             ["--terse=1"], ["--check", "x"]):
        check("modes", args)

SESSION = """
help
search
search furlong
search _
set
set digits=12
set
set d=max
set exponential=y
set
set exp=n
set format=%.3f
set format = %#.5g
set format=%q
set terse=y
set t
set t=n
set verbose=0
set v=5
set verbose=2
set bogus=1
set round
set round=yes
set strict=1
set unitlists=n
set unitlists=y
set showfactor=y
set oneline
set compact=y
set compact=n
set quiet=maybe
set digits=8
_
2 m
ft
_ * 3
m
_^2

_2
m^2
_speed = 55 mph
_speed
km/hr
_frozen:= _speed * 2 hr
_frozen
mi
bad = 3
_ok = 2 +
search _
help nothingatall
version
6 ft   # a comment
m
m
?
tempF
~tempF
usvolume
3 gal
usvolume
3 kg
?
q
3 gal
gal;qt;pt
5 m
tempF
5 m
circlearea
-3 m^2
circlearea
2 ft
3 ft + 2 kg
2 ft +
(((
2 ft
s
ft^
2 ft
foo
foot
quit
"""
check("session", [], SESSION)
check("session-v", ["-v"], SESSION)

S.mylocale, S.utf8mode = "en_US", True
os.environ.update(ENV)
counts = {"unit": [0], "prefix": [0], "func": [0]}
db.readunits(DATA, True, counts)

names = (list(db.units) + [p + "-" for p in db.prefixes] + list(db.functions)
         + ["~" + f for f in db.functions] + list(db.aliases))
names = [n.rstrip("-") for n in names]
check("every definition", [], "".join("%s\n\n" % n for n in names))
check("every definition, max digits", ["-d", "max"], "".join("%s\n\n" % n for n in names))

rng = random.Random(1)
ATOMS = ["m", "ft", "s", "kg", "2", "3.5", "1|2", "0", "radian", "deg", "N",
         "kilo", "meters", "dozen", "%", "e", "pi", "K", "mol", "bit", "1e3", "_"]
FUNCS = ["sqrt", "cuberoot", "sin", "cos", "tan", "atan", "ln", "log", "exp",
         "floor", "round", "tempF", "tempC", "circlearea", "~circlearea", "asin"]
OPS = [" ", " * ", "*", "/", " per ", " + ", " - ", "-", "^", "**", "|"]


def expr(depth=0):
    r = rng.random()
    if depth > 3 or r < .35:
        return rng.choice(ATOMS)
    if r < .45:
        return "(" + expr(depth + 1) + ")"
    if r < .55:
        return rng.choice(FUNCS) + "(" + expr(depth + 1) + ")"
    if r < .6:
        return "-" + expr(depth + 1)
    if r < .7:
        return expr(depth + 1) + "^" + rng.choice(["2", "3", "-1", "(1|2)", "0.5", "0"])
    return expr(depth + 1) + rng.choice(OPS) + expr(depth + 1)


for batch in range(20):
    # a bare number after each line clears the C parser's stale error flag
    text = "".join("%s\n2\n%s\n2\n" % (expr(), "" if rng.random() < .6 else expr())
                   for _ in range(250))
    check("fuzz %d" % batch, ["-d", "10"] if batch % 2 else [], text)

print("%d comparisons, %d differ" % (total, failures))
sys.exit(1 if failures else 0)
