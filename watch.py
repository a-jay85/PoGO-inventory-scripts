#!/usr/bin/env python3
"""Run a phone script quietly: no output while it runs, a short summary when it ends.

  POGO_PHONE=android python3 watch.py python3 pogo.py pvpc --limit 5
  python3 watch.py --wait        wait again for the newest run (after the waiter itself timed out)
  python3 watch.py --prove clear-x:2 python3 skills/gift/gift.py --dry-run
                                 stop the run once the fix has proved itself: after 2 `PROOF clear-x ok` lines
                                 (base.proof), or at the first `PROOF clear-x FAIL`

A test runs only as long as it takes to show the fix works (the user, 2026-12-03). base.proof logs the line from a
fresh look at the screen after the fix's action. Once the run has its oks, or a FAIL, the runner sends SIGINT to the
script's process group (its own, so pogo.py's steps get it too): the script cleans up (brightness, location, lock) as on any stop. <stamp>.json keeps "proved"
({name, times, ok, fail}), and merge_gate.py takes a run with its oks and no FAIL as a pass, whatever its exit code.

Claude starts it with Bash run_in_background, so a run makes one notice: the end. The script runs detached
(its own session), so it keeps going if the waiter is killed. Everything it prints goes to
/tmp/pogo-watch/<stamp>.log; read that file for details. <stamp>.json says where the run came from (the command,
the script's git checkout, its HEAD, its files' state as a tree, POGO_PHONE, start, end, exit code): merge_gate.py
reads it to find a PR's phone test. Every python3 the run starts records which lines of that checkout ran
(linetrace/sitecustomize.py): <stamp>.lines.<pid>-<n>, one per process. merge_gate.py reads those too.

Run from a worktree, it links in the main checkout's LINKED runs folders (the species lists and saved reads) the
worktree lacks, for the run only: it takes them off after, so tests/layout.py and merge_gate.py see none.

The summary is the exit code, the STOPPED / CRASHED / interrupted / error lines, and the last few lines.
"""
import json, os, re, signal, subprocess, sys, tempfile, time

DIR = "/tmp/pogo-watch"
TRACER = os.path.join(os.path.dirname(os.path.realpath(__file__)), "linetrace")  # (its sitecustomize.py)
ALARM = re.compile(r"STOPPED|CRASHED|interrupted|Error|PROOF \S+ FAIL")
PROOF = re.compile(r"^(?:\d\d:\d\d:\d\d )?PROOF (\S+) (ok|FAIL)\b")  # (base.proof's line, after base.log's time)
STOP_GRACE = 120  # seconds the script gets to clean up after the SIGINT, before a SIGTERM
TAIL = 4
LINKED = ("dex", "roster", "cleanup")  # skills whose runs folders a worktree's phone run needs from the main checkout


def git(top, *args, env=None):
    p = subprocess.run(["git", "-C", top, *args], capture_output=True, text=True, env=env)
    return p.stdout.strip() if p.returncode == 0 else None


def origin(cmd):
    """where cmd's script comes from: its checkout, HEAD, whether it's clean, and the tree of its files as they are
    now (committed or not), so a later commit of the same files still matches"""
    script = next((a for a in cmd if a.endswith(".py")), None)
    out = {"command": cmd, "cwd": os.getcwd(), "phone": os.environ.get("POGO_PHONE"),
           "script": os.path.realpath(script) if script else None}
    top = out["script"] and git(os.path.dirname(out["script"]), "rev-parse", "--show-toplevel")
    if top:
        with tempfile.TemporaryDirectory() as d:  # (a scratch index: the checkout's own index stays as it is)
            env = dict(os.environ, GIT_INDEX_FILE=os.path.join(d, "index"))
            tree = git(top, "read-tree", "HEAD", env=env) is not None and git(top, "add", "-A", env=env) is not None \
                and git(top, "write-tree", env=env)
        out.update(toplevel=top, head=git(top, "rev-parse", "HEAD"), tree=tree or None,
                   clean=git(top, "status", "--porcelain") == "")
    return out


def trace_env(stamp, top, env=None):
    """the run's environment, with line tracing on for the checkout at top (or as it was, with no checkout)"""
    env = dict(os.environ if env is None else env)
    if not top or not os.path.exists(os.path.join(TRACER, "sitecustomize.py")):
        return env
    env["PYTHONPATH"] = os.pathsep.join([TRACER] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p])
    env.update(POGO_TRACE=os.path.join(DIR, stamp + ".lines"), POGO_TRACE_ROOT=top)
    return env


def link_runs(top):
    """a worktree at top: link the main checkout's LINKED runs folders it lacks -> the links made"""
    common = top and git(top, "rev-parse", "--path-format=absolute", "--git-common-dir")
    main = common and os.path.dirname(common)
    if not main or os.path.realpath(main) == os.path.realpath(top):
        return []
    made = []
    for s in LINKED:
        src, dst = os.path.join(main, "skills", s, "runs"), os.path.join(top, "skills", s, "runs")
        if os.path.isdir(src) and os.path.isdir(os.path.dirname(dst)) and not os.path.lexists(dst):
            os.symlink(src, dst)
            made.append(dst)
    return made


def parse_prove(arg):
    """'clear-x:2' -> ('clear-x', 2). No ':n' -> 1"""
    name, _, n = arg.partition(":")
    if not name or (n and (not n.isdigit() or int(n) < 1)):
        sys.exit(f"watch.py: --prove wants name:n (n 1 or more), got {arg!r}")
    return name, int(n or 1)


def proved_ok(r):
    """a run record that proved its fix: its oks, no FAIL"""
    p = r.get("proved") or {}
    return bool(p) and p.get("fail") == 0 and p.get("ok", 0) >= p.get("times", 1)


def follow(p, log, prove, info):
    """wait for p; with prove (name, n), read the log as it grows and stop p once it has n oks or a FAIL for name.
    The count stops there: proofs logged during the cleanup don't change it. -> p's exit code"""
    name, n = prove
    got = info["proved"] = dict(name=name, times=n, ok=0, fail=0)
    pos, rest = 0, ""
    while True:
        done = p.poll() is not None  # (read once more after it ends: its last proofs may be in the log by then)
        if not done:
            time.sleep(1)
        with open(log, errors="replace") as f:
            f.seek(pos)
            new = f.read()
            pos = f.tell()
        lines = (rest + new).split("\n")
        rest = lines.pop()  # (a line still being written)
        for l in lines:
            m = PROOF.match(l)
            if m and m.group(1) == name:
                got["ok" if m.group(2) == "ok" else "fail"] += 1
        if got["fail"] or got["ok"] >= n:
            verdict = "FAILED" if got["fail"] else f"passed, {got['ok']}/{n} ok"
            with open(log, "a") as f:
                f.write(f"watch.py: proof {name} {verdict}: stopping the run\n")
            try:
                os.killpg(p.pid, signal.SIGINT)
            except OSError:
                pass
            try:
                return p.wait(timeout=STOP_GRACE)
            except subprocess.TimeoutExpired:
                p.terminate()
                return p.wait()
        if done:
            return p.wait()


def run(stamp, cmd, prove=None):
    """the detached half: run cmd, its output to the log, then its exit code to <stamp>.rc (and <stamp>.json).
    prove: (name, n): stop it once base.proof has said ok n times for name, or FAIL once"""
    info = dict(origin(cmd), start=time.strftime("%Y-%m-%dT%H:%M:%S"), end=None, rc=None)
    env = trace_env(stamp, info.get("toplevel"))
    if prove:
        env["POGO_PROVE"] = prove[0]  # (base.proof logs only this name's lines, only in a --prove run)
    info["lines"] = env.get("POGO_TRACE")
    meta = os.path.join(DIR, stamp + ".json")
    with open(meta, "w") as f:
        json.dump(info, f, indent=1)
    links = link_runs(info.get("toplevel"))  # (after origin: the tree it wrote down has no links in it)
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        # a stop meant for the script (kill by its path hits this runner too) must not end the runner: its
        # subprocess.call kills the script on the spot, cut off mid-cleanup, the Pixel left unlocked (2026-12-01).
        # A Python handler, never SIG_IGN: an ignored SIGINT carries over to the script, and then nothing stops it
        signal.signal(sig, lambda *_: None)
    log = os.path.join(DIR, stamp + ".log")
    with open(log, "ab") as f:
        try:
            # (its own process group: --prove's SIGINT reaches the script and its steps, and nothing above it)
            p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
                                 process_group=0)
            rc = follow(p, log, prove, info) if prove else p.wait()
        except OSError as e:
            f.write(f"watch.py: can't start {cmd[0]}: {e}\n".encode())
            rc = 127
        finally:
            for l in links:
                if os.path.islink(l):
                    os.unlink(l)
    with open(meta, "w") as f:
        json.dump(dict(info, end=time.strftime("%Y-%m-%dT%H:%M:%S"), rc=rc), f, indent=1)
    with open(os.path.join(DIR, stamp + ".rc"), "w") as f:
        f.write(str(rc))


def summary(stamp):
    """the alarm lines (a traceback shows as its exception line only), then the last few lines"""
    with open(os.path.join(DIR, stamp + ".log"), errors="replace") as f:
        lines = [l.rstrip() for l in f if l.strip()]
    alarms = []
    for i, l in enumerate(lines):
        if l.startswith("Traceback"):
            alarms.append(next((m for m in lines[i + 1:] if not m.startswith(" ")), l))
        elif ALARM.search(l) and not l.startswith(" "):
            alarms.append(l)
    shown = list(dict.fromkeys(alarms))[-6:]
    return shown + [l for l in lines[-TAIL:] if l not in shown]


def wait(stamp):
    rc_file = os.path.join(DIR, stamp + ".rc")
    while not os.path.exists(rc_file):
        time.sleep(5)
    rc = open(rc_file).read().strip()
    print(f"run ended, exit {rc} (0 = fine). Log: {os.path.join(DIR, stamp + '.log')}")
    try:
        with open(os.path.join(DIR, stamp + ".json")) as f:
            r = json.load(f)
    except (OSError, ValueError):
        r = {}
    p = r.get("proved")
    if p:
        print(f"proof {p['name']}: {p['ok']} ok, {p['fail']} FAIL, wanted {p['times']} ok -> "
              + ("PASSED" if proved_ok(r) else "NOT PROVED"))
    for l in summary(stamp):
        print("  " + l[:200])
    if p:
        sys.exit(0 if proved_ok(r) else 1)
    sys.exit(int(rc) if rc.lstrip("-").isdigit() else 1)


def newest():
    logs = sorted(f for f in os.listdir(DIR) if f.endswith(".log")) if os.path.isdir(DIR) else []
    if not logs:
        sys.exit("watch.py: no run to wait for")
    return logs[-1][:-4]


def new_stamp():
    """this run's name, the time to the second, with its log made so no other run takes it. Two runs started in the same
    second (one a phone) shared a log and a .json, and the last to end wrote over the other's (2026-12-31)"""
    while True:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        try:
            open(os.path.join(DIR, stamp + ".log"), "x").close()
            return stamp
        except FileExistsError:
            time.sleep(0.1)


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        sys.exit(__doc__)
    if argv[0] == "--run":
        if argv[2:3] == ["--prove"]:
            return run(argv[1], argv[4:], parse_prove(argv[3]))
        return run(argv[1], argv[2:])
    if argv[0] == "--wait":
        return wait(argv[1] if len(argv) > 1 else newest())
    prove = []
    if argv[0] == "--prove":
        if len(argv) < 3:
            sys.exit("watch.py: --prove name:n, then the command")
        parse_prove(argv[1])  # (a bad one stops here, before the run starts)
        prove, argv = argv[:2], argv[2:]
    os.makedirs(DIR, exist_ok=True)
    stamp = new_stamp()
    subprocess.Popen([sys.executable, os.path.realpath(__file__), "--run", stamp] + prove + argv,
                     start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"started, log: {os.path.join(DIR, stamp + '.log')}")
    wait(stamp)


if __name__ == "__main__":
    main(sys.argv[1:])
