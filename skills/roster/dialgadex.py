#!/usr/bin/env python3
"""Keep DialgaDex's raid counter lists fresh (Team Future, Team Ideal, every raid top) without anyone asking (the
user, 2027-01-01). A launchd job runs `dialgadex.py check` once a day: it hashes what dialgadex.com loads (its
Pokémon and moves from github.com/mgrann03/pokemon-resources, and its own math), and only when that changed since the
last pull does it pull every list again (pull.mjs, minutes). No phone.

The lists go to ~/.config/pogo/gamedata/ (gamedata.DIR), never the repo. roster.load_models reads the newest of those
and the ones in the repo. A pull lands all at once: into a temp folder first, checked against the lists in use, then
moved over. A failed one leaves the old lists, sends a macOS notice, and the next day tries again. The last KEEP pulls
of each list stay. sigmoves.json (signature moves not in GO yet) is fetched again first; if that fails, the last good
one is used.

  python3 dialgadex.py check       pull if DialgaDex changed (what launchd runs)
  python3 dialgadex.py pull        pull now, changed or not
  python3 dialgadex.py status      which lists are in use, and when the last check was
  python3 dialgadex.py install     load the daily launchd job (it always runs the main checkout's file)
  python3 dialgadex.py uninstall   remove it
"""
import fcntl, glob, hashlib, json, os, subprocess, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import gamedata, jsonfile, timer

DIR = gamedata.DIR
STATE = os.path.join(DIR, "dialgadex.json")  # {"hash": what the last pull saw, "pulled": when, "checked": when}
DATA = "https://raw.githubusercontent.com/mgrann03/pokemon-resources/main/"
SITE = "https://www.dialgadex.com/scripts/"
WATCHED = [DATA + f for f in ("pogo_pkm.min.json", "pogo_fm.json", "pogo_cm.json", "pogo_pkm_manual_announced.json")] + \
          [SITE + f for f in ("calc.js", "dataload.js", "pokemon_utils.js", "rankings.js", "settings.js")]
LISTS = ("counters-", "counters-pp2-", "counters-future-", "counters-future-pp2-", "counters-sig-",
         "counters-sig-pp2-", "types-")  # what one pull writes, as dialgadex-<list><date>.json
KEEP = 2
SHRUNK = 0.9  # a pull with fewer bosses than this share of the last one's is a broken page, not news
NET_TRIES, NET_WAIT = 10, 60  # (a Mac that just woke has no Wi-Fi yet)
LABEL = "pogo.dialgadex"
PLIST = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")
MAIN = os.path.expanduser("~/PoGO-inventory-scripts/skills/roster/dialgadex.py")
LOG = os.path.expanduser("~/.config/pogo/dialgadex.log")
AT = (4, 15)  # hour, minute. Asleep then: launchd runs it when the Mac wakes


def say(line):
    print(f"{timer.stamp()} {line}", flush=True)


def site_hash():
    """one hash of every file in WATCHED. Raises OSError with no network, or when one is gone"""
    h = hashlib.sha1()
    for url in WATCHED:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
            h.update(r.read())
    return h.hexdigest()


def dated(folder, kind):
    """this list's files in folder, oldest first (a -test<n> pull isn't one)"""
    return sorted(glob.glob(os.path.join(folder, f"dialgadex-{kind}{'[0-9]' * 8}.json")), key=os.path.basename)


def in_use(kind):
    """the file the scripts read for this list now: the newest by its date, DIR's over the repo's on a tie, or None"""
    return max(dated(HERE, kind) + dated(DIR, kind), key=lambda p: (os.path.basename(p), p.startswith(DIR)), default=None)


def vet(folder):
    """-> {list: its new file}. Raises RuntimeError when one is missing, or much shorter than the one in use"""
    new = {}
    for kind in LISTS:
        got = dated(folder, kind)
        if not got:
            raise RuntimeError(f"the pull wrote no dialgadex-{kind}<date>.json")
        new[kind] = got[-1]
        if kind.startswith("counters") and in_use(kind):
            n, old = (len(json.load(open(p))["bosses"]) for p in (got[-1], in_use(kind)))
            if n < SHRUNK * old:
                raise RuntimeError(f"{os.path.basename(got[-1])} has {n} bosses, the last one {old}")
    return new


def pull(seen):
    """every list again, into DIR. seen: the site's hash from before the pull"""
    r = subprocess.run([sys.executable, os.path.join(HERE, "sigmoves.py")], capture_output=True, text=True)
    say((r.stdout if r.returncode == 0 else f"sigmoves.py failed, using the last list: {r.stderr[-300:]}").strip())
    with tempfile.TemporaryDirectory(dir=DIR) as tmp:  # (the same disk as DIR: each move over is one step)
        subprocess.run(["/usr/bin/caffeinate", "-i", "node", os.path.join(HERE, "pull.mjs")], check=True, timeout=3600,
                       env={**os.environ, "DIALGADEX_OUT": tmp})
        for p in vet(tmp).values():
            os.replace(p, os.path.join(DIR, os.path.basename(p)))
    for kind in LISTS:
        for p in dated(DIR, kind)[:-KEEP]:
            os.remove(p)
    jsonfile.write(STATE, {"hash": seen, "pulled": timer.stamp(), "checked": timer.stamp()}, indent=1)
    say("new lists in use")


def check(force=False):
    os.makedirs(DIR, exist_ok=True)
    with open(STATE + ".lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("another dialgadex.py is pulling now")
        try:
            for left in range(NET_TRIES - 1, -1, -1):
                try:
                    seen = site_hash()
                    break
                except OSError:
                    if not left:
                        raise
                    time.sleep(NET_WAIT)
            state = jsonfile.read(STATE, {})
            if seen == state.get("hash") and not force:
                jsonfile.write(STATE, {**state, "checked": timer.stamp()}, indent=1)
                return say("DialgaDex hasn't changed since the last pull")
            pull(seen)
        except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as e:
            say(f"FAILED, the old lists stay: {e}")
            timer.notify(f"DialgaDex lists not refreshed: {str(e)[:120]}. Log: {LOG}")
            sys.exit(1)


def status():
    for kind in LISTS:
        print(in_use(kind) or f"none: dialgadex-{kind}<date>.json")
    s = jsonfile.read(STATE, {})
    print(f"last pull {s.get('pulled', 'never')}, last check {s.get('checked', 'never')}, "
          f"daily job {'on' if os.path.exists(PLIST) else 'off'}")


def install():
    with open(PLIST, "w") as f:
        f.write(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>{LABEL}</string>
<key>ProgramArguments</key><array><string>{sys.executable}</string><string>{MAIN}</string><string>check</string></array>
<key>EnvironmentVariables</key><dict><key>PATH</key><string>{timer.PATH}</string></dict>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>{AT[0]}</integer><key>Minute</key><integer>{AT[1]}</integer></dict>
<key>StandardOutPath</key><string>{LOG}</string>
<key>StandardErrorPath</key><string>{LOG}</string>
</dict></plist>
""")
    uid = os.getuid()
    subprocess.run(["launchctl", "bootout", f"gui/{uid}/{LABEL}"], capture_output=True)
    subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", PLIST], check=True)
    print(f"installed {PLIST}: every day at {AT[0]}:{AT[1]:02}, log in {LOG}")


def uninstall():
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
    if os.path.exists(PLIST):
        os.remove(PLIST)
    print("removed")


if __name__ == "__main__":
    DO = {"check": check, "pull": lambda: check(force=True), "status": status, "install": install, "uninstall": uninstall}
    if len(sys.argv) != 2 or sys.argv[1] not in DO:
        sys.exit(__doc__)
    DO[sys.argv[1]]()
