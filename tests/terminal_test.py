"""Exercise terminal-only behaviour (readline, history, pager) through a pty."""
import os, pty, re, select, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
home = tempfile.mkdtemp()

def session(keys, pager="cat"):
    pid, fd = pty.fork()
    if pid == 0:
        os.environ.update(HOME=home, PAGER=pager, TERM="dumb", LC_ALL="C.UTF-8",
                          LINES="40", COLUMNS="100")
        os.execv(sys.executable, [sys.executable, os.path.join(ROOT, "units.py"), "-q"])
    out = b""
    def drain(t=.5):
        nonlocal out
        while select.select([fd], [], [], t)[0]:
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                return
            if not chunk:
                return
            out += chunk
    drain(1.5)
    for k in keys:
        os.write(fd, k.encode()); drain()
    _, status = os.waitpid(pid, 0)
    return out.decode(errors="replace").replace("\r", ""), status

print(session(["furlo\t\n", "\n", "kilofurl\t\n", "\n", "help furlong\n", "\x04"],
              pager="echo PAGER-CALLED")[0])
print(session(["\x1b[A\x1b[A\n", "\n", "\x03"]))
print(repr(open(os.path.join(home, ".units_history")).read()))
