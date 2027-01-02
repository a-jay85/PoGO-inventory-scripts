"""pogo.py heals: a step that stops or crashes gets fixed, then runs again with only what's left.

  POGO_PHONE=android python3 ~/PoGO-inventory-scripts/pogo.py pvpc --limit 50 + ivc
  python3 ~/PoGO-inventory-scripts/pogo.py ...             the iPhone (POGO_PHONE unset), from a tmux pane too

On for every pogo.py run. Off: --no-heal, POGO_HEAL=0, or pogo.py started by a Claude session (CLAUDECODE set: the
Claude watching it fixes it, and a heal's own phone test never starts another heal). --heal: on there too.
A script run on its own (python3 skills/<x>/<y>.py, the gymfeed timer) never heals.

When a step ends STOPPED (exit 1) or CRASHED (exit 2):
- Near midnight (RUSH_S), with a step in DAILY (trade, gift, mega) in what's left of the chain: no Claude yet. The
  day's trades, gifts and Mega Evolutions are gone at midnight, so getting them done comes before the fix (the user,
  2027-01-02). A daily step runs again at once with only what's left. The same stop again: a pause, and the game closed
  and opened (session.py restart). SWAP times: the other daily steps go first. Any other step that stops lets the steps
  after it go on. Once the daily steps are done, or it's midnight, each of those stops gets its heal (settle()), and
  a step that never finished runs again after it. These reruns don't count toward ROUNDS.
- A stop only you can clear (phone in use, not plugged in, locked, the Mac locked, PIN, Screen Recording) ends the run with a note.
- iPhone Mirroring can't reach the iPhone, early in a step: wait WAIT_S, run the step again, WAITS times at most.
- Anything else: a headless Claude (`claude -p`, CLAUDE_HEADLESS=1) reads the output and the run folder. It fixes the
  code the usual way (worktree, tests, a phone test, PR, squash-merge, pull of the main checkout), or decides there
  is nothing to fix (a flaky lost tap), and answers with the step's args for only what's left. Its actions show here
  as one short line each; its report goes to ~/claude-plans/_reports/. Its prompt starts it off with what heal.py
  found (known(): the file:line that raised it, old heal reports, how often that function was fixed, a person near
  the phone, the step's carry-on line). Claude out of usage turns heal off for the rest of the run. A heal that
  ends in "stop" files a by-hand issue in the phone backlog (backlog.py), or adds to the open one.
- pogo.py then starts over as a fresh process (os.execv, so a pulled fix to any file counts): the step again with
  those args, then the steps after it, every `last` written out as its folder.
At most FIXES fixes and ROUNDS heals per run. A stop that comes back after its fix ends the run. Ctrl-C never heals.
A step ended on purpose never heals, and the chain stops: Ctrl-C, a SIGINT to any of its processes (kill -INT from
Claude or a test, watch.py --prove: base.mark_interrupts writes <stamp>.sig), a person touching the Pixel mid-run.

The step's output goes to the pane and to /tmp/pogo-heal/<stamp>.out, Claude's whole stream (and why it failed, if
it did) to <stamp>.claude.jsonl. Ctrl-C while Claude works stops it and the run.
POGO_CLAUDE_BIN: a stand-in for `claude` (tests/heal.py). The gymfeed timer skips itself while pogo.py runs.
"""
import collections, datetime, json, os, re, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.realpath(__file__))  # the repo root: the main checkout when run live
sys.path.append(os.path.join(HERE, "skills", "shared"))
import locks  # (stdlib only)
DIR = "/tmp/pogo-heal"
REPORTS = os.path.expanduser("~/claude-plans/_reports")
FIXES = 2  # code fixes per run
ROUNDS = 4  # heals of any kind per run (fixes, reruns with no fix, waits)
WAITS = 3  # "can't reach the iPhone" waits per run
WAIT_S = 300
EARLY_S = 180  # a can't-reach stop this soon after the step started did nothing yet: same args again
CLAUDE_S = 2 * 3600  # Claude's time for one heal
FREE_S = 15 * 60  # wait at most this long for the phone to be free before the rerun
TAIL = 80  # lines of output Claude gets in its prompt (the whole file is there to read)

# steps whose work is lost at midnight -> what their log says for each one done (whats_left counts them)
DAILY = {"trade": [r"\btrade \d+ today: "],
         "gift": [r": sent .* \(\d+s\)$", r": opened their gift"],
         "mega": [r": Mega Evolved\b"]}
NOT_REAL = {"look", "restart", "--dry-run", "--rehearse"}  # (these do nothing that counts)
TRADE_LIMIT = 48  # trade.py's PER_RUN, its --limit when none is given (tests/heal.py checks they agree)
RUSH_S = 4 * 3600  # midnight is near from here on: a heal takes up to 2 hours, and the longest run took 2 h 13
LAST_S = 90  # too close to midnight to start a step again
LONG_S = 600  # a run this long got things done: its stop counts as a first one
PAUSE_S, PAUSE_MAX = 30, 300  # before a try after the same stop: 30 s more each time
SWAP = 3  # the same stop this many times in a row: the other daily steps go first
RESET_S = 300  # the game's restart on one phone may take this long
RETRY = ("is using the Pixel", "is using the iPhone", "Try again later")  # near midnight: tried again till it works

END = re.compile(r"\b(STOPPED|CRASHED): (.*)")
HUMAN = ("is using the Pixel", "is using the iPhone", "you're using the iPhone", "phone not connected", "PIN",
         "the phone is locked", "unlock it by hand", "the Pixel is charging", "won't let this terminal take pictures", "the Mac is locked", "Pixel only",
         "Try again later",  # the game's server is down (gift's friend list, a trade's note)
         "signed in as '")  # a script for the other account's pile (leftovers, specieswise)
CANT_REACH = "iPhone Mirroring can't reach the iPhone"
BY_HAND = ("someone touched the Pixel", "you're using the Pixel")  # (home.unstick, session.in_use_check)


def wanted(first):
    """pogo.py's first word -> heal this run?"""
    if first in ("--heal", "--no-heal"):
        return first == "--heal"
    return os.environ.get("POGO_HEAL", "1") != "0" and not os.environ.get("CLAUDECODE")


def say(msg):
    print(time.strftime("%H:%M:%S ") + "heal: " + msg, flush=True)


# ---------- the state that rides along through each os.execv ----------

def state():
    try:
        s = json.loads(os.environ.get("POGO_HEAL_STATE", ""))
    except ValueError:
        s = {}
    for k in ("fixes", "rounds", "waits"):
        s.setdefault(k, 0)
    s.setdefault("fixed", [])  # signatures of the stops a fix was made for
    s.setdefault("prs", [])
    s.setdefault("owed", [])  # stops near midnight that wait for their heal
    s.setdefault("tries", {})  # daily step -> [its last stop's signature, how many times in a row]
    return s


def keep(st):
    """a heal that ends in a stop doesn't start pogo.py over, and the chain goes on with its next step in this
    process: that step's heal must still count this one (2026-11-21: one chain ran 7 heals, ROUNDS is 4)"""
    os.environ["POGO_HEAL_STATE"] = json.dumps(st)


# ---------- running a step ----------

def out_file():
    os.makedirs(DIR, exist_ok=True)
    return os.path.join(DIR, time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}.out")


def tee(cmd, env, path):
    """run cmd, its output to the pane and to path -> (exit code, its last lines). Ctrl-C reaches the child too
    (same terminal): wait for it to log its own end, as pogo.run_one does. A Ctrl-C here is always 130, whatever
    code the step ends with (trade.py ends with 1 after one): a step the user stopped is never healed"""
    lines = collections.deque(maxlen=400)
    env = dict(env, PYTHONUNBUFFERED="1", POGO_STOP_MARK=mark_of(path))  # (base.mark_interrupts)
    try:
        os.remove(mark_of(path))  # (two steps in one second share a stamp: one's SIGINT isn't the next one's)
    except OSError:
        pass
    interrupted = False
    with open(path, "a") as f:
        p = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             errors="replace", bufsize=1)
        while True:
            try:
                for line in p.stdout:
                    sys.stdout.write(line)
                    sys.stdout.flush()
                    f.write(line)
                    lines.append(line.rstrip("\n"))
                code = p.wait()
                break
            except KeyboardInterrupt:
                interrupted = True
    return (130 if interrupted else code), list(lines)


def mark_of(out):
    """the file base.mark_interrupts writes when a process of the step gets a SIGINT"""
    return out[:-4] + ".sig" if out.endswith(".out") else out + ".sig"


def on_purpose(out, end):
    """-> why the step was ended on purpose (no heal), or None: a SIGINT to any of its processes (kill -INT from
    Claude or a test, watch.py --prove), or a person on the phone mid-run"""
    try:
        with open(mark_of(out)) as f:
            got = f.readline().split()
        return f"pid {got[0]} got a SIGINT" if got else "a SIGINT"
    except OSError:
        pass
    return next((f"a person: {h}" for h in BY_HAND if h in end), None)


def signature(lines):
    """the step's last STOPPED / CRASHED line, numbers and paths taken out: the same stop again reads the same"""
    for l in reversed(lines):
        m = END.search(l)
        if m:
            s = re.sub(r"/\S+", "<path>", m.group(0))
            return re.sub(r"\d+", "#", s)[:200]
    return next((l for l in reversed(lines) if l.strip()), "no output")[:200]


def end_line(lines):
    return next((l for l in reversed(lines) if END.search(l)), "")


def needs_you(line):
    return next((h for h in HUMAN if h in line), None)


# ---------- the phone free again ----------

def wait_free(phones):
    end = time.time() + FREE_S
    said = False
    while True:
        busy = [p for p in phones if locks.holder(p)]
        if not busy:
            return True
        if time.time() > end:
            return False
        if not said:
            say(f"waiting for the {', '.join(busy)} to be free")
            said = True
        time.sleep(10)


def phones_of(phone):
    return {"android": ["android"], "both": ["iphone", "android"]}.get(phone, ["iphone"])


# ---------- what heal.py already knows, for Claude's prompt ----------

FRAME = re.compile(r'File "([^"]+)", line (\d+), in (\w+)')
PAUSE = re.compile(r"paused|you're using the Mac|the iPhone is in use|touched")
RESUME = re.compile(r"carry on with:|carries on|tries again|--done \d")
RAISES = re.compile(r"raise |Stop\(|exit\(|log\(|say\(")  # (a line that ends a step, before one that only names it)
HOT = 8  # fixes to one function since FIX_SINCE that make it a hot spot
FIX_SINCE = "2026-11-01"
_fix_counts = None  # (one git log per process)


def where_raised(lines):
    """-> (file:line from the repo root, its function, the words found) that raised the stop or crash, or Nones. A
    crash: the traceback's last frame in the repo. A stop: the longest run of the STOPPED message's words in skills/"""
    frames = [m for l in lines for m in FRAME.finditer(l) if m.group(1).startswith(HERE + os.sep)]
    if frames:
        f = frames[-1]
        return f"{os.path.relpath(f.group(1), HERE)}:{f.group(2)}", f.group(3), None
    m = END.search(end_line(lines))
    if not m:
        return None, None, None
    texts = {}
    for root, dirs, files in os.walk(os.path.join(HERE, "skills")):
        dirs[:] = [d for d in dirs if d != "runs" and not d.startswith(".")]
        for n in files:
            if n.endswith(".py"):
                with open(os.path.join(root, n), errors="replace") as fh:
                    texts[os.path.join(root, n)] = fh.read()
    for chunk in sorted(re.split(r"""[:'"\d()\[\]{}|<>=]+""", m.group(2)), key=len, reverse=True):
        words = chunk.split()
        for k in range(len(words), 2, -1):  # the longest run of 3+ words first
            for s in range(len(words) - k + 1):
                phrase = " ".join(words[s:s + k])
                if len(phrase) < 12:
                    continue
                hits = [(path, text, at) for path, text in texts.items() if (at := text.find(phrase)) >= 0]
                if not hits:
                    continue
                path, text, at = next((h for h in hits if RAISES.search(h[1][h[1].rfind("\n", 0, h[2]):h[2]])),
                                      hits[0])
                before = text[:at].splitlines()
                fn = next((d.group(1) for l in reversed(before) if (d := re.match(r"\s*(?:async )?def (\w+)", l))),
                          None)
                return f"{os.path.relpath(path, HERE)}:{len(before)}", fn, phrase
    return None, None, None


def fix_counts():
    """-> {module.function: fix commits on origin/main since FIX_SINCE whose diff hunk headers name it}"""
    global _fix_counts
    if _fix_counts is None:
        try:
            log = subprocess.run(["git", "-C", HERE, "log", "origin/main", f"--since={FIX_SINCE}", "-U0",
                                  "--format=%x01%s", "--", "skills/*.py", "skills/**/*.py"],
                                 capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.SubprocessError):
            log = ""
        counts, seen, fix, fname = collections.Counter(), set(), False, None
        for d in log.splitlines() + ["\x01"]:
            if d.startswith("\x01"):
                counts.update(seen)
                seen, fix, fname = set(), d[1:].startswith("fix"), None
            elif d.startswith("+++ b/"):
                fname = d[6:]
            elif fix and fname and (m := re.match(r"@@ .* @@ (?:async )?def (\w+)", d)):
                seen.add(os.path.basename(fname)[:-3] + "." + m.group(1))
        _fix_counts = counts
    return _fix_counts


def old_reports(words):
    """-> up to 3 heal reports (newest first) that name any of words"""
    try:
        names = sorted((n for n in os.listdir(REPORTS) if "heal-" in n), reverse=True)
    except OSError:
        return []
    out = []
    for n in names:
        try:
            with open(os.path.join(REPORTS, n), errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        if any(w and w in text for w in words):
            out.append(os.path.join(REPORTS, n))
            if len(out) == 3:
                break
    return out


def known(lines, out=None):
    """-> a few lines for the prompt: where it was raised, old heal reports for it, how often that function was fixed,
    a person near the phone, the step's own carry-on line. Each part is left out when it can't be found"""
    try:
        with open(out, errors="replace") as f:
            lines = f.read().splitlines() or lines
    except (OSError, TypeError):
        pass
    got = []
    for part in (_raised, _pauses, _resume):
        try:
            got += part(lines)
        except Exception:  # (a lead only: never the reason a heal fails)
            pass
    return "\n".join(got) or "nothing"


def _raised(lines):
    at, fn, phrase = where_raised(lines)
    got = [f"- Raised at {at}" + (f", in {fn}()" if fn else "")] if at else []
    if not fn:
        return got
    mod = os.path.basename(at.split(":")[0])[:-3]
    reports = old_reports([f"{mod}.{fn}", f"{fn}(" if len(fn) > 7 else None, phrase])
    if reports:
        got.append("- Old heal reports that name it: " + ", ".join(reports))
    n = fix_counts().get(f"{mod}.{fn}", 0)
    if n:
        got.append(f"- {mod}.{fn} had {n} fix commits since {FIX_SINCE}")
    if n >= HOT:
        got.append(f"- HOT SPOT: {mod}.{fn} has been patched {n} times. Look for the root cause or a shared fix "
                   "(skills/shared/), not one more special case")
    return got


def _pauses(lines):
    p = [l.strip() for l in lines if PAUSE.search(l)]
    return [f"- A person was near: {len(p)} pause/touch lines, the last: {p[-1][:160]}"] if p else []


def _resume(lines):
    r = [l.strip() for l in lines if RESUME.search(l)]
    return [f"- The step's own carry-on line: {r[-1][:200]}"] if r else []


# ---------- asking Claude ----------

PROMPT = """You are healing a Pokémon GO storage script that stopped early. Nobody is watching: never ask a question,
decide. The repo's rules are in {repo}/CLAUDE.md and your memory; follow them (worktree, PR, squash-merge, pull,
wt_cleanup.py, never edit the main checkout).

The run: {cmd}
POGO_PHONE: {phone}
Step {n} of {total} failed: {step}
Exit code: {code} (1 = STOPPED, 2 = CRASHED)
Its end: {end}
Its whole output: {out}
Its run folder (log.txt, stop/crash captures): {folder}
Earlier heals this run: {history}

{note}What heal.py already found (a lead, check it):
{known}

The last lines of its output:
{tail}

Do this:
1. Find why it stopped. Read the run folder's log.txt and the code. For a picture use skills/shared/peek.py (--text
   first). Saved iPhone shots and the Pixel come first, as the testing rules say.
2. Decide which kind of stop it is:
   - A bug in the code: fix it.
   - Not a bug, no code change helps (the phone went out of reach, a lost tap or lost screen seen once, the game
     itself acting up): no fix, just run it again.
   - Something only Ajay can decide (a rule change, a new screen whose right answer is a judgment call) or do: stop.
   A lost tap or lost screen on the iPhone has no known cause. Don't guess a fix for one seen once: run it again.
   A read that found nothing may be a screen still loading: the fix looks again with base.settle, never a tap or
   key to make it show up.
   Earlier heals list the stops already fixed this run. The same one again means the fix didn't work: stop.
   Before fixing, grep {reports}/*heal-* and git log for this stop's words: a stop fixed before in another spot
   means the fix missed a path. Fix every path that can hit it.
   A misread (OCR read a word or number a little wrong: 30 heals in Nov-Dec, the same reader fixed 2-4 times): run
   the reader over every kept png before the fix and after it, with replay.py (repo root, its top comment says how:
   `--save before`, then `--diff before`). Fix every png it reads wrong, not only this one, and check no other
   answer changed. Put both counts in the PR body: a `Replay:` line.
3. To fix: a worktree from origin/main, the fix, the tests CLAUDE.md lists for what you changed, then a phone test of
   the fix on the phone that failed, with a small --limit. Run the phone test in the foreground (watch.py, no
   run_in_background: nothing would wake you), and use watch.py --wait if it outlasts the Bash timeout. Before the
   phone test and before pulling the main checkout, run `python3 {repo}/skills/shared/session.py busy` (it says
   what uses each phone, without touching one; a hook blocks `ps | grep`): the phone free, and no other script
   running but pogo.py pid {pid} (this run, waiting for you). Then commit, push, PR, squash-merge, ExitWorktree
   keep, pull the main checkout, wt_cleanup.py. If the test fails and you can't make it pass, close the PR and stop.
   The merge goes through merge_gate.py (a hook). If it blocks, do what it says (it may ask for a `Siblings:` line).
   Write the PR body whole at gh pr create: a `Siblings:` line, and an `Unreached: <why>` line if the phone test
   can't reach the changed lines. A body fixed after a block: `gh pr edit` in one command, `gh pr merge` in the next
   (the hook checks the merge before an edit in the same command runs).
   watch.py links the main checkout's dex, roster and cleanup runs folders into a worktree for the run and takes
   them off after: don't make or remove those links yourself.
   Shell, in the worktree: after EnterWorktree run commands from there, never `cd` into it. One plain command per
   test (`python3 tests/readers.py`), no for-loops, no `$var` or `~` next to python3 or git: the worktree guard
   blocks those. Paths outside the worktree in full (`/Users/...`).
4. Work out the step's args to run again with only what's left. Read the step's script top comment for how it
   carries on (ivc `sort <run dir>`, trade --done N, a --limit less what got done, a run folder in place of `last`).
   The old args: {args}. A --limit, if any, may only go down. Args for this one step only: the steps after it run
   on their own. Nothing left: action "next". With POGO_PHONE=both and one phone fine, give the phone that failed.
5. Write a short report to {reports}/{date}-heal-{name}-{hhmm}.md: what stopped, why, what you did, the PR.
6. Your last line, exactly one line of JSON after the word HEAL:
HEAL {{"action": "rerun" | "next" | "stop", "fixed": true | false, "args": ["..."], "phone": "ios" | "android" | null, "pr": "<url>" | null, "why": "<one short sentence>"}}
"""


def show(ev):
    """one short pane line per tool Claude uses"""
    if ev.get("type") != "assistant":
        return
    for c in ev.get("message", {}).get("content", []) or []:
        if c.get("type") != "tool_use":
            continue
        i = c.get("input") or {}
        what = i.get("description") or i.get("file_path") or i.get("pattern") or i.get("command") or ""
        say(f"  claude {c.get('name')}: {str(what).splitlines()[0][:100] if what else ''}")


def ask_claude(prompt, log=os.devnull):
    """-> (Claude's last text, None) or (None, why it failed). Its whole stream, and why it failed, go to log"""
    cmd = [os.environ.get("POGO_CLAUDE_BIN", "claude"), "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--dangerously-skip-permissions"]
    env = dict(os.environ, CLAUDE_HEADLESS="1")
    env.pop("POGO_HEAL_STATE", None)
    env.pop("POGO_CHAIN_FAILED", None)  # (else its own pogo.py phone test ends exit 1 for the parent chain's failures)
    for k in ("POGO_TRACE", "POGO_TRACE_ROOT"):  # (its tests and tools aren't the phone run: keep them out of its trace)
        env.pop(k, None)
    try:
        p = subprocess.Popen(cmd, cwd=HERE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             errors="replace", stdin=subprocess.DEVNULL)
    except OSError as e:
        return None, f"can't start claude: {e}"
    with open(log, "a") as f:
        try:
            text, err = read_claude(p, f)
        except KeyboardInterrupt:
            p.kill()
            text, err = None, "Ctrl-C: stopped Claude (a worktree or PR it made may be left: wt_cleanup.py --dry-run shows)"
        if err:
            f.write(json.dumps({"type": "heal-error", "why": err}) + "\n")
    return text, err


def read_claude(p, log):
    late = threading.Timer(CLAUDE_S, p.kill)  # (a long Bash call prints nothing for a while: no check per line)
    late.daemon = True
    late.start()
    result, last_text, other = None, "", collections.deque(maxlen=5)
    for line in p.stdout:
        log.write(line)
        log.flush()
        try:
            ev = json.loads(line)
        except ValueError:
            other.append(line.strip())
            continue
        show(ev)
        if ev.get("type") == "assistant":
            texts = [c.get("text", "") for c in ev.get("message", {}).get("content", []) or [] if c.get("type") == "text"]
            last_text = texts[-1] if texts else last_text
        elif ev.get("type") == "result":
            result = ev
    code = p.wait()
    if not late.is_alive():
        return None, f"Claude took over {CLAUDE_S // 60} minutes: stopped it"
    late.cancel()
    if result is None:
        return None, f"claude ended (exit {code}) with no result: {' | '.join(other)[:300]}"
    if result.get("is_error"):
        return None, f"claude failed: {str(result.get('result') or result.get('subtype'))[:300]}"
    return (result.get("result") or last_text), None


LIMIT = re.compile(r"hit your .*limit|(weekly|usage|5-hour|session) limit", re.I)  # ("You've hit your weekly limit ·
# resets 8am": 9 heals in a row, 2026-12-05, each a new Claude that failed at once)


# ---------- a heal that ends in a stop goes in the phone backlog ----------

def branches():
    """-> the local branches now (a heal's worktree branch that's still here wasn't cleaned up after a merge, or
    never merged)"""
    try:
        out = subprocess.run(["git", "-C", HERE, "branch", "--format=%(refname:short)"], capture_output=True, text=True,
                             timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return set(out.split())


def backlog(phone, title, body):
    """file a by-hand issue through backlog.py, or add to the open one of the same title. Never raises: says why not"""
    py = [sys.executable, os.path.join(HERE, "backlog.py")]
    try:
        p = subprocess.run(py + ["new", {"android": "pixel", "both": "both"}.get(phone, "iphone"), "by-hand", title,
                                 body], capture_output=True, text=True, timeout=60)
        said = (p.stdout + p.stderr).strip()
        if p.returncode:
            return say(f"couldn't file it in the backlog: {said[:200]}")
        if m := re.match(r"already open: #(\d+)", said):
            p = subprocess.run(py + ["comment", m.group(1), body], capture_output=True, text=True, timeout=60)
            said = f"#{m.group(1)} (added to it)" if not p.returncode else f"couldn't add to #{m.group(1)}: " \
                f"{(p.stdout + p.stderr).strip()[:200]}"
        say(f"in the backlog: {said.splitlines()[-1][:200] if said else '?'}")
    except Exception as e:  # (never the reason pogo.py crashes)
        say(f"couldn't file it in the backlog: {e!r}"[:250])


def file_stop(name, phone, sig, a, text, lines, out, folder, before):
    """the heal ended in a stop: what the user must look at, in the backlog. before: the branches before Claude"""
    origin = folder if "/runs/" in folder else out
    try:
        at = where_raised(lines)[0]
    except Exception:
        at = None
    cite = at or f"heal.py:{sys._getframe().f_lineno}"
    now = branches()
    named = re.findall(r"\b(?:fix|feat|refactor|chore|docs)/[\w.-]+", text or "")  # (a branch Claude's answer names)
    left = (now - before) | {b for b in named if b in now}
    body = "\n".join(x for x in [
        origin,
        f"pogo.py step {name} stopped and the heal ended in a stop: {a.get('why') or '(no why)'}",
        f"Its end: {sig}", f"Raised at: {cite}", f"Its whole output: {out}",
        f"Claude's PR: {a['pr']}" if a.get("pr") else None,
        f"Branches the heal left (not merged or not cleaned up): {', '.join(sorted(left))}" if left else None,
        f"Claude's report: {REPORTS}/ (a *-heal-{name}-* file)",
        "Look at why it stopped and decide; until then the step stops the same way.",
    ] if x)
    backlog(phone, f"heal stop: {name}: {sig}"[:200], body)


def answer(text):
    """the HEAL {...} line -> dict, or None"""
    for l in reversed((text or "").splitlines()):
        l = l.strip().strip("`")
        if l.startswith("HEAL"):
            try:
                a = json.loads(l[4:].strip())
            except ValueError:
                return None
            return a if isinstance(a, dict) else None
    return None


# ---------- the next chain ----------

def limit_of(args):
    return int(args[args.index("--limit") + 1]) if "--limit" in args and args.index("--limit") + 1 < len(args) \
        and str(args[args.index("--limit") + 1]).isdigit() else None


def check_answer(a, old_args, phone):
    """-> why it can't be used, or None"""
    if a.get("action") not in ("rerun", "next", "stop"):
        return f"no action rerun/next/stop: {a.get('action')!r}"
    if a["action"] != "rerun":
        return None
    args = a.get("args")
    if not isinstance(args, list) or not all(isinstance(x, str) for x in args):
        return "args isn't a list of words"
    old, new = limit_of(old_args), limit_of(args)
    if "--limit" in args and new is None:
        return "--limit with no number"
    if old is not None and (new is None or new > old):
        return f"--limit went from {old} to {new}"
    p = a.get("phone")
    if p not in (None, "ios", "android"):
        return f"phone {p!r}"
    if p and phone != "both" and p != phone:
        return f"phone {p} on a {phone} run"
    return None


def chain(steps, i, args, folder_of, last):
    """the run from step i on: step i with args, then the ones after it. A `last` whose folder no earlier step of the
    new chain makes becomes that folder's path"""
    out, made = [], set()
    for j, s in enumerate(steps[i:]):
        a = list(args) if j == 0 else list(s[1:])
        f = folder_of(s[0])
        a = [last[f] if x == "last" and f not in made and f in last else x for x in a]
        out.append([s[0]] + a)
        made.add(f)
    return out


def flat(steps):
    out = []
    for k, s in enumerate(steps):
        out += (["+"] if k else []) + s
    return out


def restart(new, st, phone_first=None):
    """pogo.py again, a fresh process: new code counts"""
    env = dict(os.environ, POGO_HEAL_STATE=json.dumps(st))
    env.pop("POGO_HEAL_PHONE", None)
    if phone_first:
        env["POGO_HEAL_PHONE"] = phone_first
    say("running again: " + " ".join(flat(new)))
    sys.stdout.flush()
    os.execve(sys.executable, [sys.executable, os.path.join(HERE, "pogo.py"), "--heal", *flat(new)], env)


# ---------- before midnight: again right away, the heal waits ----------

def left_s():
    """seconds to midnight, when a day's trades, gifts and Mega Evolutions are gone"""
    now = datetime.datetime.now()
    return (datetime.datetime.combine(now.date() + datetime.timedelta(1), datetime.time()) - now).total_seconds()


def daily(step):
    """a step whose work is lost at midnight (one that only looks or practices isn't)"""
    return step[0] in DAILY and not any(a.split("=")[0] in NOT_REAL for a in step[1:])


def rush(steps):
    """midnight is near, and one of these steps must be done by then"""
    return LAST_S < left_s() < RUSH_S and any(daily(s) for s in steps)


def read_lines(out, lines=()):
    try:
        with open(out, errors="replace") as f:
            return f.read().splitlines() or list(lines)
    except (OSError, TypeError):
        return list(lines)


def whats_left(name, args, lines):
    """a daily step's args for only what's left -> a list, or None when its --limit is used up. The scripts skip what's
    done on their own; only a --limit and trade's --done need care. With both phones, --limit is per phone and the
    count is of both: it can come out low, never over"""
    args = [x for a in args for x in (a.split("=", 1) if a.startswith("--") else [a])]
    text = "\n".join(lines)
    if "--done" in args and "trades made today so far" in text:  # (trade.py has saved it: again would undo the count)
        i = args.index("--done")
        del args[i:i + 2]
    did = max(len(re.findall(p, text, re.M)) for p in DAILY[name])
    limit = limit_of(args) or (TRADE_LIMIT if name == "trade" else None)
    if not did or limit is None:
        return args
    if did >= limit:
        return None
    if "--limit" in args:
        args[args.index("--limit") + 1] = str(limit - did)
        return args
    return args + ["--limit", str(limit - did)]


def owe(st, name, args, code, sig, end, out, phone):
    """a stop to heal once nothing is in a hurry"""
    if sig not in st["fixed"] and not any(o["sig"] == sig and o["name"] == name for o in st["owed"]):
        st["owed"].append({"name": name, "args": args, "code": code, "sig": sig, "end": end[:400], "out": out,
                           "phone": phone, "again": True})


def done(name):
    """pogo.py: a step ended well. Its owed heals only fix the code now: nothing of it is left to run"""
    st = state()
    for o in st["owed"]:
        if o["name"] == name:
            o["again"] = False
    st["tries"].pop(name, None)
    keep(st)


def reset_game(phones):
    """close and open the game on each phone, for a stop that came back. Never in the way of the next try"""
    for p in phones:
        env = dict(os.environ, POGO_PHONE="android" if p == "android" else "ios")
        env.pop("POGO_KEEP_OPEN", None)
        try:
            subprocess.run([sys.executable, os.path.join(HERE, "skills", "shared", "session.py"), "restart"], env=env,
                           timeout=RESET_S)
        except (OSError, subprocess.SubprocessError) as e:
            say(f"couldn't restart the game on the {p}: {str(e)[:150]}")


def hurry(steps, i, args, code, lines, out, started, folder_of, last, phone, sig, end):
    """step i stopped with midnight near: no Claude now. A daily step runs again with what's left (never returns).
    Any other step is left for later, so the daily ones after it get their turn -> code"""
    st, name = state(), steps[i][0]
    retry = CANT_REACH in end or any(w in end for w in RETRY)  # (nothing to fix: it only needs another try)
    if not daily(steps[i]):
        if not retry:
            owe(st, name, args, code, sig, end, out, phone)
            keep(st)
            say(f"{name} stopped, and midnight is near: the steps after it go first, its heal comes after")
        return code
    left = whats_left(name, args, read_lines(out, lines))
    if not retry:
        owe(st, name, args, code, sig, end, out, phone)
    for o in st["owed"]:
        if o["name"] == name:  # (healed after midnight, it runs again with these)
            o["args"], o["again"] = left or args, left is not None
    keep(st)
    if left is None:
        say(f"{name} stopped, but its --limit is used up: nothing left to run")
        if i + 1 >= len(steps):
            return 0
        restart(chain(steps, i + 1, steps[i + 1][1:], folder_of, last), st)
    old, n = st["tries"].get(name, ["", 0])
    n = n + 1 if old == sig and time.time() - started < LONG_S else 1  # (a long run got things done)
    st["tries"][name] = [sig, n]
    say(f"{name} stopped with {left_s() / 60:.0f} minutes to midnight: running it again now, the heal comes after. "
        f"{end.strip()[:120]}")
    env_phone = os.environ.get("POGO_PHONE", "").lower()
    both = phone == "both" or (name == "trade" and env_phone not in ("android", "ios", "iphone") and phone != "android")
    phones = phones_of("both" if both else phone)
    new = steps[i:]
    later = max((k for k, s in enumerate(new) if k and daily(s)), default=0)
    if n >= SWAP and later:  # stuck: the other daily steps first, then this one again
        say(f"the same stop {n} times: the other steps that end at midnight go first")
        new = [*chain(new, 1, new[1][1:], folder_of, last)[:later], [name] + left, *new[later + 1:]]
        st["tries"].pop(name)
        restart(chain(new, 0, new[0][1:], folder_of, last), st)
    if n > 1 or retry:
        time.sleep(max(0, min(PAUSE_S * n, PAUSE_MAX, left_s() - LAST_S)))
    wait_free(phones)
    if n > 1 and not retry:
        reset_game(phones)
    restart(chain(new, 0, left, folder_of, last), st, phone if env_phone == "both" and phone != "both" else None)


def settle(rest, failed, folder_of, last, check):
    """pogo.py, before a step and at the chain's end: the heals put off for midnight, once no step left is in a hurry.
    rest: the steps still to run. failed: pogo.py's bad steps (one that's healed comes off)"""
    while state()["owed"] and not rush(rest):
        st = state()
        o = st["owed"].pop(0)
        keep(st)
        say(f"now the heal that waited: {o['name']}: {o['end'].strip()[:160]}")
        bad = [o["name"], o["code"]]
        if was := bad in failed:
            failed.remove(bad)
        os.environ["POGO_CHAIN_FAILED"] = json.dumps(failed)
        code = handle([[o["name"], *o["args"]], *rest], 0, o["args"], o["code"], read_lines(o["out"]), o["out"], 0,
                      folder_of, last, check, o["phone"], owed=o)
        os.environ.pop("POGO_CHAIN_FAILED", None)
        if code and was:
            failed.append(bad)


# ---------- one heal ----------

def handle(steps, i, args, code, lines, out, started, folder_of, last, check, phone, owed=None):
    """step i (0-based) ended with code. Starts the run over (never returns) or -> the run's exit code.
    last: the run folders made before step i (a `last` in the new chain becomes one of them).
    owed: settle()'s: the stop is from before midnight, and this is its heal"""
    if code not in (1, 2):
        return code
    end = end_line(lines) or (lines[-1] if lines else "")
    if why := on_purpose(out, end):  # (before any count: it uses up no heal)
        say(f"stopped on purpose ({why}): no heal, the chain stops here")
        return 130
    st = state()
    sig = signature(lines)
    name = steps[i][0]
    if not owed and rush(steps[i:]) and (not needs_you(end) or CANT_REACH in end or any(w in end for w in RETRY)):
        return hurry(steps, i, args, code, lines, out, started, folder_of, last, phone, sig, end)
    if (h := needs_you(end)) and CANT_REACH not in end:
        say(f"stopped for you ({h}): {end.strip()[:160]}")
        return code
    if not owed:
        st["owed"] = [o for o in st["owed"] if (o["name"], o["sig"]) != (name, sig)]  # (healed right here)
    if st.get("off"):
        say(f"heal is off for this run ({st['off'][:120]}): stopping here")
        return code
    if st["rounds"] >= ROUNDS:
        say(f"{ROUNDS} heals this run already: stopping here")
        return code
    st["rounds"] += 1
    keep(st)
    if CANT_REACH in end and time.time() - started < EARLY_S:
        if st["waits"] >= WAITS:
            say(f"the iPhone was out of reach {WAITS + 1} times: stopping. Lock it, leave it near the Mac, run again")
            return code
        st["waits"] += 1
        say(f"the iPhone is out of reach: trying again in {WAIT_S // 60} minutes ({st['waits']}/{WAITS})")
        time.sleep(WAIT_S)
        restart(chain(steps, i, args, folder_of, last), st)
    if sig in st["fixed"]:
        say(f"the stop that was fixed came back: stopping. {end.strip()[:160]}")
        return code
    hist = "; ".join(f"fixed {x}" for x in st["fixed"]) or "none"
    now = time.localtime()
    folder = next((l.split("run folder: ", 1)[1].strip() for l in reversed(lines) if "run folder: " in l), "unknown")
    note = "" if not owed else (
        "This stop is from earlier: the steps that had to be done before midnight went first. " + (
            "The step isn't finished.\n\n" if owed["again"] else
            "The step ran again and finished since: only fix the code. Nothing is left to run: action \"next\" (or "
            "\"stop\"), never \"rerun\".\n\n"))
    prompt = PROMPT.format(note=note, repo=HERE, cmd=" ".join(flat(steps)), phone=phone, n=i + 1, total=len(steps),
                           step=" ".join([name] + args), code=code, end=end.strip(), out=out, folder=folder,
                           history=hist, tail="\n".join(lines[-TAIL:]), pid=os.getpid(), args=json.dumps(args),
                           reports=REPORTS, date=time.strftime("%Y-%m-%d", now), name=name,
                           hhmm=time.strftime("%H%M", now), known=known(lines, out))
    say(f"step {i + 1} ({name}) ended: {end.strip()[:160]}")
    say("asking Claude to find why and fix it (Ctrl-C stops it)")
    before = branches()
    text, err = ask_claude(prompt, out[:-4] + ".claude.jsonl")
    if err:
        say(err)
        if LIMIT.search(err) or (owed and err.startswith("Ctrl-C")):  # (Ctrl-C: the other heals that waited stop too)
            st["off"] = err
            keep(st)
        if LIMIT.search(err):
            say("Claude is out of usage: heal is off for the rest of this run")
        return code
    a = answer(text)
    if a is None:
        say("Claude's answer had no HEAL line: stopping. Its last words: " + (text or "")[-300:].replace("\n", " "))
        return code
    if (bad := check_answer(a, args, phone)):
        say(f"can't use Claude's answer ({bad}): stopping. {json.dumps(a)[:300]}")
        return code
    if owed and not owed["again"] and a["action"] == "rerun":
        a["action"] = "next"  # (it's done already)
    say(f"Claude: {a['action']}{' (fixed, ' + str(a.get('pr')) + ')' if a.get('fixed') else ''}: {a.get('why', '')}")
    if a.get("fixed"):
        st["fixes"] += 1
        st["fixed"].append(sig)
        if a.get("pr"):
            st["prs"].append(a["pr"])
        keep(st)
    if a["action"] == "stop":
        file_stop(name, phone, sig, a, text, lines, out, folder, before)
        return code
    if a.get("fixed") and st["fixes"] > FIXES:
        say(f"that was fix {st['fixes']}, over {FIXES}: stopping here")
        return code
    if a["action"] == "next":
        if i + 1 >= len(steps):
            return 0
        new = chain(steps, i + 1, steps[i + 1][1:], folder_of, last)
        phone_first = None
    else:
        new = chain(steps, i, a["args"], folder_of, last)
        phone_first = a.get("phone") if phone == "both" else None
    try:
        check(new)
    except SystemExit as e:
        say(f"the next run doesn't check out: {str(e.code).splitlines()[0][:200]}")
        return code
    if not wait_free(phones_of(phone_first or phone)):
        say(f"the phone is still in use after {FREE_S // 60} minutes: stopping")
        return code
    restart(new, st, phone_first)
