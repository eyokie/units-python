"""--version and --info output."""
import os
import sys

from . import VERSION
from . import state as S
from . import files

LICENSE = """Copyright (C) 2026 Free Software Foundation, Inc.
GNU Units comes with ABSOLUTELY NO WARRANTY.
You may redistribute copies of GNU Units
under the terms of the GNU General Public License."""


def printversion():
    if S.flags.verbose == 0:
        print("GNU Units version %s (Python port)" % VERSION)
        return
    try:
        import readline  # noqa: F401
        rl = "With readline"
    except ImportError:
        rl = "Without readline"
    print("GNU Units version %s (Python port)\n%s, with UTF-8%s, locale %s"
          % (VERSION, rl, "" if S.utf8mode else " (disabled)", S.mylocale))
    full = S.flags.verbose == 2
    if full:
        print("\n%s program is %s" % (S.progname, os.path.join(files.progdir, "units.py")))
        print("Python %s" % sys.version.split()[0])
    print()
    print("Default units data file is '%s';\n  %s will search for this file"
          % (files.UNITSFILE, S.progname))
    if not full:
        print("Default personal units file: %s" % files.HOMEUNITSFILE)
    else:
        env = os.environ.get("UNITSFILE")
        print("Environment variable UNITSFILE set to '%s'" % env if env is not None
              else "Environment variable UNITSFILE not set")
        found = files.findunitsfile(files.SHOWFILES)
        if found:
            print(("Units data file is '%s'" if env else "Found data file '%s'") % found)
        else:
            print("*** Units data file not found ***")
        home, problem = files.findhome()
        print("\n%s" % problem if problem else "\nHome directory is '%s'" % home)

        mine = os.environ.get(files.HOME_UNITS_ENV)
        print()
        print("Environment variable %s set to '%s'" % (files.HOME_UNITS_ENV, mine)
              if mine is not None
              else "Environment variable %s not set" % files.HOME_UNITS_ENV)
        personal, exists = files.personalfile(files.HOME_UNITS_ENV, files.HOMEUNITSFILE, True)
        if personal:
            print("Personal units data file is '%s'" % personal)
            if not exists:
                print("  (File does not exist)")
        else:
            print("Personal units data file not found: no home directory")
        history = files.personalfile(None, files.HISTORY_FILE, True)[0]
        if history:
            print("\nDefault readline history file is '%s'" % history)
            if not os.access(history, os.R_OK | os.W_OK):
                print("  (File invalid: No such file or directory)")
        else:
            print("\nReadline history file unusable: no home directory")
    print("\n%s\n" % LICENSE)
