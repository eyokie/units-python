"""'search', '?', --conformable and --list-units output, and the pager."""
import os
import shutil
import subprocess
import sys

from . import state as S
from .cfmt import strwidth
from . import database as db
from .display import tight
from .evaluate import completereduce
from .parser import parseunit
from .unit import compareunits


def screensize():
    return shutil.get_terminal_size((80, 20)).lines


def find_pager():
    """The command line of the pager to use, or None."""
    if S.pager:
        return S.pager
    for name in ("pager", "less", "more"):
        if shutil.which(name):
            return name
    return None


def page(text, nlines):
    """Print text, through a pager if it will not fit on the screen."""
    pager = find_pager()
    if pager and sys.stdout.isatty() and screensize() < nlines:
        sys.stdout.flush()
        try:
            subprocess.run(pager, shell=True, input=text.encode("utf-8", "replace"))
            return
        except (OSError, KeyboardInterrupt):
            pass
    sys.stdout.write(text)


def tryallunits(have, search):
    """List units conformable with have, or whose names contain search."""
    if have is not None:
        mode = "conformable"
    elif S.flags.listallunits or search == ".":
        mode = "all"
    elif search == "_":
        mode = "runtime"
    else:
        mode = "text"
        search = search or ""
    found = []
    cache = {}

    def conforms(definition):
        if definition not in cache:
            u, code, _, _ = parseunit(definition)
            cache[definition] = bool(not code and not completereduce(u)
                                     and not compareunits(have, u, db.ignore_dimless))
        return cache[definition]

    def add(rname, name, definition):
        if mode == "conformable":
            keep = name is not None and conforms(name)
        elif mode == "text":
            keep = search in rname
        elif mode == "runtime":
            keep = rname.startswith("_")
        else:
            keep = True
        if keep:
            if S.PRIMITIVECHAR in definition:
                definition = "<primitive unit>"
            found.append((rname, definition))

    for e in db.ordered_units():
        add(e.name, e.name, e.value)
    for f in db.ordered_functions():
        if f.table is not None:
            add(f.name, f.tableunit, "<piecewise linear>")
        else:
            add(f.name, f.inverse.dimen[0], "<nonlinear>")
    for a in db.aliases.values():
        add(a.name, a.definition.split(S.UNITSEPCHAR)[0], a.definition)

    found.sort(key=lambda item: item[0].encode("utf-8", "surrogateescape"))
    if not found:
        print("No runtime variables assigned." if mode == "runtime"
              else "No matching units found.")
    width = max((strwidth(name) for name, _ in found), default=0)
    rows = []
    for name, definition in found:
        if S.flags.verbose > 0 or S.flags.interactive:
            name += " " * (width - strwidth(name) + 1) + tight(definition)
        rows.append(name + "\n")
    text = "".join(rows)
    if S.flags.listallunits:
        sys.stdout.write(text)
    else:
        page(text, len(found))
