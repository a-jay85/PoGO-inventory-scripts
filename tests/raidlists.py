#!/usr/bin/env python3
"""Checks skills/roster/dialgadex.py with made-up lists, no network and no phone: which file is in use, a good pull
swapped in, a broken one thrown away, and no pull when nothing changed."""
import json, os, sys, tempfile

TMP = tempfile.mkdtemp()
os.environ["POGO_GAMEDATA"] = os.path.join(TMP, "data")
ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "skills", "roster"))
import dialgadex as d

os.makedirs(d.DIR)
d.HERE = os.path.join(TMP, "repo")
os.makedirs(d.HERE)
d.say = lambda line: None
notes, pulls, bad = [], [], []
d.timer.notify = notes.append
d.NET_WAIT = 0


def put(folder, date, n=100, skip=()):
    for k in d.LISTS:
        if k not in skip:
            with open(os.path.join(folder, f"dialgadex-{k}{date}.json"), "w") as f:
                json.dump({"bosses": [0] * n}, f)


def case(what, ok):
    if not ok:
        bad.append(what)


def run(date, n=100, skip=(), force=False):
    """check(), its subprocesses swapped for a made-up pull. -> True if it ended fine"""
    def fake(cmd, env=None, **kw):
        if "node" in cmd:
            pulls.append(date)
            put(env["DIALGADEX_OUT"], date, n, skip)
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})
    real, d.subprocess.run = d.subprocess.run, fake
    try:
        d.check(force)
        return True
    except SystemExit:
        return False
    finally:
        d.subprocess.run = real


def used():
    return {os.path.basename(d.in_use(k))[-13:-5] for k in d.LISTS}


put(d.HERE, "20261116")
case("the repo's lists when there are no others", used() == {"20261116"})
open(os.path.join(d.HERE, "dialgadex-counters-20991231-test5.json"), "w").close()
case("a test pull is never in use", used() == {"20261116"})
site = ["a"]
d.site_hash = lambda: site[0]
case("the first check pulls", run("20270101") and used() == {"20270101"})
case("nothing changed: no pull", run("20270102") and pulls == ["20270101"])
case("forced: pulls anyway", run("20270102", force=True) and used() == {"20270102"})
site[0] = "b"
case("a list missing: the old ones stay", not run("20270103", skip=("types-",)) and used() == {"20270102"} and notes)
case("a short list: the old ones stay", not run("20270103", n=50) and used() == {"20270102"})
case("a failed pull is tried again", run("20270104") and used() == {"20270104"})
case(f"only the last {d.KEEP} kept", all(len(d.dated(d.DIR, k)) == d.KEEP for k in d.LISTS))


def down():
    raise OSError("no network")


d.site_hash = down
case("no network: the old ones stay", not run("20270105") and used() == {"20270104"})
print("\n".join(f"WRONG: {b}" for b in bad) or "all dialgadex cases right")
sys.exit(bool(bad))
