#!/usr/bin/env python3
"""In-game searches and list walking, shared by /ivc and /pvpc's fallen-out step.

Types a search into the Pokémon list's search bar (start_search), reads every tile of the results
(run_search), or visits each tile once (walk_list). Tapping and timing come from run.py.
"""
import difflib, os, random, re, time
from collections import Counter
from PIL import Image

import sys
HERE = os.path.dirname(os.path.realpath(__file__))
import pagefacts
import ui
import base
from base import Stop, Skip, Lost, GYM, log, keep_capture, go, tap, wait_for, key, type_text, back_to_list, scroll, front

ZOOM = ui.TMP + "_zoom.png"
END_AFTER_STALE = 3  # scrolls in a row that show no new tiles
# Pixel rows are 0.165 apart and a row down to ~0.83 still reads. A list whose lowest tile sits above this had room
# for another row: that's its end, no drags needed (3 stale drags on a short list cost ~10s). The iPhone's rows sit
# the same (0.327, 0.492, 0.655, 0.82, measured 2026-11-05)
LAST_ROW_ABOVE = 0.6
MAX_SKIPS_IN_A_ROW = 5
# a new search typed over a scrolled list shows its results scrolled the same way, so the top rows are never read.
# Dragging back up isn't safe (one pull-down too many closes the Pokémon screen), and a tab switch doesn't reset a list
# with a search in it. start_search drags the slider on the right edge to the top instead (Android), or sorts by HP
# and then by Name again. Both keep the search. A run can start on a list an earlier run left scrolled, so the first
# search does it too
scrolled = True
at_end = False  # read_results read the list to its end (the iPhone shows no slider there)
LAST = {"q": None, "nothing": False}  # the search start_search last left in the bar (None: unknown, or cleared since)
SORT_BUTTON = (0.838, 0.937)  # the round sort button, bottom right


# ---------- dex numbers in a search ----------

def dex_ranges(ns):
    """{1, 2, 3, 7} -> ['1-3', '7']: the game's dex numbers and ranges, in order"""
    out = []
    for d in sorted(set(ns)):
        if out and d == out[-1][1] + 1:
            out[-1][1] = d
        else:
            out.append([d, d])
    return [str(a) if a == b else f"{a}-{b}" for a, b in out]


def dex_list(ns):
    """{1, 2, 3, 7} -> '1-3,7': the game's OR of dex numbers and ranges"""
    return ",".join(dex_ranges(ns))


def dex_outside(ns):
    """{255, 256, 257} -> '1-254,258-': every dex number but these, as ranges (a search has no 'not' over a comma
    list)"""
    out, start = [], 1
    for r in dex_ranges(ns):
        a, b = (int(x) for x in (r.split("-") if "-" in r else (r, r)))
        if a > start:
            out.append(str(start) if a - 1 == start else f"{start}-{a - 1}")
        start = b + 1
    return ",".join(out + [f"{start}-"])


def dex_numbers(s):
    """'14,22,29-33' (commas or new lines) -> {14, 22, 29, ..., 33}"""
    out = set()
    for part in s.replace("\n", ",").split(","):
        if part.strip():
            a, _, b = part.strip().partition("-")
            out |= set(range(int(a), int(b or a) + 1))
    return out


def dexes_of(q):
    """'&1-3,7&!galar' -> {1, 2, 3, 7}: the dex numbers a search is for (its first term of only digits, commas and
    dashes). None if it has none (&dynamax)"""
    for term in q.split("&"):
        if term and re.fullmatch(r"[\d,\-]+", term):
            return dex_numbers(term)
    return None


# ---------- walking a list ----------

def zoom_name(im, t):
    """read one tile's name again from a 3x crop under its CP: small names read better big ('od' -> '40 d')"""
    W, H = im.size
    cx, y = t[2], t[3]  # y: middle of the sprite; the name line is ~0.04 under it
    crop = im.crop((int((cx - 0.15) * W), int((y + 0.015) * H), int((cx + 0.15) * W), int((y + 0.07) * H)))
    crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS).save(ZOOM)
    got = [x[4] for x in ui.ocr_part(ZOOM) if re.search(r"\w", x[4])]
    return ui.tile_name(got[0]) if len(got) == 1 else None


def read_tiles(texts, path, odd=None):
    """the list's tiles with clean names. odd(name): names that don't look right get read again zoomed in"""
    out, im = [], None
    for n, c, x, y in ui.tiles(texts):
        n = ui.tile_name(n)
        if odd and odd(n):
            im = im or Image.open(path)
            z = zoom_name(im, (n, c, x, y))
            if z and not odd(z):
                log(f"  tile name {n!r} read again zoomed: {z!r}")
                n = z
        out.append((n, c, x, y))
    return out


def list_ended(ts):
    """these tiles leave room for another row: nothing more to scroll to"""
    return bool(ts) and max(t[3] for t in ts) < LAST_ROW_ABOVE


def list_emptied(ts, texts, done, expect):
    """no tile on the list, and none to scroll to: the game counts 0, or the walk visited all it counted. The last one
    tagged leaves an empty page, and the walk dragged it 3 times (iPhone, 2026-12-15: 6 s)"""
    return not ts and (count_read(texts)[0] == 0 or bool(expect) and done >= expect)


def walk_list(visit, limit=10 ** 9, stop=None, odd=None, passed=None, want=None, expect=None):
    """call visit(i, name, cp) on each tile of the open list once, top to bottom. visit returns True if the tile
    left the list (so it isn't counted as passed). Ends after END_AFTER_STALE scrolls with nothing new.
    stop(name): the list is past what's wanted. odd: see read_tiles. passed: {(name, CP): n} to pass over from the
    start. want(name, cp): False passes a tile over. expect: the game's count of the list: a list that looks done
    before that many were visited gets one more drag. -> True if the list ran out"""
    passed, seen = Counter(passed), set()  # seen: CPs. At the bottom the list bounces and OCR reads names differently
    stale, done, skips = 0, 0, 0
    dragged_at_end = False
    dragged, opened = False, 0  # a drag since the last visit, and the Pokémon those drags opened

    def on_list():
        """wait for the list. A drag can land as a tap and open a tile, and the page can come up a look late: the look
        right after the drag still saw the list, the next one the page (Shinx, Pixel 2026-12-26: /ivc stopped). So
        until the next visit, a page is backed out of. -> the look with the list"""
        nonlocal opened, dragged_at_end
        while True:
            seen = wait_for("list", *(("detail", "gym") if dragged else ()))
            if seen[0] == "list":
                return seen
            opened += 1
            if opened > MAX_OPENED:
                raise Stop(f"dragging down the list opened a Pokémon {opened} times")
            log("the scroll opened a Pokémon: backing out")
            back_to_list()
            base.proof("drag-opened", base.look()[0] == "list")
            dragged_at_end = False  # that drag moved nothing

    full = None  # started on the full Pokémon list (start_search's results), not a tag's list
    while done < limit:
        _, texts, path, bounds = on_list()
        if leave_multiselect(texts, bounds):  # a drag held too long at the list's end reads as a long press
            continue
        now_full = ui.full_list(texts)
        full = now_full if full is None else full
        if now_full and not full:  # a tag's list turned into the whole Pokémon list: it was closed
            raise Stop("left the tag's list (the full Pokémon list is showing)")
        ts = read_tiles(texts, path, odd)
        seen.update(t[1] for t in ts)
        here, pick = Counter(), None
        for i, (n, c, _, _) in enumerate(ts, 1):
            if want and not want(n, c):
                continue
            here[(n, c)] += 1
            if here[(n, c)] > passed[(n, c)]:
                pick = (i, n, c)
                break
        if list_emptied(ts, texts, done, expect):  # it may still be drawing after a page closed: look again first
            def relook():
                _, t, p, _ = on_list()
                return read_tiles(t, p, odd), t
            ts, texts = base.settle(relook, lambda r: bool(r[0]), timeout=1.5, gap=0.2)
            empty = list_emptied(ts, texts, done, expect)
            base.proof("empty-list", empty, f"{len(ts)} tiles, {done} of {expect} visited, no drag")
            if empty:
                log("end of list (it's empty)")
                return True
            continue
        if not pick and list_ended(ts):  # the list may still be drawing after a page closed: look again first
            # (Pixel 2026-11-22: 'end of list' after 15 of 156 Bagons on one read; a rerun went on from the 16th)
            def reread():
                _, t, p, _ = on_list()
                return read_tiles(t, p, odd)
            if not list_ended(base.settle(reread, lambda r: not list_ended(r), timeout=1.5, gap=0.2)):
                log("  more rows came in on a second look: the list hadn't ended")
                continue
            if not (expect and done < expect and not dragged_at_end):
                log("end of list (room for another row, none there)")
                return True
            # (Pixel 2026-11-26: 'end of list' at Fletchling, 102 of 402 walked, and 2 looks agreed)
            log(f"  the list looks done at {done} of {expect}: one drag to be sure")
            dragged_at_end = True
        if not pick:
            before = set(seen)
            global scrolled
            scrolled = True
            scroll(bounds, "drag")
            dragged, were = True, opened
            texts = on_list()[1]
            if opened > were:  # the drag landed as a tap and opened a tile: drag again
                continue
            stale = 0 if {t[1] for t in ui.tiles(texts)} - before else stale + 1
            dragged_at_end = dragged_at_end and stale > 0  # new tiles: a later end gets its own drag
            if stale >= END_AFTER_STALE:
                log("end of list")
                return True
            continue
        i, n, c = pick
        if stop and stop(n):
            log(f"  {n!r}: past what's wanted, done with this list")
            return
        dragged, opened = False, 0
        try:
            gone = visit(i, n, c)
            skips = stale = 0
        except (Skip, Lost) as e:
            if isinstance(e, Lost):
                base.recover(e, f"{n} CP{c}")
            else:
                keep_capture(f"skip-{n}")
                log(f"SKIP {n} CP{c}: {e}")
            gone = False
            skips += str(e) != GYM  # a row of gym defenders is nothing wrong
            if skips >= MAX_SKIPS_IN_A_ROW:
                raise Stop(f"{skips} skips in a row, something's off")
            back_to_list()
        if not gone:
            passed[(n, c)] += 1
        done += 1


def ball_white(path):
    """the map's Poké Ball white (0-255), or None if the Poké Ball isn't there. Judged against its own white half, so a
    map the game dims all over still reads (Pixel 2026-12-01 and 2026-10-29, a countdown at the top left: white 178
    and red (164, 53, 54) in place of 255 and (234, 81, 83); /gift, /hatch and /goplus stopped, 'couldn't get to the
    map'). A box over the map dims it too ('Enable Adventure Sync': white 153), but the box itself is bright: a dimmed
    map has nothing in its middle much brighter than the ball's white"""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    red = [im.getpixel((int(fx * W), int(0.916 * H))) for fx in (0.47, 0.5, 0.53)]
    white = [im.getpixel((int(fx * W), int(0.94 * H))) for fx in (0.47, 0.53)]  # the middle can be the gray button (Pixel)
    w = min(min(p) for p in white)
    if w <= 150 or any(max(p) - min(p) > 20 for p in white):  # a grey-white half, bright or dimmed
        return None
    if not all(r > 0.78 * w and g < 0.43 * w and b < 0.47 * w for r, g, b in red):
        return None
    if w > 225:  # full brightness: the map as it always was
        return w
    hist = im.convert("L").crop((0, int(0.1 * H), W, int(0.85 * H))).histogram()
    return w if sum(hist[w + 20:]) < 200 else None  # (dimmed maps: 0 pixels over it; a box: 150,000)


def pokeball(path):
    """the red-over-white Poké Ball at the bottom middle of the map, full brightness or dimmed (ball_white)"""
    return ball_white(path) is not None


def undim(path):
    """a dimmed map's screenshot brought back to full brightness (a copy next to it), for readers that go by colour
    (goplus's ball). Any other screen: path as it is"""
    w = ball_white(path)
    if w is None or w > 225:
        return path
    k = 255 / w
    out = os.path.splitext(path)[0] + "-undim.png"
    Image.open(path).convert("RGB").point(lambda v: min(255, round(v * k))).save(out)
    return out


def off_map():
    """a pull-down past the top of the list closes the Pokémon screen. From the map: Poké Ball, then POKÉMON.
    -> True if it tapped (it was on the map or the main menu)"""
    tapped = False
    for _ in range(2):
        path, bounds = ui.capture()
        texts = ui.ocr(path)
        if ui.main_menu(texts):
            t = next(t for t in texts if ui.is_word(t[4], "POKMON"))
            fx, fy = t[0] + t[2] / 2, t[1] + 0.055  # the round button under the label
        elif len(ui.below_banners(texts)) <= 16 and pokeball(path):  # the map (an event's raid and Rocket timers add to its text: 11 seen)
            fx, fy = 0.5, 0.928
        else:
            return tapped
        log("on the map / main menu: opening the Pokémon list")
        click(fx + random.uniform(-0.01, 0.01), fy + random.uniform(-0.005, 0.005), bounds)
        time.sleep(1.5)
        tapped = True
    return tapped


click = base.click  # a tap at a spot (not a named button): moved to run.py, every skill's taps share it


def leave_multiselect(texts, bounds):
    """a tap read as a long press puts the list in multi-select ('SELECT ALL', X top left), which hides the count.
    Tap the X. True if it was on."""
    sel = next((t for t in texts if t[1] > 0.7 and re.fullmatch(r"SELECT\s*\(\d+\)", t[4].strip().upper())), None)
    if sel:  # Android: a 'SELECT (1)' button near the bottom, with a round X under it
        log("the list went into multi-select: leaving it")
        click(0.5, sel[1] + sel[3] / 2 + 0.077, bounds)
        time.sleep(0.6)
        return True
    # 'TAG (1)' and 'TRANSFER (1)' at the bottom, X top left. A search that finds the whole storage has no SELECT
    # ALL, so they're the only sign. A tap at the bottom middle (the list's round X) then lands on TRANSFER
    picked = any(t[1] > 0.7 and re.fullmatch(r"(?:TAG|TRANSFER)\s*\(\d[\d,]*\)\W?", t[4].strip().upper()) for t in texts)
    if not picked and not any(t[1] < 0.15 and ui.is_word(t[4], "SELECT ALL") for t in texts):
        return False
    x = next((t for t in texts if t[1] < 0.15 and t[4].strip() in ("X", "x", "×")), None)
    log("the list went into multi-select: leaving it")
    click(x[0] + x[2] / 2 if x else 0.11, x[1] + x[3] / 2 if x else 0.12, bounds)
    time.sleep(0.6)
    return True


def bar_y(android):
    """the search bar's middle on that phone (/trade drives both from one process, so it can't use BAR_Y)"""
    return 0.183 if android else 0.200


BAR_Y = bar_y(ui.ANDROID)  # the search bar's middle, its (x) and < too. The iPhone's tabs and bar sit lower
# than the Pixel's (0.200 to 0.178). With 0.183 on both, a tap on the iPhone's (x) hit the EGGS tab over it or nothing,
# and the search went out to the map and back (2026-12-15: 2 of 6 taps, 15 s each; 0.180-0.182 missed, 0.183+ didn't)
BAR_GAP = 0.7  # two taps on the bar closer than this act as a double-tap
RESUME_DEAF = 40  # s: the Pixel's game, brought back after the phone was locked, drops taps for 7-25 s (2026-11-19)
POLL = 0.0  # between looks while waiting for the screen: a look itself takes ~0.35 s, and waiting more saved nothing (Android, 2026-10-23)


def whole_count(texts):
    """the POKÉMON tab's count of the whole list is up ('7816/7825'): no search holds it. The EGGS tab's '11/12' is
    always up and isn't it: x_button took it for the list being back, also on the Eggs tab (iPhone, 2026-12-15)"""
    return any(t[1] < 0.15 and (m := re.fullmatch(r"[\d,]+\s*/\s*([\d,]+)", t[4].strip()))
               and len(re.sub(r"\D", "", m[1])) >= 3 for t in texts)  # (storage starts at 300, eggs end at 12)


def empty_bar(texts):
    """after the (x) clears it, the bar shows only the magnifier, or nothing past the < (no 'Search' word)"""
    bar = [t[4].strip() for t in texts if 0.15 < t[1] < 0.2]
    whole = whole_count(texts)  # 'POKÉMON 7816/7825'
    return bool(bar) and all(b in ("Q", "9", "<", "‹", "< Q", "‹ Q", "< 9", "‹ 9") for b in bar) and (whole or "Q" in bar)


def bare_pill(texts, path):
    """an empty bar OCR reads nothing in (not even the magnifier): the POKÉMON count up top, no words in the bar
    row, and the bar's pale green pill there (iPhone 2026-10-28)"""
    if any(0.15 < t[1] < 0.2 for t in texts):
        return False
    if not whole_count(texts):
        return False
    im = Image.open(path).convert("RGB")
    w, h = im.size
    pts = [im.getpixel((int(w * fx), int(h * fy))) for fx in (0.3, 0.4, 0.5, 0.6, 0.7) for fy in (0.177, 0.188)]
    return all(200 < r < 235 and 215 < g < 245 and 195 < b < 228 and g > r + 5 and g > b + 10 for r, g, b in pts)


def open_panel(bounds):
    """tap the search bar. True if the panel opened with an empty bar"""
    click(random.uniform(0.35, 0.55), BAR_Y + random.uniform(-0.003, 0.003), bounds, gap=BAR_GAP)
    for _ in range(10 if ui.ANDROID else 5):  # Android's keyboard can take over 1.5s to come up
        time.sleep(POLL)
        got, texts = panel_text()
        if ui.search_panel(texts):
            return not got
    base.tap_missed("search bar")
    return False


def leave_panel(texts, bounds):
    """a stop mid-search can leave the search panel open: close it. True if it was open"""
    if not ui.search_panel(texts):
        return False
    box = ui.search_box(texts)
    if box and ui.search_text(box):
        close_panel(bounds)  # the (x) empties the bar and closes it
    else:  # an empty bar has no (x): the < back arrow
        click(0.10, 0.176 if ui.ANDROID else BAR_Y, bounds)  # (on the bar's line: 0.155 misses it on the Pixel, 0.176 on the iPhone)
        time.sleep(1.2)
    return True


def to_search_list():
    """the full Pokémon list with its search bar: Tags tab, then the POKÉMON tab (switching tabs puts the list back at the top)"""
    LAST["q"] = None
    path, bounds = ui.capture()
    texts = ui.ocr(path)
    if not ui.ANDROID and ui.search_panel(texts):
        box = ui.search_box(texts)
        if not (box and ui.search_text(box)):  # open and empty (home.trainer leaves it so): ready to type. Its < then
            log("  the search panel is up and empty: typing there")  # POKÉMON cost 24 s (2026-11-05), see pokemon_tab
            return
    leave_panel(texts, bounds)
    if base.look()[0] == "tags":  # cut off with the tag sheet open
        if any(base.tick_tags().values()):
            base.tags_done()  # (a Remote Trade tag asks first: a plain go(DONE) stopped on that box, Pixel 2026-11-21)
        else:  # ticks may be half changed (IVC off, the next tag not on yet): DONE would save that, the X saves nothing
            log("  left on the tag sheet with nothing ticked: out by its X, that Pokémon stays as it was")
            base.cancel_tags()
        screen, texts, _, bounds = base.look()
        if screen == "list":  # (a multi-select's sheet: back on that list, still in multi-select)
            leave_multiselect(texts, bounds)
    if base.look()[0] in ("detail", "menu", "appraisal", "gym"):  # left on a Pokémon (a stop mid-visit): back out first
        back_to_list()
    off_map()
    screen, texts, _, _ = base.look()
    if not scrolled and screen == "list" and ui.full_list(texts) and bar_seen():
        log("  the full list, still at the top: no tab switch")  # (start_search clears what's in the bar)
        return
    for _ in range(3):
        base.to_tags_tab()
        time.sleep(0.8)  # a tab tap during the tab animation gets ignored
        if wait_for("list", "tag-tab")[0] == "tag-tab":  # POKÉMON only ever on the Tags tab: on the list it's REFUSED
            if ui.ANDROID:  # (not seen on the Pixel: its own recovery stays)
                go("POKMON", "list")
            else:
                tab = pokemon_tab()
                if tab == "panel":
                    break
                if tab is None:  # still the Tags tab, or between tabs: no bar to wait for
                    log("  POKÉMON didn't open: the Tags tab again")
                    continue
        if bar_seen():
            break
        log("  no search bar yet: back to the Tags tab, POKÉMON again")
    else:
        keep_capture("nosearch")
        raise Stop("no search bar on the Pokémon list")


def pokemon_tab():
    """Tags tab -> POKÉMON. -> "list", "panel" or None (didn't land). The iPhone has opened it with the search panel
    up (empty bar, the tag shortcuts, no keyboard) every time once a run left the panel open, and its < goes back to
    the Tags tab (2026-10-27). An empty panel is where a search gets typed anyway: leave it up"""
    for attempt in range(3):
        if attempt:
            log("  tap POKMON didn't land, again")
            if ui.classify(texts) != "tag-tab":
                return None
        tap("POKMON")
        for _ in range(16):
            time.sleep(0.25)
            got, texts = panel_text()
            if ui.search_panel(texts) and not got:
                log("  the POKÉMON tab opened with the search panel up: typing there")
                return "panel"
            if ui.classify(texts) == "list":
                return "list"
        if ui.classify(texts) == "tag-tab":
            base.tap_missed("POKEMON tab")
    return None


def bar_seen():
    """the list's search bar, read over ~1s: OCR now and then misses it on one look"""
    for _ in range(4):
        _, texts, path, _ = wait_for("list")
        if ui.search_box(texts) or empty_bar(texts) or bare_pill(texts, path):
            return True
        time.sleep(0.25)
    return False


def search_screen():
    """after a search the list can be short (no 'Search' word, under 6 CPs): any screen with the typed query on top"""
    for _ in range(40):
        path, bounds = ui.capture()
        texts = ui.ocr(path)
        box = ui.search_box(texts)
        if box is not None and ui.search_text(box).strip().upper() not in ("", "SEARCH"):
            return texts, bounds
        time.sleep(0.15)
    keep_capture("search")
    raise Stop("typed query never showed in the search bar")


def amp_as_8(got, want):
    """OCR reads a '&' right after a digit as an 8 ('4&3' as '483'), a 0 after letters as an o ('countcandyo-') and
    an l as a 1 or | ('countcandyx1360-'): put back what the query has there"""
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, got, want, autojunk=False).get_opcodes():
        swap = op == "replace" and i2 - i1 == j2 - j1 and (set(got[i1:i2]), set(want[j1:j2])) in (
            ({"8"}, {"&"}), ({"o"}, {"0"}), ({"1"}, {"l"}), ({"|"}, {"l"}))
        out.append(want[j1:j2] if swap else got[i1:i2])
    out = "".join(out)
    if len(out) == len(want):  # 'xl1' read as 'x11': difflib pairs the wrong 1s, so put the l back by position
        out = "".join(w if w == "l" and c in "1|" else c for c, w in zip(out, want))
    return out


def amp(q):
    """q as it gets typed: ending in '&'. While the last term is still open, the game shows autocomplete chips under
    the bar, and they hide the top row's CPs (/pvpc's fallen-out step read 36 of 41 tiles with no CP, so an old
    Corsola never fell, 2026-11-28). An AND with nothing after it changes nothing. Every typed search goes through
    this, and so does every check of what the bar holds"""
    return q if not q or q.endswith("&") else q + "&"


def last_is(q):
    """the bar holds q, typed by start_search (LAST keeps it as typed: amp(q))"""
    return bool(q) and LAST.get("q") == amp(q)


def same_query(got, want):
    """OCR of the search bar vs what was typed. OCR can drop or swap a symbol, but a leftover old query makes it much longer."""
    want = re.sub(r"\s", "", want).lower()  # (OCR drops the spaces in '@focus blast')
    a0 = re.sub(r"\s", "", got or "").lower()
    a0 = re.sub(r"^[•·…]+", "", a0)  # a long search's cut-off start can read as a bullet ('• defense&4attack...')
    cut = a0[1:] if len(want) > 22 else a0  # a long search's end cut by the bar's left edge: its 1st letter half shows
    # ('…982-983,...' read ',82-983,...': Pixel, CyrillJan's #GIV&...&1019 walk, 2026-11-24)
    for a in (a0, a0[1:] if a0[:1] in ("9", "q", "0") else a0, cut):  # the magnifier read as a 9 or 0, or glued on ('qlucky&203-...')
        ends = [want]
        if len(want) > 22 and 12 <= len(a) < len(want):  # a long search doesn't fit in the bar: only its end shows
            ends = [want[-len(a):], want[:len(a)]]  # (Android shows its start once Return is pressed)
        for b in ends:
            r = amp_as_8(a, b)  # (fixed up against this b only: the end's fix-ups would spoil the start's)
            if difflib.SequenceMatcher(None, r, b).ratio() >= 0.8 and abs(len(r) - len(b)) <= 2 \
                    and re.sub(r"\D", "", r) == re.sub(r"\D", "", b):  # symbols can misread, dex numbers can't
                return True
    return False


def x_button(bounds):
    """the (x) at the right end of a typed search bar empties it (much quicker than closing the list).
    Then a tap on the bar opens the panel. True if it's open and empty."""
    click(0.905 + random.uniform(-0.006, 0.006), BAR_Y + random.uniform(-0.003, 0.003), bounds, gap=BAR_GAP)
    for _ in range(12):  # the whole list reloads: a tap on the bar before it's back gets ignored
        time.sleep(POLL)
        texts = ui.ocr(ui.capture()[0])
        if whole_count(texts):
            break  # 'POKÉMON 7816/7825' is back
    if ui.gps_banner():
        base.proof("clear-count", whole_count(texts), "the whole list's count read under the GPS banner")
    for n in range(2):
        up = open_panel(bounds)
        base.proof("bar-tap", up and n == 0, "the first tap on the bar opened the panel")
        if up:
            return True
    return False


def clear_search():
    """typing only lands in an empty search bar, and the game empties it when the Pokémon screen reopens:
    close it with the X at the bottom, then Poké Ball -> POKÉMON"""
    global scrolled
    LAST["q"] = None
    want = ("list", "tag-tab", "detail", "menu", "appraisal", "gym")
    t0, tries = time.time(), 0
    while tries < 3:
        tries += 1
        screen, texts, path, bounds = base.look()
        if leave_multiselect(texts, bounds):
            continue
        if base.popups.over_any(texts) and base.popups.clear(texts, bounds):  # over the list, it eats the X's tap
            continue
        if ui.profile_tabs(texts):  # the Friends tab mid-run (a tap on a friend's banner): its X, then the list
            log("  on the profile: closing it")
            base.tap_x(bounds)
            time.sleep(1.5)
            off_map()
            scrolled = False  # opened from the map: at the top
            continue
        if ui.search_panel(texts):  # left open: a Return that didn't take
            box = ui.search_box(texts)
            if not (box and ui.search_text(box)):
                return "panel"  # open and empty: ready to type
            close_panel(bounds)
            screen = None
        try:
            if screen not in want:  # the first look is enough when it's already one of them
                screen, texts, path, bounds = wait_for(*want, timeout=6)
        except Stop:
            # a box (a friend card) came up as the bottom X closed the list, so off_map saw no map; wait_for closed
            # the box and was left on the map (Pixel, 2026-11-11)
            if off_map():
                scrolled = False  # opened from the map: at the top
                continue
            if not ui.ANDROID:
                raise
            for _ in range(4):  # a panel that took its time to open
                got, texts = panel_text()
                if ui.search_panel(texts):
                    break
                time.sleep(0.5)
            else:
                raise
            if not got:
                return "panel"
            continue
        if screen == "list" and ui.search_box(texts) and not ui.search_text(ui.search_box(texts)):
            return "list"
        if screen == "list" and ui.search_box(texts) and x_button(bounds):
            return "panel"
        # an empty bar OCR reads nothing in, not even the < (Pixel 2026-11-19: 'couldn't get an empty search bar' twice)
        if screen == "list" and (empty_bar(texts) or bare_pill(texts, path)):
            if open_panel(bounds):
                return "panel"
            if time.time() - t0 < RESUME_DEAF:  # the game just brought back drops taps: the bar again, never the X
                log("  the bar's tap didn't open the panel: again")
                tries -= 1
                continue
        if screen not in ("list", "tag-tab"):
            back_to_list()
            screen, texts, _, bounds = wait_for("list", "tag-tab")
        _, texts, _, bounds = base.look()  # the round X is where TRANSFER (n) sits in multi-select: look again first
        if leave_multiselect(texts, bounds):
            continue
        click(0.5 + random.uniform(-0.01, 0.01), 0.93 + random.uniform(-0.004, 0.004), bounds)
        time.sleep(1.6)
        off_map()
    # the last try's tap (or its off_map) may have just reopened the list with an empty bar: look before giving up
    # (iPhone 2026-11-19: stopped on the list's empty bar, reopened from the main menu 2 s before)
    try:
        screen, texts, path, bounds = wait_for("list", timeout=4, capture=False)
    except Stop:
        screen = None
    if screen == "list" and ui.search_box(texts) and not ui.search_text(ui.search_box(texts)):
        return "list"
    keep_capture("clear")
    raise Stop("couldn't get an empty search bar")


def result_count(texts, sharp=True):
    """the 'Q (7)' under the POKÉMON tab after a search. Nothing above the tabs counts: the iPhone's status bar shows
    the battery as '(100)' on the clock's line (2026-11-19: read as 100 results when the game said 0). A screen with
    no tabs (the trade picker): nothing on the clock's line. sharp: a count box that shows but won't read is read
    again off one new 3x look (iPhone 2026-12-02: 'Q (78)' read as '(8L)%' 16 looks running, and leftovers stopped
    on 'didn't come back with a count'; at 3x it read 'Q (78)'). sharp=False: from the texts alone"""
    n, garbled = count_read(texts)
    if n is None and garbled and sharp:
        n, _ = count_read(ui.ocr(ui.sharp()))
    return n


def count_read(texts):
    """result_count from the texts alone -> (count or None, whether a box in the count's spot has a bracket
    but didn't read as a count)"""
    tabs = [t[1] for t in (ui.tab(texts, w) for w in ("POKMON", "EGGS", "TAGS")) if t]
    clock = [t[1] for t in texts if t[1] < 0.1 and re.match(r"\d{1,2}:\d{2}\b", t[4].strip())]
    garbled = False
    for t in texts:
        if t[1] >= 0.15 or (tabs and t[1] < min(tabs)) or any(abs(t[1] - c) < 0.012 for c in clock):
            continue
        m = re.match(r"[Q9a]?[,.]?\s*\((\d[\d,]*|O)\)", t[4])  # the Q icon can read as 9 or a (Pixel 2026-11-21:
        # 'a (O)', and /trade stopped on 'the search bar doesn't show'), with a comma after it (iPhone 2026-11-27:
        # '9, (74)', and cleantrades stopped on 'didn't come back with a count'), and (0) as (O)
        if m:
            if m.group(1) == "O":  # trust it only with no tiles: a misread (8) must never skip a search
                if ui.tiles(texts):
                    return None, True
                return 0, False
            return int(m.group(1).replace(",", "")), False
        if "(" in t[4] or ")" in t[4]:
            garbled = True
    return None, garbled


def bar_read(texts):
    """the search bar's text, no spaces. OCR can split a long query in two boxes on the bar's line ('483*,' +
    '4*&shadow'): join them. The bar's (x) can be a box of its own on that line too ('...977&' + '(×)', iPhone
    2026-12-16: /pvpc stopped with the search typed right): not text"""
    box = ui.search_box(texts)
    if not box:
        return ""
    rest = sorted((t for t in texts if t is not box and t[0] > box[0] and abs(t[1] - box[1]) < 0.01), key=lambda t: t[0])
    return re.sub(r"\s", "", ui.search_text(box) + "".join(ui.no_bar_x(t) for t in rest))


def panel_text(quick=False):
    """quick: no waiting for the looks' pace (for a loop that goes by the clock, not by how many looks it took)"""
    if quick:
        ui.last_look = None
    path, bounds = ui.capture()
    texts = ui.ocr(path)
    SHOT[:] = [path, texts, bounds]
    return bar_read(texts), texts


SHOT = [None, None, None]  # panel_text's last look (path, texts, bounds): the one that saw the panel close is the
# results' first look


def bar_shows(got, q):
    """same_query, and a second look: the normal-size picture loses small symbols ('!', '&'), so read the bar off a
    3x look (ui.sharp)"""
    if same_query(got, q):
        return True
    if not ui.near_len(got, q):
        return False
    box = ui.search_box(ui.ocr(ui.sharp()))
    return bool(box) and same_query(ui.search_text(box), q)


BAR_TRIES = 3  # A's sent to the bar before tapping it again: when it takes keys at all, it takes the 1st or 2nd


def bar_ready():
    """iPhone: the panel can be up with the bar not yet taking keys, and then a whole search is lost. Send an A until
    one shows, then take it off. (It also wakes up the Shift: the first shifted keys after a tap lose it, '#IVC' ->
    '3iVC'.) False if none showed"""
    for i in range(BAR_TRIES):
        type_text("A")
        got, _ = panel_text(quick=True)
        if got:
            for _ in range(max(1, got.upper().count("A"))):
                key("delete")
            if panel_text(quick=True)[0]:  # a late A from an earlier try: it would end up in front of the search
                key("a", cmd=True)
                key("delete")
            return True
    key("a", cmd=True)  # (an A that only showed after the last look)
    key("delete")
    return False


def stray_a(got, q):
    """the bar reads 'Apikachu', wanted 'pikachu': a late A from bar_ready. same_query lets one extra letter through,
    and that search finds nothing"""
    a, b = (re.sub(r"\s", "", x).lower() for x in (got, q))
    return a == "a" + b


LOST_KEY_WAIT = 1.5  # seconds a bar can sit one or two keys short before they count as lost


def lost_tail(got, q):
    """iPhone: the last key of a search can get lost, and typing it all again loses it again ('150' stays '15', with the
    list already showing dex 15, 2026-11-06). -> the one or two digits the bar is short of q, or ''.
    Digits only: OCR can drop a last '*', and one more typed would pass the bar's checks ('4**' reads as '4*')"""
    tail = q[len(got):]
    return tail if got and len(tail) in (1, 2) and tail.isdigit() and q.lower().startswith(got.lower()) else ""


def late_keys(q, check):
    """a try's keys can land late, after it gave up: typing again on top made '888&!shadow888&!shadow' (2026-11-18,
    '6&!shadow' three times running on the Pixel). One look before typing again: True if q is there (done), else the
    bar gets emptied"""
    got, _ = panel_text(quick=not ui.ANDROID)
    if got and check(got, q) and not stray_a(got, q):
        log(f"  {q!r} landed late: no typing again")
        return True
    if got:
        key("a", cmd=True)
        key("delete")
    return False


def type_into_panel(q, bounds, check=None):
    """the panel doesn't always put the cursor in the bar, and a tap on the bar doesn't always either.
    Tap the bar, type, wait for the letters to show. False if they come out wrong (the caller starts over).
    check(got, q): does the bar's read show q (default bar_shows). q gets its '&' (amp)"""
    check = check or bar_shows
    q = amp(q)
    deaf, shut = 0, False
    for attempt in range(4):
        if attempt:  # the tap that opened the panel already put the cursor in the bar: a 2nd tap can lose it
            if deaf >= 2:  # iPhone: the panel can be open with no cursor in its bar, Mirroring in front and all. One tap
                # mostly puts it there (2026-12-31), but once 12 taps didn't and /trade stopped (2026-12-21)
                shut = leave_panel(SHOT[1], bounds)  # (bar_ready just looked)
            click(random.uniform(0.35, 0.55), BAR_Y + random.uniform(-0.003, 0.003), bounds, gap=BAR_GAP)
            time.sleep(0.3)
            if late_keys(q, check):
                return True
        if ui.ANDROID:  # adb's input text never loses keys or a shift
            time.sleep(0.4)
        elif not bar_ready():
            deaf += 1
            if attempt:
                base.tap_missed("search bar")
            log("  the bar isn't taking keys: " + ("tapping it" if deaf < 2 else "closing the panel and opening it again"))
            continue
        if shut:
            base.proof("deaf-bar", True, "the bar took keys once the panel was closed and opened again")
        type_text(q)
        got, t0, mended = "", time.time(), False
        while time.time() - t0 < 5.6:
            got, texts = panel_text(quick=not ui.ANDROID)
            if got and check(got, q):
                if stray_a(got, q):
                    log(f"search bar says {got!r}, wanted {q!r}: a stray A")
                    return False
                return True
            if not ui.ANDROID and not mended and time.time() - t0 > LOST_KEY_WAIT and lost_tail(got, q):
                log(f"  search bar says {got!r}, wanted {q!r}: typing the lost end")
                type_text(lost_tail(got, q))
                mended = True
                continue
            late = time.time() - t0 < 2.8
            short = len(got) < len(q)  # the keys can land late, and a misread '!' stops the read matching q's start
            if got and not (short and (late or q.lower().startswith(re.sub(r"\s", "", got).lower()))):
                break
            if not got and not late:
                base.tap_missed("search bar")
                log("  nothing showed in the search bar after typing: again")
                break  # nothing landed: tap and type again
        if got:
            log(f"search bar says {got!r}, wanted {q!r}")
            return False
    return False


def nudge_bar(q):
    """a search typed too fast can land with the bar right and the results blank: the game never ran it. One more key
    and a delete make it run again, once the caller commits (Return, or the friend box's OK). The bar is focused and
    q is what it holds. iPhone: a lost A would let the delete eat q's end, so the A has to show first. A search too
    long for the bar hides its end under the clear X: there the A shows by the text sliding left. If neither shows,
    one more A; if that doesn't show either, the bar gets emptied (the caller types it whole) -> False"""
    if ui.ANDROID:  # adb's input text never loses keys
        ui.android.shell("input keyevent KEYCODE_MOVE_END")
        type_text("A")
        key("delete")
        return True
    plain = lambda s: re.sub(r"[il1|]", "l", re.sub(r"[^a-z0-9|]", "", s.lower()))  # (OCR garbles & and !)
    whole_q = plain(q)

    def shown(texts):
        """the line showing the middle of q, cut off at the bar's left edge -> its start, plain"""
        lines = [plain(t[4]) for t in texts]
        return next((p for p in lines if len(p) >= 16 and p[:8] in whole_q and not whole_q.startswith(p[:8])), None)

    def a_after(texts):
        """how many A's follow q's end in the bar, or None when no box shows q's end. The game's grey autocomplete
        sits after the typed text, a space between ('raid& RAZZ BERRY', and with the A 'raid&A AZZ BERRY', which
        looks like AA on the phone: iPhone 2026-12-07): only the part before that space counts"""
        w = whole_q[-6:]
        for t in texts:
            raw = t[4]
            ends = [i for i in range(1, len(raw) + 1) if plain(raw[:i]).endswith(w)]
            if ends:
                rest = re.sub(r"^[&8]", "", raw[ends[-1]:])  # (q's own last '&', which OCR can read as 8)
                return len(re.match(r"[Aa]*", rest if rest[:1].strip() else "").group())
        return None

    key("right", cmd=True)
    time.sleep(0.2)
    before = shown(panel_text(quick=True)[1])
    for typed in (1, 2):  # the bar can sit up and not take keys after the tap that opened it (iPhone 2026-12-07:
        type_text("A")  # nine looks in 2 s, no A). One more A rather than emptying it and typing q whole (~10 s)
        end = time.time() + (1.2 if typed == 1 else 2.0)
        while time.time() < end:
            texts = panel_text(quick=True)[1]
            n, now = a_after(texts), shown(texts)
            slid = before and now and not now.startswith(before[:8]) and any(now.startswith(before[k:k + 8]) for k in range(1, 5))
            if n or (n is None and slid):
                for _ in range(min(n or 1, typed)):
                    key("delete")
                time.sleep(0.1)
                if typed > 1 or os.environ.get("POGO_PROVE") == "nudge-a":  # a late 1st A could still land
                    left = a_after(panel_text(quick=True)[1])
                    if left:
                        for _ in range(min(left, typed)):
                            key("delete")
                        left = a_after(panel_text(quick=True)[1])
                    base.proof("nudge-a", left == 0 or (left is None and slid), f"{q[-12:]!r}, {typed} A typed")
                return True
        if typed == 1:
            log(f"  the A didn't show after {q!r}: one more A")
    log(f"  the A didn't show after {q!r}: emptying the bar")
    key("a", cmd=True)
    key("delete")
    return False


def reopen_and_nudge(q, bounds):
    """tap the filled bar and nudge it (nudge_bar): the caller presses Return. q None: whatever the bar holds.
    False: the panel is shut again and the caller types the search whole"""
    for attempt in range(2):  # the iPhone drops a bar tap now and then
        click(0.45, BAR_Y + random.uniform(-0.003, 0.003), bounds, gap=BAR_GAP)
        for _ in range(10):
            time.sleep(POLL)
            got, texts = panel_text()
            if ui.search_panel(texts) or "FAVORITE" in ui.Words(texts):  # (FAVORITE: the trade picker's panel)
                if got and nudge_bar(q or got):
                    return True
                leave_panel(panel_text()[1], bounds)
                return False
        base.tap_missed("search bar")
    log("  the tap on the search bar didn't open it")
    return False


def rerun_blank(q, bounds, check=None):
    """blank results: nudge the bar and press Return -> the texts after it, or None (the caller types it whole).
    check(got, q): does the bar still show q"""
    log(f"  {q or 'the search'}: nothing on the list: an A and a delete to make sure the game ran it")
    if not reopen_and_nudge(q, bounds):
        return None
    key("return")
    for _ in base.tries(30, 0.02):
        got, texts = panel_text(quick=not ui.ANDROID)
        if not ui.search_panel(texts) and ui.classify(texts) == "list":
            return texts if not check or check(got, q) else None
    log("the panel didn't close after Return")
    return None


BLANK_WAIT = 1.5  # seconds the tiles get to show under a count: a look right after Return can beat them to the screen


def settle_list(path, texts):
    """after a search: tiles, or a blank list? -> (blank, path, texts). A (0) goes at once. Anything but a list isn't blank"""
    end = time.time() + BLANK_WAIT
    while True:
        if ui.tiles(texts) or ui.tile_cps(texts) or ui.search_panel(texts) or ui.classify(texts) != "list":
            return False, path, texts
        if result_count(texts) == 0 or time.time() > end:
            return True, path, texts
        time.sleep(0.2)
        path = ui.capture()[0]
        texts = ui.ocr(path)


def unblank(q, bounds):
    """Return was just pressed on a search with no check of its own (savedsearch.append). False: it needs typing again"""
    for _ in base.tries(30, 0.02):
        path = ui.capture()[0]
        texts = ui.ocr(path)
        if not ui.search_panel(texts) and ui.classify(texts) == "list":
            break
    else:
        return True  # (the caller's count read says what's wrong)
    return not settle_list(path, texts)[0] or rerun_blank(q, bounds) is not None


def close_panel(bounds):
    """the panel's (x) empties the bar and closes the panel"""
    LAST["q"] = None
    click(0.905 + random.uniform(-0.006, 0.006), BAR_Y + random.uniform(-0.003, 0.003), bounds, gap=BAR_GAP)
    time.sleep(1.2)


def hp_bar(im, t):
    """the coloured HP bar right under a tile's name"""
    W, H = im.size
    cx = t[0] + t[2] / 2
    for dy in (0.004, 0.007, 0.010, 0.013):
        px = [im.getpixel((int((cx + dx) * W), int((t[1] + t[3] + dy) * H))) for dx in (-0.03, 0, 0.03)]
        if all(max(p) - min(p) > 50 and max(p) > 150 for p in px):
            return True
    return False


def top_row(path, texts):
    """a chip row ('#Luckydex +') can hide the top row's CPs under the search bar: read those names off their HP bars.
    Only on the first screen, so a row that scrolled up under the bar isn't counted twice."""
    cps = ui.tile_cps(texts)
    first_cp = min((c[1] for c in cps), default=1.0)
    head = max((t[1] + t[3] for t in texts if t[1] < 0.35 and (ui.is_word(t[4], "SHOW EVOLUTIONARY LINE") or ui.search_box([t]))), default=0.2)
    im = Image.open(path).convert("RGB")
    out = []
    for t in texts:
        if head < t[1] < first_cp + 0.05 and t not in cps and hp_bar(im, t):
            if not any(0 < t[1] - c[1] < 0.13 and abs((t[0] + t[2] / 2) - (c[0] + c[2] / 2)) < 0.1 for c in cps):
                out.append((ui.tile_name(t[4]), 0))
    return out


def small_scroll(bounds):
    """down the list about a row and a half (a row is 0.164 of the screen), so every tile is read on two screens:
    only 3 to 4 rows read whole (the bottom one's names hide under the buttons), and twins (same name and CP) count
    as two only when one screen shows both"""
    global scrolled
    scrolled = True
    front()
    # The Pixel moves ~7.7 rows per screen of drag, give or take half a row. 4* (178 tiles), 2026-11-17: 0.17-0.19
    # and a 0.7-0.9 s wait took 164 s, 45 swipes; 0.2-0.22 and LIST_SETTLE 54-59 s and 178 every time. 0.27-0.29 (2
    # rows) lost twins (176, 178), 0.38-0.42 skipped rows (168). The list barely drifts after the drag (0.1 row in
    # 1.2 s). The iPhone (pikachu, 265 tiles, 2026-11-18): from 0.6-0.7, 0.2-0.25 and a 0.7-0.9 s wait took 100 s,
    # 50 swipes; from 0.75-0.8, 0.3 and 0.2 s 53 s, 40 swipes, 265 every time and no more names read differently
    # than two old runs differ
    fx, fy = random.uniform(0.3, 0.7), random.uniform(0.75, 0.8)
    x, y = base.to_points(fx, fy, bounds)
    dist = bounds[3] * (random.uniform(0.2, 0.22) if ui.ANDROID else random.uniform(0.29, 0.31))
    ms = 500  # (the Pixel's motionevent drag has its own pace)
    ui.sh(ui.HELPER, "drag", f"{x:.1f}", f"{y:.1f}", f"{x + random.uniform(-6, 6):.1f}", f"{y - dist:.1f}", str(ms))
    time.sleep(base.LIST_SETTLE if ui.ANDROID else 0.15)


def nameless(texts):
    """a CP with no name read under it: OCR misses a one-letter name ('f'). -> [('', cp)], folded into the
    full name later if another screen reads it. Not the bottom row, where the buttons cover names"""
    out = []
    for c in ui.tile_cps(texts):
        if c[1] < 0.75 and not any(ui.under(t, c) for t in texts):
            out.append(("", int(re.sub(r"\D", "", c[4]))))
    return out


def merge_cutoffs(most, sightings, together=()):
    """a name read while half hidden (under the X button or the edge) comes out short: 'Cha' for 'Charmander',
    '96' for '96 AD'. Same CP and the start of a longer name: fold it into the longer one.
    together: pairs seen side by side on one screen, two Pokémon ('93 H' and '93 HP', both CP2191)"""
    squash = lambda n: re.sub(r"\s", "", n)
    for k in sorted(most, key=lambda k: sightings[k]):  # a space read or not ('82 ha f', '82 haf'): one name
        same = [o for o in most if o != k and o[1] == k[1] and squash(o[0]) == squash(k[0]) and frozenset((k, o)) not in together]
        if k[1] and same:
            o = max(same, key=lambda o: sightings[o])
            most[o] = max(most[o], most[k])
            sightings[o] += sightings[k]
            del most[k]
    for k in sorted(most, key=lambda k: len(k[0])):
        if not k[1]:  # no CP (read off its HP bar, top_row): '93 H' and '93 HP ATK' are two Pokémon
            continue
        longer = [o for o in most if o != k and o[1] == k[1] and len(o[0]) > len(k[0]) and o[0].startswith(k[0])
                  and frozenset((k, o)) not in together]
        if longer:
            o = max(longer, key=lambda o: sightings[o])
            most[o] = max(most[o], most[k])
            sightings[o] += sightings[k]
            del most[k]
    # one tile read two ways on two screens: '98 HD PsyS*Y' and '98 HD Psys*W', both CP2975 (raidteam, 2026-11-18,
    # then 'not found' and a walk to the list's end looking for the 2nd). Never side by side: one Pokémon
    for k in sorted(most, key=lambda k: sightings[k]):
        if not k[1] or most[k] > 1:
            continue
        like = [o for o in most if o != k and o[1] == k[1] and looks_same(o[0], k[0]) and frozenset((k, o)) not in together]
        if like:
            o = max(like, key=lambda o: sightings[o])
            sightings[o] += sightings[k]
            del most[k]


def screen_rows(cps, tiles):
    """one screen's rows, top down: [{column: (cp, name)}]. cps: (x middle, y, cp), tiles: as ui.tiles"""
    column = lambda x: 0 if x < 0.33 else 1 if x < 0.66 else 2
    rows = []
    for x, y, cp in sorted(cps, key=lambda c: c[1]):
        name = next((ui.tile_name(t[0]) for t in tiles if t[1] == cp and column(t[2]) == column(x) and 0 < t[3] - y < 0.13), "")
        row = next((r for r in rows if abs(r[0] - y) < 0.03), None)
        if row is None:
            row = (y, {})
            rows.append(row)
        row[1][column(x)] = (cp, name)
    return [r[1] for r in rows]


def add_to_grid(grid, rows):
    """lay a screen's rows on the rows read so far, where most CPs agree. A row is a place on the list, so twins on two
    screens stay two. Screens of nothing but twins can line up wrong: the count then comes out off, and grid_tiles' answer
    isn't used. grid: [{column: (Counter of CPs, Counter of names)}]"""
    def score(at):
        good = bad = 0
        for i, row in enumerate(rows[:len(grid) - at]):
            for col, (cp, _) in row.items():
                if col in grid[at + i]:
                    if cp in grid[at + i][col][0]:
                        good += 1
                    else:
                        bad += 1
        return good - 2 * bad
    at = max(range(max(0, len(grid) - len(rows) - 1), len(grid) + 1), key=score, default=0)
    for i, row in enumerate(rows):
        if at + i == len(grid):
            grid.append({})
        for col, (cp, name) in row.items():
            cell = grid[at + i].setdefault(col, (Counter(), Counter()))
            cell[0][cp] += 1
            cell[1][name] += 1


def grid_tiles(grid):
    """one (name, cp) per place on the list: what most screens read there, and the longest name that starts the same
    (a name half hidden by a button or an edge comes out short)"""
    out = []
    for row in grid:
        for col in sorted(row):
            cps, names = row[col]
            names = Counter({n: v for n, v in names.items() if n}) or names
            top = max(names, key=lambda n: (names[n], len(n)))
            out.append((max(n for n in names if n.startswith(top)) if top else "", cps.most_common(1)[0][0]))
    return out


def drop_misreads(most, sightings, extra):
    """more tiles than the game counts: a CP read wrong once makes a twin of a real tile.
    Drop the twins seen on the fewest screens whose name matches a tile with a CP one digit away."""
    def near(a, b):
        a, b = str(a), str(b)
        return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1
    twins = sorted((sightings[k], k) for k in most
                   if any(o != k and o[0] == k[0] and near(o[1], k[1]) and sightings[o] > sightings[k] for o in most))
    for _, k in twins[:extra]:
        log(f"  dropping {k}: looks like a misread twin")
        most[k] -= 1
        if most[k] <= 0:
            del most[k]


def edit_tail(prev, q, check):
    """the bar holds prev and its list isn't scrolled: tap the bar, delete back to where q starts to differ, type the
    rest, Return. Skips the clear and most of the typing ('...&!shadow' -> '...&lucky'). -> the results' texts, or
    None (the panel is closed again: start over the usual way).
    Android: also with nothing in common ('45' -> '186'): one adb call deletes it all, and that skips the X, the list
    reloading and the second tap on the bar (family searches 4.0-5.4 s -> 2.5-3.2 s, 2026-11-18). iPhone: only with
    half in common: an edit there took as long as a clear and type (3.3-3.5 s against 3.5 s), and one lost its keys"""
    prev, q = amp(prev), amp(q)  # (the bar holds prev's '&': the deletes must take it too)
    k = len(os.path.commonprefix([prev, q]))
    if k < len(q) / 2 and not ui.ANDROID:  # little in common: typing it whole is as quick
        return None
    screen, texts, _, bounds = base.look()  # the full list, its bar holding prev, before any tap
    box = ui.search_box(texts)
    if screen != "list" or not ui.full_list(texts) or not box \
            or not check(ui.search_text(box), prev):
        return None
    click(random.uniform(0.35, 0.55), BAR_Y + random.uniform(-0.003, 0.003), bounds, gap=BAR_GAP)
    for _ in range(10):
        time.sleep(POLL)
        got, texts = panel_text()
        if ui.search_panel(texts):
            break
    else:
        return None
    if not check(got, prev):
        log(f"  the bar holds {got!r}, not {prev!r}: typing the search whole")
        close_panel(bounds)
        return None
    if ui.ANDROID:
        ui.android.shell("input keyevent KEYCODE_MOVE_END " + " ".join(["67"] * (len(prev) - k)))
    else:
        key("right", cmd=True)
        type_text("A")  # the first shifted keys after the tap lose their shift: wake it up (see _type_into_panel)
        for _ in range(len(prev) - k + 1):  # (+1: the A)
            key("delete")
    type_text(q[k:])
    for i in range(16):
        time.sleep(base.poll_gap(0.25))  # (Android: a look itself takes ~0.35 s)
        got, texts = panel_text()
        if got and check(got, q):
            break
    else:
        log(f"  editing the search's end: the bar says {got!r}, wanted {q!r}")
        close_panel(bounds)
        return None
    key("return")
    for _ in base.tries(12, 0.25):
        got, texts = panel_text()
        if not ui.search_panel(texts) and ui.classify(texts) == "list":
            break
    else:
        log("the panel didn't close after Return")
        return None
    if not check(got, q) or not ui.full_list(texts):
        return None
    return texts


LIVE = {"q": None}  # Android: the search count_live() left typed in the bar, keyboard still up (None: not)
KEYBOARD_TOP = 0.57  # the keyboard's suggestion row starts here (Pixel): the tiles' CPs above it are what shows
LIVE_WAIT = 3.0  # seconds a search typed with the keyboard up gets for its count and tiles to show


def keyboard_up(texts):
    return any(t[1] > 0.85 and t[4].strip() == "?123" for t in texts)


def live_read(q, check):
    """one look with the keyboard up -> (count, path, texts, bounds) when the bar reads q, SHOW EVOLUTIONARY LINE is
    unticked and every result is a tile above the keyboard (nothing hidden under it). MORE: there are more results
    than show above it. None: not that yet"""
    path, bounds = ui.capture()
    texts = ui.ocr(path)
    n = result_count(texts)
    above = [c for c in ui.tile_cps(texts) if c[1] < KEYBOARD_TOP]  # (the keyboard's '?123' reads as a shiny's CP)
    if n is None or ui.search_panel(texts) or not keyboard_up(texts) or len(above) > n \
            or ui.evo_ticked(path, texts) is not False or not check(bar_read(texts), q):
        return None, path, texts, bounds
    return (n if len(above) == n else MORE), path, texts, bounds


MORE = -1


def live_settle(q, check):
    """live_read until two looks in a row agree -> as live_read (None: never showed right in LIVE_WAIT)"""
    last = [None]

    def read():
        r = live_read(q, check)
        same, last[0] = r[0] is not None and last[0] == r[0], r[0]
        return r, same
    r, same = base.settle(read, lambda v: v[1], LIVE_WAIT)
    return r if same else (None,) + r[1:]


def count_live(q, check):
    """Android, a search only counted: type it with the keyboard up and read the count above the keyboard. When every
    result is a tile above it, the count is sure without Return, and the next search edits this one in place (no
    Return, no tap on the bar, no clear). -> (path, texts, bounds), or None: the caller goes on the usual way, and if
    LIVE["q"] == q the search is typed, keyboard up, and only needs Return"""
    q = amp(q)
    prev, LIVE["q"], LAST["q"] = LIVE["q"], None, None
    typed = False
    if prev:
        path, bounds = ui.capture()
        texts = ui.ocr(path)
        if keyboard_up(texts) and not ui.search_panel(texts) and check(bar_read(texts), prev):
            k = len(os.path.commonprefix([prev, q]))
            ui.android.shell("input keyevent KEYCODE_MOVE_END" + " 67" * (len(prev) - k))
            type_text(q[k:])
            typed = True
        else:
            log(f"  the keyboard isn't up holding {prev!r}: typing {q!r} the usual way")
    if not typed:
        c = clear_search()
        if c == "list":
            tap("search")
            time.sleep(1.0)
        path, bounds = ui.capture()
        if not ui.search_panel(ui.ocr(path)) or not type_into_panel(q, bounds, check):
            return None
    LIVE["q"] = q
    n, path, texts, bounds = live_settle(q, check)
    if n == 0:  # a 0 gets a nudge, as rerun_blank's: one more key and a delete make the game run it again
        ui.android.shell("input keyevent KEYCODE_MOVE_END")
        type_text("A")
        key("delete")
        time.sleep(0.3)
        n, path, texts, bounds = live_settle(q, check)
    if n is None or n == MORE:
        return None
    return path, texts, bounds


def panel_look():
    """a fresh look -> (its bounds, the search panel is up)"""
    path, bounds = ui.capture()
    return bounds, ui.search_panel(ui.ocr(path))


def start_search(q, check=None, edit=False, nudges=2, live=False):
    """type one search (Return, SHOW EVOLUTIONARY LINE unticked). -> (path, texts, bounds) of the results, at the top.
    check(got, q): does the bar's read show q (default bar_shows; tagsheet.strict is stricter).
    edit: if the bar still holds the last search and its list didn't scroll, edit its end (edit_tail).
    Blank results get nudged once (rerun_blank): only a 0 after that is a real 0. nudges: tries left if that goes wrong.
    q is typed with its '&' (amp): no autocomplete chips over the top row. LAST["q"] keeps it that way (last_is)"""
    check = check or bar_shows
    q = amp(q)
    global scrolled
    t0 = time.time()
    typed = False
    done = None  # the results' texts, off the look that saw the panel close
    if live and ui.ANDROID:
        got = count_live(q, check)
        if got:
            log(f"  timing: counted with the keyboard up, {time.time() - t0:.1f}s")
            return got
        typed = LIVE["q"] == q  # typed, keyboard up, but more results than show above it: Return and read the list
    LIVE["q"] = None
    prev, LAST["q"], LAST["nothing"] = LAST["q"], None, False
    if typed:
        attempts = range(3)
    elif edit and prev and prev != q and not scrolled and (done := edit_tail(prev, q, check)):
        log(f"  timing: edited the end, {time.time() - t0:.1f}s")
        attempts = []  # (no clear, no typing it whole)
    else:
        attempts = range(3)
    for attempt in attempts:
        c, t1 = "typed", time.time()
        if not (typed and not attempt):
            c = clear_search()
            t1 = time.time()
            if c == "list":
                tap("search")
                time.sleep(1.0)  # the panel comes up
            bounds, up = base.settle(panel_look, lambda v: v[1], timeout=3)  # it can come up late: one look missed
            if not up:  # it in a tag's list, and the next try tapped a bar that wasn't there (iPhone 2026-11-30)
                base.tap_missed("search bar")
                log("search panel didn't open")
                continue
            if not type_into_panel(q, bounds, check):
                continue
        for ret in range(2):  # a Return sent while late keys still land can be lost (iPhone, 2026-11-19: the
            key("return")  # panel stayed up 3 times in a row with the whole search in the bar): one more Return
            for _ in base.tries(30, 0.02):  # the panel closes and the results show
                got, texts = panel_text(quick=not ui.ANDROID)
                if not ui.search_panel(texts) and ui.classify(texts) == "list":
                    break
            else:
                log("the panel didn't close after Return" + (": Return again" if not ret else ""))
                continue
            break
        else:
            continue
        if check(got, q):
            if not ui.full_list(texts):  # the tabs may not be drawn yet: look again before calling it a tag's list
                # (iPhone 2026-11-19: a full list read too soon got its X, which closed the whole Pokémon screen)
                texts = base.settle(lambda: ui.ocr(ui.capture()[0]), ui.full_list, timeout=2)
            if not ui.full_list(texts) and ui.ANDROID and ui.full_list(ui.ocr(ui.android.sharp_last())):
                pass  # the pale TAGS and EGGS tabs over a light list read only 3x bigger (Pixel, CyrillJan's
                # '150&!shadow&cp…' search, 2026-11-22: 3 plain reads of 3 missed both, 3 sharp ones read both)
            elif not ui.full_list(texts):  # typed in a tag's list: only searched that tag
                log("  that searched inside a tag's list: going to the full Pokémon list")
                to_search_list()
                continue
            log(f"  timing: clear {t1 - t0:.1f}s, type {time.time() - t1:.1f}s ({c})")
            done = texts
            break
        log(f"search bar says {got!r}, wanted {q!r}: typing it again")
    else:
        if attempts:
            keep_capture("search")
            raise Stop(f"search bar never showed {q!r}")
    shot = SHOT[:] if done is not None and SHOT[1] is done else None  # the look that saw the panel close, if
    # nothing looked since: the tick box is read off it, with no new look (~0.5 s a search, Pixel)
    if shot and base.popups.over_any(shot[1]):  # 'You're going too fast!' came up over the results: its green read as
        shot = None  # a tick 3 times, and the run stopped (iPhone on a plane, 2026-12-31). base.look closes it
    for attempt in range(3):  # SHOW EVOLUTIONARY LINE would pull in the whole family
        if shot:
            (path, texts, bounds), shot = shot, None
            ticked = ui.evo_ticked(path, texts)
            if ticked is None:  # the tick box not drawn yet on that look: a new one, as before
                _, texts, path, bounds = base.look()
                ticked = ui.evo_ticked(path, texts)
        else:
            _, texts, path, bounds = base.look()
            ticked = ui.evo_ticked(path, texts)
        if not ticked:
            break
        if attempt:
            base.tap_missed("evolutionary line tick")
        log("SHOW EVOLUTIONARY LINE is ticked: unticking it")
        tap("EVOLINE")
        time.sleep(1.0)
    else:
        keep_capture("evoline")
        raise Stop("SHOW EVOLUTIONARY LINE stays ticked")
    if ticked is None:
        log("can't see SHOW EVOLUTIONARY LINE after the search")
    blank, path, texts = settle_list(path, texts)
    if blank and nudges:
        if rerun_blank(q, bounds, check) is None:
            log(f"  {q}: typing it again")
            return start_search(q, check, nudges=nudges - 1)
        path, bounds = ui.capture()
        blank, path, texts = settle_list(path, ui.ocr(path))
        log(f"  {q}: {'really nothing' if blank else f'the nudge brought back {result_count(texts)}'}")
    LAST["nothing"] = blank and nudges > 0  # blank after the nudge: a real 0, even with no (0) on screen to read
    want = result_count(texts)
    if want is not None and want <= len(ui.tiles(texts)):  # every result fits on one screen: nothing to scroll
        scrolled = False
    if scrolled:
        path, texts, bounds = to_top(bounds)
    LAST["q"] = q
    return path, texts, bounds


def sort_row(t, label):
    """a sort menu row. OCR can glue the row's icon on ('COMBAT POWER CP'). Raw text, not norm(): that drops
    digits, and a tile name '98 HP DEF' would pass as HP"""
    return t[1] > 0.3 and re.fullmatch(re.escape(label) + r"(?:\s+\S{1,3})?", t[4].strip().upper()) is not None


def sort_menu(texts):
    return any(sort_row(t, l) for t in texts for l in ("RECENT", "FAVORITE", "NUMBER", "COMBAT POWER"))


def sort_by(label, bounds):
    """open the sort menu, pick RECENT / FAVORITE / NUMBER / HP / NAME / COMBAT POWER, wait for the list"""
    opened = False
    for attempt in range(2):
        click(SORT_BUTTON[0] + random.uniform(-0.01, 0.01), SORT_BUTTON[1] + random.uniform(-0.004, 0.004), bounds)
        end = time.time() + 10  # a slow iPhone has opened it 5+ s after the tap: a 2nd tap then lands on its X
        while time.time() < end:
            time.sleep(0.25)
            path, bounds = ui.capture()
            texts = ui.ocr(path)
            row = [t for t in texts if sort_row(t, label)]
            if row and any(sort_row(t, "COMBAT POWER") for t in texts):
                opened = True
                break
        if not opened and not sort_menu(texts) and ui.classify(texts) == "list":
            base.tap_missed("sort button")
        # iPhone Mirroring drops a tap now and then: still the plain list with no menu at all -> tap it once more
        if opened or attempt or sort_menu(texts) or ui.classify(texts) != "list":
            break
        log("  the sort menu didn't open: tapping the sort button again")
    if not opened:
        keep_capture("sortmenu")
        if sort_menu(texts):  # open after all, but the row wasn't read: its X (where the sort button was) shuts it
            click(SORT_BUTTON[0] + random.uniform(-0.01, 0.01), SORT_BUTTON[1] + random.uniform(-0.004, 0.004), bounds)
        raise Stop("the sort menu didn't open")
    for attempt in range(2):
        click(0.868 + random.uniform(-0.01, 0.01), row[0][1] + row[0][3] / 2 + random.uniform(-0.004, 0.004), bounds)
        for _ in range(12):  # the menu fades out: a tap on the button before it's gone gets lost
            time.sleep(0.25)
            path, bounds = ui.capture()
            texts = ui.ocr(path)
            # every label gone: half faded, RECENT / FAVORITE still cover the top row, which is read only once.
            # Loose here ('RECENT.' counts): a label read wrong only means waiting a moment longer
            if not any(t[1] > 0.3 and ui.norm(t[4]).startswith(l) for t in texts for l in ("RECENT", "FAVORITE", "NUMBER", "COMBAT POWER")) \
                    and ui.classify(texts) == "list":
                return path, texts, bounds
        # iPhone Mirroring dropped the tap on the row: the whole menu still up, 3 s on (a fade takes under 1 s)
        row = [t for t in texts if sort_row(t, label)]
        up = row and any(sort_row(t, "COMBAT POWER") for t in texts)
        if up:
            base.tap_missed("sort row")
        if attempt or not up:
            break
        log(f"  the tap on {label} didn't take: tapping it again")
    keep_capture("sortmenu")
    raise Stop(f"the list didn't come back after sorting by {label}")


def find_slider(path):
    """the slider on the right edge, shown for a moment after a scroll: a white pill with teal arrows.
    -> the middle of its arrows (fx, fy), or None. Below 0.88 the sort button's arrows would look the same.
    fx is measured, never fixed: the iPhone's pill sits 8 px further left than the Pixel's (the Mirroring window's
    right edge), arrows at 0.926 where the Pixel's are at 0.945. A drag at 0.95 held the pill's right rim and slid
    the list instead (2026-12-07: 14 of 18 back-to-tops missed in two /ivc runs)"""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    xs, ys = [], []
    for y in range(int(H * 0.2), int(H * 0.88), 2):
        row = [x for x in range(int(W * 0.90), int(W * 0.965), 2)
               if (p := im.getpixel((x, y)))[1] > 150 and p[2] > 150 and p[0] < 120]
        if row:
            xs += row
            ys.append(y)
    if not ys or (max(ys) - min(ys)) / H > 0.05:  # nothing, or something bigger than the pill's arrows
        return None
    return (min(xs) + max(xs)) / 2 / W, (min(ys) + max(ys)) / 2 / H


def at_top(texts):
    """the first row of CPs sits right under SHOW EVOLUTIONARY LINE only at the top of the list (0.020 on the Pixel)"""
    head = max((t[1] + t[3] for t in texts if t[1] < 0.35 and ui.is_word(t[4], "SHOW EVOLUTIONARY LINE")), default=None)
    cps = [t[1] for t in texts if re.fullmatch(r"CP\s*\d+", t[4].upper().replace(" ", ""))]
    return head is not None and bool(cps) and 0.01 < min(cps) - head < 0.03


def slider_to_top(bounds):
    """a short drag down the list shows the slider. Hold it, then pull it to the top. -> (path, texts, bounds) or None"""
    fx = random.uniform(0.4, 0.6)
    x, y = base.to_points(fx, random.uniform(0.65, 0.7), bounds)
    ui.sh(ui.HELPER, "drag", f"{x:.1f}", f"{y:.1f}", f"{x:.1f}", f"{y - bounds[3] * 0.08:.1f}", "400")  # finger up: never past the top
    path, bounds = ui.capture()
    got = find_slider(path)
    if got is None:
        log("  no slider on the right edge")
        return None
    fx, fy = got
    x1, y1 = base.to_points(fx + random.uniform(-0.004, 0.004), fy, bounds)
    x2, y2 = base.to_points(fx + random.uniform(-0.004, 0.004), random.uniform(0.14, 0.16), bounds)
    if ui.ANDROID:
        ui.android.hold_drag((x1, y1), (x2, y2))
    else:  # the helper's 8th arg: hold still that long first (the slider only follows a finger that held still)
        ui.sh(ui.HELPER, "drag", f"{x1:.1f}", f"{y1:.1f}", f"{x2:.1f}", f"{y2:.1f}", f"{random.uniform(150, 250):.0f}",
              f"{random.uniform(350, 450):.0f}")
    time.sleep(0.3)
    path, bounds = ui.capture()
    texts = ui.ocr(path)
    if not base.proof("slider-top", at_top(texts) and ui.classify(texts) == "list", f"x {fx:.3f} y {fy:.3f}"):
        log(f"  the slider didn't reach the top (held at x {fx:.3f}, y {fy:.3f})")
        return None
    return path, texts, bounds


def sort_down(label, bounds):
    """sorted by label, arrow down (Recent: newest first. Combat Power: highest first) -> (path, texts, bounds).
    Picking the sort it already has flips the order (arrow up): read the arrow and pick it once more if it points up"""
    for attempt in range(3):
        got = sort_by(label, bounds)
        bounds = got[2]
        way = ui.sort_arrow(got[0], right_most=True)  # sort_by's own last shot
        if way is None:  # no arrow read: the menu can still be fading out
            way = base.settle(lambda: ui.sort_arrow(ui.capture()[0], right_most=True), lambda w: w, 2)
        if way == "down":
            return got
        if way is None:
            keep_capture("sort_unread")
        log(f"  sort arrow reads {way}: {label} again")
    keep_capture("sort")
    raise Stop(f"couldn't get the list sorted by {label}, arrow down")


def sort_recent(bounds):
    """sorted Recent, newest first -> (path, texts, bounds)"""
    return sort_down("RECENT", bounds)


def sort_by_name(bounds):
    """sorted by Name, at the top of the list (sorting by what it's sorted by already wouldn't move it: so HP first)"""
    global scrolled
    _, _, bounds = sort_by("HP", bounds)
    got = sort_by("NAME", bounds)
    scrolled = False
    return got


def to_top(bounds):
    """back to the top of the list, the search still in the bar: the slider, else sort by HP then Name"""
    global scrolled, at_end
    t0 = time.time()
    # the iPhone shows no slider at the list's end, not even after a drag back down (4 of 4, 2026-11-18): a try there
    # wastes 0.6 s. Up the list it gets there in 2.2-2.5 s, where sorting HP then Name takes 4.5-7.7 s
    got = slider_to_top(bounds) if ui.ANDROID or not at_end else None
    how = "slider"
    if not got:
        path, bounds = ui.capture()
        if leave_multiselect(ui.ocr(path), bounds):  # the hold on the slider landed on a tile after it faded: a long press
            bounds = ui.capture()[1]
        got, how = sort_by_name(bounds), "sort HP, then Name"
    scrolled = at_end = False
    log(f"  back to the top ({how}): {time.time() - t0:.1f}s")
    return got


def run_search(q, iv_only=False, edit=False, enough=None):
    """type one search, read every tile. -> [(name, cp)], duplicates counted by the most seen on one screen.
    iv_only: the list is sorted by name, so IV names ('96 HA') come first: stop at the plain names. The count
    can't be checked then, so want comes back None. edit: see start_search. enough: see read_results"""
    path, texts, bounds = start_search(q, edit=edit)
    return read_results(q, path, texts, bounds, iv_only, enough=enough)


MAX_OPENED = 3  # one list read's swipes (walk_list: in a row) that opened a Pokémon, backed out of: more is a Stop
BUBBLES = set()  # (name, cp) of every tile read in this run that showed a lucky's gold bubbles


def swipe_opened(texts):
    """after a swipe down the list: did it land as a tap and open a Pokémon? Then backs out to the list. texts: the
    screen read after the swipe. No tile at all may be a page still opening: a look again before saying so. (A list's
    last rows can read 'unknown', so only a page that's seen counts.) -> True if one was open"""
    n = len(ui.tiles(texts))
    if n >= 3:  # the list for sure: a page reads as 2 tiles at most (100 kept pngs of one). And 'detail' could be a
        return False  # tile's 'n/n HP' (a hurt one, a nickname): backing out of the list would close it
    screen = ui.classify(texts)
    if screen not in ("detail", "gym"):
        if n:
            return False
        screen = wait_for("list", "detail", "gym")[0]
        if screen == "list":
            return False
    log("  the swipe opened a Pokémon: backing out")
    back_to_list()
    base.proof("swipe-opened", bool(ui.tiles(base.look()[1])))
    return True


def read_results(q, path, texts, bounds, iv_only=False, resorted=False, enough=None):
    """read every tile of the results on screen (any search: typed, or a saved one). q: for the log. -> as run_search
    resorted: this list was just sorted by Name, because it looked like it wasn't
    enough(tiles): asked after each screen with every tile read so far. True: the rest can't change what the caller
    wants to know, so it stops there (want comes back None: the count can't be checked)"""
    if leave_multiselect(texts, bounds):
        path, bounds = ui.capture()
        texts = ui.ocr(path)
    global at_end
    at_end = False
    want = result_count(texts)
    if want is None and LAST.get("nothing") and last_is(q) and not ui.tiles(texts):  # start_search's nudge found nothing: the Pixel
        want = 0  # showed no (0), and the door threw the real 0 away as not read (Rattata xs, 2026-11-28)
    LAST["nothing"] = False
    if want == 0:
        return [], 0
    most, sightings, seen, stale, last, together = Counter(), Counter(), set(), 0, None, set()
    held = again = False
    grid = []
    opened = 0
    for turn in range(300):
        if turn and swipe_opened(texts):  # before any other swipe: on a page it scrolls, or taps a button (Dialga's
            opened += 1  # page swiped to its bottom, 'unknown', Pixel 2026-12-09: /ivc stopped)
            if opened > MAX_OPENED:
                raise Stop(f"{q}: swiping down the list opened a Pokémon {opened} times")
            path, bounds = ui.capture()
            texts = ui.ocr(path)
            last, held, again = None, False, False
        add_to_grid(grid, screen_rows([(c[0] + c[2] / 2, c[1], int(re.sub(r"\D", "", c[4]))) for c in ui.tile_cps(texts)],
                                      ui.tiles(texts)))
        now = Counter((ui.tile_name(t[0]), t[1]) for t in ui.tiles(texts))
        BUBBLES.update((ui.tile_name(t[0]), t[1]) for t in ui.tiles(texts) if pagefacts.tile_icons(path, t, only=("lucky",)).get("lucky"))
        now.update(nameless(texts))
        if turn == 0:
            now.update(top_row(path, texts))
        for k, v in now.items():
            most[k] = max(most[k], v)
            sightings[k] += 1
        together |= {frozenset((a, b)) for a in now for b in now if a != b and a[1] == b[1]}
        if want is not None and want <= 9 and sum(most.values()) == want:  # one screen, all read
            break
        if want is not None and sum(most.values()) == want == len(grid_tiles(grid)):  # all read, and as many places
            break  # on the list: no swipe at the end to see it not move, then 1.5 s more (Rayquaza: 14, 2026-11-18)
        order = [bool(re.match(r"\d", ui.tile_name(t[0]))) for t in ui.tiles(texts)]  # row by row
        if iv_only and order.count(False) >= 3:  # past the IV names
            if True in order[order.index(False):]:  # an IV name after a plain one: not sorted by name
                if not resorted:  # (reading it all took 4 minutes for 156 Pikachu, and lost twins on different screens)
                    log(f"  {q}: the list isn't sorted by Name (IV names after plain ones): sorting it")
                    path, texts, bounds = sort_by_name(bounds)
                    return read_results(q, path, texts, bounds, iv_only, resorted=True, enough=enough)
                log(f"  {q}: still IV names after plain ones, sorted by Name: reading all of it")
                iv_only = False
            else:
                if want is not None and sum(most.values()) < want:
                    want = None
                break
        if enough and (want is None or sum(most.values()) < want):
            sure, looks = most.copy(), sightings.copy()  # (a half-hidden name isn't a second Pokémon)
            merge_cutoffs(sure, looks, together)
            if enough([k for k, v in sure.items() for _ in range(v)]):
                log(f"  {q}: {sum(sure.values())} of {want or '?'} read, the rest can't change anything: stopped")
                want = None
                break
        if want is None and len(now) < 9:  # under three rows: everything is on screen
            break
        if now == last:  # the list didn't move: the end, once it still hasn't a moment later (a long list can lag: 30 of 105)
            if held and not again and want is not None and sum(most.values()) < want:  # tiles still to come: one more
                again = True  # swipe before calling it the end (145 of 178 and 24 of 64 ended there, 2026-11)
                log(f"  {q}: the list didn't move with {sum(most.values())} of {want} read: swiping again")
                small_scroll(bounds)
                path, bounds = ui.capture()
                texts = ui.ocr(path)
                continue
            if held:
                at_end = True
                break
            held = True
            time.sleep(1.5)
            path, bounds = ui.capture()
            texts = ui.ocr(path)
            continue
        held = False
        last = now
        fresh = set(now) - seen
        seen |= set(now)
        stale = 0 if fresh else stale + 1
        if stale >= END_AFTER_STALE:
            at_end = True
            break
        small_scroll(bounds)
        path, bounds = ui.capture()  # the search bar may have scrolled away: just read the tiles
        texts = ui.ocr(path)
    merge_cutoffs(most, sightings, together)
    if want is not None and sum(most.values()) > want:
        drop_misreads(most, sightings, sum(most.values()) - want)
    got = [k for k, v in most.items() for _ in range(v)]
    if want is not None and len(got) < want:  # twins on different screens count once above: count places on the list
        places = grid_tiles(grid)
        if len(places) == want:
            log(f"  {q}: read {len(got)} tiles, {want} places on the list, as the game says: using those")
            return places, want
    if want is not None and len(got) != want:
        log(f"  {q}: read {len(got)} tiles, the game says {want}")
    return got, want


def looks_same(a, b):
    """'98 AD BS*' and '98 ADBS V': one name OCR'd two ways. '96 ATK' and '96 HA' are two Pokémon. A name not read
    (None: a detail page swiped to before its name drew, raidteam keep 2026-11-22) looks like nothing"""
    if not a or not b:
        return False
    a, b = ui.alnum(a), ui.alnum(b)
    return abs(len(a) - len(b)) <= 1 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


