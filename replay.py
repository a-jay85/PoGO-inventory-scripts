#!/usr/bin/env python3
"""Replay a reader over every saved screenshot: what it says on each png the runs kept, before and after a fix.

A heal that fixes a misread tests its fix on the one png that stopped the run. The same misread then comes back on
the next png, and gets fixed again: the trainer name took 4 heals, the evo box 3 and the result count 2 in Nov-Dec
2026. This runs the reader over every kept png (847 stop pngs, about 4,800 in all), so a fix is seen to hold on all
of them, and to change nothing it shouldn't.

  python3 replay.py 'search.result_count(texts, sharp=False)' --name stop --save before
  (fix the reader)
  python3 replay.py 'search.result_count(texts, sharp=False)' --name stop --diff before

The expression gets texts (ui.ocr of the png), path, and any module under skills/ by its name (ui, home, search,
tagsheet, pages, dex, trade...). Each png runs with its own phone (POGO_PHONE from the png's name or its run's
log.txt), in a process per phone, so a reader's per-phone numbers are the right ones. Nothing taps: a reader that
wants a new look (ui.sharp, ui.capture) gets an error, shown as its answer.

The pngs come from the main checkout's skills/*/runs/ (never in the repo: trainer names, inventory). Each png's
OCR is kept in ~/.cache/pogo-replay/ (by path, size, time and ui.py's code, so a fix to ui.ocr reads them all
again), so the first pass takes a few minutes and the next ones seconds. --fresh reads them again anyway (after a
change to android.py's picture or the OCR helper). Answers saved with --save go there too.

  --name REGEX   only pngs whose file name matches (stop, stuck, lost, crash: the ones a run stopped on)
  --grep REGEX   only pngs whose OCR text (one line, ' | ' between boxes) matches
  --since DATE   only run folders from that day on (20261201)
  --phone android|iphone   one phone only
  --show N       pngs to list per answer (default 3)
  --runs DIR     the checkout whose runs/ to read (an old copy of the code, unpacked with git archive, has none)
"""
import argparse, collections, hashlib, json, os, re, subprocess, sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.expanduser("~/.cache/pogo-replay")
SKILLS = [os.path.join(ROOT, "skills", d) for d in sorted(os.listdir(os.path.join(ROOT, "skills")))
          if os.path.isdir(os.path.join(ROOT, "skills", d))]


def main_checkout():
    """the main checkout (a worktree has no runs/ folders): the parent of git's common dir"""
    out = subprocess.run(["git", "-C", ROOT, "rev-parse", "--git-common-dir"], capture_output=True, text=True).stdout.strip()
    return os.path.dirname(os.path.abspath(os.path.join(ROOT, out))) if out else ROOT


def phone_of(png):
    """android or iphone: from the run folder's or png's name (hatch's '-android', gift's '-ios', trade's
    'ios-stop'), else its run's log.txt (only Pixel runs write 'phone: on 4h45m' or 'the phone is locked: unlocking
    it'; only iPhone runs name Mirroring). Neither: the iPhone, the only phone before 2026-11"""
    name = "/".join(png.lower().split("/")[-2:])
    if "android" in name or "pixel" in name:
        return "android"
    if "ios" in name or "iphone" in name:
        return "iphone"
    try:
        with open(os.path.join(os.path.dirname(png), "log.txt"), errors="replace") as f:
            head = f.read(20000)
    except OSError:
        return "iphone"
    if "Mirroring" in head:
        return "iphone"
    return "android" if re.search(r"phone: on |unlocking it|POGO_PHONE=android|adb", head) else "iphone"


def pngs(a):
    """every kept png that passes --name, --since and --phone -> {phone: [path]}"""
    out = collections.defaultdict(list)
    base = a.runs or main_checkout()
    for skill in sorted(os.listdir(os.path.join(base, "skills"))):
        runs = os.path.join(base, "skills", skill, "runs")
        if not os.path.isdir(runs):
            continue
        for d, _, files in os.walk(runs):
            stamp = re.match(r"\d{8}", os.path.relpath(d, runs))
            if a.since and (not stamp or stamp.group(0) < a.since):
                continue
            for f in sorted(files):
                if f.endswith(".png") and (not a.name or re.search(a.name, f)):
                    p = os.path.join(d, f)
                    ph = phone_of(p)
                    if not a.phone or a.phone == ph:
                        out[ph].append(p)
    return out


class Modules(dict):
    """the expression's names: texts and path, else a module under skills/ imported on first use"""
    def __missing__(self, name):
        import builtins, importlib
        if hasattr(builtins, name):
            return getattr(builtins, name)
        try:
            m = importlib.import_module(name)
        except ImportError:
            raise NameError(name)
        self[name] = m
        return m


def setup(phone):
    """a worker's phone and its path to skills/: no screenshot, no tap"""
    os.environ["POGO_PHONE"] = phone if phone == "android" else ""
    sys.path[:0] = SKILLS
    import ui

    def no_look(*_, **__):
        raise RuntimeError("wants a new look")
    ui.sharp = ui.capture = no_look
    if ui.ANDROID:
        ui.android.sharp_last = ui.android.capture = ui.android.sharp = no_look


def ocr_code():
    """a hash of ui.py, where ui.ocr and its look-alike letters live: a fix there reads every png again"""
    with open(os.path.join(ROOT, "skills", "shared", "ui.py"), "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()[:12]


def texts_of(png, fresh):
    """ui.ocr of the png, kept in CACHE by path, size, time, phone and ui.py's code. The GPS banner flags ocr_once
    sets (ui.gps_banner, gps_banner_solid: readers branch on them) are kept with it and set again"""
    import ui
    st = os.stat(png)
    key = hashlib.sha1(f"{png}|{st.st_size}|{st.st_mtime}|{ui.ANDROID}|{ocr_code()}".encode()).hexdigest()
    f = os.path.join(CACHE, "ocr", key[:2], key + ".json")
    if not fresh and os.path.exists(f):
        with open(f) as fh:
            got = json.load(fh)
        ui._banner.up, ui._banner.solid = got["banner"]
        return [tuple(t) for t in got["texts"]]
    texts = ui.ocr(png)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "w") as fh:
        json.dump({"texts": texts, "banner": [ui.gps_banner(), ui.gps_banner_solid()]}, fh)
    return texts


def answer(expr, png, grep, fresh):
    """the expression's answer on one png, as text, or None when --grep leaves it out"""
    try:
        texts = texts_of(png, fresh)
    except Exception as e:  # a png cut short when its run was stopped
        return None if grep else f"NO OCR {type(e).__name__}"
    if grep and not re.search(grep, " | ".join(t[4] for t in texts)):
        return None
    names = Modules(texts=texts, path=png)
    try:
        v = eval(expr, {"__builtins__": __builtins__}, names)
    except Exception as e:
        return f"ERR {type(e).__name__}: {str(e)[:80]}"
    return repr(v)[:200]


def worker(job):
    expr, chunk, grep, fresh = job
    return [(p, answer(expr, p, grep, fresh)) for p in chunk]


def run(a):
    by_phone = pngs(a)
    if not by_phone:
        print("no kept pngs to replay (no runs/ folders in the main checkout, or none match)")
        return {}
    got = {}
    for ph, ps in by_phone.items():  # a pool per phone: ui reads POGO_PHONE once, when a worker first imports it
        jobs = [(a.expr, ps[i:i + 40], a.grep, a.fresh) for i in range(0, len(ps), 40)]
        with ProcessPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) - 2), initializer=setup, initargs=(ph,)) as pool:
            for part in pool.map(worker, jobs):
                got.update({p: v for p, v in part if v is not None})
    return got


def short(p):
    m = re.search(r"skills/(.+)", p)
    return m.group(1).replace("/runs/", ":") if m else p


def report(got, a):
    print(f"{len(got)} pngs")
    counts = collections.Counter(got.values())
    for v, n in counts.most_common():
        print(f"{n:6}  {v}")
        for p in [p for p, x in got.items() if x == v][:a.show]:
            print(f"          {short(p)}")


def diff(got, a):
    with open(os.path.join(CACHE, f"answers-{a.diff}.json")) as f:
        old = json.load(f)
    changed = [(p, old[p], v) for p, v in sorted(got.items()) if p in old and old[p] != v]
    print(f"{len(changed)} of {len(got)} pngs changed answer since '{a.diff}'")
    kinds = collections.Counter((o, v) for _, o, v in changed)
    for (o, v), n in kinds.most_common():
        print(f"{n:6}  {o}  ->  {v}")
        for p in [p for p, x, y in changed if (x, y) == (o, v)][:a.show]:
            print(f"          {short(p)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("expr")
    ap.add_argument("--name")
    ap.add_argument("--grep")
    ap.add_argument("--since")
    ap.add_argument("--phone", choices=("android", "iphone"))
    ap.add_argument("--show", type=int, default=3)
    ap.add_argument("--save")
    ap.add_argument("--diff")
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--runs", help="the checkout whose skills/*/runs/ to read (default: the main checkout)")
    a = ap.parse_args()
    got = run(a)
    if not got:
        return
    if a.diff:
        diff(got, a)
    else:
        report(got, a)
    if a.save:
        os.makedirs(CACHE, exist_ok=True)
        with open(os.path.join(CACHE, f"answers-{a.save}.json"), "w") as f:
            json.dump(got, f)
        print(f"saved as '{a.save}'")


if __name__ == "__main__":
    main()
