"""Locating the data files and the user's personal files."""
import os

from . import state as S
from .output import err

UNITSFILE = "definitions.units"
LOCALEMAP = "locale_map.txt"
HOME_UNITS_ENV = "MYUNITSFILE"
HOMEUNITSFILE = "unitdef.units" if os.name == "nt" else ".units"
HISTORY_FILE = ".units_history"

progdir = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SEARCHDIRS = (progdir, os.path.join(progdir, "data"))

ERRMSG, NOERRMSG, SHOWFILES = "errmsg", "noerrmsg", "showfiles"


def _openable(path):
    """None if path can be read, else the OSError."""
    try:
        if os.path.isdir(path):
            return IsADirectoryError(21, "Is a directory")
        with open(path, "rb"):
            return None
    except OSError as e:
        return e


def findunitsfile(mode):
    env = os.environ.get("UNITSFILE")
    if env:
        error = _openable(env)
        if error is None:
            return env
        if mode == ERRMSG:
            err("%s: cannot open units file '%s' in environment variable UNITSFILE.  : %s\n"
                % (S.progname, env, error.strerror))
        return None
    for directory in SEARCHDIRS:
        path = os.path.join(directory, UNITSFILE)
        error = _openable(path)
        if error is None:
            return path
        if mode == SHOWFILES:
            print("  Checking %s" % path)
    if mode == ERRMSG:
        err("%s: cannot find units file '%s'\n" % (S.progname, UNITSFILE))
    return None


def findhome():
    """Return (home directory or None, error message or None)."""
    home = os.environ.get("HOME")
    if not home and os.name == "nt":
        home = os.environ.get("HOMEDRIVE", "") + os.environ.get("HOMEPATH", "")
        home = home or os.environ.get("USERPROFILE")
    if not home:
        return None, "no home directory"
    if not os.path.exists(home):
        return home, "Specified home directory '%s' does not exist" % home
    if not os.path.isdir(home):
        return home, "Specified home directory '%s' is not a directory" % home
    return home, None


def personalfile(envname, basename, checkonly):
    """Return (filename or None, exists)."""
    name = os.environ.get(envname) if envname else None
    if name:
        error = _openable(name)
        if error is None:
            return name, True
        if checkonly:
            return name, False
        err("%s: cannot open file '%s' specified in %s environment variable: : %s\n"
            % (S.progname, name, envname, error.strerror))
        return None, False
    home = findhome()[0]
    if not home:
        return None, False
    name = os.path.join(home, basename)
    error = _openable(name)
    if error is None:
        return name, True
    if checkonly:
        return name, False
    if isinstance(error, (PermissionError, IsADirectoryError)):
        err("%s: cannot open file '%s': %s\n" % (S.progname, name, error.strerror))
    return None, False


def remaplocale(mapfile, name):
    """Translate a Windows locale name using locale_map.txt."""
    name = name.replace("-", "_", 1)
    try:
        with open(mapfile, encoding="utf-8", errors="replace") as f:
            for entry in f:
                entry = entry.rstrip("\n").split("#")[0]
                if "\t" in entry:
                    key, value = entry.split("\t", 1)
                    if key.strip(" ") == name:
                        return value.strip(" ")
    except OSError as e:
        err("%s: cannot open locale map '%s'. : %s\n" % (S.progname, mapfile, e.strerror))
    return name
