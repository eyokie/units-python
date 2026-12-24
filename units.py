#!/usr/bin/env python3
"""GNU Units, ported to Python.  Run:  python3 units.py  [options] [from [to]]

Copyright (C) Free Software Foundation, Inc. (original program by Adrian
Mariano).  GPL version 3 or later; see COPYING.
"""
import sys

if sys.version_info < (3, 8):
    sys.exit("units.py needs Python 3.8 or later")

from gnuunits.cli import main

if __name__ == "__main__":
    sys.exit(main())
