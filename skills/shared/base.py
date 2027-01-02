#!/usr/bin/env python3
"""The shared tapper: screen reading, taps, timing, run folders and logging, and the detail-screen steps (appraise,
tags, star, rename) every skill's script uses. One copy in memory per run: scripts `import base`, so all of
them share one RUN_DIR and one last_tap. /pvpc's own walk is ../pvpc/run.py.
"""
import contextlib, json, math, os, random, re, shutil, subprocess, sys, time, unicodedata
from collections import Counter

from PIL import Image, ImageOps
import ui, pvp, pokedb
from jsonfile import read as read_json, write as write_json  # (stdlib only: timer.py and ui.py use it too)
from ui import Refused, Moving

HERE = os.path.dirname(os.path.realpath(__file__))
RUNS = os.path.join(os.path.dirname(HERE), "pvpc", "runs")  # where a run that doesn't pick its own folder logs
RUN_DIR = os.path.join(RUNS, time.strftime("%Y%m%d-%H%M%S"))
from rules import ALWAYS_KEEP


class Stop(Exception):
    """something unexpected: stop the whole run"""


class Skip(Exception):
    """not sure about this one: leave it for a human"""


GYM = "in a gym"  # the Skip for a Pokémon defending a gym: not counted toward MAX_SKIPS_IN_A_ROW


class Lost(Stop):
    """the screen isn't the one expected (a tap didn't land, or landed late). Mid-Pokémon, a walk can back out
    with recover() and go on; anywhere else it stops the run like any Stop"""


MAX_LOST = 15  # backed out this many times in one run: something's really off, stop (the 10-07 run had ~8)
lost = 0


@contextlib.contextmanager
def changing(what):
    """something on this Pokémon may have changed already: a lost screen from here on stops the run"""
    try:
        yield
    except Lost as e:
        raise Stop(f"{e} (while {what})") from e


# ---------- logging ----------

def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    os.makedirs(RUN_DIR, exist_ok=True)
    with open(os.path.join(RUN_DIR, "log.txt"), "a") as f:
        f.write(line + "\n")


STOP_MARK = "POGO_STOP_MARK"  # heal.tee sets it: the file a SIGINT writes, so a stop on purpose is never healed


def mark_interrupts():
    """a SIGINT to any process of a pogo.py step (kill -INT, watch.py --prove, a test) writes heal's marker file, then
    acts as always (KeyboardInterrupt, so session.main's close still runs). A script can turn that into exit 1 or a
    STOPPED: a both-phone trade's phone.py, the pid session.py busy names, ends and its parent says STOPPED.
    Off outside pogo.py's healing: a script run on its own keeps Python's own handler"""
    path = os.environ.get(STOP_MARK)
    if not path:
        return
    import signal

    def on_int(signum, frame):
        try:
            with open(path, "a") as f:
                f.write(f"{os.getpid()} SIGINT {time.strftime('%H:%M:%S')}\n")
        except OSError:
            pass
        raise KeyboardInterrupt

    try:
        signal.signal(signal.SIGINT, on_int)
    except ValueError:  # (not the main thread)
        pass


mark_interrupts()


def proof(name, ok, detail=""):
    """a fix's phone test, from inside the fix: right after the action, the code reads the screen and says whether the
    action did its job (the X tap cleared the box, the tag shows on the page). Logs `PROOF <name> ok` or
    `PROOF <name> FAIL`. `watch.py --prove <name>:<n>` stops the run cleanly after n oks, or at the first FAIL, so a
    test ends once the fix has shown it works (the user, 2026-12-03). ok must come from a fresh read of the screen
    after the action. The line is only logged in a `--prove` run for this name (watch.py sets POGO_PROVE): other run
    logs stay clean (the user, 2026-12-06). -> ok"""
    if os.environ.get("POGO_PROVE") == name:
        log(f"PROOF {name} {'ok' if ok else 'FAIL'}" + (f" {detail}" if detail else ""))
    return ok


def keep_capture(tag):
    """copy the latest window capture into the run folder"""
    if os.path.exists(ui.CAP):
        os.makedirs(RUN_DIR, exist_ok=True)
        dst = os.path.join(RUN_DIR, f"{time.strftime('%H%M%S')}-{re.sub(r'[^A-Za-z0-9]+', '_', tag)}.png")
        shutil.copy(ui.CAP, dst)
        return dst


MISSED_KEPT = 10  # missed taps of one kind a run keeps the pictures of (up to 8 each, ~0.3 MB a picture)
missed_taps = {}  # what -> how many of its taps were missed this run


def tap_missed(what):
    """the last tap did nothing: save what the phone showed right before it and in the seconds after it (the looks
    ui.keep_look kept) in the run folder, as 232305-missed-local-1-before.png, -2-0.4s.png ... Call it where a script
    finds a tap missed, before anything taps again. what: the tap's name, the same each time (no Pokémon or friend
    names: each name keeps MISSED_KEPT). A 2nd call for the same tap does nothing. It never taps, looks or raises"""
    shots, at = ui.tap_shots, ui.tap_at
    ui.tap_shots, ui.tap_at = [], None
    if not at or not shots:
        return
    missed_taps[what] = missed_taps.get(what, 0) + 1
    if missed_taps[what] > MISSED_KEPT:
        return
    name = f"{time.strftime('%H%M%S')}-missed-{re.sub(r'[^A-Za-z0-9]+', '_', what)}"
    try:
        if os.path.exists(ui.CAP) and (now := os.path.getmtime(ui.CAP)) - at > 0.05 + max(
                (float(w[:-1]) for w, _ in shots if w != "before"), default=0):
            shots = shots + [(f"{now - at:.1f}s", ui.CAP)]  # the look that found it missed
        os.makedirs(RUN_DIR, exist_ok=True)
        for i, (when, path) in enumerate(shots, 1):
            shutil.copy(path, os.path.join(RUN_DIR, f"{name}-{i}-{when}.png"))
    except OSError as e:
        log(f"  couldn't save the missed tap's pictures: {e}")
        return
    log(f"  missed tap ({what}): {len(shots)} pictures in {name}-*.png")
    proof("missed-shots", shots[0][0] == "before" and len(shots) > 1, what)


def new_run_dir(runs, d=None, suffix=""):
    """a new run folder in runs, named by the time (and suffix), or d if given"""
    global RUN_DIR
    if d:
        RUN_DIR = d
        os.makedirs(RUN_DIR, exist_ok=True)
        return RUN_DIR
    os.makedirs(runs, exist_ok=True)
    while True:  # the other phone's run may have started this same second: never share its folder
        RUN_DIR = os.path.join(runs, time.strftime("%Y%m%d-%H%M%S") + (f"-{suffix}" if suffix else ""))
        try:
            os.mkdir(RUN_DIR)
            return RUN_DIR
        except FileExistsError:
            time.sleep(1)


def trainer_of(run):
    """the account a run folder was: its trainer.txt (dex writes one), else the first "signed in: X" in its log.txt
    (home.trainer logs it), else None"""
    try:
        return open(os.path.join(run, "trainer.txt")).read().strip() or None
    except OSError:
        pass
    try:
        with open(os.path.join(run, "log.txt")) as f:
            return next((m[1] for m in re.finditer(r"signed in: (\S+)", f.read())), None)
    except OSError:
        return None


def newest(folder, pattern):
    """the newest file matching folder/pattern (dated names sort by date), or None"""
    import glob
    got = sorted(glob.glob(os.path.join(folder, pattern)))
    return got[-1] if got else None


def save(name, data):
    with open(os.path.join(RUN_DIR, name), "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def load(name, default=None):
    path = os.path.join(RUN_DIR, name)
    if default is not None and not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


# ---------- human-ish timing ----------

# quick taps, as /ivc had them: 0.1-0.25s since the last one (screen reading counts toward it).
# (think(), a 0.7-1.3 s pause on the appraisal, is gone: the user's own pace there is ~0.3 s, 2026-11-18)
last_tap = 0.0
USER_IDLE = 5  # a pause ends this long after the user's last key, click or mouse move. Opening or switching to iPhone
# Mirroring waits for it too, input from before the script started included (bring_forward)


def tap_gap():
    """wait until a short random gap has passed since the last tap"""
    time.sleep(max(0.0, last_tap + (ANDROID_WAIT if ui.ANDROID else 0.1) - time.time()))


# ---------- screen ----------

BADGES = {"XXL", "LXX", "XXS", "SXX"}
HEIGHT_LABELS = ("HEIGHT", "TALLEST", "SHORTEST")
ZOOM = ui.TMP + "_badge.png"


def letters(text):
    return re.sub(r"[^A-Z]", "", text.upper())


def zoomed_badge(path, texts):
    """the size badge over HEIGHT, read again from a zoomed crop -> one more text line, or none. It's small and white on
    pale teal: reading the whole page often misses it (real XXLs read as no badge, 2026-11-04). This runs with the look,
    so the badge stays with this page's text however far the page has moved on when extras() reads it"""
    height = [t for t in texts if ui.norm(t[4]) in HEIGHT_LABELS]  # (the tallest of its species: gold pill, TALLEST)
    if not height:
        return []
    y = height[0][1]
    if any(letters(t[4]) in BADGES and t[0] > 0.55 and y - 0.07 < t[1] < y for t in texts):  # (a nickname can say XXL)
        return []
    with Image.open(path) as im:
        w, h = im.size
        crop = im.convert("RGB").crop((int(0.72 * w), int((y - 0.07) * h), w, int((y - 0.01) * h)))
    if ui.is_word(height[0][4], "HEIGHT") and sum(n for n, (r, g, b) in crop.getcolors(1 << 16) if abs(r - 140) < 20 and abs(g - 200) < 15 and abs(b - 200) < 15) < 60:
        return []  # no teal pill (most pages): skip the extra reads
    gray = crop.convert("L")
    for zoom, invert in ((3, False), (6, True)):  # (a bright background needs the second one)
        big = gray.resize((gray.width * zoom, gray.height * zoom), Image.LANCZOS)
        (ImageOps.invert(ImageOps.autocontrast(big)) if invert else big).save(ZOOM)
        for t in ui.ocr_part(ZOOM):
            if letters(t[4]) in BADGES:
                return [(0.85, y - 0.035, 0.1, 0.015, t[4])]
    return []


def look(where=None, remember=True):
    """capture and OCR the screen. -> (screen, texts, path, bounds). where(path, texts): the screen's name (default
    ui.classify, the storage screens; home.where and dex.where know more). remember: keep it for ui.plan() (/gift
    never taps a named button, so it skips that). Each look's capture and OCR seconds go to RUN_DIR/steps.txt.
    A box that comes up over any screen (Android's battery saver, 'You're going too fast!', a Weather warning) is
    closed here (popups.over_any), and the screen looked at again"""
    t0 = time.time()
    path, bounds = ui.capture()
    t1 = time.time()
    texts = ui.ocr(path)
    texts += zoomed_badge(path, texts)
    # Android's own battery saver box at 10% can come up over any screen, in any loop: close it here, once for all
    # of them, and look again (Pixel 2026-11-26: over a detail page, back_to_top read None 12 times and stopped)
    # 'You're going too fast!' does the same in a moving car (Pixel 2026-12-30: the same stop, on Bunnelby)
    if popups.over_any(texts) and popups.clear(texts, bounds):
        return look(where, remember)
    if remember:
        ui.remember(path, texts, bounds)
    screen = where(path, texts) if where else ui.classify(texts)
    step(t0, t1, screen)
    global LAST_LOOK
    LAST_LOOK = (t0, time.time(), screen, texts, path, bounds)
    return screen, texts, path, bounds


LAST_LOOK = None  # the latest look(): (capture began, ended, screen, texts, path, bounds)


def just_seen(screen):
    """the look that just found this screen (a wait_for's), as a steady read's first one -> (texts, path) or None.
    Only if its capture began after the last tap and it ended a moment ago: a two-reads-agree check then needs
    one new look, not two (~0.5 s a check on the Pixel: the appraisal's bars, the detail page after a tap)"""
    if LAST_LOOK and LAST_LOOK[2] == screen and LAST_LOOK[0] > last_tap and time.time() - LAST_LOOK[1] < 0.3:
        return LAST_LOOK[3], LAST_LOOK[4]
    return None


def sharp_again():
    """Android, right after look(): that look's own screenshot read again 3x bigger (small text, like a date: two
    reads that should agree), with no new screenshot. Its seconds go to steps.txt too, as 'sharp'. -> texts"""
    t0 = time.time()
    path = ui.android.sharp_last(ui.SHARP)
    t1 = time.time()
    texts = ui.ocr(path)
    step(t0, t1, "sharp")
    return texts


def step(t0, t1, screen):
    """one line in steps.txt: when, who looked, the screen, capture and OCR (+ classify) seconds, to see where a
    run's time goes. Only once the run folder is there (a log line or new_run_dir made it): a read-only look makes
    no folder"""
    if not os.path.isdir(RUN_DIR):
        return
    f = sys._getframe(2)  # step <- look <- the caller, past wrapping look()s and wait_for (it names who waited)
    while f.f_back and f.f_code.co_name in ("look", "<lambda>", "wait_for"):
        f = f.f_back
    with open(os.path.join(RUN_DIR, "steps.txt"), "a") as out:
        out.write(f"{time.strftime('%H:%M:%S', time.localtime(t0))}.{int(t0 % 1 * 10)} {f.f_code.co_name:12} {screen:10} "
                  f"cap {t1 - t0:.1f} ocr {time.time() - t1:.1f}\n")


def tapped(fx, fy):
    """one line in steps.txt per tap: where, and the 3 callers that asked for it. iPhone 2026-12-03: a tap opened
    Safari from the home screen, and the steps only had looks, so no one could say which tap it was"""
    if not os.path.isdir(RUN_DIR):
        return
    f, who = sys._getframe(2), []
    while f and len(who) < 3:
        if f.f_code.co_name not in ("tap", "tap_box", "tap_text", "<lambda>"):
            who.append(f.f_code.co_name)
        f = f.f_back
    with open(os.path.join(RUN_DIR, "steps.txt"), "a") as out:
        out.write(f"{time.strftime('%H:%M:%S')}.{int(time.time() % 1 * 10)} TAP {fx:.3f},{fy:.3f} by {' < '.join(who)}\n")


def poll_gap(ios):
    """the pause between two looks while waiting for the screen. Android: none, a look itself takes ~0.35 s and
    waiting more saved nothing (search.POLL, measured 2026-10-23). ios: the iPhone's pause, as it always was"""
    return 0.0 if ui.ANDROID else ios


LOOK_S = 0.35  # about how long one Android look takes (capture + OCR)
LIST_REDRAW = 1.5  # seconds a list may take to draw its tiles after a close
ANDROID_WAIT = 0.05  # (0.1 till 2026-11-29: 0 was no faster) Android: every fixed wait in a Pokémon's check and the list walk, the shortest one there was
# (tap_gap's low end, settle's poll). Tried 2026-11-18 against 0.15-0.5 s ones: a look takes ~0.35 s anyway


def short_wait(ios):
    """a fixed wait in a Pokémon's check or the list walk: ANDROID_WAIT on Android, as it was on the iPhone"""
    return ANDROID_WAIT if ui.ANDROID else ios


def tries(n, ios):
    """the turns of a wait loop that reads the screen each turn. iPhone: n turns, ios seconds apart, the pause first
    (as it always was). Android: no pause, as many turns as fit in the time the n took there, n * (ios + LOOK_S),
    so a slow screen gets as long as before. Only for loops that just read until the screen is right (the turn
    number isn't used, and a turn never taps)"""
    if not ui.ANDROID:
        for i in range(n):
            time.sleep(ios)
            yield i
        return
    end, i = time.time() + n * (ios + LOOK_S), 0
    while i == 0 or time.time() < end:
        yield i
        i += 1


SIZE_CARDS = ((95, 206, 250), (20, 203, 252))  # the card's sky blue: the Pixel's, the iPhone's (deeper)


def size_record(path):
    """a 'New Size Record' card: it slides up over a Pokémon's detail page the first time it's opened after the
    record, and covers the bottom third. Its words fade in after it lands, so it's told by its blue: a row of it,
    edge to edge, where the detail page is white. Every row from 0.60 to 0.96 is tried: the card's height changes
    with what it holds, so its lines move. A Dragonite's New Height Record covered 0.78 (/ivc, Pixel, 2026-11-27).
    A Weezing's card with a '↓ 1.99 kg' badge started at 0.61 and its lines covered both 0.78 and 0.85 (/ivc,
    Pixel, 2026-11-28: three pencil taps lost under it, then a stop). The iPhone's blue is deeper, (20, 203, 252):
    with only the Pixel's, a Fearow's card after an evolve hid the pencil (/ivc, iPhone, 2026-12-07)"""
    im = ui.Image.open(path).convert("RGB")
    W, H = im.size
    return any(any(all(sum(abs(a - b) for a, b in zip(im.getpixel((int(fx * W), int(r / 100 * H))), blue)) < 30
                       for fx in (0.05, 0.3, 0.5, 0.7, 0.95)) for blue in SIZE_CARDS) for r in range(60, 97))


def size_title(texts):
    """the card's title: 'New Size Record', or 'New Height Record' / 'New Weight Record' (2026-11-14, an XXS got in a
    trade)"""
    return next((t for t in texts if re.match(r"NEW (SIZE|HEIGHT|WEIGHT) RECORD", ui.norm(t[4]))), None)


def close_size_record(texts, path, bounds):
    """tap the card's own X, a pale circle at the bottom centre, under its height and weight lines. It sits about
    where the detail page's X does, so it's found on the picture, never guessed. -> False, with no tap, while the
    title is up but the lines under it haven't faded in yet (Snover's evolve, /ivc, Pixel, 2026-12-01): the caller
    looks again"""
    title = size_title(texts)
    lines = [t[1] + t[3] for t in texts if t[1] > title[1]]
    if not lines:
        return False
    low = max(lines)  # the bottom of the card's last line (the weight)
    im = ui.Image.open(path).convert("RGB")
    W, H = im.size
    x, y0 = W // 2, int((low + 0.02) * H)
    bg = im.getpixel((x, y0))  # the card's blue
    ys = [y for y in range(y0, H) if sum(abs(a - b) for a, b in zip(im.getpixel((x, y)), bg)) > 60]
    ys = [y for i, y in enumerate(ys) if all(b - a < 0.01 * H for a, b in zip(ys[:i], ys[1:i + 1]))]  # the circle only
    if not ys or not 0.02 * H < ys[-1] - ys[0] < 0.12 * H:
        keep_capture("size_record")
        raise Lost("a New Size Record card is up and its X isn't where it should be")
    log("  a New Size Record card is up: closing it")
    click(0.5, (ys[0] + ys[-1]) / 2 / H, bounds)
    return True


OF_A_POKEMON = {"detail", "menu", "tags", "appraisal", "rename"}  # screens that come up on or over an open Pokémon's page
SCROLLED_DUST = 0.4  # a detail page's STARDUST sits at 0.72. Its HP line is 0.23 above: off the top, STARDUST is above
# 0.3 (0.12-0.25 on the kept scrolled pages, both phones). Lower than this, the page isn't scrolled and a drag closes it


def wait_for(*screens, timeout=10, capture=True, look=None, poll=None, catch=True, detail=False):
    """poll until one of the screens shows up. Brief unknown screens (animations) are fine. It always looks at least
    once, and once more after the time is up, then raises Lost.
    look: () -> (screen, texts, path, bounds) (default run.look). poll: seconds between looks (default poll_gap(0.12)).
    catch: a Refused look (window gone for a moment) is waited out; False: it's raised. capture: keep a capture
    when it gives up. detail: the error has the last screen's text even when it's a known screen"""
    see = look or globals()["look"]
    pause = poll_gap(0.12) if poll is None else poll
    began = time.time()
    end, last, nudges, cards, held = began + timeout, "?", 0, 0, None
    banner, page, no_hp, late = False, None, False, False
    while True:
        try:
            screen, texts, path, bounds = see()
        except Refused as e:  # window gone for a moment
            if not catch:
                raise
            last = str(e)
        else:
            if screen == "detail" and cards < 10 and size_record(path):
                cards += 1  # a "New Size Record" card slid up over the detail: it hides the candy and the X
                if not (size_title(texts) and close_size_record(texts, path, bounds)):
                    time.sleep(poll_gap(0.3))  # still blank, or only its title: its words and X are fading in
                end = max(end, time.time() + 3)
                continue
            tried = time.time()
            if ui.gps_banner_solid() and (session.unbanner() or time.time() - tried > 1):
                # the solid GPS banner hid the screen's top: it's off, look again. Tried and stayed too: the try took
                # ~14 s, so this look is old and the time is up. The nickname box had closed meanwhile, the wait never
                # looked again, and pvpc stopped on "wanted ('rename',), screen is detail" (Pixel 2026-12-30)
                late = late or time.time() >= end  # this try used up the wait's time
                end = max(end, time.time() + 3)
                continue
            if screen in screens:
                if no_hp:
                    proof("no-hp", True, screen)
                if late:
                    proof("banner-late", True, screen)
                return screen, texts, path, bounds
            # a box over the screen (an 'evolve?' box from a late tap, a friend card, a trade's late 'expired'):
            # popups.py closes it, and the wait goes on
            # Android's own boxes sit over a screen that still reads as itself (the battery saver box over the list,
            # Pixel 2026-11-18: four tiles lost, then no empty search bar)
            if (screen == "unknown" or popups.over_any(texts)) and popups.clear(texts, bounds):
                end = max(end, time.time() + 3)
                continue
            # a whole screen another script owns (a trade's waiting screen after a stray tap on TRADE, a gym...):
            # pages.py's way out, and the wait goes on. Only once two looks name the same page, so a screen still
            # loading isn't backed out of. (/gift waited out a trade's 'Waiting for ...' and stopped, Pixel 2026-11-30)
            known = pages.which(texts) if screen == "unknown" else None
            if known and known[0] == "trade: result" and OF_A_POKEMON & set(screens):
                # the page of the Pokémon this run has open, its HP line unread for a moment (the tag sheet or the
                # appraisal fading out over it): it reads like a trade's new Pokémon, and that one's X closed it (ivc
                # stopped on Ho-Oh, Pixel 2026-12-21; cleanup lost a tile 3 times, 12-08 to 12-10). Only looked at again
                known = None
                if not no_hp:
                    no_hp = True
                    log("  the Pokémon's page with no HP line read: looking again")
                    keep_capture("no_hp")
            if known and known[1] and page == known[0]:
                page = None
                pages.step_out(texts, bounds)
                end = max(end, time.time() + 3)
                continue
            page = known[0] if known else None
            if screen == "unknown" and not banner and ui.gift_banner(texts):
                banner = True  # a friend's banner hides the screen for a few seconds: give it the time, once
                end = max(end, time.time() + 8)
            last = screen
            words = ui.Words(texts)
            scrolled = "detail" in screens and screen == "unknown" and "STARDUST" in words and \
                ui.has_word(texts, "WEIGHT", "HEIGHT", "POWER UP") and nudges < 3
            if scrolled and words == held and ui.ANDROID and not ui.android.game_in_front():
                # Android's 'No location access' box over the detail hides the HP line, so it reads as scrolled.
                # ready()'s Back closes the box; a drag then would land on a page that isn't scrolled and close it
                # (the list came up, /raidteam keep, Pixel 2026-11-29)
                held = None
                try:
                    ui.android.ready(force=True)
                except ui.android.NotReady as e:
                    raise Stop(str(e))
                end = max(end, time.time() + 3)
                continue
            if scrolled and words == held and any(ui.is_word(t[4], "STARDUST") and t[1] < SCROLLED_DUST for t in texts):
                nudges += 1  # a detail page left scrolled down (the HP line is off the top): pull it back up
                log("  the detail page looks scrolled down: pulling it back up")
                held = None
                scroll(bounds, "drag", up=True)
                end = max(end, time.time() + 3)
                continue
            # (only once two looks agree: a sheet fading out over the detail reads like this for one look, and this
            # drag on a page that isn't scrolled closes it: the list came up after a DONE that had landed, 2026-11-03)
            held = words if scrolled else None
            if screen == "unknown" or detail:
                last += ": " + ui.summary(texts, 200)
        if time.time() >= end:
            break
        time.sleep(pause)
    if late:
        proof("banner-late", False, last)
    if capture:
        if ui.tap_at and began - 5 < ui.tap_at <= began:  # the wait was for this tap's screen
            tap_missed("wait for " + " or ".join(screens))
        keep_capture("stuck")
    raise Lost(f"wanted {screens}, screen is {last}")


def idle_seconds():
    """seconds since the last real keyboard/mouse input on the Mac"""
    out = subprocess.run(["ioreg", "-c", "IOHIDSystem", "-d", "4"], capture_output=True, text=True).stdout
    m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', out)
    return int(m.group(1)) / 1e9 if m else 999


# ---------- sharing the Mac with the user (iPhone: its taps and keys go through the Mac's pointer and keyboard) ----------

INPUT_LAG = 0.15  # the idle timer can see the script's own last input this long after the helper has ended
paused = 0.0  # seconds this run has spent paused
_real_time = time.time
_pausing = False
STALE_SETTLE = 2.0  # a screen that differs right after a pause gets this long to finish moving before it counts
CHANGED_WORDS, CHANGED_SHARE = 3, 0.25  # screen_changed: more words than this, and this share of them, differ


def user_active():
    """has the user touched the Mac since the script's own last input? The script's clicks and keys reset the idle
    timer too (measured 2026-11-04), so a short idle alone says nothing: only input newer than the script's counts"""
    return idle_seconds() < time.time() - ui.last_input - INPUT_LAG


def texts_now():
    """what's on the screen right now, or None if it can't be seen"""
    try:
        return ui.ocr(ui.capture()[0])
    except Refused:
        return None


def screen_changed(before, after):
    """is this another screen, or a popup over it, by the OCR of two looks? Counts words, since ui.classify calls every
    popup and every /trade screen "unknown". A few words may differ on the same screen: a countdown, OCR's own jitter"""
    if before is None or after is None:
        return False
    if ui.classify(before) != ui.classify(after):
        return True
    a, b = ({ui.norm(t[4]) for t in texts} for texts in (before, after))
    return len(a ^ b) > max(CHANGED_WORDS, CHANGED_SHARE * len(a | b))


def yield_to_user(tapping=False, force=False):
    """the user is at the Mac: stop here until it's been idle USER_IDLE seconds, then bring iPhone Mirroring back and
    go on. Every deadline in the run stands still meanwhile (the clock below). tapping: a tap or key was planned on a
    look from before the pause: if the screen is still another one after a moment to settle, raise Lost instead of
    tapping blind"""
    global paused, _pausing
    if _pausing or not (force or user_active()):
        return
    _pausing = True
    try:
        before = texts_now() if tapping else None
        log(f"you're using the Mac: paused until it's been idle {USER_IDLE}s (last touch {idle_seconds():.2f}s ago, "
            f"the script's own {time.time() - ui.last_input:.2f}s ago)")
        t0 = tick = _real_time()
        while idle_seconds() < USER_IDLE:
            time.sleep(0.5)
            paused += _real_time() - tick
            tick = _real_time()
            with open(ui.PAUSE_FILE, "w") as f:
                f.write(f"{paused:.1f}")
        ui.last_input = time.time()
        ui._seen = ui._older = None  # a look from before the pause isn't the screen now
        bring_forward()
        log(f"the Mac has been idle {USER_IDLE}s: going on after {_real_time() - t0:.0f}s")
        if tapping:
            after = texts_now()
            if screen_changed(before, after):
                time.sleep(STALE_SETTLE)
                after = texts_now()
            if screen_changed(before, after):
                keep_capture("stale")
                raise Lost(f"the screen changed during a pause: was {ui.summary(before, 100)}; now {ui.summary(after, 100)}")
    finally:
        _pausing = False


PHONE_WAIT = 30 * 60  # seconds a run waits for an iPhone in use (a call) before it stops
PHONE_LOOK = 10.0  # seconds between looks meanwhile
PHONE_CONNECT = 30.0  # seconds between taps on Mirroring's Connect meanwhile (only with the Mac left alone)


def wait_for_phone(texts):
    """iPhone Mirroring says iPhone in Use (a call came in, or the iPhone was picked up, 2026-11-23): wait here till
    it shows the iPhone again, then go on. Mirroring doesn't connect by itself once the iPhone is locked: its Connect
    button does it (seen 2026-11-23: still "in Use" 5 min after the lock, one click and the run went on). So every
    PHONE_CONNECT s, with the Mac left alone USER_IDLE s, it clicks Connect; while the iPhone is still in use that
    only shows the same page again.
    Every deadline in the run stands still meanwhile, as in yield_to_user. -> the text of a fresh capture (ui.CAP).
    The game on another screen than before (a reload after the call): Lost, as after a Mac pause. Still in use after
    PHONE_WAIT: Stop, in the words timer.py tries again on"""
    global paused, _pausing
    before = ui.last_read
    keep_capture("inuse")
    log("the iPhone is in use (a call, or someone picked it up): paused until iPhone Mirroring shows it again")
    t0 = tick = tried = _real_time()
    bounds = None  # the window's, from the first look below (the page in `texts` came with no bounds)
    was, _pausing = _pausing, True  # (the looks below mustn't wait for the Mac too)
    try:
        while ui.in_use(texts) or "CONNECTING" in ui.joined(texts):
            button = next((t for t in texts if t[4].strip().upper() == "CONNECT"), None)
            if button and bounds and _real_time() - tried >= PHONE_CONNECT and idle_seconds() >= USER_IDLE:
                tried = _real_time()
                bring_forward()
                click(*ui.center(button), bounds, bring_front=False, spaced=False, counted=False)
            if _real_time() - t0 > PHONE_WAIT:
                raise Stop(f"you're using the iPhone (iPhone Mirroring says iPhone in Use) for over "
                           f"{PHONE_WAIT // 60} min: run this after you lock it")
            time.sleep(PHONE_LOOK)
            paused += _real_time() - tick
            tick = _real_time()
            with open(ui.PAUSE_FILE, "w") as f:
                f.write(f"{paused:.1f}")
            try:
                path, bounds = ui.capture()
                texts = ui.ocr_once(path)
            except Refused:
                pass  # the window gone for a moment: look again
    finally:
        paused += _real_time() - tick
        _pausing = was
    if any(w in ui.joined(texts) for w in session.TROUBLE):
        return texts  # another of Mirroring's troubles: its own handling (home.start opens Mirroring again)
    ui.last_input = time.time()
    ui._seen = ui._older = None  # a look from before the wait isn't the screen now
    bring_forward()
    log(f"iPhone Mirroring shows the iPhone again: going on after {_real_time() - t0:.0f}s")
    if screen_changed(before, texts):
        time.sleep(STALE_SETTLE)  # the game coming back from the background
        texts = ui.ocr_once(ui.capture()[0])
    if screen_changed(before, texts):
        keep_capture("stale")
        raise Lost(f"you're using the iPhone: the screen changed while it was in use (a timed run tries again in "
                   f"5 min): was {ui.summary(before, 100)}; "
                   f"now {ui.summary(texts, 100)}")
    return texts


if not ui.ANDROID:
    time.time = lambda: _real_time() - paused  # (time.strftime still gives the real time for logs and folder names)
    ui.gate = yield_to_user
    ui.phone_back = wait_for_phone


def bring_forward():
    """iPhone Mirroring to the front (opened if it isn't). Opening it or switching to it takes the Mac's keyboard, so
    first the Mac must be idle USER_IDLE s, counting the keys from before the script started too (a timer or Claude
    may start a run while the user types)"""
    if ui.sh(ui.HELPER, "front").strip() != "iPhone Mirroring" and idle_seconds() < USER_IDLE:
        yield_to_user(force=True)  # (it calls this again once the Mac is idle)
    for tries in range(3):  # the first open sometimes loses to whatever app had focus
        if ui.sh(ui.HELPER, "front").strip() == "iPhone Mirroring":
            if tries:  # this call opened it (or brought it back): every open can come up at another size
                session.fit()
            return
        subprocess.run(["open", "-a", "iPhone Mirroring"])
        time.sleep(1.5)
    now = ui.sh(ui.HELPER, "front").strip()
    if now == "loginwindow":
        raise Stop("the Mac is locked: unlock it and run again")
    if now != "iPhone Mirroring":
        raise Stop("can't bring iPhone Mirroring to the front")


def front(planned=False):
    """bring iPhone Mirroring forward. If the user is at the Mac, wait until they've left it alone for USER_IDLE
    seconds first, so their typing doesn't land on the phone. planned: the caller already chose its tap or key from an
    earlier look, so a screen that changes during that wait raises Lost. Leave it off if the caller looks again after this.
    Android: adb never touches the Mac's mouse or keyboard, so just check the phone (and unlock it if it locked
    itself mid-run)."""
    if ui.ANDROID:
        try:
            return ui.android.ready()
        except ui.android.NotReady as e:
            if not session.locked():
                raise Stop(str(e))
        session.unlock()
        try:
            return ui.android.ready(force=True)
        except ui.android.NotReady as e:
            raise Stop(str(e))
    # another app in front and a recent touch: they switched, even if that touch came during one of the script's own
    # taps and so looks older than it (the keys that started this script count too)
    switched = ui.sh(ui.HELPER, "front").strip() != "iPhone Mirroring" and idle_seconds() < USER_IDLE
    yield_to_user(tapping=planned, force=switched)
    bring_forward()


def to_points(fx, fy, bounds):
    x, y, w, h = bounds
    return x + fx * w, y + fy * h


TAP_WOBBLE = 0.002  # every tap lands up to this far off (x; half in y), under the tightest fuzz (0.004, gift's X)


X_BUTTON = (0.5, 0.937)  # the round X at the bottom middle. It closes the screen it's on: a Pokémon, a tag's list, the
# Pokémon screen, the profile, a gym, a badge, the main menu, a box


def tap_x(bounds, **how):
    """tap the round X at the bottom middle. how: as click()"""
    click(*X_BUTTON, bounds, **how)


def back_or_x(bounds):
    """close a box or menu that has its round X at the bottom middle: Back on Android, that X on the iPhone
    (no Back key there)"""
    if ui.ANDROID:
        ui.android.key("back")
    else:
        tap_x(bounds)


def click(fx, fy, bounds, gap=0.0, ms=None, fuzz=0.0, rest=0.0, bring_front=True, spaced=True, counted=True,
          under_banner=False):
    """a tap at a spot (window fractions), not a named button: every skill's taps go through here.
    gap: at least this long since the last tap (two quick taps on the search bar would make a double-tap).
    ms: how long it holds (default ui.tap_ms(); 900 is a long press). fuzz: up to this much off in x, half that in y,
    on top of TAP_WOBBLE, which every tap gets so no two land on the same pixel.
    rest: seconds to wait after it.
    bring_front: front() first (iPhone: a click while another app is in front only brings the window forward, and
    is lost). spaced: wait out tap_gap() and gap first. counted: it counts as the last tap for the next one's gap.
    under_banner: the spot was checked to sit just under a friend's banner, so the tap doesn't wait for it to go"""
    global last_tap
    if bring_front:
        front(planned=True)
    if fy < ui.BANNER_LOW and not under_banner:
        banner_gone()
    fuzz = max(fuzz, TAP_WOBBLE)
    x, y = to_points(fx + random.uniform(-fuzz, fuzz), fy + random.uniform(-fuzz / 2, fuzz / 2), bounds)
    if spaced:
        tap_gap()
        time.sleep(max(0.0, last_tap + gap - time.time()))
    ui.sh(ui.HELPER, "click", f"{x:.1f}", f"{y:.1f}", str(ui.tap_ms() if ms is None else ms))
    tapped(fx, fy)
    if counted:
        last_tap = time.time()
    if rest:
        time.sleep(rest)


BANNER_GONE = 15  # seconds a friend's banner gets to go away before a tap under it goes ahead anyway


def banner_gone():
    """a tap up top waits while the latest look shows a friend's banner over that strip (ui.gift_banner): the banner
    eats the tap ('ME' didn't land twice under 'X received 12 items from your Gift!', iPhone, 2026-11-19). It goes
    by itself in a few seconds. Costs nothing when the latest look had no banner"""
    if not (LAST_LOOK and ui.gift_banner(LAST_LOOK[3])):
        return
    log("  a friend's banner covers the top: waiting for it to go before the tap")
    if ui.gift_banner(settle(lambda: look(remember=False)[1], lambda tx: not ui.gift_banner(tx), BANNER_GONE)):
        log(f"  the banner stayed {BANNER_GONE}s: tapping anyway")
    else:
        time.sleep(0.3)  # (it slides up: let it clear the spot)


def tap_box(t, bounds, dy=0.0, spread=0.0, **kw):
    """click() an OCR box (x, y, w, h, text): its middle (dy lower), or with spread anywhere within that much of the
    middle (0.15: 35-65% across and down). kw: click()'s"""
    fx = t[0] + t[2] * (random.uniform(0.5 - spread, 0.5 + spread) if spread else 0.5)
    fy = t[1] + t[3] * (random.uniform(0.5 - spread, 0.5 + spread) if spread else 0.5) + dy
    click(fx, fy, bounds, **kw)


def tap(target, dry=False, rested=False):
    """rested: ui.plan's rested (go() only: it taps again if a tap is lost)"""
    for _ in range(8):
        front()
        try:
            fx, fy, bounds, screen = ui.plan(target, rested)
        except Moving:
            time.sleep(short_wait(0.15))
            continue
        except Refused as e:
            # caught mid-animation: a menu still opening, or the appraisal still fading off the detail page, its X not
            # drawn yet ("found 0 close buttons on 'detail'" stopped /pvpc, Pixel, 2026-11-07), or a power-up's "CP417 +2"
            # still over the page, its buttons hidden ("found 0 menu buttons", tradeable, Pixel, 2026-11-09), or a list
            # still drawing its tiles after a close (0 tiles: 2 lost at ANDROID_WAIT, raidteam, Pixel, 2026-11-18)
            if any(w in str(e) for w in ("screen is 'unknown'", "found 0 matches", "found 0 close buttons",
                                         "found 0 appraisal buttons", "found 0 menu buttons", "(0 tiles)")) and _ < 7:
                ui._seen = ui._older = None  # that look was mid-animation: don't reuse it
                time.sleep(0.4 if "(0 tiles)" in str(e) else short_wait(0.4))  # a list's redraw: the longer wait
                continue
            keep_capture("refused")
            if "never-tap" in str(e):
                raise Stop(f"tap {target}: {e}")
            raise Lost(f"tap {target}: {e}")  # not there, or not on this screen
        if dry:
            px, py = to_points(fx, fy, bounds)
            log(f"DRY tap {target} on {screen} at {px:.0f},{py:.0f}")
            return
        click(fx, fy, bounds, bring_front=False)  # (front() ran at the top of this try)
        return
    raise Stop(f"tap {target}: screen never stopped moving")


def go(target, *screens):
    """a tap that moves to another screen: if it doesn't land, tap again (never used for tick boxes)"""
    for attempt in range(3):
        try:
            tap(target, rested=True)
        except Stop:
            if not attempt:
                raise
            break  # button's gone: the last tap did land, the screen is just slow
        try:
            return wait_for(*screens, timeout=4, capture=False)
        except Stop:
            if ui.ANDROID:  # a slow screen isn't a lost tap: wait some more before tapping again
                try:
                    return wait_for(*screens, timeout=4, capture=False)
                except Stop:
                    pass
            if ui.ANDROID:  # a tap read as a long press: the list is in multi-select and won't open tiles
                path, bounds = ui.capture()
                if search.leave_multiselect(ui.ocr(path), bounds):
                    continue
            tap_missed(re.sub(r"\W*\d+", "", str(target)))
            log(f"  tap {target} didn't land, again")
    return wait_for(*screens)


def key(name, cmd=False):
    front(planned=True)
    ui.sh(ui.HELPER, "key", name, *(["cmd"] if cmd else []))
    time.sleep(0.08 if ui.ANDROID else 0.03)


# iPhone, ms: after Shift, key held, between keys. 1-1-0 still landed, 0-0-0 lost keys (2026-11-05). The game now shows
# search chips as you type: at a 1 ms gap 'mega1' stayed 'me' 5 times in 6, at 10/20/40 ms it read back 6 of 6 (2026-11-11)
TYPE_SPEED = ("2", "1", "20")


def type_text(text):
    front(planned=True)
    ui.sh(ui.HELPER, "type", text, *TYPE_SPEED)  # one go, about 0.1 s a search: a pause waits for the next tap or key
    time.sleep(0.05)


def type_name(text):
    """type a nickname into its emptied box. The Pixel's autocorrect changes names typed the plain way
    (android.type_name)"""
    if not ui.ANDROID:
        return type_text(text)
    front(planned=True)
    ui.android.type_name(text)
    time.sleep(0.05)


def scroll(bounds, how, up=False):
    """one screenful-ish down (or up) the list, from a random spot in the middle of the window"""
    front(planned=True)
    fx, fy = random.uniform(0.3, 0.7), random.uniform(0.3, 0.45) if up else random.uniform(0.55, 0.7)
    x, y = to_points(fx, fy, bounds)
    dist = bounds[3] * random.uniform(0.3, 0.42) * (-1 if up else 1)
    if how == "wheel":
        ui.sh(ui.HELPER, "scroll", f"{x:.1f}", f"{y:.1f}", str(-int(dist)), str(random.randint(8, 16)))
    else:
        ui.sh(ui.HELPER, "drag", f"{x:.1f}", f"{y:.1f}", f"{x + random.uniform(-8, 8):.1f}", f"{y - dist:.1f}",
              str(random.randint(350, 600)))
    time.sleep(0.6 if not ui.ANDROID else ANDROID_WAIT)  # (LIST_SETTLE before 2026-11-18)  # let the list settle before reading it (adb's drag pauses before lifting, so it glides less)


# ---------- one Pokémon ----------

def is_tag(t, name):
    return ui.norm(t) == name.upper()


def appraise():
    """-> (verdict name or NOPE). Raises Skip if unsure. Leaves the appraisal open."""
    reads = []
    seen = just_seen("appraisal")  # (the look open_appraisal found it with counts as the first read)
    for _ in range(6):  # bars fill in with an animation: wait for two identical reads
        texts, path = seen or wait_for("appraisal")[1:3]
        seen = None
        ivs, raws = ui.bars(path, texts)
        reads.append((ivs, raws))
        if len(reads) >= 2 and reads[-1] == reads[-2] and ivs is not None:
            return ivs, raws
        time.sleep(poll_gap(0.25))  # (Android: a look takes ~0.5 s, the bars fill in ~0.3 s)
    keep_capture("bars")
    raise Skip(f"bars unreadable or unsteady: {reads[-1][1]}")


def back_to_list():
    """from appraisal, detail, menu or a gym defender's screen to the list, by the known-safe path"""
    seen = next((s for s in ("appraisal", "detail") if just_seen(s)), None)  # a look from a moment ago will do
    screen = seen or wait_for("appraisal", "detail", "menu", "gym", "list")[0]
    if screen == "appraisal":
        screen = go("dialog", "detail")[0]
    if screen == "menu":
        screen = go("close", "detail")[0]
    texts = go("close", "list")[1] if screen in ("detail", "gym") else wait_for("list")[1]  # (go's own look found
    # the list: no second one)
    if not ui.tiles(texts):  # the list shows before its tiles redraw (2 lost at ANDROID_WAIT, raidteam, Pixel,
        # 2026-11-18): wait for them, so the next tap finds its tile. A list that's empty for real costs LIST_REDRAW
        settle(lambda: look()[1], ui.tiles, LIST_REDRAW)


def recover(e, what):
    """after a Lost mid-Pokémon: back out to the list by the known-safe path, so the walk can pass this one and
    go on. Stops instead on the tag sheet or the nickname box (backing out there could save a half-made change)"""
    global lost
    lost += 1
    keep_capture(f"lost-{what}")
    try:
        screen = look()[0]
    except Refused:
        screen = "?"  # back_to_list() below can't find a known screen either, and stops
    if screen in ("tags", "rename"):
        raise Stop(f"{e} (on the {screen} screen: not safe to back out)") from e
    if lost > MAX_LOST:
        raise Stop(f"{e} (lost the screen {lost} times this run)") from e
    log(f"LOST {what}: {e}. Backing out to the list and passing it")
    back_to_list()


def settle(read, ok, timeout=3, gap=0.1, tries=None):
    """keep reading until ok(value) or timeout: taps land faster than the screen redraws. gap: seconds between two
    reads. tries: at most that many reads (timeout None: only tries). -> the last value read"""
    end = None if timeout is None else time.time() + timeout
    n = 0
    while True:
        v = read()
        n += 1
        if ok(v) or (end is not None and time.time() > end) or (tries is not None and n >= tries):
            return v
        time.sleep(gap)


def steady(read, tries=30, gap=None, look=None, first=None, whole=False, last=False):
    """look until read(texts) gives the same answer (not None) twice in a row: a page that slides up or a box that
    grows in reads wrong mid-way, and a tap then misses. -> (answer or None, texts, bounds)
    look: the look to use (default base.look), -> (screen, texts, path, bounds). first: the answer of a look taken
    just now, as the first read (one new look can confirm it). whole: read gets the whole look and the result is
    (answer or None, look). last: when tries run out, the last answer instead of None"""
    prev = first
    for _ in range(tries):
        time.sleep(short_wait(0.15) if gap is None else gap)
        seen = (look or globals()["look"])()
        r = read(seen if whole else seen[1])
        if r is not None and r == prev:
            break
        prev = r
    else:
        r = prev if last else None
    return (r, seen) if whole else (r, seen[1], seen[3])


# ---------- which Pokémon is open ----------
# Tags, the star and the name may only change the Pokémon that was opened. A stray swipe on the detail screen
# slides to its neighbour, and the tag sheet doesn't show which one it's on: on 10-07 a Nope meant for
# Mewtwo CP2945 landed on Mewtwo CP2371. So each change checks CP and max HP before and after.
OPENED = {}  # "who": (CP, max HP, kg, m) read on the detail screen right after open_tile()


def number(s, unit):
    """'12.5 kg' -> 12.5 (a comma decimal too), None if it isn't that (an OCR misread like '..27 m' too)"""
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*" + unit, (s or "").strip())
    return float(m.group(1).replace(",", ".")) if m else None


def who(info):
    """CP, max HP, weight and height: raid twins often share CP and HP, but hardly ever weight and height too"""
    kg = next((v for v in (number(t, "kg") for t in info.get("texts", [])) if v is not None), None)
    m = next((v for v in (number(t, "m") for t in info.get("texts", [])) if v is not None), None)
    return info["cp"], info["hp"], kg, m


def same_pokemon(a, b):
    """two who() reads: the same Pokémon? Unread values, or a dropped CP digit ('CP62' for CP626), still match. So does
    any CP, if HP, weight and height were all read and agree: something moving can cover a digit (Castform's bubble)"""
    (c1, *r1), (c2, *r2) = a, b
    if any(x is not None and y is not None and x != y for x, y in zip(r1, r2)):
        return False
    if None not in r1 + r2:
        return True
    return not (c1 and c2 and c1 != c2 and not (str(c1).startswith(str(c2)) or str(c2).startswith(str(c1))))


def detail_now():
    _, texts, _, _ = wait_for("detail")
    return ui.detail_info(texts)


def still_opened(what, info=None):
    """raise Stop unless the detail screen still shows the Pokémon that was opened. info: a read already made.
    Nothing opened through open_tile() yet: this read becomes the one to compare with"""
    info = info or detail_now()
    if not OPENED:
        OPENED["who"] = who(info)
        return
    now = who(info)
    if not same_pokemon(OPENED["who"], now):  # a read mid-slide: look again
        now = settle(lambda: who(detail_now()), lambda w: same_pokemon(OPENED["who"], w), timeout=2)
    if not same_pokemon(OPENED["who"], now):
        keep_capture("moved")
        say = lambda w: f"CP{w[0]} HP{w[1]} {w[2]}kg {w[3]}m"
        raise Stop(f"{what}: the screen shows {say(now)}, but {say(OPENED['who'])} was opened. "
                   f"It slid to another Pokémon: check that one's tags, star and name by hand")


def changed_detail(cp=None, tries=12):
    """the detail page after a power-up or purify, once it holds still: its HP counts up and the weight and height
    hide for a moment. Two reads with the same CP, HP, weight and height, all read (or tries looks). cp: the CP to use when
    the page's is hidden (the GPS banner). On 2026-12-11 a Charmander read HP65 mid-count, then HP67, and the tags
    stopped it as another Pokémon. -> detail_info"""
    last = {}

    def read(texts):
        if not ui.hp_lines(texts):  # the power-up's sparkles hide the HP line for a moment (2026-12-13): look again
            return None
        last["d"] = d = {**(i := ui.detail_info(texts)), "cp": i["cp"] or cp}
        return who(d) if None not in who(d)[1:] else None
    if steady(read, tries=tries, gap=poll_gap(0.3))[0] is None:  # never held still: one more read, as before
        d = detail_now()
        return {**d, "cp": d["cp"] or cp}
    return last["d"]


def moved(info, **facts):
    """the opened Pokémon's CP and HP moved (a power-up, purify): still the same one. The database's record follows.
    info: read with changed_detail(), so a count-up mid-way isn't kept"""
    now = who(info)
    pokedb.changed(OPENED.get("who"), now, **facts)
    OPENED["who"] = now


def detail_tags():
    info = detail_now()
    still_opened("after the tags", info)
    return [row_name(t) for t in info["tags"]]  # (the Remote Trade chip has an icon too)


def detail_name():
    info = detail_now()
    still_opened("after the rename", info)
    return info["name"] or ""


TAG_AT = {}  # tag sheet row -> where it sits in the list (screen heights), learned this run: one phone per run
VIEW = [None]  # where the rows showing now start, on that same scale (None: no row seen before is showing)
ASKED = set()  # the tags this run looked for


def one_letter_off(a, b):
    """'TRANSTER' and 'TRANSFER'. Long names only: GIV and IVC, or two short tags, are too close to call"""
    return len(a) == len(b) >= 6 and sum(x != y for x, y in zip(a, b)) == 1


def clean_row(n):
    """the sheet's scroll bar can glue on as a letter ('REMOTE TRADEL' after a scroll): drop it off a tag we know.
    OCR can get one letter of a row wrong ('Transter', 2026-11-06): that's the tag we're looking for"""
    if n in ASKED:
        return n
    if n[-1:] in ("L", "I", "|") and (n[:-1] in ASKED or n[:-1] in TAG_AT):
        return n[:-1]
    if "U" in n and n.replace("U", "V") in ASKED:  # a V read as U ('PupC', Pixel /ivc stopped on it 2026-11-19)
        return n.replace("U", "V")
    near = [T for T in ASKED if one_letter_off(n, T)]
    return near[0] if len(near) == 1 else n


def tick_tags(seen=None):
    """the showing rows' ticks. seen: a look at the sheet from just now, no tap since (tag_sheet_step's after)"""
    _, texts, path, _ = seen or wait_for("tags")
    ticks = {ui.norm(n): on for n, on in ui.ticked_tags(path, texts)}
    learn_rows(texts, set(ticks))
    # row_name, so the icon by Remote Trade ('C Remote Trade') is dropped here too: a sought REMOTE TRADE went
    # unseen for 44 scrolls and only RT got ticked (Pixel /ivc fallen step stopped on it, 2026-11-20)
    return {row_name(n): on for n, on in ticks.items()}


def learn_rows(texts, names):
    """place the showing rows in TAG_AT, from the rows already placed (the first look: the top one at 0)"""
    ys = {}
    for t in texts:
        n = ui.norm(t[4].lstrip("•· ").strip())
        if n in names and len(n) > 1:  # (the tick itself can read as a 'V')
            ys.setdefault(row_name(n), t[1])
    known = sorted(TAG_AT[n] - y for n, y in ys.items() if n in TAG_AT)
    if not known and TAG_AT:  # no row in common with what's placed: can't tell where this is
        VIEW[0] = None
        return
    VIEW[0] = known[len(known) // 2] if known else 0.0
    for n, y in ys.items():
        TAG_AT.setdefault(n, VIEW[0] + y)


SHEET_SETTLE = 0.3  # after a tag sheet drag (was 0.7-0.9 s). A look caught mid-glide is fine: each step
# looks again, and tap_tag_row waits for two looks that agree before it taps (2026-11-17, the user's video: 1.65 s a sheet)


FLING_SETTLE = 0.5  # after a fling to the sheet's end: the glide stops there
ANDROID_SHEET_SETTLE, ANDROID_FLING_SETTLE = 0.0, 0.3  # the Pixel's (2026-11-29, were 0.3 and 0.5): adb's drag holds
# still before it lifts, so a step's sheet is still at once. A fling glides on: its look waits a little


def tag_sheet_step(up=False, big=False, before=None, fling=False):
    """scroll the tag sheet a small step (a big one skips rows: big only when the rows to stop at are known,
    and it still keeps some of the rows in sight). before: the look just taken (no look of its own then).
    fling: a quick flick that glides to the sheet's end (only when the row sought is near that end).
    -> (did the rows move?, the look after: tick_tags takes it, so no second look)"""
    before = before or wait_for("tags")
    a, b = (0.3, 0.7) if big or fling else (0.4, 0.62)
    drag(0.3, *((a, 0.3, b) if up else (b, 0.3, a)), before[3], settle=FLING_SETTLE if fling else SHEET_SETTLE,
         android_settle=ANDROID_FLING_SETTLE if fling else ANDROID_SHEET_SETTLE,
         ms=random.randint(120, 170) if fling else random.randint(140, 190) if ui.ANDROID else None, fling=fling)
    after = wait_for("tags")
    return [t[4] for t in after[1]] != [t[4] for t in before[1]], after


END_ROWS = 0.45  # a row this close to the sheet's first or last row shows once the sheet is at that end


def seek_tag(T, seen=None):
    """a row seen before this run: scroll straight to it, big steps while it's far, or one fling when it's near the
    sheet's end (iPhone: 2 big drags, 2.9 s, to Fallen near the bottom, 2026-11-18). seen: a look at the sheet from
    just now. -> the ticks, or None if that didn't find it (show_tag's search takes over)"""
    flung = False
    for _ in range(30):
        seen = seen or wait_for("tags")
        ticks = tick_tags(seen)
        if T in ticks:
            return ticks
        if VIEW[0] is None:
            return None
        gap = TAG_AT[T] - (VIEW[0] + 0.5)  # from the middle of the sheet
        # a big step moves 0.4 of the window, a small one 0.22: big whenever the row is past a big step away
        end = min(TAG_AT.values()) if gap < 0 else max(TAG_AT.values())
        fling = not flung and abs(gap) > 0.45 and abs(end - TAG_AT[T]) < END_ROWS  # once: no flinging back and forth
        flung = flung or fling
        moved, seen = tag_sheet_step(up=gap < 0, big=abs(gap) > 0.45, before=seen, fling=fling)
        if not moved:
            return None
    return None


def show_tag(T, seen=None):
    """scroll the tag sheet until row T shows: straight there when this run has seen it, else down first, then back
    up. A long list hides tags past the first screen (HashTagAJay's GuaranteedLucky and Old).
    seen: a look at the sheet from just now, no tap or drag since (the look go() found it with).
    -> the showing rows' ticks, or None if the account has no T"""
    ASKED.add(T)
    if T in TAG_AT:
        ticks = seek_tag(T, seen)
        if ticks is not None:
            return ticks
        seen = None
    for up in (False, True):
        same = 0
        for _ in range(30):
            seen = seen or wait_for("tags")
            ticks = tick_tags(seen)
            if T in ticks:
                return ticks
            if same >= 2:
                break
            moved, seen = tag_sheet_step(up, before=seen)
            same = 0 if moved else same + 1
    return None


# the icon by Remote Trade reads as a stray letter ('C Remote Trade'), or two ('Cp Remote Trade', Pixel 2026-11-20)
ICON = r"^[A-Z]{1,2} (?=REMOTE TRADE$)|^[A-Z] (?=[A-Z]{2})"


def row_name(s):
    """a tag sheet row's text -> its name, upper case (the icon by Remote Trade dropped: ICON)"""
    return clean_row(re.sub(ICON, "", ui.norm(s.lstrip("•· "))))


def tap_tag_row(T, name, first=None):
    """tap a row of the open tag sheet. A tag tap() doesn't know (GIV, RT ...) or with a never-tap button's word in it
    (Transfer, Remote Trade) is tapped by its own row, and only when two looks in a row agree it's the tag sheet,
    standing still, with exactly one row that says just that. first: a look at the sheet from just now, no tap since"""
    if T in ui.CONFIRM_SCREENS and not any(z in T for z in ui.HAZARDS):
        try:
            return tap(name)
        except Lost:  # its word misread ('PupC'): found by its own row below, where clean_row mends it
            first = None
    seen = [first] if first else []

    def read():
        if seen and not ui.ANDROID:  # (Android: a look takes ~0.5 s, so the two are that far apart already)
            time.sleep(0.4)
        _, texts, _, bounds = wait_for("tags")
        seen.append((texts, bounds))
        return seen
    # the sheet only scrolls up and down, so only the row's top counts. Its left edge isn't steady: the tick box by
    # it can join the word's box or not ('Transfer' at x 0.143 then 0.157, same right edge, 2026-11-12)
    still = lambda s: len(s) > 1 and all(len(r) == 1 for r in map(rows, s[-2:])) and \
        abs(rows(s[-2])[0][1] - rows(s[-1])[0][1]) <= 0.01
    rows = lambda look: [t for t in look[0] if row_name(t[4]) == T]
    # a glide stops in ~1 s. The time is for slow looks: over Wi-Fi a look took 1.5-2.5 s, so 2 s held only two looks
    # and a glide caught by the first stopped the run (2026-11-13). A still sheet ends it at the first two that agree
    done = lambda s: len(s) > 1 and (still(s) or len(rows(s[-1])) != 1)
    settle(read, done, timeout=6)
    # one look can outlast the time: the OCR helper restarted after an e5rt failure took 11 s, so the run stopped on
    # a single look, with 'moved' (Pixel, 2026-12-13). Two looks are needed to judge it: the time starts again
    if len(seen) < 2:
        settle(read, done, timeout=6)
    # gone from sight: the lift drag carried it off (Transfer above the top, Evo first, Pixel load 7.2, 2026-11-20),
    # or the sheet glided on after one look saw it, and the last look found it faded under the sheet's top edge
    # ('fransici' over 'Spot Transfer', Pixel load 6.3, 2026-12-14). Either way set_tick scrolls back to it
    if not rows(seen[-1]):
        return False
    if len(rows(seen[-1])) != 1:
        raise Stop(f"tag sheet: {len(rows(seen[-1]))} rows read {name!r}, wanted 1")
    if not still(seen):
        tops = [round(r[0][1], 3) for r in map(rows, seen) if r]
        raise Stop(f"tag sheet: the {name} row moved between two looks (its top in {len(seen)} looks: {tops})")
    tap_box(rows(seen[-1])[0], seen[-1][1])


def lift_tag_row(T):
    """Android: a tap on the last row showing, or the first one of a scrolled list (under the list's fades), doesn't
    take. Drag it to about the sheet's middle first, sized from where it is now: the finger stops before it lifts, so
    the rows don't glide on (tap_tag_row waits for two looks that agree). At the list's top the down drag changes
    nothing. -> the look at the sheet, when nothing moved (tap_tag_row's first)"""
    _, texts, _, bounds = wait_for("tags")
    row = next((t for t in texts if row_name(t[4]) == T), None)
    # Remote Trade at the list's top is no fade: a tap takes there. After the down scroll two taps didn't (2026-11-03)
    top = T == "REMOTE TRADE" and row and row[1] >= 0.28
    if not row or 0.33 <= row[1] <= 0.7 or top:
        return texts, bounds
    x, mid = random.uniform(0.45, 0.55), random.uniform(0.47, 0.53)
    if row[1] > 0.7:
        y = random.uniform(0.64, 0.67)
        to = max(0.3, y - (row[1] - mid))
    else:  # (seen 2026-10-29: IVC at 28%, faded, two taps didn't untick it)
        y = random.uniform(0.38, 0.41)
        to = min(0.72, y + (mid - row[1]))
    drag(x, y, x, to, bounds, ms=random.randint(450, 600), android_settle=0.15)
    return None


def high_iv(ivs=None, raws=None):
    """on the detail screen: 98%+ (a shadow: 98%+ once purified)? Appraises first unless the bars are given, and
    comes back to the detail screen. A bar between two values counts as the higher one. -> (keep?, ivs, raws, what)"""
    _, texts, _, _ = wait_for("detail")
    shadow = is_shadow(texts)
    if ivs is None:
        open_appraisal()
        try:
            ivs, raws = appraise()
        finally:
            go("dialog", "detail")
            # the appraisal fades out slowly and reads as the detail screen while it does: wait until its bars are gone
            for _ in range(20):
                _, texts, _, _ = wait_for("detail")
                if not ui.has_word(texts, "ATTACK", "DEFENSE"):
                    break
                time.sleep(poll_gap(0.25))
    top =[min(15, max(v, math.floor(r + 0.7))) for v, r in zip(ivs, raws or ivs)]
    if shadow:
        top = [min(15, v + 2) for v in top]
    what = f"{'/'.join(map(str, ivs))}{' shadow' if shadow else ''}"
    return sum(top) >= ALWAYS_KEEP, ivs, raws, what


def remote_trade_box(texts):
    """the 'Cannot Trade Recently Caught Pokémon Remotely' box ('This Pokémon will keep the Remote Trade tag')"""
    return any("REMOTE TRADE TAG" in ui.norm(t[4]) for t in texts)


def remote_trade_ok(texts, bounds, again=True):
    """OK on that box. The game once put the tag sheet back after it, not the detail (ivc, Pixel 2026-11-21): DONE
    once more (the ticks are the ones wanted, and the detail's tags get checked after)"""
    def read():
        try:
            return look()
        except Refused:
            return "?", [], None, None

    def spot(texts):
        ys = [t[1] for t in texts if ui.norm(t[4]) == "OK"] if remote_trade_box(texts) else []
        return round(ys[0], 2) if len(ys) == 1 else None
    # the box slides in: OK is tapped once two looks agree on where it is. An OK read on the first look (0.88 and 0.71
    # down, mid-slide; it settles at 0.63) missed: the box stayed up, or the tag sheet came back (ivc, Pixel 2026-12-10)
    got, texts, bounds = steady(spot, gap=poll_gap(0.12), look=read, first=spot(texts))
    if got is None:
        raise Stop("the Remote Trade question: no one OK button that holds still")
    log("  the game: it can trade remotely in a while and keeps the Remote Trade tag: OK")
    tap_box(next(t for t in texts if ui.norm(t[4]) == "OK"), bounds)
    seen = wait_for("detail", "tags")
    proof("remote-ok", seen[0] == "detail", seen[0])
    if seen[0] == "tags" and again:
        log("  the tag sheet came back after OK: DONE again")
        tap("DONE")
        seen = settle(read, lambda s: s[0] == "detail" or remote_trade_box(s[1]), timeout=6)
        if remote_trade_box(seen[1]):
            return remote_trade_ok(seen[1], seen[3], again=False)
        return wait_for("detail")
    return wait_for("detail") if seen[0] != "detail" else seen


def tags_done():
    """DONE on the tag sheet. A Remote Trade tag on one caught under 30 days asks first ('This Pokémon will keep the
    Remote Trade tag'): OK keeps it. That box is looked for right after the first DONE: go()'s wait and second DONE
    tap missed it and cost ~25 s each time (6 of 20 Meltans, iPhone /pvpc, 2026-11-10)"""
    tap("DONE")

    def read():
        try:
            return look()
        except Refused:
            return "?", [], None, None
    seen = settle(read, lambda s: s[0] == "detail" or (
        remote_trade_box(s[1]) and sum(ui.norm(t[4]) == "OK" for t in s[1]) == 1), timeout=4)
    screen, texts, _, bounds = seen
    if screen == "detail":
        return seen
    if remote_trade_box(texts):
        return remote_trade_ok(texts, bounds)
    try:  # neither yet: the old way (a DONE that didn't land gets a second tap)
        return go("DONE", "detail")
    except Lost:
        _, texts, _, bounds = look()
        if not remote_trade_box(texts):
            raise
        return remote_trade_ok(texts, bounds)


TAGS_BACKED_OUT = [0]  # sheets left in a row because a tick wouldn't take
TAGS_BACK_OUT_MAX = 3  # that many in a row: the taps aren't getting through, so stop


def cancel_tags():
    """leave the open tag sheet by the round X under DONE: nothing on it is saved. Both phones have that X, and no CANCEL.
    A sheet opened from a multi-select list closes back to that list (Pixel 2026-11-24): the caller leaves multi-select"""
    for _ in range(3):
        screen, texts, _, bounds = look()
        if screen in ("detail", "list"):
            return
        done = [t for t in texts if ui.is_word(t[4], "DONE")]
        if screen != "tags" or len(done) != 1:
            break
        d = done[0]
        tap_box((d[0] + d[2] / 2 - 0.03, d[1] + 0.075, 0.06, 0.03, ""), bounds, spread=0.15)
        try:
            wait_for("detail", "list", timeout=4, capture=False)
            return
        except Stop:
            tap_missed("tag sheet X")
    raise Stop("couldn't leave the tag sheet by its X")


def back_out_of_tags(T, ticks):
    """a tick wouldn't take after every try (seen on the iPhone 2026-11-05: taps lost for a while, then fine again).
    Nothing is saved until DONE, so the X leaves this Pokémon as it was and the run goes on to the next one"""
    keep_capture("tags")
    TAGS_BACKED_OUT[0] += 1
    front_app = "" if ui.ANDROID else f", {ui.sh(ui.HELPER, 'front').strip()} in front"
    log(f"  the {T} tick wouldn't take{front_app}, Mac idle {idle_seconds():.0f}s, {ticks}")
    if TAGS_BACKED_OUT[0] >= TAGS_BACK_OUT_MAX:
        raise Stop(f"{TAGS_BACK_OUT_MAX} Pokémon in a row where a tag tick wouldn't take: {ticks}")
    cancel_tags()
    raise Skip(f"the {T} tick wouldn't take: left by the X, nothing saved, it stays as it was")


def set_tick(T, v, name, ticks):
    """row T of the open tag sheet (one Pokémon or a whole search's), showing: tap until its tick reads v. ticks: the
    rows' ticks from show_tag. -> the ticks now: the caller looks at T and leaves the sheet if it didn't take"""
    ASKED.add(T)  # (a row seen earlier this run skips show_tag)
    back = False
    for wait in (3, 3, 6):  # a tick only gets tapped again once a slow read has shown it didn't change
        if ticks.get(T) is not v:
            if tap_tag_row(T, name, lift_tag_row(T) if ui.ANDROID else None) is False:
                log(f"  the {T} row slid out of sight: back to it")
                ticks = show_tag(T)  # the row was there a moment ago: scroll back to it, then try again
                if ticks is None:
                    return {}
                back = True
                continue
            ticks = settle(tick_tags, lambda t: t.get(T) is v, timeout=wait)
            if ticks.get(T) is not v:
                tap_missed("tag row")
            if back:
                proof("tag-row-back", ticks.get(T) is v, T)
    return ticks


def set_tags(on=(), off=(), only=False):
    """tick the on tags and untick the off ones, leave the rest. only: afterwards the detail must show just the on tags.
    Chips that don't match after DONE get one more pass through the sheet: a look on the tap read PvpC unticked while
    the tick still stood, so DONE kept the tag (Lechonk, Pixel /pvpc, 2026-12-13). Ticks are set to a state, so the
    second pass only taps what's still wrong"""
    still_opened("before the tags")
    go("menu", "menu")
    sheet = [go("TAG", "tags")]  # the look that found the sheet: the first show_tag starts from it
    fresh = lambda: sheet.pop() if sheet else None
    missing = [t for t in on if ui.norm(t) not in TAG_AT and show_tag(ui.norm(t), fresh()) is None]  # (seen: it's there)
    if missing:  # this account may not have the tag: change nothing
        go("DONE", "detail")  # nothing ticked or unticked yet, so DONE changes nothing
        raise Skip(f"no {', '.join(missing)} tag on this account")
    names = {ui.norm(t): t for t in (*off, *on)}
    down = lambda ts: sorted(ts, key=lambda t: TAG_AT.get(ui.norm(t), 0))  # one trip down the sheet, not back and forth
    want = {**{ui.norm(t): False for t in down(off)}, **{ui.norm(t): True for t in down(on)}}  # unticks first
    ON, OFF = {ui.norm(t) for t in on}, {ui.norm(t) for t in off}
    good = lambda t: (sorted(t) == sorted(ON)) if only else (ON <= set(t) and not OFF & set(t))
    with changing("ticking tags"):
        for attempt in range(2):
            if attempt:
                log(f"  after DONE tags are {tags}: through the tag sheet once more")
                go("menu", "menu")
                sheet = [go("TAG", "tags")]
            for T, v in want.items():
                ticks = show_tag(T, fresh())
                if ticks is None:  # an off tag this account doesn't have
                    continue
                ticks = set_tick(T, v, names[T], ticks)
                if ticks.get(T) is not v:
                    back_out_of_tags(T, ticks)
            tags_done()
            TAGS_BACKED_OUT[0] = 0
            # the chips can draw late: an XLX chip showed after the 3 s look gave up (Pixel /leftovers, 2026-11-16)
            tags = settle(detail_tags, good, timeout=6)
            if not good(tags) and LAST_LOOK and LAST_LOOK[2] == "detail":  # white on green: the 1x read can miss a chip
                # the 2x read sees (a GIV chip, Pixel /tradeable stopped on it 2026-11-19)
                tags = [row_name(t) for t in ui.detail_info(ui.ocr_2x(LAST_LOOK[4]))["tags"]] or tags
            if attempt:
                proof("tags-again", good(tags))
            if good(tags):
                break
        else:
            keep_capture("tags")
            raise Stop(f"after DONE tags are {tags}, wanted {sorted(ON)} on{' only' if only else ''}, {sorted(OFF)} off")
        pokedb.tagged(OPENED.get("who"), tags)


SOLID_STARS_KEPT = 10  # pictures of an unread star under the solid banner a run keeps
solid_stars = []  # the ones this run saved


def keep_solid_star(path):
    """the star didn't read under the solid 'Failed to detect location' banner: save the top of the phone's own
    screenshot (path, ui.android.sharp) in the run folder, to see why ui.solid_star couldn't tell. -> the picture's
    path, None once SOLID_STARS_KEPT are saved"""
    if len(solid_stars) >= SOLID_STARS_KEPT:
        return None
    os.makedirs(RUN_DIR, exist_ok=True)
    dst = os.path.join(RUN_DIR, f"star-solid-{time.strftime('%H%M%S')}.png")
    im = ui.Image.open(path)
    im.crop((0, 0, im.width, int(im.height * 0.2))).save(dst)
    solid_stars.append(dst)
    log(f"  the solid location banner hides the star: saved {os.path.basename(dst)}")
    return dst


def star_look(why):
    """on the open detail page: -> (a favorite or not, None when the star can't be told; the star's spot; the screen's
    bounds). The red 'GPS signal not found' banner can sit on the CP and tint the star, so neither reads (5 skips in a
    row, /pvpc, Pixel 2026-12-02): it goes with location on for a moment (session.unbanner), and the star is read again"""
    for attempt in range(2):
        _, texts, path, bounds = wait_for("detail")
        still_opened(why, ui.detail_info(texts))
        filled, spot = ui.star_filled(path, texts), ui.star_spot(texts)
        if filled is None and ui.ANDROID:  # the CP next to the star misread: look again at the phone's own screenshot
            path = ui.android.sharp()
            texts = ui.ocr(path)
            filled, spot = ui.star_filled(path, texts), ui.star_spot(texts)
            if ui.gps_banner_solid():
                proof("solid-star", filled is not None, f"favorite: {filled}")
                if filled is None:
                    keep_solid_star(path)
        if filled is not None or attempt or not (ui.gps_banner() and session.unbanner(solid=False)):
            break
    return filled, spot, bounds


def star_now():
    """on the open detail page: -> (a favorite or not, None when the star can't be told; the star's spot; the screen's
    bounds)"""
    return star_look("before the star")


def set_star(on):
    """favorite (on) or not. The star toggles, so it's only tapped when it's the other way. A tap the game drops
    (the Pixel, 2026-11-28: 2 of ~200 in raidteam keep, each ~0.5 s after the page opened) gets one more, after the
    star is read again"""
    def read():
        return star_look("after the star")[0]
    for attempt in range(2):
        if attempt:  # after a tap: a lost screen now stops the run
            with changing("reading the star again"):
                filled, spot, bounds = star_now()
        else:
            filled, spot, bounds = star_now()
        if filled is None:
            raise (Stop if attempt else Skip)("can't find the favorite star")
        if filled is on:
            break
        if attempt:
            log("  the star tap didn't take: one more")
        with changing("tapping the star"):
            if spot:
                search.click(*spot, bounds)  # tap() would read the CP again, and a 2nd read can miss it
            else:
                tap("star")
            if settle(read, lambda f: f is on, timeout=8 if ui.ANDROID else 3) is on:  # a sharp() look takes ~2s
                break
            tap_missed("star")
    else:
        keep_capture("star")
        raise Stop(f"tapped the star twice but it still looks {'empty' if on else 'filled'}")
    pokedb.learn(OPENED.get("who"), star=on)


def same_name(got, want):
    """OCR mangles the v in Pvp (Pyp, PУp, PvP): be loose on the first three letters only"""
    got, want = (got or "").strip(), want.strip()
    # Leafeon's l in Eevee names can read as 1 or I. A form letter o can read as 0 ('Pvp Go4' read 'Pvp G04' in the
    # pale box after the first OK tap, Pixel 2026-12-17): a rank never starts with 0, so the two can't be mixed up
    ell = lambda s: re.sub(r"0", "o", re.sub(r"[1I|]", "l", s[3:])).lower()
    return (len(got) == len(want) and ell(got) == ell(want)
            and re.fullmatch(r"P\S?p", got[:3], re.I) is not None)


def clear_name(ok=lambda g: bool(g) and not re.match(r"P\S?p ?[LGU]|\d", g)):
    """blank the nickname: the game shows the species name again. ok(name): the name read after OK is a species
    name (default: not a Pvp name and not starting with a digit like an /ivc name. Porygon2 is a species)"""
    still_opened("before the rename")
    go("pencil", "rename")
    with changing("clearing the name"):
        tap("field")
        time.sleep(short_wait(0.3))
        for attempt in range(2):
            if attempt:  # the field's tap can miss the keyboard, so no key lands: tap it again, as do_rename does
                tap_missed("name field")
                tap("field")  # (iPhone /ivc, 2026-11-26: '93 all' stayed through both tries)
                time.sleep(0.5)
            key("a", cmd=True)
            key("delete")
            if not settle(field_text, lambda g: not g, timeout=1.5):
                break
        else:
            shown = field_text()  # read before CANCEL: after it the box is gone
            keep_capture("rename")
            leave_rename("CANCEL")
            raise Stop(f"couldn't empty the nickname box (it shows {shown!r})")
        leave_rename("OK")
        got = settle(detail_name, ok)
        if not ok(got):
            keep_capture("rename")
            raise Stop(f"after OK the name reads {got!r}, wanted the species name")


def field_text():
    """the nickname box's text. A blank read is read again 3x bigger: after the first OK tap the box loses focus and
    its paler text can read as nothing at 1x ('Pvp L76' read '' on the Pixel, 2026-11-25; 3x read it)"""
    _, texts, _, _ = wait_for("rename")
    got = ui.nickname_field(texts)[4].strip()
    if not got:
        big = sharp_again() if ui.ANDROID else ui.ocr(ui.sharp())
        if any(norm.startswith("SET NICKNAME") for norm in (ui.norm(t[4]) for t in big)):
            got = ui.nickname_field(big)[4].strip()
    return got


def leave_rename(button, name=None, same=same_name):
    """after typing, the first tap only ends editing: tap again until the dialog closes. The Pixel's keyboard hides
    CANCEL (the stop then named CANCEL, not the name that didn't take, 2026-12-29): Back hides only the keyboard"""
    if button == "CANCEL" and ui.ANDROID and home.keyboard_up():
        ui.android.key("back")
        proof("cancel-keyboard", not settle(home.keyboard_up, lambda up: not up, timeout=2))
    for attempt in range(3):
        got = field_text() if name is not None else None
        if name is not None and not same(got, name):
            keep_capture("rename")
            raise Stop(f"nickname box changed to {got!r} before {button}")
        tap(button)
        try:
            wait_for("detail", timeout=3, capture=False)
            return
        except Stop:
            if attempt:
                tap_missed(f"rename {button}")
    raise Stop(f"{button} didn't close the nickname dialog")


def do_rename(name, same=same_name):
    """same(read, wanted): how loosely the OCR of the name may match (each skill's names misread their own way)"""
    still_opened("before the rename")
    go("pencil", "rename")
    with changing("renaming"):
        tap("field")
        time.sleep(short_wait(0.25))  # field taking focus
        for attempt in range(2):
            if attempt:  # the field's tap can miss the keyboard: the box stays up with no keys, and nothing types
                tap_missed("name field")
                tap("field")  # (iPhone /ivc, 2026-11-10: 'Grookey' stayed through both tries)
                time.sleep(0.5)
            key("a", cmd=True)
            key("delete")
            time.sleep(short_wait(0.15))  # typing straight after cmd+a once dropped the first letter
            type_name(name)
            got = settle(field_text, lambda g: same(g, name), timeout=1.5)
            if proof("type-name", same(got, name), repr(got)):  # the reading is fuzzy, the typing isn't
                break
            log(f"  field shows {got!r}, wanted {name!r}" + (", retyping" if attempt == 0 else ""))
        else:
            keep_capture("rename")
            leave_rename("CANCEL")
            raise Stop(f"couldn't get {name!r} into the nickname box")
        leave_rename("OK", name, same)
        got = settle(detail_name, lambda g: same(g, name))
        if not same(got, name):
            keep_capture("rename")
            raise Stop(f"after OK the name reads {got!r}, wanted {name!r}")
    pokedb.learn(OPENED.get("who"), nickname=name)


# ---------- the detail screen (shared with /ivc) ----------

TYPES = {"NORMAL", "FIRE", "WATER", "GRASS", "ELECTRIC", "ICE", "FIGHTING", "POISON", "GROUND", "FLYING", "PSYCHIC",
         "BUG", "ROCK", "GHOST", "DRAGON", "DARK", "STEEL", "FAIRY"}


def steady_detail():
    """the screen slides in: wait for two reads that agree. The first one after open_tile() is the Pokémon that
    tags, star and name may change (OPENED)"""
    import powerup  # here: powerup imports base
    prev = None
    seen = just_seen("detail")  # (the look that found the page, after open_tile or a close, counts as the first)
    for _ in range(6):
        texts, path = seen or wait_for("detail")[1:3]
        seen = None
        info = ui.detail_info(texts)
        now = (info["name"], info["cp"], info["hp"], tuple(info["tags"]), powerup.page_cost(texts))
        if now == prev:
            if now[4] is not None:  # the power-up cost, from the same two reads: powerup.cost_levels takes no more
                OPENED["steady_cost"] = (info["cp"], now[4])  # looks for it (they were after the page bottom, ~1 s)
            break
        prev = now
        time.sleep(poll_gap(0.15))
    texts = zoomed_types(path, texts)
    info["texts"] = [t[4] for t in texts]
    OPENED.setdefault("who", who(info))
    remember(info, texts)
    return info, texts, path


def remember(info, texts):
    """this steady read of the page's top goes into the database (pokedb): no tap, no look"""
    try:
        shadow, lucky, size = extras(texts)
        flags = {"shadow": shadow, "lucky": lucky, "size": size, "dynamax": dynamax(texts)}
    except (Skip, StopIteration):
        flags = {}
    pokedb.seen(who(info), info["name"], info["tags"], **flags)
    remember_counts(texts)


def remember_counts(texts, xl=None):
    """the page's Candy, Candy XL and Mega Energy into the database, kept per family, and the Stardust owned, kept per
    account (pokedb.counts_seen). Whatever
    doesn't read is left as it was. xl: a count already read sharper (the door's close look)"""
    import taps, pagefacts  # here: taps imports base
    family = candy(texts)
    dust = have = None
    try:  # (each on its own: a candy label that didn't read keeps the Stardust)
        dust = taps.dust_owned(texts)
        have = taps.owned(texts)[1]
    except Exception:  # (taps.Pass: the row didn't read)
        pass
    xl = pagefacts.candy_xl(texts) if xl is None else xl
    pokedb.counts_seen(family, candy=have, xl=xl, energy=pagefacts.mega_energy(texts), dust=dust)


def short(s):
    """for comparing two reads of a name: OCR adds or drops spaces and dots, reads O as 0 ('84 A 0*' is '84 AO*')
    and * as \" ('84 A 0\"')"""
    if ui.is_nidoran(s):  # (a tile's ♀ read '+', the page's 'f': skipped run after run, 2026-11-02 to 12-19)
        return "nidoran"
    s = re.sub(r"[.…\s]+", "", s or "").replace("\"", "*").replace("0", "o")
    return re.sub(r"[·•]+$", "", s).lower()


CP_LOOKS = 6  # looks at the CP when the read is the tile's CP with its end missing


def opened_right(info, tile_name, tile_cp):
    """the detail is the tile that was tapped: same CP, and one name starts the other (tiles cut long names)"""
    cut = info["cp"] and str(tile_cp).startswith(str(info["cp"]))  # the tile's CP with its end missing
    if info["cp"] and info["cp"] != tile_cp and (ui.ANDROID or cut):
        # a digit can go unread in the small picture (CP180 for CP1806, 2026-11-02): look again at the full-size one.
        # A moving arm can cover it too (Chandelure's, CP183 for CP1839, 2026-11-03): only a few looks get past that.
        # The iPhone has no full-size one: a new look, for a cut CP only (/ivc's CP62 for CP626)
        look = ui.android.sharp if ui.ANDROID else lambda: ui.capture()[0]
        for i in range(CP_LOOKS if cut else 1):
            if i:
                time.sleep(short_wait(0.5))
            try:
                again = ui.detail_info(ui.ocr(look()))["cp"]
            except StopIteration:  # no HP line in this read
                continue
            if again == tile_cp or again and len(str(again)) == len(str(tile_cp)):  # every digit read: it's this one
                info["cp"] = again
                break
    if info["cp"] and info["cp"] != tile_cp:
        raise Skip(f"opened CP{info['cp']} but tile said CP{tile_cp}")
    # I, l, | and 1 read for each other ('Pvp GI18U118' on the tile, 'Pvp G|18U|18' on the page, 2026-11-02),
    # or a stray | comes in between (/ivc's names: '84|A 0*' for '84 A 0*')
    fixes = (lambda x: re.sub(r"[il|1]", "i", short(x)), lambda x: short(x).replace("|", ""))
    # OCR can run a row's names together ('Pvp Gm38 Um9 •Pvp Gn50U26+ •...'): one of them, same CP, is fine
    same = lambda name: any(a and b and (a.startswith(b) or b.startswith(a))
                            for f in fixes for a in [f(name)] for b in map(f, (tile_name or "").split("•")))
    if same(info["name"]):
        return True
    if ui.ANDROID and tile_name:  # the big name can misread in the small picture (Machop's as 'doyew', upside down,
        try:  # run after run, 2026-11-20 to 23): the full-size one reads it
            again = ui.detail_info(ui.ocr(ui.android.sharp()))["name"]
        except StopIteration:
            return False
        if again and same(again):
            log(f"  name read {info['name']!r}, the full-size picture reads {again!r}")
            info["name"] = again
            return True
    return False


def open_checked(i, tile_name, tile_cp, name_ok=False):
    """open tile i and check the detail is the one that was tapped (opened_right) -> (info, texts, path).
    A wrong CP is a Skip. A wrong name is a Skip too, unless name_ok (a cut-short tile name: only the CP counts)"""
    open_tile(i)
    info, texts, path = steady_detail()
    if not opened_right(info, tile_name, tile_cp) and not name_ok:
        raise Skip(f"opened {info['name']!r} but tile said {tile_name!r}")
    return info, texts, path


def is_shadow(texts):
    return any(ui.norm(t[4]).startswith("PURIFY") for t in texts)


def extras(texts):
    """shadow, lucky and XXL/XXS badge from the detail screen"""
    words = [ui.norm(t[4]) for t in texts]
    lucky = any(w.startswith("LUCKY POK") for w in words)
    hp_line = ui.hp_line(texts)
    dust = [t[1] for t in texts if ui.is_word(t[4], "STARDUST")]
    bottom = min(dust) if dust else hp_line[1] + 0.2
    # the badge sits over the height on the right; "CANDY XL" is lower down, below STARDUST
    badge = {re.sub(r"[^A-Z]", "", t[4].upper()) for t in texts
             if hp_line[1] + 0.04 < t[1] < bottom and t[0] > 0.55}
    size = "XXL" if badge & {"XXL", "LXX"} else "XXS" if badge & {"XXS", "SXX"} else None
    if badge & {"XXL", "LXX"} and badge & {"XXS", "SXX"}:
        raise Skip(f"both size badges read: {badge}")
    return is_shadow(texts), lucky, size


def candy(texts):
    """the family's candy name: 'ABSOL CANDY' on one line, or the word right above CANDY (not CANDY XL).
    Accents off first: norm would drop FLABÉBÉ's É and leave FLABB"""
    texts = [(*t[:4], unicodedata.normalize("NFKD", t[4]).encode("ascii", "ignore").decode(), *t[5:]) for t in texts]
    one = {re.sub(r"\s+CANDY$", "", ui.norm(t[4])) for t in texts if re.search(r"\S\s+CANDY$", ui.norm(t[4]))}
    if len(one) == 1:
        return one.pop()
    c = [t for t in texts if ui.is_word(t[4], "CANDY")]
    if len(c) != 1:
        return None
    x, y, w, _ = c[0][:4]
    above = [t for t in texts if 0 < y - t[1] < 0.035 and t[0] < x + w and x < t[0] + t[2]]
    return ui.norm(max(above, key=lambda t: t[1])[4]) if above else None


def type_line(texts):
    """the types under the name ('ICE / FLYING'), between the HP line and STARDUST"""
    hp = ui.hp_line(texts)
    words = lambda t: ui.norm(t[4]).replace("/", " ").split()
    for t in texts:
        if hp[1] < t[1] < hp[1] + 0.2 and words(t) and all(w in TYPES for w in words(t)):
            # the two types can come out as two texts: 'FLYING' and '/ STEEL'
            return {w for x in texts if abs(x[1] - t[1]) < 0.012 and words(x) and all(w in TYPES for w in words(x)) for w in words(x)}
    return set()


def zoomed_types(path, texts):
    """texts, with the type line read again from a zoomed crop when the page's read has none. A lone ICE is small and
    the whole page's read loses it: Alolan Vulpix was "species unclear" run after run (Pixel, 2026-12-31). ~0.1 s"""
    hp = ui.hp_line(texts)
    if type_line(texts):
        return texts
    with Image.open(path) as im:
        w, h = im.size
        x0, y0, x1, y1 = box = int(0.3 * w), int((hp[1] + 0.06) * h), int(0.7 * w), min(h, int((hp[1] + 0.2) * h))
        crop = im.convert("RGB").crop(box)
    crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS).save(ZOOM)
    k = (x1 - x0) / w, (y1 - y0) / h
    found = [(x0 / w + x * k[0], y0 / h + y * k[1], tw * k[0], th * k[1], t) for x, y, tw, th, t in ui.ocr_part(ZOOM)
             if (ws := ui.norm(t).replace("/", " ").split()) and all(a in TYPES for a in ws)]
    return texts + found


def can_have(sid, cp, hp):
    """some IVs at some level give this exact CP and HP: a CP too high for the earlier stages rules them out.
    cp None (it didn't read): the HP alone"""
    if cp is None:
        b = pvp.SPECIES[sid]["baseStats"]
        return any(pvp.hp(b, (0, 0, h), lv) == hp for lv in pvp.LEVELS for h in pvp.IVS)
    return next(pvp.combos([sid], cp, hp), None) is not None


def narrow(sp, ivs, cp, hp):
    """the species it could be, once the appraisal's IVs are known: only those where they give this CP and HP
    (Beldum or Metang). Forms of one dex with the same stats (costume Pikachus) are the plain one. None fits (a misread):
    sp as it was"""
    if len(sp) < 2 or not ivs or cp is None or hp is None:
        return sp
    got = [s for s in sp if s in pvp.SPECIES and pvp.levels_for(s, ivs, cp, hp)] or sp
    one = {(pvp.SPECIES[s]["dex"], tuple(sorted(pvp.SPECIES[s]["baseStats"].items()))) for s in got}
    plain = [s for s in got if "_" not in s]
    return plain if len(got) > 1 and len(one) == 1 and len(plain) == 1 else got


def species_from_candy(texts, cp, hp):
    """for a Pokémon whose name isn't its species (a nickname): the line from the candy name, the forms in it
    with the types shown, and of those the ones that can have this CP and HP. -> list of species, or Skip"""
    got = candy(texts)  # a line with a baby takes the next one's candy (Azurill: MARILL CANDY)
    lines = {pvp.kin_root(s) for s in pvp.PLAIN if ui.norm(pvp.base_name(s)) == ui.norm(got or "")}
    if not lines and ui.is_nidoran(got):  # the sign after it reads as anything (NIDORAN&', NIDORANo): both lines, and
        lines = {"NIDORAN_FEMALE_NORMAL", "NIDORAN_MALE_NORMAL"}  # the IVs, CP and HP pick ('Nidoran-smol', 2026-12-31)
    if not lines:
        raise Skip(f"species unclear: candy reads {got!r}")
    seen = type_line(texts)
    # every form in that candy family: tree() leaves out the ones no evolution reaches (Alolan Raichu).
    # No type read (busy art behind it) says nothing: then every form, and the CP and HP pick
    forms = [s for s in pvp.PLAIN if pvp.kin_root(s) in lines
             and (not seen or {t.upper() for t in pvp.PLAIN[s]["types"] if t != "none"} == seen)]
    sp = [s for s in forms if can_have(s, cp, hp)]
    if not sp:
        raise Skip(f"species unclear: no form in the {got} line has types {sorted(seen)} and CP{cp} {hp}HP")
    log(f"  {got} candy, {'/'.join(sorted(seen))}, CP{cp} {hp}HP: {sp}")
    return sp


def dynamax(texts):
    hp = ui.hp_line(texts)
    return any(ui.is_word(t[4], "DYNAMAX", "GIGANTAMAX") and hp[1] < t[1] < hp[1] + 0.3 for t in texts)


LIST_SETTLE = 0.35  # Android: a list or grid holds still this soon after a drag (adb's drag pauses before
# lifting, so it doesn't glide on). Measured on the Pokémon list (scroll()); /gift and /dex scroll lists the same way


def drag(fx, fy, tx, ty, bounds, ms=None, settle=0.7, android_settle=None, bring_front=True, hold=None,
         fling=False):
    """a finger drag from (fx, fy) to (tx, ty), window fractions, then wait for it to stop moving.
    ms: how long the drag takes (default 400-600). settle: seconds after it. android_settle: on Android
    that instead (LIST_SETTLE for a list; None keeps settle there too). bring_front: front() first.
    hold: ms the finger holds still before it moves (default a few ms: a long press starts multi-select in the list).
    fling: let go while still moving, so what's under it glides on"""
    if bring_front:
        front(planned=True)
    x1, y1 = to_points(fx, fy, bounds)
    x2, y2 = to_points(tx, ty, bounds)
    ms = random.randint(400, 600) if ms is None else ms
    if fling and ui.ANDROID:  # a plain adb swipe: android.drag pauses before it lifts, and that kills the glide
        (a, b), (c, d) = ui.android.own_px(fx, fy, strict=False), ui.android.own_px(tx, ty, strict=False)
        ui.by_adb(f"input swipe {a} {b} {c} {d} {int(ms)}", "drag")  # (fx..ty as the Pixel's own screen fractions)
        ui._seen = ui._older = None  # (it doesn't go through ui.sh, which forgets the old looks)
    else:
        ui.sh(ui.HELPER, "drag", f"{x1:.1f}", f"{y1:.1f}", f"{x2:.1f}", f"{y2:.1f}", str(ms),
              *([str(int(hold or random.randint(20, 40))), "fling"] if fling else [str(int(hold))] if hold else []))
    time.sleep(android_settle if ui.ANDROID and android_settle is not None else settle)


def open_tile(i):
    """tap the tile. Now and then the detail opens already scrolled down to the moves: drag it back to the top,
    starting on the weight (no button there). A Pokémon defending a gym opens its gym screen instead (its CP there
    is lower than the tile's): Skip, and the caller backs out and passes it."""
    OPENED.clear()
    ui.TILE_PICK = None
    try:
        got = go(f"tile {i}", "detail", "gym")
        OPENED["tile"] = ui.TILE_PICK  # the list capture and tile it was tapped on (pagefacts.tile_icons)
    except Stop:
        screen, texts, _, bounds = look()
        words = ui.Words(texts)
        kg = [t for t in texts if re.search(r"\d\s*kg$", t[4].strip())]
        if screen != "unknown" or not ("WEIGHT" in words and "STARDUST" in words) or len(kg) != 1 \
                or any(re.search(r"\d+\s*/\s*\d+\s*HP", t[4]) for t in texts):
            raise
    else:
        if got[0] == "gym":
            raise Skip(GYM)
        return got
    OPENED["tile"] = ui.TILE_PICK
    log("  detail opened scrolled down, dragging it back to the top")
    x, y = kg[0][0] + kg[0][2] / 2, kg[0][1] + kg[0][3] / 2
    drag(x, y, x, min(y + random.uniform(0.45, 0.5), 0.85), bounds)
    return wait_for("detail")


def open_appraisal():
    """from the detail screen to the appraisal, its bars showing. Taps the appraisal button above the menu
    button: one tap shows the bars (the game's single-tap appraisal, 2026-12-14). When the button finder misses it,
    the menu's APPRAISE goes there too"""
    try:
        go("appraisal", "appraisal")
    except Lost as e:
        if "appraisal button" not in str(e):
            raise
        log("  no appraisal button: through the menu")
        go("menu", "menu")
        go("APPRAISE", "appraisal")


def appraisal_species(detail_texts):
    """the appraisal's 'This Meditite was caught on ...' line names the species whatever the nickname.
    detail_texts: the detail screen's, whose type line tells regional forms apart. Leaves the appraisal open"""
    for _ in range(6):
        _, texts, _, _ = wait_for("appraisal")
        m = re.search(r"\bThis (.+?) was\b", " ".join(t[4] for t in texts))
        if m:
            break
        time.sleep(poll_gap(0.25))
    else:
        raise Skip("species unclear: no 'This ... was' line on the appraisal")
    sp = ui.species_for(m.group(1), detail_texts)
    if not sp:
        raise Skip(f"species unclear: the appraisal says {m.group(1)!r}")
    log(f"  the appraisal names it {m.group(1)}: {sp}")
    return sp


def exact_ivs(sp, cp, hp, ivs, raws):
    """bar reading checked against CP and HP: the names depend on exact IVs. The database learns them (and the
    species, when only one fits)"""
    got = _exact_ivs(sp, cp, hp, ivs, raws)
    learn_ivs(sp, cp, hp, got)
    return got


def ivs_by_hp(sp, hp, ivs, raws, levels=None):
    """exact_ivs for a page whose CP didn't read (busy art or the Pokémon over it): crisp bars only, and their
    stamina must give this HP at a level the power-up cost allows (levels: powerup.cost_levels', None = any).
    The database learns them, and the species when only one fits. -> the IVs, or Skip"""
    if any(abs(r - round(r)) > 0.3 for r in raws):
        raise Skip(f"IVs unsure: no CP and bars not crisp {raws}")
    lvs = levels or pvp.LEVELS
    fit = [s for s in sp if s in pvp.SPECIES
           and any(pvp.hp(pvp.SPECIES[s]["baseStats"], tuple(ivs), lv) == hp for lv in lvs)]
    if not fit:
        raise Skip(f"IVs unsure: no CP, and {ivs} gives no {sp} {hp}HP at {lvs[0]}-{lvs[-1]}")
    pokedb.learn(OPENED.get("who"), ivs=tuple(ivs), species=fit[0] if len(fit) == 1 else None)
    if len(fit) > 1:
        log(f"  no CP: {fit} all fit {hp}HP, species not learned")
    return tuple(ivs)


def learn_ivs(sp, cp, hp, ivs, raws=None):
    """the database learns the opened one's IVs, and its species when only one fits. raws: bar reads still to check
    against CP and HP first (an unsure read teaches nothing)"""
    sp = [s for s in sp or () if s in pvp.SPECIES]
    if not ivs or not sp or cp is None or hp is None:
        return
    kg, m = (OPENED.get("who") or (None,) * 4)[2:]
    if raws is not None:
        try:
            ivs = _exact_ivs(sp, cp, hp, ivs, raws)
        except Skip:  # IVs unsure: a sure species still counts
            if len(sp) == 1:
                pokedb.learn((cp, hp, kg, m), species=sp[0])
            return
    one = narrow(sp, ivs, cp, hp)
    pokedb.learn((cp, hp, kg, m), ivs=tuple(ivs), species=one[0] if len(one) == 1 else None)


def _exact_ivs(sp, cp, hp, ivs, raws):
    crisp = all(abs(r - round(r)) <= 0.3 for r in raws)
    near = [range(max(0, v - 1), min(15, v + 1) + 1) for v in ivs]  # each bar's IV, one either side
    cands = {v for _, _, v in pvp.combos(sp, cp, hp, ranges=near)}
    if crisp and tuple(ivs) in cands:
        return tuple(ivs)
    if len(cands) == 1:
        return next(iter(cands))
    raise Skip(f"IVs unsure: bars={ivs} raw={raws}, CP/HP fit {sorted(cands) or 'nothing'}")


def open_tag(name):
    """on the Tags tab, scroll down until the tag's row is clear of the bottom buttons, then open it.
    Down first: pulling down at the top of the Tags tab closes the whole Pokémon screen."""
    want = name.upper()
    dragged, opened = False, 0
    for up in (False, True, False):  # the tab can be left scrolled past the tag: then back up, as far as its top row.
        prev, still = None, 0        # From there down once more: every drag of the first go down may have been lost
        for _ in range(40):
            screen, texts, _, bounds = wait_for("tag-tab", *(("list",) if dragged else ()))
            if screen == "list":  # the drag landed as a tap on a tag's row and opened its list (Reroll's instead of
                opened += 1       # PvpC's, Pixel 2026-12-19): its X, then look for the tag again
                if opened > 3:
                    raise Stop(f"looking for the {name} tag: {opened} drags opened another tag's list")
                log("  the drag opened a tag's list: back to the Tags tab")
                to_tags_tab()
                proof("drag-opened-tag", look()[0] == "tag-tab")
                dragged, prev, still = False, None, 0
                continue
            rows = [t for t in texts if ui.norm(t[4]) == want]
            if len(rows) == 1 and 0.15 < rows[0][1] < 0.78:
                go(name, "list")
                return
            seen = [t[4] for t in texts]
            # (one look that didn't change can be a drag the phone lost: at the tab's top that was taken for the
            # bottom, and the pull back up closed the Pokémon screen. ivc, Pixel 2026-12-10)
            still = still + 1 if seen == prev else 0
            if still >= 2 or up and any(ui.is_word(t, "REMOTE TRADE") for t in seen):  # (Remote Trade: the top row)
                break  # bottom (or top) reached
            prev = seen
            scroll(bounds, "drag", up=up)
            dragged = True
    keep_capture("tag")
    raise Stop(f"couldn't find the {name} tag on the Tags tab (scrolled to the bottom)")


def to_tags_tab():
    """get to the Tags tab. The full Pokémon list (TAGS / POKÉMON / EGGS header showing) has a TAGS tab to tap.
    A tag's list has the round X: back to the Tags tab from anywhere in the list, in under a second (2026-11-06).
    If two X taps don't get there, it pulls down past the top of the list, which also drops back to the Tags tab."""
    _, texts, _, bounds = look()
    search.leave_panel(texts, bounds)  # home.trainer can leave the search panel up, empty
    try:
        screen = wait_for("list", "tag-tab", "detail", "menu", "appraisal", "gym")[0]
    except Lost as e:  # another screen came up over the list (a trade's late 'expired' box -> OK -> a friend's page)
        log(f"  lost the Pokémon screens ({str(e)[:100]}): back to them from wherever this is")
        home.start()
        screen = wait_for("list", "tag-tab", "detail", "menu", "appraisal", "gym")[0]
    if screen not in ("list", "tag-tab"):
        back_to_list()  # a run that was cut off left a Pokémon open
    x_taps, lost_once = 0, False
    for _ in range(150):  # (the fallback: a stop deep in a 700+ list needs 60+ pulls to get back up)
        try:
            screen, texts, _, bounds = wait_for("list", "tag-tab", "detail", "gym")
        except Lost as e:  # the X closed a list the Pokédex opened, onto the Pokédex (Pixel, /dex reopened, 2026-11-22)
            if lost_once:  # (only once: a full list misread as a tag's list gets the X every time, 2026-11-22)
                raise
            lost_once = True
            log(f"  that X left the Pokémon screens ({str(e)[:60]}): back to them from wherever this is")
            home.start()
            continue
        if screen == "tag-tab":
            return
        if screen != "list":  # a tap or a drag landed on a tile and opened it
            back_to_list()
            continue
        if search.leave_multiselect(texts, bounds):  # a run cut off mid-swipe can leave the list in multi-select
            continue
        words = ui.Words(texts)
        if ui.full_list(texts):  # unfiltered list: pulling down here would close the Pokémon screen
            hidden = ui.gps_banner_solid()  # (then the tap goes through the banner, ui.solid_tabs)
            go("TAGS", "tag-tab")
            if hidden:
                proof("solid-tabs", look()[0] == "tag-tab")
            return
        if ui.gps_banner() and session.unbanner(solid=False):
            continue  # the banner can hide the full list's tabs too: its X would close the whole Pokémon screen
        if x_taps < 2:
            x_taps += 1
            log("  a tag's list: its X, back to the Tags tab")
            hidden = ui.gps_banner_solid()  # (then ui.tab_ink told it from the full list)
            tap_x(bounds, fuzz=0.006, rest=short_wait(0.8))
            if hidden:
                proof("solid-tag-list", settle(lambda: look()[0], lambda s: s == "tag-tab", 4) == "tag-tab")
            search.off_map()  # (the full list with its header misread: there this X closes the Pokémon screen)
            continue
        scroll(bounds, "drag", up=True)
    raise Stop("never got back to the Tags tab")


def to_top(tag="PvpC"):
    """open the tag's list fresh from the Tags tab, so it starts at the top"""
    to_tags_tab()
    open_tag(tag)


def slots_of(sp, cp, hp, ivs):
    """{(league, form): rank} for exact IVs. sp: the forms it could be; CP and HP pick between them"""
    fit = [s for s in sp if s in pvp.PLAIN and pvp.level_of(s, ivs, cp, hp) is not None]
    slots = {tuple(sorted(pvp.iv_slots(s, ivs, pvp.level_of(s, ivs, cp, hp)).items())) for s in fit}
    if len(slots) != 1:
        raise Skip(f"species unclear: {fit} rank differently")
    return dict(slots.pop()), fit[0]


import search, fallen, home, session, popups, pages  # down here: they `import base`, which has to be all there first


def start():
    """a run's first step: from wherever the phone is (Pokémon GO closed too) to the Pokémon screens"""
    home.start()
