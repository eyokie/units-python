"""Command line processing and program startup."""
import getopt
import os
import signal
import sys
import time

from . import state as S
from . import database as db
from . import files
from .check import checkunits
from .display import (processunit, processwant, replacealias, showanswer,
                      showdefinition, showfunc, showfuncdefinition,
                      showunitlist, showunitlistdef, NOPOINT)
from .info import printversion
from .listing import page, tryallunits
from .numfmt import checksigdigits, parsenumformat, setnumformat
from .output import err
from .texts import USAGE

MAXFILES = 25
SHORTOPTIONS = "VIUu:vqechSstf:o:d:mnpr1l:L:8H:"
LONGOPTIONS = [
    "list-units", "check", "check-verbose", "compact", "digits=", "exponential",
    "file=", "help", "history=", "info", "locale=", "log=", "minus", "newstar",
    "nolists", "oldstar", "one-line", "output-format=", "product", "quiet",
    "round", "show-factor", "conformable", "silent", "strict", "terse",
    "unitsfile", "units=", "verbose", "verbose-check", "version"]


def usage():
    unitsfile = files.findunitsfile(files.NOERRMSG)
    text = USAGE % (S.progname, S.DEFAULTPRECISION, S.DEFAULTPRECISION, S.DEFAULTTYPE)
    if unitsfile:
        text += "\nTo learn about the available units look in '%s'\n\n" % unitsfile
    else:
        text += "Units data file '%s' not found.\n\n" % files.UNITSFILE
    text += "Report bugs in the original GNU Units to adrianm@gnu.org.\n\n"
    page(text, text.count("\n") + 4)


def helpmsg():
    err("\nTry '%s --help' for more information.\n" % S.progname)
    raise SystemExit(1)


class Options:
    def __init__(self):
        self.unitsfiles = []
        self.logfile = None
        self.historyfile = files.personalfile(None, files.HISTORY_FILE, True)[0]
        self.have = self.want = None


def _getopt_message(e):
    """Word option errors the way glibc's getopt_long does."""
    short = len(e.opt) == 1
    name = "-- '%s'" % e.opt if short else "'--%s'" % e.opt
    if "requires argument" in e.msg:
        return ("option requires an argument %s" % name if short
                else "option %s requires an argument" % name)
    if "must not have" in e.msg:
        return "option %s doesn't allow an argument" % name
    if "not a unique prefix" in e.msg:
        return "option %s is ambiguous" % name
    return "invalid option %s" % name if short else "unrecognized option %s" % name


def processargs(argv):
    o = Options()
    flags, nf = S.flags, S.num_format
    try:
        optlist, args = getopt.gnu_getopt(argv, SHORTOPTIONS, LONGOPTIONS)
    except getopt.GetoptError as e:
        err("%s: %s\n" % (S.progname, _getopt_message(e)))
        helpmsg()
    digits = None
    doversion = False
    unitsystem = None
    for opt, arg in optlist:
        if opt in ("-m", "--minus"):
            S.parserflags.minusminus = True
        elif opt in ("-p", "--product"):
            S.parserflags.minusminus = False
        elif opt == "--oldstar":
            S.parserflags.oldstar = True
        elif opt == "--newstar":
            S.parserflags.oldstar = False
        elif opt in ("-t", "--terse"):
            flags.oneline = flags.quiet = flags.strictconvert = True
            flags.verbose = 0
        elif opt in ("-d", "--digits"):
            digits = arg
            nf.format = None
        elif opt in ("-e", "--exponential"):
            nf.type = "e"
            nf.format = None
        elif opt in ("-o", "--output-format"):
            nf.format = arg
            digits = None
        elif opt == "-c":
            flags.unitcheck = 1
        elif opt == "--check":
            flags.unitcheck = 1
        elif opt in ("--check-verbose", "--verbose-check"):
            flags.unitcheck = 2
        elif opt in ("-f", "--file"):
            if len(o.unitsfiles) == MAXFILES:
                err("At most %d -f specifications are allowed\n" % MAXFILES)
                raise SystemExit(1)
            if not arg:
                arg = files.findunitsfile(files.ERRMSG)
                if not arg:
                    raise SystemExit(1)
            o.unitsfiles.append(arg)
        elif opt in ("-L", "--log"):
            o.logfile = arg
        elif opt in ("-l", "--locale"):
            S.mylocale = arg
        elif opt in ("-n", "--nolists"):
            flags.unitlists = False
        elif opt in ("-q", "--quiet", "--silent"):
            flags.quiet = True
        elif opt in ("-r", "--round"):
            flags.round = True
        elif opt in ("-S", "--show-factor"):
            flags.showfactor = True
        elif opt in ("-s", "--strict"):
            flags.strictconvert = True
        elif opt in ("-v", "--verbose"):
            flags.verbose = 2
        elif opt == "--compact":
            flags.verbose = 0
        elif opt in ("-1", "--one-line"):
            flags.oneline = True
        elif opt in ("-I", "--info"):
            flags.verbose = 2
            doversion = True
        elif opt in ("-V", "--version"):
            doversion = True
        elif opt in ("-U", "--unitsfile"):
            print(files.findunitsfile(files.NOERRMSG) or "Units data file not found")
            raise SystemExit(0)
        elif opt in ("-u", "--units"):
            unitsystem = arg.lower()
        elif opt in ("-h", "--help"):
            usage()
            raise SystemExit(0)
        elif opt in ("-H", "--history"):
            o.historyfile = arg or None
        elif opt == "--list-units":
            flags.listallunits = True
        elif opt == "--conformable":
            flags.showconformable = True
        else:
            helpmsg()

    if digits is not None and checksigdigits(digits) < 0:
        raise SystemExit(1)
    S.mylocale = S.mylocale.split(".")[0]
    if doversion:
        printversion()
        raise SystemExit(0)
    if unitsystem:
        os.environ["UNITS_SYSTEM"] = unitsystem

    flags.interactive = True
    if flags.unitcheck:
        if args:
            err("Too many arguments (arguments are not allowed with -c).\n")
            helpmsg()
    elif len(args) == 2:
        if flags.showconformable:
            err("Too many arguments (only one unit expression allowed with '--conformable').\n")
            helpmsg()
        flags.quiet = True
        flags.interactive = False
        o.have, o.want = args
    elif len(args) == 1:
        flags.quiet = True
        flags.interactive = False
        o.have = args[0]
    elif len(args) > 2:
        err("Too many arguments (maybe you need quotes).\n")
        helpmsg()
    return o


def checklocale():
    import locale
    try:
        name = locale.setlocale(locale.LC_CTYPE, "")
    except locale.Error:
        name = "en_US"
    if os.name == "nt":
        S.utf8mode = True
        name = name.split(".")[0]
        name = files.remaplocale(os.environ.get("UNITSLOCALEMAP") or
                                 os.path.join(files.progdir, files.LOCALEMAP), name)
        name = os.environ.get("LANG", name)
    else:
        S.utf8mode = locale.nl_langinfo(locale.CODESET) == "UTF-8"
    S.mylocale = name.split(".")[0]


def setup_streams():
    encoding = "utf-8" if S.utf8mode else None
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            if encoding:
                stream.reconfigure(encoding=encoding, errors="surrogateescape")
            else:
                stream.reconfigure(errors="surrogateescape")
        except (AttributeError, ValueError):
            pass


def one_shot(havestr, wantstr):
    """Non-interactive conversion.  Returns the exit status."""
    def clean(text):
        text = db.replacectrlchars(text)
        return text

    havestr = clean(havestr)
    wantstr = None if wantstr is None else clean(wantstr)
    from .cfmt import strwidth
    for text in (havestr, wantstr):
        if text is not None and S.utf8mode and strwidth(text) < 0:
            print("Error: %s on input" % S.INVALID_UTF8)
            return 1
    havestr = db.removespaces(db.replace_operators(havestr))
    if wantstr is not None:
        wantstr = db.removespaces(db.replace_operators(wantstr))
    if db.fnlookup(havestr):
        showfuncdefinition(db.fnlookup(havestr), False)
        return 0
    if db.invfnlookup(havestr):
        showfuncdefinition(db.invfnlookup(havestr), True)
        return 0
    if havestr in db.aliases:
        showunitlistdef(db.aliases[havestr])
        return 0
    have = processunit(havestr, NOPOINT)
    if have is None:
        return 1
    if S.flags.showconformable:
        tryallunits(have, None)
        return 0
    if wantstr is None:
        showdefinition(havestr, have)
        return 0
    wantstr, failed = replacealias(wantstr)
    if failed:
        return 1
    func = db.fnlookup(wantstr)
    if func:
        return 1 if showfunc(havestr, have, func) else 0
    failed, want = processwant(wantstr, NOPOINT)
    if failed:
        return 1
    if S.UNITSEPCHAR in wantstr:
        if want is None:
            return 1 if showunitlist(havestr, have, wantstr) else 0
    return 1 if showanswer(havestr, have, wantstr, want) else 0


def _run(argv):
    checklocale()
    setup_streams()
    S.pager = os.environ.get("PAGER")
    o = processargs(argv)
    flags, nf = S.flags, S.num_format

    if o.logfile:
        if not flags.interactive:
            err("Log file '%s' ignored in non-interactive mode.\n" % o.logfile)
        else:
            try:
                S.logfile = open(o.logfile, "a", encoding="utf-8", errors="surrogateescape")
            except OSError as e:
                err("%s: cannot write to log file '%s'.  : %s\n" % (S.progname, o.logfile, e.strerror))
                return 1
            S.logfile.write("### Log started %s\n \n" % time.ctime())

    if nf.format is not None:
        if parsenumformat():
            return 1
    else:
        if nf.type in "Ee":
            nf.precision -= 1
        setnumformat()
    if flags.verbose == 0:
        S.deftext = ""

    if not o.unitsfiles:
        unitsfile = files.findunitsfile(files.ERRMSG)
        if not unitsfile:
            return 1
        o.unitsfiles = [unitsfile]
        personal = files.personalfile(files.HOME_UNITS_ENV, files.HOMEUNITSFILE, False)[0]
        if personal:
            o.unitsfiles.append(personal)

    if flags.listallunits:
        flags.quiet = True
    counts = {"unit": [0], "prefix": [0], "func": [0]}
    for filename in o.unitsfiles:
        if db.readunits(filename, True, counts) == S.E_FILE:
            return 1

    if flags.listallunits:
        tryallunits(None, None)
        return 0
    if not flags.quiet:
        print("%d units, %d prefixes, %d nonlinear units\n"
              % (counts["unit"][0], counts["prefix"][0], counts["func"][0]))
    if flags.unitcheck:
        checkunits(flags.unitcheck == 2 or flags.verbose == 2)
        return 0
    if not flags.interactive:
        return one_shot(o.have, o.want)

    from .interactive import Query, Readline, run
    rl = None
    if sys.stdin.isatty():
        rl = Readline(o.historyfile)

    def finish(*_):
        if rl:
            rl.save()

    def terminate(signum, _frame):
        finish()
        if S.logfile:
            S.logfile.write("\n")
            S.logfile.close()
        signal.signal(signum, signal.SIG_DFL)
        os.kill(os.getpid(), signum)

    signal.signal(signal.SIGINT, terminate)
    signal.signal(signal.SIGTERM, terminate)
    if hasattr(signal, "SIGQUIT"):
        signal.signal(signal.SIGQUIT, signal.SIG_IGN)
    try:
        run(Query())
    finally:
        finish()
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    sys.setrecursionlimit(10000)
    try:
        status = _run(argv)
        sys.stdout.flush()
    except SystemExit as e:
        status = e.code
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        status = 1
    except KeyboardInterrupt:
        status = 130
    finally:
        if S.logfile and not S.logfile.closed:
            S.logfile.write("\n")
            S.logfile.close()
            S.logfile = None
    return status
