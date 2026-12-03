#!/usr/bin/env python3
"""The lock gate: a Claude session that used a phone doesn't end its turn with the phone left open. Two hooks in
.claude/settings.json (the user, 2026-12-03: lock the phone after any test, any use, any script work on it):

  python3 lock_gate.py --mark    PostToolUse on Bash: a command that can touch a phone stamps this session for that phone
  python3 lock_gate.py --stop    Stop: blocks the end of the turn while a phone this session used is still open

The Pixel is open when it's awake and past its lock screen. The iPhone is open when iPhone Mirroring runs. Neither
counts while a run holds the phone (locks.holder): that run locks it at its end. Nor when a person took over after
Claude's last phone command: a Pixel touched by hand since then (the user, 2026-11-27: a Claude test pressed Back
through their raid), or an iPhone Mirroring opened since then. Without a stamp the Stop hook touches no phone.
The fix it asks for: `python3 skills/shared/session.py close` (POGO_PHONE=android for the Pixel). Once per stop:
the phone still open on the second try lets the turn end, with a warning.

A stamp is /tmp/pogo-claude-<phone>-<session id>; its mtime is when Claude's last phone command ended. It counts
along with the Pixel's INPUT_MARK (every script tap), so a background run's taps are Claude's too."""
import json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "skills", "shared"))
import locks

STAMP_DIR = os.environ.get("POGO_LOCK_GATE_DIR", "/tmp")
INPUT_MARK = "/tmp/pogo-android-input"  # android.INPUT_MARK (not imported: android.py pulls in PIL)
MIRRORING = "iPhone Mirroring"
CLOSE = "python3 ~/PoGO-inventory-scripts/skills/shared/session.py close"
SLACK = 2.0  # seconds: the phone's touch time and the Mac's clock never line up exactly

# a command that can touch a phone: a phone script run with python, or adb itself. `session.py busy` touches none
RUNS = re.compile(r"\badb\s|python3?\s+(-\S+\s+)*\S*(watch|pogo|peek|session|android|adbwifi|heal)\.py"
                  r"|python3?\s+(-\S+\s+)*\S*skills/[a-z]+/[a-z_]+\.py")
READ_ONLY = re.compile(r"session\.py\s+busy|peek\.py\s+\S+\.png|--help\b")


def phones(cmd):
    """-> the phones a Bash command can touch: {'android', 'iphone'}, or none"""
    if not RUNS.search(cmd) or (READ_ONLY.search(cmd) and not re.search(r"\badb\s", cmd)):
        return set()
    if re.search(r"POGO_PHONE=['\"]?both", cmd):
        return {"android", "iphone"}
    if re.search(r"POGO_PHONE=['\"]?android|\badb\s", cmd):
        return {"android"}
    return {"iphone"}


def stamp(phone, sid):
    return os.path.join(STAMP_DIR, f"pogo-claude-{phone}-{re.sub(r'[^A-Za-z0-9_-]', '', sid)}")


def mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def mark(event):
    if event.get("tool_name") != "Bash":
        return
    cmd = (event.get("tool_input") or {}).get("command", "")
    for phone in phones(cmd):
        with open(stamp(phone, event.get("session_id", "")), "a"):
            os.utime(stamp(phone, event.get("session_id", "")))


def adb(*a, timeout=8):
    """-> adb's stdout, or '' when adb is missing, hangs or fails"""
    try:
        return subprocess.run(["adb", *a], capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def pixel_open(since):
    """-> why the Pixel counts as left open by Claude, or None. since: when Claude last touched it"""
    rows = [l.split() for l in adb("devices", timeout=5).splitlines()[1:]]
    ok = [r[0] for r in rows if len(r) >= 2 and r[1] == "device"]
    if not ok:
        return None
    serial = ([s for s in ok if ":" not in s] or ok)[0]  # USB first, as android.pick()
    out = adb("-s", serial, "shell", "dumpsys power | grep -m2 -E 'mWakefulness=| lastUserActivityTime='; "
              "dumpsys window displays | grep isKeyguardShowing=; dumpsys window policy | grep mIsShowing=")
    if "mWakefulness=Awake" not in out or "=true" in out:  # (asleep, on its lock screen, or no answer)
        return None
    m = re.search(r"lastUserActivityTime=\d+ \((\d+) ms ago\)", out)
    if m:
        touched = time.time() - int(m.group(1)) / 1000
        ours = max(since, mtime(INPUT_MARK) or 0)
        if touched > ours + SLACK:  # a person touched it after Claude: it's theirs now
            return None
    return "the Pixel is still unlocked"


def mirroring_since():
    """-> when iPhone Mirroring started (epoch seconds), or None when it isn't running"""
    pids = subprocess.run(["pgrep", "-x", MIRRORING], capture_output=True, text=True).stdout.split()
    if not pids:
        return None
    out = subprocess.run(["ps", "-o", "lstart=", "-p", pids[0]], capture_output=True, text=True).stdout.strip()
    try:
        return time.mktime(time.strptime(out, "%a %b %d %H:%M:%S %Y"))
    except ValueError:
        return 0.0


def iphone_open(since):
    started = mirroring_since()
    if started is None or started > since + SLACK:  # (opened after Claude's last phone command: a person's)
        return None
    return "iPhone Mirroring is still open"


def check(sid):
    """-> [(phone, why)] for each phone this session used and left open"""
    left = []
    for phone, is_open in (("android", pixel_open), ("iphone", iphone_open)):
        since = mtime(stamp(phone, sid))
        if since is None or locks.holder(phone):
            continue
        if why := is_open(since):
            left.append((phone, why))
    return left


def stop(event):
    left = check(event.get("session_id", ""))
    if not left:
        return
    fixes = "; ".join(f"{'POGO_PHONE=android ' if p == 'android' else ''}{CLOSE}" for p, _ in left)
    whys = " and ".join(w for _, w in left)
    if event.get("stop_hook_active"):
        print(json.dumps({"systemMessage": f"lock gate: {whys} after a second try. Lock it by hand: {fixes}"}))
        return
    print(json.dumps({"decision": "block", "reason":
                      f"lock gate: {whys}, and this session used it. Close it before you end the turn: {fixes} . "
                      "(Leave it open only if the user asked for that in this turn: then say so and end the turn.)"}))


def main():
    if sys.argv[1:] not in (["--mark"], ["--stop"]):
        sys.exit(__doc__)
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    try:
        mark(event) if sys.argv[1] == "--mark" else stop(event)
    except Exception as e:  # a broken gate never blocks the session
        print(f"lock gate: {type(e).__name__}: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
