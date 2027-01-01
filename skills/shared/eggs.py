#!/usr/bin/env python3
"""The Eggs tab: read the eggs, put the mode's one in the free ∞ incubator, and set the hatch timer. The Pixel only.

hatch.py (after its fresh start and hatches) and account.py (after every run's advsync, 2026-11-14) both use it:
fill_and_time() does the work on the Eggs tab, check() goes there from the map and back.

1. On the Eggs tab each egg reads "walked / km". A teal label is an egg in an incubator. The mode picks which egg
   that isn't in one goes in: shortest (the default) takes the one with the fewest km, longest the one with the
   most (the user, 2026-11-14). Same km: the top one. `hatch.py shortest|longest` sets the mode, and it stays in
   ~/.config/pogo/hatch_mode for every later run (the timer's, and account.py's egg check). That egg is opened,
   INCUBATE, and the ∞ incubator is taken only if it's free: the picker's first slot
   with no "N USE" under it. A paid incubator (1, 2 or 3 uses) is never tapped (the user, 2026-11-13).
2. The next hatch run: max(8, 7 x the km left) minutes from now, read off the incubated egg that has the least left.
   The km shown is what's left to walk, bonus and all (a 10 km egg showed "0 / 5 km" during a half-distance bonus:
   35 min, the user, 2026-11-13). 8 min at least: 1 km is the smallest egg (the daily 1 km one, or a 2 km one with
   a half-distance bonus; the user, 2026-11-14). Nothing incubating: the timer goes off.
   The Pixel on power: no timer is set (the user, 2026-12-03: hatch sets its timer on battery only). An account.py
   switch on a charger leaves hatch off, till a hand run or a hatch in another run on battery turns it on.
"""
import os, re
from PIL import Image

import ui
import base
from base import Stop, log, keep_capture
import home, timer

EGG_ABOVE = 0.06  # an egg sits this far above its "walked / km" label
INFINITE = (0.145, 0.77)  # the incubator picker's first slot: the ∞ one when it's free
FREE_SLOT_X = 0.25  # a "N USE" label left of this is under the first slot: the ∞ is busy, that slot is a paid one
TEAL_MIN = 15  # teal pixels in a label that make it an incubating egg's (2026-11-13: 46 and 85 teal, the rest 0)
MIN_PER_KM, MIN_MINUTES = 7, 8  # the user's rule: 7 min a km, 8 at least (a 1 km egg)
RETRY_MINUTES = 15  # eggs, but none went in (the ∞ never showed free): look again this much later
USE_RE = re.compile(r"\d+\s*USES?", re.I)  # a paid incubator's '1 USE' under its slot
KM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*km", re.I)
MODES = ("shortest", "longest")  # the first is the default
MODE_FILE = os.path.expanduser("~/.config/pogo/hatch_mode")


# ---------- the mode ----------

def mode():
    """shortest or longest: the saved mode (no file, or anything else in it: shortest)"""
    try:
        m = open(MODE_FILE).read().strip()
    except OSError:
        return MODES[0]
    return m if m in MODES else MODES[0]


def set_mode(m):
    if m not in MODES:
        raise Stop(f"no hatch mode {m!r}: {' or '.join(MODES)}")
    os.makedirs(os.path.dirname(MODE_FILE), exist_ok=True)
    with open(MODE_FILE, "w") as f:
        f.write(m + "\n")


def pick(free, have, m):
    """the free egg the mode takes: the fewest km (shortest) or the most (longest); same km, the top one"""
    sign = -1 if m == "longest" else 1
    return min(free, key=lambda e: (sign * e[1], have.index(e)))


# ---------- reading ----------

def oh(texts):
    return any(t[4].strip() == "Oh?" for t in texts)


def eggs_tab(texts):
    """the Pokémon screens' EGGS tab, with its eggs: its tab label and at least one 'walked / km'"""
    return bool(ui.tab(texts, "EGGS")) and any(KM_RE.search(t[4]) for t in texts)


def teal(path, t):
    """how many teal pixels the label has: an incubating egg's number is teal, the others grey"""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    box = (int(t[0] * w), int(t[1] * h), int((t[0] + t[2]) * w), int((t[1] + t[3]) * h))
    px = im.crop(box).tobytes()
    return sum(1 for i in range(0, len(px), 3) if px[i + 1] - px[i] > 60 and px[i + 2] - px[i] > 60)


def eggs(path, texts):
    """-> [(walked, km, incubating, label box)], top to bottom"""
    out = []
    for t in sorted(texts, key=lambda t: (round(t[1], 2), t[0])):
        m = KM_RE.search(t[4])
        if m:
            out.append((float(m.group(1)), float(m.group(2)), teal(path, t) >= TEAL_MIN, t))
    return out


def look():
    return base.look(home.where)


def said(have):
    return ", ".join(f"{w:g}/{k:g}{' (incubating)' if i else ''}" for w, k, i, _ in have)


# ---------- the steps ----------

def to_eggs():
    """from the map to the Eggs tab: home.start() to the Pokémon list (a hatch on the way is tapped through), then
    the EGGS tab"""
    home.start()
    tapped = False
    for _ in range(4):
        screen, texts, path, bounds = look()
        if eggs_tab(texts):
            return
        tab = ui.tab(texts, "EGGS")
        if not tab and ui.gift_banner(texts):  # a friend's banner hides the tabs for a few seconds ('Friendship
            base.banner_gone()  # level with X increased!', Pixel 2026-11-22): wait it out, then look again
            continue
        if not tab and screen == "list" and not ui.full_list(texts):  # a tag's list has no tabs: home.start()
            base.to_tags_tab()  # stops on it as a list ('PvpC 10', left by another run, Pixel 2026-11-24)
            continue
        if not tab:
            break
        if tapped:
            base.tap_missed("EGGS tab")
        tapped = True
        base.tap_box(tab, bounds, dy=ui.TAB_DY, rest=1.5)  # (under its word, as every tab tap)
    keep_capture("eggs")
    raise Stop("couldn't open the Eggs tab")


def read_eggs():
    """the Eggs tab read until its eggs show -> (eggs, bounds). The tab gone (a person's tap on its X sent hatch back to
    the map, and the run stopped there and turned its timer off, Pixel 2027-01-01): opened again, once"""
    for again in (True, False):
        screen, texts, path, bounds = base.settle(look, lambda g: eggs_tab(g[1]), timeout=5)
        if eggs_tab(texts):
            if not again:
                base.proof("eggs-again", True)
            return eggs(path, texts), bounds
        keep_capture("eggs")
        if not again or screen not in ("map", "mainmenu", "list", "tag-tab"):
            break
        ago = ui.android.touched_mid_run()
        log(f"  the Eggs tab is gone ({screen}{f', a person touched the phone {ago:.0f}s ago' if ago is not None else ''}): "
            "opening it again")
        to_eggs()
    raise Stop(f"not on the Eggs tab: {ui.summary(texts, 100)}")


def incubate(egg, bounds):
    """open this egg, INCUBATE, and the ∞ incubator if it's free. Back on the Eggs tab at the end.
    -> True if it went in"""
    walked, km, _, t = egg
    log(f"opening a {km:g} km egg")
    base.click(t[0] + t[2] / 2, t[1] - EGG_ABOVE, bounds, fuzz=0.01, rest=1.5)
    _, texts, _, bounds = base.settle(look, lambda g: ui.label(g[1], "INCUBATE"), timeout=6)
    button = ui.label(texts, "INCUBATE")
    if not button:
        if eggs_tab(texts):  # the list is still there: its page never opened
            base.tap_missed("egg")
        log(f"  no INCUBATE on its page: {ui.summary(texts, 80)}")
        leave_to_eggs()
        return False
    base.tap_box(button, bounds, rest=1.0)
    uses = lambda ts: [x for x in ts if USE_RE.fullmatch(x[4].strip())]  # not 'Use an Incubator to hatch...'
    _, texts, _, bounds = base.settle(look, lambda g: ui.label(g[1], "INCUBATORS") and uses(g[1]), timeout=6)
    if not ui.label(texts, "INCUBATORS"):
        if ui.label(texts, "INCUBATE"):  # (still on the egg's page)
            base.tap_missed("INCUBATE")
        keep_capture("picker")
        log(f"  the incubator picker didn't open: {ui.summary(texts, 80)}")
        leave_to_eggs()
        return False
    first = min((x[0] for x in uses(texts)), default=1.0)
    if first < FREE_SLOT_X:
        log("  the ∞ incubator is busy (only paid ones in the picker): leaving it")
        keep_capture("busy")
        leave_to_eggs()
        return False
    log("  into the ∞ incubator")
    base.click(*INFINITE, bounds, fuzz=0.01, rest=1.5)
    leave_to_eggs(BACK_BY_ITSELF)
    return True


BACK_BY_ITSELF = 10  # seconds an incubated egg's page may take to go back to the Eggs tab by itself. About 2 s
# mostly. Pixel 2026-11-22: no Eggs tab read for 5 s after the ∞ tap, then the X closed the Eggs tab to the map (an
# 'EGGSI' misread, before ui.tab, may have been part of it)


def leave_to_eggs(wait=3):
    """the X until the Eggs tab shows (the picker, then the egg's page). An incubated egg's page goes back by itself:
    wait is how long the X waits for that first, or it would close the Eggs tab"""
    for i in range(3):
        screen, texts, path, bounds = base.settle(look, lambda g: eggs_tab(g[1]), timeout=wait if i == 0 else 1)
        if eggs_tab(texts):
            return
        if i > 1:  # (the picker, then the egg's page: two X's are normal)
            base.tap_missed("egg page X")
        base.tap_x(bounds, rest=1.5)
    if not eggs_tab(look()[1]):
        keep_capture("eggs")
        raise Stop("couldn't get back to the Eggs tab")


def to_map():
    """the Eggs tab's X goes to the map"""
    screen, texts, path, bounds = look()
    if screen in ("list", "tag-tab") or eggs_tab(texts):
        base.tap_x(bounds)
    screen = base.settle(look, lambda g: g[0] in ("map", "mainmenu"), timeout=8)[0]
    if screen not in ("map", "mainmenu"):
        log(f"  not sure it's on the map ({screen}); leaving the game as it is")


def fill_and_time():
    """on the Eggs tab: the mode's free egg into the ∞ incubator (if it's free), then the hatch timer (see 1. and 2.)"""
    have, bounds = read_eggs()
    m = mode()
    log(f"eggs ({m} first): " + said(have))
    free = [e for e in have if not e[2]]
    if free:
        best = pick(free, have, m)
        if incubate(best, bounds):
            have = base.settle(lambda: read_eggs()[0], lambda h: sum(e[2] for e in h) > sum(e[2] for e in have),
                               timeout=4)
            log("eggs now: " + said(have))
    left = [k - w for w, k, i, _ in have if i]
    if (left or free) and timer.pixel_charging():  # (account.py's egg check runs on a charger too; hatch.py stops)
        log("next hatch run: not set, the Pixel is charging (eggs don't move on a charger)")
    elif left:
        km = max(0.0, min(left))
        minutes = max(MIN_MINUTES, MIN_PER_KM * km)
        log(f"next hatch run in {minutes:.0f} min ({km:g} km left), at {timer.later('hatch', minutes)}")
    elif free:
        log(f"next hatch run in {RETRY_MINUTES} min (no egg went in), at {timer.later('hatch', RETRY_MINUTES)}")
    else:
        timer.off("hatch")
        log("next hatch run: none, no egg is incubating (timer off)")


def check():
    """from the map: the Eggs tab, fill_and_time, and back to the map"""
    if not ui.ANDROID:
        raise Stop("the egg check works on the Pixel only (POGO_PHONE=android)")
    log("checking the eggs")
    to_eggs()
    fill_and_time()
    to_map()
