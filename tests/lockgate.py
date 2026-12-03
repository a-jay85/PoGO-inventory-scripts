#!/usr/bin/env python3
"""Checks lock_gate.py with no phone: a stand-in `adb` (the Pixel awake or asleep, locked or not, touched N seconds
ago) and `pgrep` / `ps` (iPhone Mirroring running since a given time) go first on PATH. The stamps and the Pixel's
input mark live in a temp folder, and the phone locks are stood in for, so a real run never counts.

  python3 tests/lockgate.py
"""
import contextlib, io, json, os, stat, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="lockgate-test-")
os.environ["POGO_LOCK_GATE_DIR"] = T
BIN = os.path.join(T, "bin")
os.makedirs(BIN)
os.environ["PATH"] = BIN + os.pathsep + os.environ["PATH"]
sys.path.insert(0, ROOT)
import lock_gate as g

g.INPUT_MARK = os.path.join(T, "input")
held = set()
g.locks.holder = lambda phone: "pid 1 (run.py)" if phone in held else None
SID = "test-session"


def stub(name, body):
    path = os.path.join(BIN, name)
    with open(path, "w") as f:
        f.write("#!/bin/sh\n" + body + "\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)


def pixel(there=True, awake=True, locked=False, touched=600, wifi=False):
    """touched: seconds since the phone's last touch"""
    if not there:
        return stub("adb", 'if [ "$1" = devices ]; then echo "List of devices attached"; fi')
    serial = "192.168.1.5:5555" if wifi else "ABC123"
    stub("adb", f'if [ "$1" = devices ]; then echo "List of devices attached"; echo "{serial}\tdevice"; exit 0; fi\n'
                f'[ "$2" = "{serial}" ] || exit 1\n'
                f'echo "  mWakefulness={"Awake" if awake else "Asleep"}"\n'
                f'echo "  lastUserActivityTime=5 ({int(touched * 1000)} ms ago)"\n'
                f'echo "  isKeyguardShowing={str(locked).lower()}"; echo "  mIsShowing={str(locked).lower()}"')


def mirroring(since=None):
    """since: seconds ago iPhone Mirroring started, or None when it isn't running"""
    if since is None:
        stub("pgrep", "exit 1")
        return
    stub("pgrep", "echo 4242")
    stub("ps", f"echo '{time.strftime('%a %b %d %H:%M:%S %Y', time.localtime(time.time() - since))}'")


def ago(path, seconds):
    with open(path, "a"):
        pass
    t = time.time() - seconds
    os.utime(path, (t, t))


def fresh():
    for f in os.listdir(T):
        if f != "bin":
            os.remove(os.path.join(T, f))
    held.clear()
    pixel()
    mirroring()


def run(flag, event):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        (g.mark if flag == "--mark" else g.stop)({"session_id": SID, **event})
    return json.loads(out.getvalue()) if out.getvalue().strip() else {}


def bash(cmd):
    run("--mark", {"tool_name": "Bash", "tool_input": {"command": cmd}})


def stop(active=False):
    return run("--stop", {"stop_hook_active": active})


bad = []


def case(name, got, want):
    if got != want:
        bad.append(f"{name}: got {got!r}, want {want!r}")


# which phones a command can touch
for cmd, want in [
    ("POGO_PHONE=android python3 ~/x/watch.py python3 ~/x/skills/pvpc/run.py --limit 1", {"android"}),
    ("POGO_PHONE=android python3 skills/shared/peek.py --text", {"android"}),
    ("adb shell input keyevent KEYCODE_BACK", {"android"}),
    ("POGO_PHONE=both python3 pogo.py gift", {"android", "iphone"}),
    ("python3 skills/pvpc/run.py --limit 1", {"iphone"}),
    ("python3 -I skills/shared/session.py open", {"iphone"}),
    ("python3 skills/shared/session.py busy", set()),
    ("python3 skills/shared/peek.py /tmp/x.png --text", set()),
    ("grep -n lock skills/shared/session.py", set()),
    ("python3 tests/lockgate.py", set()),
    ("git status", set()),
]:
    case(f"phones({cmd!r})", g.phones(cmd), want)

fresh()
case("no phone command this session: no adb, no block", stop(), {})
pixel(there=False)  # (would say nothing anyway)

fresh()
bash("git status")
case("only a git command: no block", stop(), {})

fresh()
bash("POGO_PHONE=android python3 skills/shared/session.py open")
case("Pixel left unlocked: block", stop().get("decision"), "block")
case("the block says the close command", "session.py close" in stop().get("reason", ""), True)
case("second try still open: a warning, no block", "decision" in stop(active=True), False)
case("second try still open: the warning says it", "Pixel" in stop(active=True).get("systemMessage", ""), True)

fresh()
bash("POGO_PHONE=android python3 skills/shared/session.py open")
pixel(locked=True)
case("Pixel on its lock screen: no block", stop(), {})
pixel(awake=False)
case("Pixel asleep: no block", stop(), {})
pixel(there=False)
case("Pixel not on adb: no block", stop(), {})
pixel(wifi=True)
case("Pixel on Wi-Fi only, unlocked: block", stop().get("decision"), "block")

fresh()
bash("POGO_PHONE=android python3 skills/shared/session.py open")
held.add("android")
case("a run holds the Pixel: no block (it locks at its end)", stop(), {})

fresh()
ago(g.stamp("android", SID), 120)
pixel(touched=30)
case("a person touched the Pixel after Claude's last command: no block", stop(), {})
pixel(touched=200)
case("the last touch came before Claude's last command: block", stop().get("decision"), "block")
ago(g.INPUT_MARK, 10)
pixel(touched=11)
case("the last touch was a background run's tap: block", stop().get("decision"), "block")

fresh()
bash("python3 skills/pvpc/run.py --limit 1")
mirroring(since=600)
case("iPhone Mirroring left open: block", stop().get("decision"), "block")
case("the iPhone fix has no POGO_PHONE", "POGO_PHONE" in stop().get("reason", ""), False)
held.add("iphone")
case("a run holds the iPhone: no block", stop(), {})
held.clear()
mirroring(since=0)
ago(g.stamp("iphone", SID), 60)
case("Mirroring opened after Claude's last command: no block", stop(), {})
mirroring()
case("Mirroring not running: no block", stop(), {})

fresh()
bash("POGO_PHONE=both python3 pogo.py gift")
mirroring(since=600)
r = stop()
case("both left open: one block naming both", ("Pixel" in r.get("reason", ""), "iPhone" in r.get("reason", "")),
     (True, True))

fresh()
bash("POGO_PHONE=android python3 skills/shared/session.py open")
case("another session's stamp doesn't count", run("--stop", {"session_id": "other"}), {})

print("\n".join(bad) if bad else "all lock gate cases right")
sys.exit(1 if bad else 0)
