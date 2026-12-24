# GNU Units 2.27, Python port

An independent, unofficial Python port of [GNU Units](https://www.gnu.org/software/units/).
It is not a GNU release and is not endorsed by the GNU Project. Please report
problems with this port in this repository's issue tracker, not to the GNU
maintainers.

It is a terminal program and needs Python 3.8 or later. Only the optional
currency updater needs anything else.

## Getting started

    git clone https://github.com/YokieNuclear/units-python.git
    cd units-python

    python3 units.py                      # interactive
    python3 units.py '6 ft' m             # one conversion
    python3 units.py -t 'tempF(212)' tempC
    python3 units.py --help               # all options

At the prompts: `help`, `help <unit>`, `search <text>`, `?`, `set`, `quit`.

## Files

| Path | Contents |
|---|---|
| `units.py` | launcher |
| `gnuunits/parser.py`, `parsetables.py` | expression lexer and parser (same tables as the C program) |
| `gnuunits/database.py` | reads `.units` files |
| `gnuunits/evaluate.py`, `unit.py`, `mathfns.py` | unit reduction and functions |
| `gnuunits/display.py`, `listing.py` | output, unit lists, search |
| `gnuunits/interactive.py`, `cli.py` | prompts, `set`, command line |
| `gnuunits/check.py` | `--check` |
| `*.units`, `locale_map.txt` | data files, unchanged from GNU Units |
| `units_cur.py` | updates currency, metal, crypto and CPI data (`pip install requests`) |

Your own definitions go in `~/.units` (`unitdef.units` in your home folder on Windows).

## Differences from the C program

* **Fixed:** in the C program a failed expression can leave an error flag set,
  so a later valid one fails too (enter `m+s`, then `sqrt(acre)`).
* `help <name>` for a variable set at the prompt says so; C runs a broken pager command.
* If there is no pager, or output is not a terminal, `help <unit>` prints the definition.
* `--version` says "(Python port)".
* With no locale set, the port still enables UTF-8; C turns it off.
* Tab completion and history need Python's `readline` module, which the standard
  Windows Python lacks.

## Testing

The comparison test needs the original program. Download `units-2.27.tar.gz`
from <https://ftp.gnu.org/gnu/units/>, build it, then:

    python3 tests/compare.py /path/to/c/units    # compares output of both
    python3 tests/terminal_test.py               # Tab, history, pager (Linux/macOS)

`tools/` holds the generators for the parser tables and help text. They read a
GNU Units source tree unpacked beside this folder as `units-2.27`.

## Credits

GNU Units was written by Adrian Mariano. This project translates GNU Units 2.27
from C into Python. The unit data files and help text come from the original.

The port was written with the help of Claude, an AI model made by Anthropic.

## License

GNU Units is Copyright (C) Free Software Foundation, Inc. This is a modified
version, ported to Python in December 2026. It is distributed under the GNU
General Public License, version 3 or later, with no warranty. See `COPYING`.
