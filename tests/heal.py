#!/usr/bin/env python3
"""Checks pogo.py --heal (heal.py) with no phone and no Claude: a made-up step that stops, and a stand-in `claude`
(POGO_CLAUDE_BIN) that streams a canned answer. The restart (os.execve) is caught, so each case shows what would run.

  python3 tests/heal.py
"""
import json, os, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import heal, pogo

T = tempfile.mkdtemp(prefix="heal-test-")
heal.DIR = os.path.join(T, "out")
heal.WAIT_S = 0
heal.wait_free = lambda phones: True  # (a real script on a real phone mustn't hold up the test)
heal.REPORTS = os.path.join(T, "reports")


class Restarted(Exception):
    pass


def fake_restart(new, st, phone_first=None):
    raise Restarted({"chain": heal.flat(new), "state": st, "phone": phone_first})


heal.restart = fake_restart


def script(name, body):
    path = os.path.join(T, name)
    with open(path, "w") as f:
        f.write(body)
    return path


def step(name, msg, code=1):
    """a step in its own folder that prints msg and ends with code"""
    d = os.path.join(T, name)
    os.makedirs(os.path.join(d, "runs"), exist_ok=True)
    p = os.path.join(d, "run.py")
    with open(p, "w") as f:
        f.write(f"import os, sys, time\nr = os.path.join({d!r}, 'runs', str(time.time()))\nos.makedirs(r)\n"
                f"print({msg!r})\nprint('run folder: ' + r)\nsys.exit({code})\n")
    pogo.STEPS[name] = (p, {"fallen"}, set())


CALLS = os.path.join(T, "claude-calls")
os.environ["POGO_CLAUDE_BIN"] = script("claude", f"""#!/usr/bin/env python3
import json, os, sys
open({CALLS!r}, "a").write(sys.argv[2][:40] + "\\n")
print(json.dumps({{"type": "assistant", "message": {{"content": [{{"type": "tool_use", "name": "Bash",
      "input": {{"description": "read the log"}}}}]}}}}))
reply = os.environ["FAKE_REPLY"]
err = reply in ("ERROR", "LIMIT")
why = "You've hit your weekly limit \u00b7 resets 8am (America/Los_Angeles)" if reply == "LIMIT" else "quota hit"
print(json.dumps({{"type": "result", "is_error": err, "result": why if err else "looked\\n" + reply}}))
""")
os.chmod(os.environ["POGO_CLAUDE_BIN"], 0o755)

GH_CALLS = os.path.join(T, "gh-calls")  # (a heal that ends in "stop" files it in the backlog: never the real one here)
os.environ["BACKLOG_GH"] = script("gh", f"""#!/usr/bin/env python3
import json, os, sys
open({GH_CALLS!r}, "a").write(json.dumps(sys.argv[1:]) + "\\n")
if os.environ.get("FAKE_GH") == "fail":
    sys.exit("gh: no network")
if sys.argv[1:3] == ["issue", "list"]:
    open_one = os.environ.get("FAKE_GH") == "open"
    title = sys.argv[sys.argv.index("--search") + 1].split('"')[1] if "--search" in sys.argv else ""
    print(json.dumps([{{"number": 7, "title": title, "labels": [], "createdAt": "2026"}}] if open_one else []))
elif sys.argv[1:3] == ["issue", "create"]:
    print("https://github.com/x/backlog/issues/8")
""")
os.chmod(os.environ["BACKLOG_GH"], 0o755)


def gh_calls():
    if not os.path.exists(GH_CALLS):
        return []
    got = [json.loads(l) for l in open(GH_CALLS)]
    os.remove(GH_CALLS)
    return got


def calls():
    return len(open(CALLS).read().splitlines()) if os.path.exists(CALLS) else 0


def run(argv, reply=None, st=None):
    """pogo.main(--heal argv) -> ('restart', what) or ('exit', code), and how many times Claude was asked"""
    if os.path.exists(CALLS):
        os.remove(CALLS)
    os.environ["FAKE_REPLY"] = "HEAL " + json.dumps(reply) if isinstance(reply, dict) else (reply or "")
    os.environ["POGO_HEAL_STATE"] = json.dumps(st or {})
    os.environ.pop("POGO_PHONE", None)
    try:
        return ("exit", pogo.main(["--heal", *argv])), calls()
    except Restarted as e:
        return ("restart", e.args[0]), calls()
    finally:
        sys.stdout.flush()


fails = 0


def case(what, got, ok):
    global fails
    good = ok(got)
    fails += not good
    print(("ok    " if good else "WRONG ") + what + ("" if good else f"\n      got {got}"))


rerun = {"action": "rerun", "fixed": True, "args": ["--limit", "3"], "phone": None, "pr": "https://x/pr/1",
         "why": "a misread"}
os.environ["POGO_KEEP_OPEN"] = "1"  # (a chain mustn't close a real phone at its end)

step("aa", "12:00:01 STOPPED: lost the screen at /a/b/c 42")
step("bb", "fine", code=0)
step("cc", "12:00:01 STOPPED: Pixel is using the Pixel: run this after it ends")
step("dd", "12:00:01 STOPPED: iPhone Mirroring can't reach the iPhone: lock the iPhone")
step("ee", "12:00:01 interrupted", code=130)
step("ff", "12:00:01 CRASHED", code=1)  # (below: it Ctrl-Cs pogo.py first, as the terminal does, then ends with 1)
with open(pogo.STEPS["ff"][0], "r+") as f:
    body = f.read()
    f.seek(0)
    f.write("import os, signal, time\nos.kill(os.getppid(), signal.SIGINT)\ntime.sleep(0.3)\n" + body)

print("signature: " + heal.signature(["x", "12:00 STOPPED: lost tile 7 at /tmp/a/b.png", "run folder: /x"]))
case("signature drops numbers and paths",
     heal.signature(["12:00 STOPPED: lost tile 7 at /tmp/a/b.png"]), lambda s: s == "STOPPED: lost tile # at <path>")

(r, n) = run(["aa", "--limit", "5", "+", "bb"], rerun)
case("a fix reruns the step with Claude's args, then the rest", (r, n),
     lambda g: g[0][0] == "restart" and g[0][1]["chain"] == ["aa", "--limit", "3", "+", "bb"] and g[1] == 1
     and g[0][1]["state"]["fixes"] == 1 and len(g[0][1]["state"]["fixed"]) == 1)

(r, n) = run(["bb", "+", "aa", "+", "bb", "fallen", "last"], dict(rerun, args=[]))
case("a later `last` whose folder isn't run again becomes the path", r,
     lambda g: g[0] == "restart" and g[1]["chain"][:2] == ["aa", "+"] and g[1]["chain"][-1].startswith(T))

(r, n) = run(["aa", "--limit", "5"], dict(rerun, args=["--limit", "9"]))
case("a --limit that goes up is refused", r, lambda g: g == ("exit", 1))

(r, n) = run(["aa"], dict(rerun, args=["sort", "x"]))
case("args the step doesn't take are refused (pogo's own check)", r, lambda g: g == ("exit", 1))

(r, n) = run(["aa"], "I fixed it but forgot the line")
case("no HEAL line: stop", r, lambda g: g == ("exit", 1))

(r, n) = run(["aa"], "ERROR")
case("Claude failing (quota): stop", r, lambda g: g == ("exit", 1))
logs = [os.path.join(heal.DIR, f) for f in sorted(os.listdir(heal.DIR)) if f.endswith(".claude.jsonl")]
case("Claude's stream and why it failed go to <stamp>.claude.jsonl", open(logs[-1]).read() if logs else "",
     lambda g: '"tool_use"' in g and '"heal-error"' in g and "quota hit" in g)

gh_calls()
(r, n) = run(["aa"], {"action": "stop", "fixed": False, "why": "a rule for Ajay"})
case("Claude says stop: stop", r, lambda g: g == ("exit", 1))
made = [c for c in gh_calls() if c[:2] == ["issue", "create"]]
body = made[0][made[0].index("--body") + 1] if made else ""
case("... and it's filed in the backlog as by-hand, its run folder first, the why in it", (made, body),
     lambda g: len(g[0]) == 1 and "by-hand" in g[0][0] and "/runs/" in g[1].splitlines()[0] and "a rule for Ajay" in g[1])

os.environ["FAKE_GH"] = "open"
(r, n) = run(["aa"], {"action": "stop", "fixed": False, "why": "a rule for Ajay"})
got = gh_calls()
case("... the same stop again: a comment on the open issue, no new one", got,
     lambda g: not any(c[:2] == ["issue", "create"] for c in g) and any(c[:3] == ["issue", "comment", "7"] for c in g))

os.environ["FAKE_GH"] = "fail"
(r, n) = run(["aa"], {"action": "stop", "fixed": False, "why": "a rule for Ajay"})
os.environ.pop("FAKE_GH")
case("... gh failing to file it doesn't crash the run", r, lambda g: g == ("exit", 1))

(r, n) = run(["aa", "+", "aa", "+", "aa"], "LIMIT")
case("Claude out of usage: heal off for the rest of the run, Claude asked once", (r, n), lambda g: g == (("exit", 1), 1))
case("... and the run's heal state says so", heal.state(), lambda g: "weekly limit" in g.get("off", ""))

tb = ["Traceback (most recent call last):", f'  File "{ROOT}/skills/shared/base.py", line 12, in tap',
      '  File "/usr/lib/python3/json.py", line 3, in loads', "12:00:02 you're using the Mac: paused until it's idle",
      "12:00:03 stopped? carry on with: raidteam.py count /x/copies.json", "12:00:04 CRASHED: ValueError: x"]
import time
t0 = time.time()
k = heal.known(tb)
case(f"the prompt's lead: file:line from the traceback, the pause, the carry-on line ({time.time() - t0:.2f}s)", k,
     lambda g: "skills/shared/base.py:12, in tap()" in g and "paused" in g and "carry on with: raidteam.py" in g)
case("... nothing found: nothing", heal.known(["12:00 something odd"]), lambda g: g == "nothing")

(r, n) = run(["aa", "+", "bb"], {"action": "next", "fixed": False})
case("nothing left: on to the next step", r, lambda g: g[0] == "restart" and g[1]["chain"] == ["bb"])

(r, n) = run(["aa"], {"action": "next", "fixed": False})
case("nothing left in the last step: the run ends fine", r, lambda g: g == ("exit", 0))

sig = heal.signature(["STOPPED: lost the screen at /a 42"])
(r, n) = run(["aa"], rerun, st={"fixed": [sig], "fixes": 1, "rounds": 1})
case("the stop that was fixed comes back: stop, Claude not asked", (r, n), lambda g: g == (("exit", 1), 0))

(r, n) = run(["aa"], rerun, st={"rounds": heal.ROUNDS})
case("too many heals: stop, Claude not asked", (r, n), lambda g: g == (("exit", 1), 0))

(r, n) = run(["aa"], rerun, st={"fixes": heal.FIXES, "fixed": ["other"], "rounds": 1})
case("a fix over FIXES: stop after it", r, lambda g: g == ("exit", 1))

(r, n) = run(["cc"], rerun)
case("a stop for you: stop, Claude not asked", (r, n), lambda g: g == (("exit", 1), 0))

(r, n) = run(["dd", "--limit", "4"], rerun)
case("can't reach the iPhone, early: same args again after a wait, no Claude", (r, n),
     lambda g: g[0][0] == "restart" and g[0][1]["chain"] == ["dd", "--limit", "4"] and g[1] == 0
     and g[0][1]["state"]["waits"] == 1)

(r, n) = run(["dd"], rerun, st={"waits": heal.WAITS})
case("can't reach the iPhone too many times: stop", (r, n), lambda g: g == (("exit", 1), 0))

(r, n) = run(["ee"], rerun)
case("Ctrl-C: never healed", (r, n), lambda g: g == (("exit", 130), 0))

(r, n) = run(["ff", "+", "bb"], rerun)
case("Ctrl-C, then the step ends with 1 (trade.py does): never healed, the chain stops", (r, n),
     lambda g: g == (("exit", 130), 0))

SHARED = os.path.join(ROOT, "skills", "shared")
step("gg", "12:00:01 STOPPED: ios: its phone process ended")  # (below: its worker, with base, gets a kill -INT first)
with open(pogo.STEPS["gg"][0], "r+") as f:
    body = f.read()
    f.seek(0)
    worker = f"import sys; sys.path.insert(0, {SHARED!r}); import base, os, signal; os.kill(os.getpid(), signal.SIGINT)"
    f.write(f"import subprocess, sys\nsubprocess.run([sys.executable, '-c', {worker!r}])\n" + body)
(r, n) = run(["gg", "+", "bb"], rerun)
case("a kill -INT to a step's worker (trade's phone.py), then STOPPED: never healed, the chain stops", (r, n),
     lambda g: g == (("exit", 130), 0))

step("hh", "12:00:01 STOPPED: someone touched the Pixel 4s ago, mid-run: stopped so it doesn't tap over what you're")
(r, n) = run(["hh", "+", "bb"], rerun)
case("a person touched the Pixel mid-run: never healed, the chain stops", (r, n), lambda g: g == (("exit", 130), 0))

import subprocess
plain = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {SHARED!r}); import base, signal; "
                        "print(signal.getsignal(signal.SIGINT) is signal.default_int_handler)"],
                       capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != "POGO_STOP_MARK"})
case("a script run on its own keeps Python's SIGINT handler", plain.stdout.strip(), lambda g: g == "True")


def bb_runs():
    return len(os.listdir(os.path.join(T, "bb", "runs")))


b = bb_runs()
(r, n) = run(["aa", "+", "bb"], {"action": "stop", "fixed": False, "why": "a rule for Ajay"})
case("a step that stays stopped: the next step still runs, the chain ends with its code", (r, bb_runs() - b),
     lambda g: g == (("exit", 1), 1))

(r, n) = run(["aa", "+", "aa", "+", "aa", "+", "aa", "+", "aa", "+", "aa"],
             {"action": "stop", "fixed": False, "why": "the Mac is locked"})
case("heals that end in a stop still count toward ROUNDS for the steps after", n, lambda g: g == heal.ROUNDS)

b = bb_runs()
(r, n) = run(["ee", "+", "bb"], rerun)
case("Ctrl-C in a chain: the steps after it don't run", (r, bb_runs() - b), lambda g: g == (("exit", 130), 0))

b = bb_runs()
os.environ.pop("POGO_HEAL_STATE", None)
code = pogo.main(["--no-heal", "cc", "+", "bb", "+", "bb"])
case("--no-heal: a stop doesn't stop the chain", (code, bb_runs() - b), lambda g: g == (1, 2))

os.environ[pogo.FAILED] = json.dumps([["aa", 1]])
(r, n) = run(["bb", "+", "bb"])
case("a stop before a heal's restart still counts at the end", r, lambda g: g == ("exit", 1))
case("... and isn't left behind for the next run", os.environ.get(pogo.FAILED), lambda g: g is None)

os.environ["POGO_PHONE"] = "both"
try:
    os.environ["FAKE_REPLY"] = "HEAL " + json.dumps(dict(rerun, phone="ios"))
    os.environ["POGO_HEAL_STATE"] = "{}"
    pogo.main(["--heal", "aa", "--limit", "5"])
    r = None
except Restarted as e:
    r = e.args[0]
finally:
    os.environ.pop("POGO_PHONE")
case("POGO_PHONE=both: the rerun goes to the phone that failed", r, lambda g: g and g["phone"] == "ios")

os.environ["POGO_HEAL_PHONE"] = "android"
os.environ["FAKE_REPLY"] = ""
seen = []
real_tee = heal.tee
heal.tee = lambda cmd, env, out: (seen.append(env.get("POGO_PHONE")), (0, []))[1]
try:
    pogo.main(["--heal", "bb", "+", "bb"])
finally:
    heal.tee = real_tee
case("POGO_HEAL_PHONE goes to the first step only", seen, lambda g: g[0] == "android" and g[1] != "android")


def wanted(first, **env):
    keep = {k: os.environ.pop(k) for k in ("CLAUDECODE", "POGO_HEAL") if k in os.environ}
    os.environ.update(env)
    try:
        return heal.wanted(first)
    finally:
        for k in env:
            os.environ.pop(k, None)
        os.environ.update(keep)


case("on by default", wanted("pvpc"), lambda g: g is True)
case("--no-heal: off", wanted("--no-heal"), lambda g: g is False)
case("POGO_HEAL=0: off", wanted("pvpc", POGO_HEAL="0"), lambda g: g is False)
case("started by a Claude session: off", wanted("pvpc", CLAUDECODE="1"), lambda g: g is False)
case("--heal in a Claude session: on", wanted("--heal", CLAUDECODE="1"), lambda g: g is True)

os.environ["CLAUDECODE"] = "1"
seen = []
heal.tee = lambda cmd, env, out: (seen.append(1), (0, []))[1]
real_run_one = pogo.run_one
pogo.run_one = lambda cmd, env: 0
try:
    pogo.main(["bb"])
finally:
    heal.tee, pogo.run_one = real_tee, real_run_one
case("pogo.py in a Claude session runs a step the plain way", seen, lambda g: g == [])

# ---------- before midnight: the daily steps again first, the heal after ----------

real_left, heal.left_s = heal.left_s, lambda: 3600
heal.PAUSE_S = 0
resets = []
heal.reset_game = resets.append
STOP = "12:00:01 STOPPED: lost the screen at /a/b/c 42"
SIG = heal.signature([STOP])
saved = {k: pogo.STEPS[k] for k in ("trade", "gift", "mega")}
step("trade", "trades made today so far\ntrade 31 today: a\ntrade 32 today: b\n" + STOP)
step("gift", STOP)
step("mega", "fine", code=0)


def owed(name, again=True, sig=SIG, args=()):
    out = heal.out_file()
    with open(out, "w") as f:
        f.write(STOP + "\n")
    return {"name": name, "args": list(args), "code": 1, "sig": sig, "end": STOP, "out": out, "phone": "ios", "again": again}


(r, n) = run(["gift", "+", "bb"], rerun)
case("near midnight a daily step runs again at once, Claude not asked, the heal owed", (r, n, resets),
     lambda g: g[0][0] == "restart" and g[0][1]["chain"] == ["gift", "+", "bb"] and g[1] == 0
     and [o["name"] for o in g[0][1]["state"]["owed"]] == ["gift"] and g[0][1]["state"]["rounds"] == 0 and not g[2])
(r, n) = run(["gift"], rerun, st=r[1]["state"])
case("the same stop again: the game restarted first, the heal owed once", (r, n, resets),
     lambda g: g[0][0] == "restart" and g[1] == 0 and g[2] == [["iphone"]] and len(g[0][1]["state"]["owed"]) == 1)
(r, n) = run(["gift", "+", "bb", "+", "mega", "+", "aa"], rerun, st={"tries": {"gift": [SIG, heal.SWAP - 1]}})
case("stuck: the other daily steps go first", r,
     lambda g: g[0] == "restart" and g[1]["chain"] == ["bb", "+", "mega", "+", "gift", "+", "aa"])
(r, n) = run(["trade", "--done", "30"], rerun)
case("trade: its default limit less what's done, --done dropped", r,
     lambda g: g[1]["chain"] == ["trade", "--limit", str(heal.TRADE_LIMIT - 2)])
(r, n) = run(["trade", "--limit", "2", "+", "bb"], rerun)
case("trade: the limit used up: on to the next step", r, lambda g: g[0] == "restart" and g[1]["chain"] == ["bb"])
(r, n) = run(["gift", "--dry-run"], rerun)
case("a dry run heals as always", (r[0], n), lambda g: g == ("restart", 1))

(r, n) = run(["mega", "+", "bb"], {"action": "rerun", "fixed": True, "args": []}, st={"owed": [owed("mega")]})
case("the daily step done: its heal now, still before midnight, never a rerun", (r, n),
     lambda g: g[0] == ("restart", g[0][1]) and g[0][1]["chain"] == ["bb"] and g[1] == 1 and not g[0][1]["state"]["owed"])
(r, n) = run(["mega"], {"action": "next", "fixed": True}, st={"owed": [owed("mega")]})
case("... as the last step: the run ends well after it", (r, n), lambda g: g == (("exit", 0), 1))
(r, n) = run(["aa", "+", "mega"], dict(rerun, args=["--limit", "3"]))
case("another step stops with a daily one after it: that one first, then the heal and its rerun", (r, n),
     lambda g: g[0][0] == "restart" and g[0][1]["chain"] == ["aa", "--limit", "3"] and g[1] == 1)
case("... and its stop doesn't count as a bad end any more", json.loads(os.environ.pop(pogo.FAILED, "[]")), lambda g: g == [])

step("gift", "12:00:01 STOPPED: pid 4 (x) is using the iPhone: run this after it ends")
(r, n) = run(["gift"], rerun)
case("the phone in use by a script: tried again, nothing to heal", (r, n),
     lambda g: g[0][0] == "restart" and g[1] == 0 and not g[0][1]["state"]["owed"])
step("gift", "12:00:01 STOPPED: someone touched the Pixel 4s ago, mid-run")
case("a person on the phone: still stops", run(["gift"], rerun), lambda g: g == (("exit", 130), 0))
step("gift", "12:00:01 STOPPED: the phone is locked")
case("a stop only you can clear: still stops", run(["gift"], rerun), lambda g: g == (("exit", 1), 0))
step("gift", STOP)
for what, s in (("midnight passed", 86000), ("the afternoon", 9 * 3600), ("too close to midnight", 30)):
    heal.left_s = lambda: s
    (r, n) = run(["gift"], rerun, st={"owed": []})
    case(f"{what}: heals as always", (r[0], n), lambda g: g == ("restart", 1))
heal.left_s = real_left
case("left_s is the time to midnight", heal.left_s(), lambda g: 0 < g <= 25 * 3600)
pogo.STEPS.update(saved)
with open(os.path.join(ROOT, "skills", "trade", "trade.py")) as f:
    case("TRADE_LIMIT is trade.py's PER_RUN", f.read(), lambda g: f"\nPER_RUN = {heal.TRADE_LIMIT} " in g)
case("the log lines counted are the scripts' own", [heal.whats_left(*a) for a in (
    ("gift", ["--limit", "9"], ["16:22:07 android Bob (None): sent Pier 39 (12s)", "x done: 1 gifts sent, out of gifts"]),
    ("mega", ["--limit=9"], ["15:04:23 100 CP1462: Mega Evolved for 24 energy (High)", "done: 1 Mega Evolved, 8 skipped"]))],
     lambda g: g == [["--limit", "8"], ["--limit", "8"]])

print(f"\n{'all heal cases right' if not fails else f'{fails} WRONG'}")
sys.exit(1 if fails else 0)
