#!/usr/bin/env python3
"""A saved search (a favorite) put on the phone under a name, or replaced by a new one: Android only for now.
../dex/luckydex.py (CyrillJan's Luckydex) and ../cleanup/transfersearch.py (each account's Transfer) use it.

A saved search can't be edited, only renamed or removed. So put(name, part, safe):
 1. Type part, then add safe, then clear it with the bar's (x): only then does it show under Recent (See More).
 2. Hold the newest Recent search: it's saved as a favorite, named after its start ('369,377,44...').
 3. Hold the old one of that name, Remove, YES. (12 favorites max: when full, the old one goes first.)
 4. Hold the new one, Rename, the name, OK.
 5. Run it: the same count, and the bar holds part's start (its digits: part starts with dex numbers) and safe's end.
After a Rename or Remove the panel shows Recent: it's switched back to Favorite each time. A favorite still named
after the search's start, from a run that stopped early, is removed at the start of the next run.
"""
import re, time

import ui
import base
from base import Stop, log, keep_capture
import search, tagsheet
import savedsearch

MAX_FAVORITES = 12
SEE = (0.88, 0.234)  # See More / See Less, right of the panel's header
RECENT_X = 0.165  # the leftmost (newest) Recent search
BUTTON_UP = 0.055  # a shortcut's round button sits this far above its label
HOLD_MS = 900
MAX_NAME = 12  # the Set Search Name box takes no more ('High Atk Xfer' was saved as 'High Atk Xfe', 2026-12-14)
TOO_MANY = savedsearch.key("too many search")  # 'You have too many search queries favorited...', a banner for a few seconds


def hold(fx, fy, bounds):
    """a long press: the Manage Favorite Search box on a favorite, a save on a Recent search"""
    base.click(fx, fy, bounds, ms=HOLD_MS)


def read():
    path, bounds = ui.capture()
    texts = ui.ocr(path)
    guard(texts, bounds)
    return texts, bounds


def guard(texts, bounds):
    """a stray long press on the list selects a Pokémon, and a tap at the bottom then lands on TRANSFER: never"""
    j = ui.joined(texts)
    if "TRANSFER" in j and ("PROFESSOR" in j or re.search(r"TRANSFER\s*\(\d+\)", j)):
        cancel = ui.label(texts, "CANCEL")
        if cancel:
            search.click(cancel[0] + cancel[2] / 2, cancel[1] + cancel[3] / 2, bounds)
        keep_capture("transfer")
        raise Stop("a transfer showed up: canceled it, stopping")


def header(texts):
    """the panel's header: 'favorite', 'recent' or None (not the panel)"""
    for t in texts:
        if 0.2 < t[1] < 0.26 and t[0] < 0.3:
            w = ui.norm(t[4])
            if w in ("FAVORITE", "RECENT"):
                return w.lower()
    return None


def view(want):
    """the open panel on its Favorite or Recent page, keyboard down. -> texts, bounds"""
    reopened, turned = 0, False
    for _ in range(8):
        time.sleep(0.6)
        texts, bounds = read()
        if any(ui.is_word(t[4], "MANAGE FAVORITE SEARCH") for t in texts):
            base.tap_x(bounds)  # closes the Manage Favorite Search box
            continue
        if TOO_MANY in savedsearch.key(ui.joined(texts)):  # 12 already. Its banner blurs the labels under it: wait it out
            log("  the game says there are too many favorites")
            time.sleep(1.5)
            continue
        if ui.ANDROID and any(t[4].strip() == "?123" and t[1] > 0.5 for t in texts):
            base.key("back")  # hides the keyboard only: the panel stays
            continue
        h = header(texts)
        if h == want:
            return texts, bounds
        if h:
            if turned:
                base.tap_missed("see more")
            search.click(*SEE, bounds)
            turned = True
            continue
        # the plain list: the panel closed by itself (CyrillJan 2026-11-28, right after a save that filled the 12th
        # slot, the list and its 8411/8425 count showed instead). Its search bar opens it again
        if reopened < 2 and ui.tab(texts, "TAGS") and ui.tab(texts, "EGGS"):
            reopened += 1
            if reopened > 1:
                base.tap_missed("search bar")
            log(f"  the search panel closed: opening it again for its {want} page")
            base.tap("search")
            time.sleep(1.0)
            continue
        break
    keep_capture("view")
    raise Stop(f"the search panel's {want} page didn't show")


def handle(q):
    """a new favorite's label is the search's start ('369,377,44...'): this much of it finds it with find_label,
    also inside a row OCR read as one box"""
    return q[:7]


def keyed(q):
    return savedsearch.key(handle(q))


def unnamed(texts, q):
    """a favorite still named after q's start (not renamed yet)?"""
    return savedsearch.find_label(savedsearch.labels(texts), handle(q)) is not None


def manage(name, action):
    """hold a favorite, tap Rename or Remove in its box. -> texts, bounds of what opened"""
    for _ in range(3):  # OCR now and then misreads a label ('Luckyaex')
        texts, bounds = view("favorite")
        lab = savedsearch.find_label(savedsearch.labels(texts), name)
        if lab:
            break
    else:
        raise Stop(f"no {name!r} favorite to {action.lower()}: {sorted(savedsearch.labels(texts))}")
    hold(lab[0], lab[1] - BUTTON_UP, bounds)

    def opened():
        texts, bounds = read()
        # the first letter can misread on a live capture ('Kename', CyrillJan 2026-12-14): Rename and Remove differ after it
        row = next((t for t in texts if ui.norm(t[4])[1:] == action.upper()[1:] and t[1] > 0.6), None)
        return row if row and any(ui.is_word(t[4], "MANAGE FAVORITE SEARCH") for t in texts) else None, bounds

    # the box can take 4 s+ to open: a Pixel just booted (CyrillJan 2026-12-14, right after a save filled slot 12)
    row, bounds = base.settle(opened, lambda v: v[0], timeout=8, gap=0.5)
    if row:
        search.click(row[0] + row[2] / 2, row[1] + row[3] / 2, bounds)
        time.sleep(1.2)
        return read()
    base.tap_missed("hold a favorite")
    keep_capture("manage")
    raise Stop(f"holding {name!r} didn't open the Manage Favorite Search box")


def remove(name):
    texts, bounds = manage(name, "Remove")
    yes = ui.label(texts, "YES")
    if not yes and ui.ANDROID:  # white YES on a light green button: the plain shot misses it, the sharp one reads it
        texts = ui.ocr(ui.android.sharp())  # (CyrillJan 2026-11-28: only the question was read)
        yes = ui.label(texts, "YES")
    if not (yes and "REMOVE THIS" in ui.joined(texts)):
        keep_capture("remove")
        raise Stop(f"no 'remove this search' box for {name!r}")
    search.click(yes[0] + yes[2] / 2, yes[1] + yes[3] / 2, bounds)
    texts, _ = view("favorite")
    if savedsearch.find_label(savedsearch.labels(texts), name):
        raise Stop(f"{name!r} is still a favorite after Remove")
    log(f"removed {name!r}")


def rename(name, to):
    if len(to) > MAX_NAME:
        raise Stop(f"{to!r} is over {MAX_NAME} characters: the Set Search Name box cuts the rest")
    texts, bounds = manage(name, "Rename")
    if "SET SEARCH NAME" not in ui.joined(texts):
        keep_capture("rename")
        raise Stop("no Set Search Name box")
    ui.android.type_text(to)
    for _ in range(6):
        time.sleep(0.5)
        texts, bounds = read()
        if any(savedsearch.key(t[4]) == savedsearch.key(to) for t in texts if t[1] < 0.5):
            break
    else:
        keep_capture("rename")
        raise Stop(f"{to!r} didn't show in the Set Search Name box")
    base.key("return")  # the keyboard goes, the box stays
    for _ in range(6):
        time.sleep(0.6)
        texts, bounds = read()
        ok = next((t for t in texts if ui.norm(t[4]) == "OK" and 0.35 < t[0] + t[2] / 2 < 0.65 and t[1] < 0.6), None)
        if ok and "SET SEARCH NAME" in ui.joined(texts) and not any(t[4].strip() == "?123" for t in texts):
            search.click(ok[0] + ok[2] / 2, ok[1] + ok[3] / 2, bounds)
            break
    else:
        keep_capture("rename")
        raise Stop("no OK in the Set Search Name box")
    texts, _ = view("favorite")
    if not savedsearch.find_label(savedsearch.labels(texts), to):
        raise Stop(f"no {to!r} favorite after Rename: {sorted(savedsearch.labels(texts))}")
    log(f"renamed {name!r} to {to!r}")


def save_recent(q, n):
    """the newest Recent search must be q (its start, its count): hold it, and it's a favorite"""
    texts, bounds = view("recent")
    rec = next(t[1] for t in texts if header(texts) and ui.is_word(t[4], "RECENT"))
    row = sorted((t for t in texts if rec + 0.08 < t[1] < rec + 0.16 and not re.fullmatch(r"[\d,]+", t[4].strip())),
                 key=lambda t: t[0])
    first = row[0][4].split()[0] if row else ""
    count = next((int(t[4].replace(",", "")) for t in texts if rec + 0.12 < t[1] < rec + 0.2 and t[0] < 0.3
                  and re.fullmatch(r"[\d,]+", t[4].strip())), None)
    if not savedsearch.key(first).startswith(keyed(q)) or (count is not None and count != n):
        keep_capture("recent")
        raise Stop(f"the newest Recent search reads {first!r} ({count}), wanted {q[:10]!r}... ({n})")
    hold(RECENT_X, row[0][1] - BUTTON_UP, bounds)
    time.sleep(1.5)
    texts, _ = view("favorite")
    if not unnamed(texts, q):
        return None
    log(f"saved it as a favorite: {first!r}")
    return handle(q)


def bar_ends(want):
    """run nothing: tap the filled bar, jump to its end, read it sharp. True if it ends with want"""
    if not savedsearch.bar_end(read()[1], taps=3):
        return False
    end = savedsearch.same_l(want.rstrip("&"))[-20:]  # the game drops a trailing & when it saves a search
    for _ in range(4):
        time.sleep(0.5)
        if any(savedsearch.same_l(ui.search_text(t)).endswith(end) for t in ui.ocr(ui.android.sharp())):
            return True
    return False



def run_saved(name):
    """tap a favorite with the keyboard down (savedsearch.run_shortcut keeps it up, and it hides the 3rd row). -> its count"""
    for _ in range(3):
        texts, bounds = view("favorite")
        lab = savedsearch.find_label(savedsearch.labels(texts), name)
        if not lab:
            continue
        search.click(lab[0], lab[1] - BUTTON_UP, bounds)
        time.sleep(1.0)
        texts, bounds = read()
        if any(ui.is_word(t[4], "MANAGE FAVORITE SEARCH") for t in texts):  # the tap was a long press
            continue
        return savedsearch.results(texts)
    keep_capture("shortcut")
    raise Stop(f"couldn't run the {name!r} favorite")


def check(name, q, safe, n):
    """name finds n, and the bar holds q's start and safe's end"""
    search.clear_search()
    got = run_saved(name)
    if got != n:
        raise Stop(f"{name} finds {got}, the typed search {n}")
    # the plain shot first, then the sharp one, until one finds the bar (CyrillJan 2026-11-28: the sharp shot alone
    # missed a bar the plain one read, '13-14,16-17,...' with no magnifier in front)
    shots = iter([lambda: ui.capture()[0], ui.android.sharp] * 3)
    box = base.settle(lambda: ui.search_box(ui.ocr(next(shots)())), lambda b: b is not None, timeout=None, tries=6, gap=0.3)
    if not box:
        keep_capture("bar")
    start = re.sub(r"\D", "", ui.search_text(box) if box else "")[:8]
    if not start or not re.sub(r"\D", "", q).startswith(start):
        raise Stop(f"{name}'s bar doesn't start with the list: {ui.search_text(box) if box else None!r}")
    if not bar_ends(safe):
        keep_capture("end")
        raise Stop(f"{name}'s search doesn't end with {safe!r}")
    _, bounds = read()
    search.close_panel(bounds)


def put(name, part, safe, only_check=False):
    """the favorite name = part + safe, the old one replaced. only_check: type it and check the favorite finds the
    same, change nothing. -> how many it finds"""
    q = part + safe
    path, bounds = ui.capture()
    search.leave_multiselect(ui.ocr(path), bounds)
    n0 = tagsheet.count_exact(part)  # part, checked whole on the bar
    if not savedsearch.append(safe, before=search.amp(part)):  # safe, checked on the bar's end (the list scrolls out of it)
        raise Stop("couldn't add the safe terms to the search")
    n = savedsearch.results()
    log(f"the new search finds {n} ({part[:12]}... alone {n0})")
    _, bounds = read()
    if not search.x_button(bounds):  # cleared: only now is it a Recent search
        raise Stop("couldn't clear the search")
    if only_check:
        check(name, q, safe, n)
        return n

    for _ in range(3):  # an earlier run stopped before its Rename
        texts, _ = view("favorite")
        if not unnamed(texts, q):
            break
        log(f"a favorite from an earlier run: {handle(q)!r}...")
        remove(handle(q))
    else:
        raise Stop(f"couldn't remove the favorites named {handle(q)!r}...")
    for _ in range(3):  # a misread ('Luckyaex') mustn't leave two of them
        had = savedsearch.find_label(savedsearch.labels(texts), name)
        if had:
            break
        texts, _ = view("favorite")
    else:
        log(f"no {name} favorite yet: {sorted(savedsearch.labels(texts))}")
    new = save_recent(q, n)
    if not new and had:  # 12 already: the old one goes first
        log(f"no room for another favorite: removing the old {name} first")
        remove(name)
        had = None
        new = save_recent(q, n)
    if not new:
        keep_capture("save")
        raise Stop("holding the Recent search didn't save it as a favorite"
                   + ("" if had else f" (12 favorites already? Remove one by hand for {name})"))
    if had:
        remove(name)
    rename(new, name)
    check(name, q, safe, n)
    return n
