#!/usr/bin/env python3
"""backlog.py's `ready` with made-up phones: a locked Mac holds the iPhone back, never the Pixel. No phone, no network.
  python3 tests/backlog.py"""
import contextlib, io, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import backlog

bad = []


class Out:
    def __init__(self, stdout):
        self.stdout, self.returncode = stdout, 0


def ready(locked=False, held=None, adb=True, script=""):
    """-> (exit code, what it printed, the label it listed issues by; False when it listed none)"""
    asked = [False]
    said = {"pgrep": script, "which": "", "adb": "List\nabc\tdevice\n" if adb else "List\n",
            "ioreg": f"<key>IOConsoleLocked</key>\n\t<{'true' if locked else 'false'}/>"}

    class Sub:
        run = staticmethod(lambda cmd, **k: Out(said[cmd[0]]))

    def issues(state="open", label=None, search=None):
        asked[0] = label
        return []
    backlog.subprocess, backlog.issues = Sub, issues
    backlog.locks = type("L", (), {"holder": staticmethod(lambda p: (held or {}).get(p))})
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = backlog.main(["ready"])
    return rc, out.getvalue(), asked[0]


def check(what, ok, got):
    if not ok:
        bad.append(f"{what}: {got}")


r = ready()
check("both free: every issue", r[0] == 0 and r[2] is None, r)
r = ready(locked=True)
check("locked Mac: the Pixel's issues only", r[0] == 0 and r[2] == "pixel" and "the Mac is locked" in r[1], r)
r = ready(locked=True, adb=False)
check("locked Mac, no Pixel: nothing to work", r[0] == 1 and r[2] is False, r)
r = ready(locked=True, held={"android": "gift"})
check("locked Mac, Pixel busy: nothing to work", r[0] == 1 and r[2] is False, r)
r = ready(held={"iphone": "gift"})
check("iPhone in a run: the backlog waits", r[0] == 1 and r[2] is False, r)
r = ready(locked=True, script="1 python3 skills/gift/gift.py")
check("a script running beats the lock", r[0] == 1 and r[2] is False, r)

if bad:
    print("\n".join(bad))
    sys.exit(f"{len(bad)} backlog case(s) wrong")
print("all backlog cases right")
