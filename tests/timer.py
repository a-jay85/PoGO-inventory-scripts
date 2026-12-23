#!/usr/bin/env python3
"""Checks skills/shared/timer.py's tick with no phone: a phone out of reach turns its timers off. A stand-in `adb`
(says the Pixel is there or not) and `osascript` (no real notice) go first on PATH; the jobs are made-up scripts that
print a line. Its own timers.json (POGO_TIMER_CONF), so the real one is never touched.

  python3 tests/timer.py
"""
import json, os, stat, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="timer-test-")
os.environ["POGO_TIMER_CONF"] = T
BIN = os.path.join(T, "bin")
os.makedirs(BIN)
os.environ["PATH"] = BIN + os.pathsep + os.environ["PATH"]
sys.path.insert(0, os.path.join(ROOT, "skills", "shared"))
import timer

timer.busy = lambda phone: None  # (a real script on a real phone mustn't hold up the test)


def stub(name, body):
    path = os.path.join(BIN, name)
    with open(path, "w") as f:
        f.write("#!/bin/sh\n" + body + "\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)


stub("osascript", "exit 0")
# a stand-in tmux: open, and its run-shell just runs the command (the calls go to a file)
TMUX = f'echo "$1" >> {T}/tmux-calls; [ "$1" = run-shell ] && exec /bin/sh -c "$2"; exit 0'
stub("tmux", TMUX)


def pixel(there, idle=60, locked=True, charging=False, awake=True):
    """the Pixel on adb or not; idle: minutes since its last touch; charging: on AC power; awake: screen on"""
    if not there:
        return stub("adb", 'echo "error: no devices/emulators found" >&2; exit 1')
    stub("adb", f'if [ "$1" = shell ]; then echo "  lastUserActivityTime=5 ({int(idle * 60000)} ms ago)"; '
                f'echo "  mWakefulness={'Awake' if awake else 'Dozing'}"; echo "  isKeyguardShowing={str(locked).lower()}"; echo "  AC powered: {str(charging).lower()}"; '
                f'echo "  USB powered: false"; else echo device; fi')


def job(name, phone, line, code=0):
    """a made-up job on phone whose run prints line and ends with code"""
    path = os.path.join(T, f"{name}.py")
    with open(path, "w") as f:
        f.write(f"print({line!r})\nraise SystemExit({code})\n")
    timer.JOBS[name] = (path, lambda: phone, (15, 15))


def fresh(**due):
    for f in (timer.STATE, timer.AWAY, timer.LOG):
        if os.path.exists(f):
            os.remove(f)
    for name, when in due.items():
        timer.at(name, when)


def log():
    return open(timer.LOG).read() if os.path.exists(timer.LOG) else ""


now = time.time()
bad = []


def check(what, ok):
    print(("  ok   " if ok else "  WRONG ") + what)
    if not ok:
        bad.append(what)


REAL = dict(timer.JOBS)
timer.JOBS.clear()
job("pix", "android", "done: 1 thing")
job("pix2", "android", "done: 1 thing")
job("ios", "iphone", "16:21:11 STOPPED: iPhone Mirroring can't reach the iPhone: lock the iPhone, leave it near the Mac",
    1)
job("stops", "android", "15:49:39 STOPPED: no Eggs tab or map in 150s", 1)
job("inuse", "iphone", "12:40:01 STOPPED: you're using the iPhone (iPhone Mirroring says iPhone in Use): run this "
    "after you lock it", 1)
job("crowded", "android", "STOPPED: pid 12 (gift.py) is using the Pixel: run this after it ends", 1)
job("plugged", "android", "STOPPED: the Pixel is charging: eggs don't move on a charger. Unplug it, then run hatch again", 1)

print("Pixel off adb for a minute: skip, timer stays on")
pixel(False)
fresh(pix=now - 60)
timer.tick()
check("pix still due", "pix" in timer.due())
check("the skip is in the log", "skipped: Pixel not connected over adb" in log())

print("Pixel off adb for 5 min in a row: every Pixel timer off")
fresh(pix=now - 600, pix2=now + 600, ios=now + 600)
json.dump({"android": int(now - 6 * 60)}, open(timer.AWAY, "w"))
timer.tick()
check("pix off", "pix" not in timer.due())
check("pix2 off (same phone, not due yet)", "pix2" not in timer.due())
check("ios still on (other phone)", "ios" in timer.due())
check("the off line says how to turn it back on", "off: the Pixel was off adb" in log() and "timer.py in" in log())
check("the miss count starts again", "android" not in json.load(open(timer.AWAY)))

print("Pixel back on adb after a short miss: runs, miss count cleared")
pixel(True)
fresh(pix=now - 60)
json.dump({"android": int(now - 2 * 60)}, open(timer.AWAY, "w"))
timer.tick()
check("pix ran", "pix: start" in log())
check("pix due again", "pix" in timer.due())
check("miss count cleared", "android" not in json.load(open(timer.AWAY)))

print("iPhone run stops on can't reach the iPhone: iPhone timers off")
fresh(ios=now - 60, pix=now + 600)
timer.tick()
check("ios off", "ios" not in timer.due())
check("pix still on (other phone)", "pix" in timer.due())
check("the off line", "ios off: a ios run couldn't reach the iPhone" in log())

print("an iPhone run goes through tmux, with its env, output and exit code")
with open(os.path.join(T, "envy.py"), "w") as f:
    f.write("import os\nprint('done: by timer', os.environ.get('POGO_BY_TIMER'), os.environ.get('ODD'))\n")
timer.JOBS["envy"] = (os.path.join(T, "envy.py"), lambda: "iphone", (15, 15))
os.environ["ODD"] = "a 'b' #{c} $d"
open(f"{T}/tmux-calls", "w").close()
fresh(envy=now - 60)
timer.tick()
check("ran inside tmux", "run-shell" in open(f"{T}/tmux-calls").read())
check("its env came through as it was", "done: by timer 1 a 'b' #{c} $d" in log())
check("ended fine, due in 15 min", "envy: end (exit 0)" in log()
      and abs(timer.due().get("envy", 0) - (time.time() + 15 * 60)) < 30)
open(f"{T}/tmux-calls", "w").close()
fresh(pix=now - 60)
timer.tick()
check("a Pixel run doesn't use tmux", "pix: end (exit 0)" in log() and not open(f"{T}/tmux-calls").read())

print("tmux not open: the iPhone's job waits, the Pixel's runs")
stub("tmux", "exit 1")
fresh(envy=now - 90, pix=now - 60)
timer.tick()
check("envy didn't run, still due", "envy: start" not in log() and timer.due().get("envy", 0) <= time.time())
check("pix ran", "pix: end (exit 0)" in log())
fresh(envy=now - 90)
timer.tick()
check("the skip is in the log", "skipped: tmux isn't open" in log())

print("tmux closes mid-run: a stop, its timer off")
stub("tmux", '[ "$1" = run-shell ] && exit 1; exit 0')
fresh(envy=now - 60)
timer.tick()
check("envy off, and why", "envy" not in timer.due() and "STOPPED: tmux closed" in log())
stub("tmux", TMUX)

print("a Pixel run that ends fine: next run as before")
fresh(pix=now - 60)
timer.tick()
check("pix due in 15 min", abs(timer.due().get("pix", 0) - (time.time() + 15 * 60)) < 30)

print("a run that stops: its timer off, the others stay")
fresh(stops=now - 60, pix=now + 600)
timer.tick()
check("stops off", "stops" not in timer.due())
check("pix still on", "pix" in timer.due())
check("the off line says how to turn it back on", "stops off: its run ended with exit 1" in log()
      and "timer.py in stops 0" in log())

print("Pixel touched a minute ago: skip, timer stays on, no away count")
pixel(True, idle=1)
fresh(pix=now - 60)
timer.tick()
check("pix didn't run", "pix: start" not in log())
check("pix still due now", timer.due().get("pix", 0) <= time.time())
check("the skip is in the log", "skipped: you're using the Pixel" in log())
check("no away count", not os.path.exists(timer.AWAY) or "android" not in json.load(open(timer.AWAY)))

print("Pixel locked and dozing, touched a minute ago by its slow clock (a script's tap): runs")
pixel(True, idle=1, awake=False)
fresh(pix=now - 60)
timer.tick()
check("pix ran", "pix: start" in log())

print("Pixel unlocked, touched 5 min ago: skip")
pixel(True, idle=5, locked=False)
fresh(pix=now - 60)
timer.tick()
check("pix didn't run", "pix: start" not in log())

print("Pixel locked, touched 5 min ago: runs")
pixel(True, idle=5)
fresh(pix=now - 60)
timer.tick()
check("pix ran", "pix: start" in log())

print("Pixel unlocked, untouched 20 min (a run left it so): runs")
pixel(True, idle=20, locked=False)
fresh(pix=now - 60)
timer.tick()
check("pix ran", "pix: start" in log())

print("an iPhone run that found you using it: tries again in 5 min, other iPhone timers stay")
fresh(inuse=now - 60, ios=now + 600)
timer.tick()
check("inuse due in 5 min", abs(timer.due().get("inuse", 0) - (time.time() + 5 * 60)) < 30)
check("ios still on", "ios" in timer.due())
check("no off notice", " off:" not in log())

print("a run that only found another script on the phone: tries again")
fresh(crowded=now - 60)
timer.tick()
check("crowded due again", "crowded" in timer.due())

print("a run tick starts has the timer's mark in its env (hatch skips Adventure Sync on it), a hand run doesn't")
pixel(True)
path = os.path.join(T, "marked.py")
with open(path, "w") as f:
    f.write("import os\nprint('done: mark=' + os.environ.get('POGO_BY_TIMER', 'none'))\n")
timer.JOBS["marked"] = (path, lambda: "android", (15, 15))
fresh(marked=now - 60)
timer.tick()
check("the timed run saw POGO_BY_TIMER=1", "done: mark=1" in log())
check("this test (a hand run) has no mark", not timer.by_timer())

print("a run that found the Pixel plugged in after the check: stays on")
fresh(plugged=now - 60)
timer.tick()
check("plugged due again", "plugged" in timer.due())

print("a run holds the Pixel, an older Pixel job and a newer iPhone job are due: the iPhone job runs")
job("ios2", "iphone", "done: 1 thing")
pixel(True)
no_busy = timer.busy
timer.busy = lambda phone: "pid 1 (specieswise.py)" if phone == "android" else None
fresh(pix=now - 600, ios2=now - 60)
timer.tick()
check("ios2 ran (the Pixel's lock isn't its phone's)", "ios2: start" in log())
check("pix didn't run", "pix: start" not in log())
check("pix still due now", timer.due().get("pix", 0) <= time.time())

print("a run holds the Pixel, only a Pixel job is due: it waits, one skip line")
fresh(pix=now - 60)
timer.tick()
timer.tick()
check("pix didn't run", "pix: start" not in log())
check("one skip line, naming the script", log().count("skipped: another phone script is running (pid 1 (specieswise.py))") == 1)

print("a run holds the iPhone, a Pixel job and an iPhone job are due: the Pixel job runs")
timer.busy = lambda phone: "pid 2 (gift.py)" if phone == "iphone" else None
fresh(ios2=now - 600, pix=now - 60)
timer.tick()
check("pix ran", "pix: start" in log())
check("ios2 didn't run", "ios2: start" not in log())
check("ios2 still due now", timer.due().get("ios2", 0) <= time.time())
timer.busy = no_busy

print("Pixel off adb, an iPhone job is due behind it: the iPhone job runs")
pixel(False)
fresh(pix=now - 600, ios2=now - 60)
timer.tick()
check("ios2 ran", "ios2: start" in log())
check("pix still on (a short miss)", "pix" in timer.due())
pixel(True)

print("Pixel charging, hatch due: hatch waits, the job behind it runs")
job("hatch", "android", "done: hatched 1")
pixel(True, charging=True)
fresh(hatch=now - 600, pix=now - 60)
timer.tick()
check("hatch didn't run", "hatch: start" not in log())
check("hatch still due now", timer.due().get("hatch", 0) <= time.time())
check("the skip is in the log", "skipped: the Pixel is charging: hatch waits" in log())
check("pix ran (not held up by hatch)", "pix: start" in log())

print("Pixel charging, only hatch due: nothing runs")
fresh(hatch=now - 60)
timer.tick()
check("hatch didn't run", "hatch: start" not in log())

print("Pixel charging, only hatch due, an old away count: cleared (adb answered), so a later blip starts from 0")
fresh(hatch=now - 60)
json.dump({"android": int(now - 10 * 60)}, open(timer.AWAY, "w"))
timer.tick()
check("away count cleared", "android" not in json.load(open(timer.AWAY)))
pixel(False)
timer.tick()
check("one blip after: hatch still on", "hatch" in timer.due())
pixel(True, charging=True)

print("Pixel off power: hatch runs")
pixel(True, charging=False)
fresh(hatch=now - 60)
timer.tick()
check("hatch ran", "hatch: start" in log())
del timer.JOBS["hatch"]

print("gymfeed on each phone: each sets its own timer, the other one stays")
timer.JOBS.update(REAL)
fresh(**{"gymfeed-iphone": now + 600})
timer.gymfeed(True, "android")
check("gymfeed-pixel due in 30-32 min", 29 * 60 < timer.due().get("gymfeed-pixel", 0) - time.time() < 33 * 60)
check("gymfeed-iphone as it was", timer.due().get("gymfeed-iphone") == int(now + 600))
timer.gymfeed(True, "iphone", raid=True)
check("a raid on: gymfeed-iphone due in 45 min", abs(timer.due().get("gymfeed-iphone", 0) - (time.time() + 45 * 60)) < 30)
check("a raid on: gymfeed-pixel as it was", 29 * 60 < timer.due().get("gymfeed-pixel", 0) - time.time() < 33 * 60)
timer.gymfeed(False, "iphone", raid=True)
check("a raid on but no gym to feed: off, as without a raid", "gymfeed-iphone" not in timer.due())
timer.gymfeed(False, "iphone")
check("gymfeed-iphone off", "gymfeed-iphone" not in timer.due())
check("gymfeed-pixel still on", "gymfeed-pixel" in timer.due())
check("both jobs known, one per phone", {n: p() for n, (_, p, _) in REAL.items() if n.startswith("gymfeed")}
      == {"gymfeed-pixel": "android", "gymfeed-iphone": "iphone"})

print("gymfeed by account: 29 min after the account's last berry, on either phone")
mins = lambda n: (timer.due().get(n, 0) - time.time()) / 60
fresh(**{"gymfeed-iphone": now + 300})
timer.gymfeed(True, "iphone", account="A")  # the iPhone's last run read A, fed nothing
fresh(**{"gymfeed-iphone": now + 300})
timer.gymfeed(True, "android", account="A", last_berry=now - 120)
check("fed 2 min ago: gymfeed-pixel due in 27 min", abs(mins("gymfeed-pixel") - 27) < 0.5)
check("the iPhone, same account, due in 5 min: pushed to 27", abs(mins("gymfeed-iphone") - 27) < 0.5)
timer.gymfeed(True, "iphone", account="A")
check("an iPhone run that fed none on A: due at A's time", abs(mins("gymfeed-iphone") - 27) < 0.5)
timer.gymfeed(True, "iphone", raid=True, account="A")
check("a raid on: the later of 45 min and A's time", abs(mins("gymfeed-iphone") - 45) < 0.5)
check("gymfeed_ready says A's time", abs(timer.gymfeed_ready("A") - (now - 120 + 29 * 60)) < 2)
fresh(**{"gymfeed-iphone": now + 300})
timer.gymfeed(True, "iphone", account="B")  # the iPhone now on B
timer.gymfeed(True, "android", account="A", last_berry=now)
check("the iPhone on another account: left alone", abs(mins("gymfeed-iphone") - 30.5) < 2)
timer.gymfeed(True, "android", account="B")
fresh(**{"gymfeed-pixel": now + 100})
timer.gymfeed(None, "iphone", account="B", last_berry=now)
check("a stopped run that fed: the other phone pushed", abs(mins("gymfeed-pixel") - 29) < 0.5)
check("a stopped run: its own timer not set", "gymfeed-iphone" not in timer.due() or mins("gymfeed-iphone") > 29.5)
timer.off("gymfeed-pixel")  # its last run read B, and its timer is off
timer.gymfeed(True, "iphone", account="B", last_berry=now + 60)
check("the other phone off: stays off", "gymfeed-pixel" not in timer.due())
timer.gymfeed(True, "android", account="C", last_berry=now - 40 * 60)
check("a berry long ago: 30-32 min from now", 29.5 < mins("gymfeed-pixel") < 32.5)

print(f"\n{'all timer cases right' if not bad else f'{len(bad)} WRONG'} ({T})")
sys.exit(1 if bad else 0)
