"""The interactive prompt: help, search, set, readline and the main loop."""
import os
import re
import subprocess
import sys

from . import state as S
from . import database as db
from .cfmt import strwidth
from .display import (checkunitlist, definevariable, processunit, processwant,
                      replacealias, showanswer, showdefinition, showfunc,
                      showfuncdefinition, showunitlist, showunitlistdef, tight)
from .files import findunitsfile, HISTORY_FILE, NOERRMSG, personalfile
from .info import printversion
from .listing import find_pager, page, tryallunits
from .numfmt import parsenumformat, setnumformat
from .output import err, line, out
from .texts import HELP

QUERYHAVE = "You have: "
QUERYWANT = "You want: "
MAXHISTORYFILE = 5000


class Query:
    def __init__(self):
        self.set()

    def set(self):
        if S.flags.quiet:
            self.have = self.want = ""
        else:
            prefix = S.promptprefix or ""
            self.have = prefix + QUERYHAVE
            self.want = " " * len(prefix) + QUERYWANT
        self.havewidth = strwidth(self.have)
        self.wantwidth = strwidth(self.want)


# ---- readline --------------------------------------------------------------

def completions(text):
    """All completions of a partial unit name."""
    found = [n for n in db.aliases if n.startswith(text)]
    found += [n for n in S.BUILTINS if n.startswith(text)]
    found += [f.name for f in db.ordered_functions() if f.name.startswith(text)]
    found += [p.name for p in db.ordered_prefixes() if p.name.startswith(text)]
    ordered = db.ordered_units()
    found += [u.name for u in ordered if u.name.startswith(text)]
    prefix = db.plookup(text)
    if prefix and len(prefix.name) > 1:
        rest = text[len(prefix.name):]
        found += [prefix.name + u.name for u in ordered if u.name.startswith(rest)]
    return list(dict.fromkeys(found))


class Readline:
    def __init__(self, historyfile):
        self.module = None
        self.historyfile = historyfile
        try:
            import readline
        except ImportError:
            return
        self.module = readline
        S.flags.readline = True
        matches = []

        def completer(text, state):
            if state == 0:
                matches[:] = completions(text)
            return matches[state] if state < len(matches) else None

        readline.set_completer(completer)
        readline.set_completer_delims(" \t+-*/()|^;")
        if "libedit" in (readline.__doc__ or ""):
            readline.parse_and_bind("bind ^I rl_complete")
        else:
            readline.parse_and_bind("tab: complete")
        self.initial = 0
        if historyfile:
            try:
                readline.read_history_file(historyfile)
            except OSError:
                pass
            self.initial = readline.get_current_history_length()

    def save(self):
        readline = self.module
        if not readline or not self.historyfile:
            return
        new = readline.get_current_history_length() - self.initial
        if new <= 0:
            return
        try:
            readline.set_history_length(MAXHISTORYFILE)
            if hasattr(readline, "append_history_file") and os.path.exists(self.historyfile):
                readline.append_history_file(new, self.historyfile)
            else:
                readline.write_history_file(self.historyfile)
            self.initial = readline.get_current_history_length()
        except OSError as e:
            line("Unable to write history to '%s': %s" % (self.historyfile, e.strerror))


def getuser(prompt):
    """Read one line; exits the program at end of file."""
    while True:
        try:
            if S.flags.readline:
                text = input(prompt)
            else:
                sys.stdout.write(prompt)
                sys.stdout.flush()
                text = sys.stdin.readline()
                if not text:
                    raise EOFError
                # join backslash continuation lines
                text = text.rstrip("\n")
                while text.endswith("\\"):
                    text = text[:-1] + sys.stdin.readline().rstrip("\n")
        except EOFError:
            if not S.flags.quiet:
                line()
            raise SystemExit(0)
        text = text.translate({c: " " for c in list(range(32)) + [127]})
        if S.utf8mode and strwidth(text) < 0:
            line("Error: %s" % S.INVALID_UTF8)
            continue
        return text


# ---- help, search, quit ----------------------------------------------------

def _show_source(filename, linenumber):
    pager = find_pager()
    if pager and sys.stdin.isatty() and sys.stdout.isatty():
        quoted = '"%s"' % filename if " " in filename or os.name == "nt" else filename
        if os.name == "nt":
            linenumber = max(0, linenumber - 3)
        sys.stdout.flush()
        if subprocess.call("%s +%d %s" % (pager, linenumber, quoted), shell=True):
            err("%s: cannot invoke pager '%s' to display help\n" % (S.progname, pager))
        return
    # no pager or not a terminal: print the definition and its comments
    with open(filename, encoding="utf-8", errors="replace") as f:
        lines = f.read().split("\n")
    start = max(0, linenumber - 1)
    while start > 0 and lines[start - 1].startswith("#"):
        start -= 1
    line("%s, line %d:" % (filename, linenumber))
    for text in lines[start:linenumber + 5]:
        line(text)


def ishelpquery(text, have):
    """Handle '?', quit, search and help.  Returns True if handled."""
    if have is not None and text == "?":
        tryallunits(have, None)
        return True
    if text in S.EXIT_COMMANDS:
        raise SystemExit(0)
    if text.startswith("search"):
        rest = text[6:]
        if rest and rest[0] != " ":
            return False
        rest = rest.strip(" ")
        if not rest:
            out("\nType 'search text' to see a list of all unit names \n"
                "containing 'text' as a substring\n\n")
        else:
            tryallunits(None, rest)
        return True
    if not text.startswith("help"):
        return False
    rest = text[4:]
    if rest and rest[0] != " ":
        return False
    name = rest.strip(" ")
    if not name:
        unitsfile = findunitsfile(NOERRMSG)
        msg = HELP % (S.progname, QUERYHAVE, QUERYHAVE, QUERYWANT, QUERYWANT,
                      QUERYHAVE, QUERYWANT, QUERYHAVE, QUERYWANT, S.progname,
                      QUERYHAVE, QUERYWANT, QUERYWANT, "?", QUERYHAVE, QUERYWANT)
        if unitsfile:
            msg += "To learn about the available units look in '%s'\n\n" % unitsfile
        page(msg, msg.count("\n"))
        return True
    entry = (db.functions.get(name) or db.units.get(name)
             or db.prefixes.get(name) or db.aliases.get(name))
    if not entry:
        line("Unknown unit '%s'" % name)
    elif not entry.file:
        line("'%s' was defined at the prompt" % name)
    else:
        _show_source(entry.file, entry.linenumber)
    return True


# ---- the 'set' command -----------------------------------------------------

_SETTING = re.compile(r"\s*([a-z]+)(?:\s*=\s*([-a-zA-Z0-9!#$%&'()*+,./;<=>?@ ]+))?")
_last_type = None


def _yes(flag):
    return "yes" if flag else "no"


def _check_yn(tag, value):
    v = value.lower()
    if ("yes".startswith(v) and v) or v == "1":
        return True
    if ("no".startswith(v) and v) or v == "0":
        return False
    err("invalid value (%s) for %s; choices are \"y[es]\" or \"n[o]\"\n" % (v, tag))
    return None


def _setflag_yn(tag, value, attr):
    if value is not None:
        answer = _check_yn(tag, value)
        if answer is None:
            return
        setattr(S.flags, attr, answer)
    line("  %s = %s" % (tag, _yes(getattr(S.flags, attr))))


def _is_terse():
    f = S.flags
    return bool(f.oneline and f.quiet and f.strictconvert and f.verbose == 0)


def _ndigits():
    nf = S.num_format
    return nf.precision + 1 if nf.type in "Ee" else nf.precision


def _show_settings():
    f, nf = S.flags, S.num_format
    pad = " " * (22 + 5 + 2)

    def row(status, choices, desc):
        line("%-22s %s%s" % (status, "(%s) " % choices if choices else "", desc))

    def yn(tag, flag, default, desc):
        row(" %c%s = %s" % ("*" if flag != default else " ", tag, _yes(flag)), "y|n", desc)

    def ival(tag, value, default, choices, desc):
        row(" %c%s = %d" % ("*" if value != default else " ", tag, value), choices, desc)

    yn("q[uiet]", f.quiet, False, "do/don't suppress prompting")
    yn("o[neline]", f.oneline, False, "do/don't suppress the second line of output")
    yn("st[rict]", f.strictconvert, False, "do/don't suppress reciprocal unit conversion")
    line(pad + "(e.g., Hz<->s)")
    yn("t[erse]", _is_terse(), False, "do/don't give very terse output")
    yn("c[ompact]", _is_terse(), False, "do/don't suppress printing tab, SETFLAG, and '/'")
    line(pad + "characters in results")
    ival("v[erbose]", f.verbose, 1, "0|1|2", "amount of information shown")
    if nf.type in "EeGg":
        ival("d[igits]", _ndigits(), S.DEFAULTPRECISION, "", "number of significant digits in output")
    else:
        ival("d[digits]", _ndigits(), S.DEFAULTPRECISION, "",
             "number digits to the right of the decimal point")
    yn("e[xponential]", nf.type == "e", False, "do/don't use exponential (\"scientific\") notation")
    row(" %cf[ormat] = %s" % (" " if nf.format == "%.8g" else "*", nf.format), "",
        "printf(3) format specification")
    yn("u[nitlists]", f.unitlists, True, "do/don't allow conversion to unit lists")
    yn("r[ound]", f.round, False, "do/don't round last element of unit list output")
    line(pad + "to an integer")
    yn("sh[owfactor]", f.showfactor, False, "do/don't show non-unity factor before 1|x")
    line(pad + "in multi-unit output")


def iscommand(text, comment, query):
    """Handle version, info and set.  Returns True if handled."""
    global _last_type
    if text == "version":
        line("GNU Units version %s (Python port)" % _version())
        return True
    if text == "info":
        verbose = S.flags.verbose
        S.flags.verbose = 2
        printversion()
        S.flags.verbose = verbose
        return True
    if not text.startswith("set"):
        return False
    text = text.strip(" ")
    if text == "set":
        _show_settings()
        return True
    if S.logfile:
        S.logfile.write(text + "\n")
    p = text[3:]
    if not p.startswith(" "):
        return False
    p = p.lstrip(" ")
    m = _SETTING.match(p)
    if not m:
        err("invalid setting (%s)\n" % p)
        return True
    setting, value = m.group(1), m.group(2)
    if value is None:
        tail = p[len(setting):]
        if tail:
            err("invalid command (%s)%s\n" % (text, "--missing value" if "=" in tail else ""))
            return True

    nf, flags = S.num_format, S.flags

    def matches(tag, minimum):
        n = max(minimum, len(setting))
        return tag[:n] == setting[:n] and n <= len(setting)

    if matches("quiet", 1):
        _setflag_yn("quiet", value, "quiet")
        query.set()
    elif matches("oneline", 1):
        _setflag_yn("oneline", value, "oneline")
    elif matches("strict", 2):
        _setflag_yn("strict", value, "strictconvert")
    elif matches("terse", 1):
        if value is None:
            line("  terse = %s" % _yes(_is_terse()))
        else:
            answer = _check_yn("terse", value)
            if answer is not None:
                flags.oneline = flags.quiet = flags.strictconvert = answer
                flags.verbose = 0 if answer else 1
                line("  terse = %s" % _yes(answer))
                query.set()
    elif matches("compact", 1):
        if value is None:
            line("  compact = %d" % (flags.verbose == 0))
        else:
            answer = _check_yn("compact", value)
            if answer is not None:
                flags.verbose = 0 if answer else 1
                line("  compact = %s" % _yes(answer))
                line("  verbose = %d" % flags.verbose)
    elif matches("verbose", 1):
        if value is not None:
            try:
                number = int(value) if value.strip() else 0
            except ValueError:
                err("invalid value (%s) for verbose; integer required\n" % value)
                return True
            if not 0 <= number <= 2:
                err("invalid value (%d) for verbose; range is 0 to 2\n" % number)
                return True
            flags.verbose = number
        line("  verbose = %d" % flags.verbose)
    elif matches("unitlists", 1):
        _setflag_yn("unitlists", value, "unitlists")
    elif matches("round", 1):
        _setflag_yn("round", value, "round")
    elif matches("showfactor", 2):
        _setflag_yn("showfactor", value, "showfactor")
    elif matches("digits", 1):
        digits = _ndigits()
        old = nf.precision
        if value is not None:
            if value.strip() == "max":
                digits = nf.precision = S.MAXPRECISION
            else:
                try:
                    number = int(value)
                except ValueError:
                    err("invalid value (%s) for digits; integer required\n" % value)
                    return True
                if number < 1:
                    err("invalid value (%d) for digits; using minimum of 1\n" % number)
                    nf.precision = 1
                else:
                    if nf.type in "EeGg" and number > S.MAXPRECISION:
                        err("invalid value (%d) for digits; maximum for '%c' format is %d\n"
                            % (number, nf.type, S.MAXPRECISION))
                        digits = S.MAXPRECISION
                    else:
                        digits = number
                    nf.precision = digits - 1 if nf.type in "Ee" else digits
            if nf.precision != old:
                setnumformat()
        line("  digits = %d" % digits)
        line("  format = %s" % nf.format)
    elif matches("exponential", 1):
        if value is None:
            line("  exponential = %s" % _yes(nf.type in "Ee"))
        else:
            answer = _check_yn("exponential", value)
            if answer is None:
                return True
            if answer:
                reformat = nf.type not in "Ee"
                if reformat:
                    _last_type = nf.type
                if nf.type in "Gg":
                    nf.precision -= 1
                nf.type = "e"
            else:
                if _last_type:
                    nf.type = _last_type
                    if _last_type in "Gg":
                        nf.precision += 1
                else:
                    nf.precision += 1
                    nf.type = "g"
                reformat = True
            if reformat:
                setnumformat()
            line("  exponential = %s" % _yes(answer))
        line("  format = %s" % nf.format)
    elif matches("format", 1):
        if value is not None:
            # a '#' flag was mistaken for the start of a comment
            if comment is not None and value[-1] in "%-+0":
                value = "%s#%s" % (value, comment.split("#")[0].strip(" "))
            old = nf.format
            nf.format = value
            if parsenumformat():
                nf.format = old
        line("  format = %s" % nf.format)
    else:
        err("invalid setting (%s)\n" % setting)
    return True


def _version():
    from . import VERSION
    return VERSION


# ---- main loop -------------------------------------------------------------

def _read(prompt):
    text = getuser(prompt)
    text = db.replace_operators(text)
    text, comment = db.strip_comment(text)
    leading = len(text) - len(text.lstrip(" "))
    return db.removespaces(text), comment, leading


def _logcomment(text, comment):
    if S.logfile and comment is not None and not text:
        S.logfile.write("#%s\n" % comment)
        return True
    return False


def run(query):
    while True:
        # "You have:"
        have = None
        while True:
            sys.stdout.flush()
            havestr, comment, leading = _read(query.have)
            _logcomment(havestr, comment)
            if not havestr:
                continue
            if ishelpquery(havestr, None):
                continue
            if iscommand(havestr, comment, query):
                continue
            if definevariable(havestr, query.havewidth + leading):
                continue
            if (db.fnlookup(havestr) or db.invfnlookup(havestr)
                    or havestr in db.aliases):
                break
            have = processunit(havestr, query.havewidth + leading)
            if have is not None:
                break
        if S.logfile:
            S.logfile.write("From: %s%s\n" % (havestr, "\t#%s" % comment if comment is not None else ""))
        if havestr in db.aliases:
            showunitlistdef(db.aliases[havestr])
            continue
        if db.fnlookup(havestr):
            showfuncdefinition(db.fnlookup(havestr), False)
            continue
        if db.invfnlookup(havestr):
            showfuncdefinition(db.invfnlookup(havestr), True)
            continue

        # "You want:"
        while True:
            while True:
                sys.stdout.flush()
                wantstr, comment, leading = _read(query.want)
                repeat = _logcomment(wantstr, comment)
                if ishelpquery(wantstr, have):
                    repeat = True
                    line("%s%s" % (query.have, havestr))
                elif iscommand(wantstr, comment, query):
                    repeat = True
                if not repeat:
                    break
            wantstr, failed = replacealias(wantstr)
            if failed:
                continue
            want = None
            if not db.fnlookup(wantstr):
                failed, want = processwant(wantstr, query.wantwidth + leading)
                if failed:
                    continue
            break
        if S.logfile:
            S.logfile.write("To:   %s%s\n" % (tight(wantstr),
                                               "\t#%s" % comment if comment is not None else ""))
        if not wantstr:
            showdefinition(havestr, have)
        elif S.UNITSEPCHAR in wantstr:
            showunitlist(havestr, have, wantstr)
        elif db.fnlookup(wantstr):
            showfunc(havestr, have, db.fnlookup(wantstr))
        else:
            if want is None:        # unit lists disabled, or parsed earlier
                want = processunit(wantstr, -1)
            if want is not None:
                showanswer(havestr, have, wantstr, want)
        S.lastunit = have.copy()
