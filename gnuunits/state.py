"""Global program state (the C program's global variables) and constants."""
import math

# ---- error codes and messages ---------------------------------------------
(E_NORMAL, E_PARSE, E_PRODOVERFLOW, E_REDUCE, E_CIRCULARDEF, E_BADSUM,
 E_NOTANUMBER, E_NOTROOT, E_UNKNOWNUNIT, E_FUNC, E_BADFUNCTYPE,
 E_BADFUNCARG, E_NOTINDOMAIN, E_BADFUNCDIMEN, E_NOINVERSE, E_PARSEMEM,
 E_FUNARGDEF, E_FILE, E_BADFILE, E_MEMORY, E_BADNUM, E_UNITEND, E_LASTUNSET,
 E_IRRATIONAL_EXPONENT, E_BASE_NOTROOT, E_DIMEXPONENT, E_NOTAFUNC,
 E_OVERFLOW, E_UNDERFLOW, E_TOOMANYARGS, E_TOOFEWARGS, E_ARGSNOFUNC,
 E_BADCOMPOPERATOR, E_BADCOMP) = range(34)

ERRORMSG = (
    "Successful completion",
    "Parse error",
    "Product overflow",
    "Unit reduction error (bad unit definition)",
    "Circular unit definition",
    "Invalid sum or difference of non-conformable units",
    "Unit not dimensionless",
    "Unit not a root",
    "Unknown unit",
    "Bad argument",
    "Weird nonlinear unit type (bug in program)",
    "Function argument has wrong dimension",
    "Argument of function outside domain",
    "Nonlinear unit definition has unit error",
    "No inverse defined",
    "Parser memory overflow (recursive function definition?)",
    "Argument wrong dimension or bad nonlinear unit definition",
    "Cannot open units file",
    "Units file contains errors",
    "Memory allocation error",
    "Malformed number",
    "Unit name ends with a digit other than 0 or 1 without preceding '_'",
    "No previous result; '_' not set",
    "Base unit not dimensionless; rational exponent required",
    "Base unit not a root",
    "Exponent not dimensionless",
    "Unknown function name",
    "Overflow: number too large",
    "Underflow: number too small",
    "Too many arguments to function",
    "Not enough arguments to function",
    "Multiple arguments without valid function",
    "Unknown comparison",
    "Invalid comparison of non-conformable units",
)

INVALID_UTF8 = "invalid/nonprinting UTF-8"
PRIMITIVECHAR = "!"
COMMENTCHAR = "#"
UNITSEPCHAR = ";"
NODIM = "!dimensionless"
NOERROR_KEYWORD = "noerror "
MAXSUBUNITS = 100
MAXPRECISION = 15          # DBL_DIG
DEFAULTPRECISION = 8
DEFAULTTYPE = "g"
DBL_EPSILON = 2.220446049250313e-16

EXIT_COMMANDS = ("quit", "exit")
ALL_COMMANDS = ("quit", "exit", "help", "info", "search", "set", "?", "version")
BUILTINS = ("sin", "cos", "tan", "csc", "secant", "cot", "ln", "log", "exp",
            "acos", "atan", "asin", "acsc", "asecant", "acot", "sqrt",
            "cuberoot", "per", "sinh", "cosh", "tanh", "asinh", "atanh",
            "acosh", "csch", "sech", "coth", "acsch", "acoth", "asech")


class Flags:
    listallunits = False
    interactive = True
    unitlists = True
    oneline = False
    quiet = False
    round = False
    showconformable = False
    showfactor = False
    strictconvert = False
    unitcheck = 0
    verbose = 1
    readline = False


class ParserFlags:
    oldstar = False        # '*' has higher precedence than '/'
    minusminus = True      # '-' means subtraction


class NumFormat:
    flags = ""
    format = None
    width = 0
    precision = DEFAULTPRECISION
    type = DEFAULTTYPE


flags = Flags()
parserflags = ParserFlags()
num_format = NumFormat()

powerstring = "^"
progname = "units"
mylocale = "en_US"
utf8mode = True
promptprefix = None
deftext = "        Definition: "
pager = None
logfile = None

# error state shared between the parser and the math wrappers (C's errno)
errno = 0

# last result, for '_'
lastunit = None

# parameters of the nonlinear unit currently being evaluated
function_parameters = {}

# name of the last irreducible (unknown) unit
irreducible = None


def isfinite(x):
    return math.isfinite(x)
