"""Standard output, optionally mirrored to the log file."""
import sys

from . import state as S


def out(text):
    """printf / puts without newline: screen only."""
    sys.stdout.write(text)


def line(text=""):
    sys.stdout.write(text + "\n")


def log(text):
    """logprintf / logputs: screen and log file."""
    sys.stdout.write(text)
    if S.logfile:
        S.logfile.write(text)


def err(text):
    sys.stdout.flush()
    sys.stderr.write(text)
    sys.stderr.flush()
