#!/usr/bin/env python3
"""Shared taps: the swipe to the next Pokémon, SELECT ALL, an exact search, the Stardust and candy owned, and
purify (one PURIFY, one YES, the animation waited out).

It used to purify and bulk-transfer every shadow tagged Nope. Nothing tags Nope now: a shadow that isn't a keeper goes
through the door (door.py), and the user's shadow rules (purify + Transfer under 360 Candy XL ...) wait on
the not-sure list for verdict.py. purify() is here for them.
"""
import os, random, re, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import ui
import base
from base import Stop, log, keep_capture, go, look, wait_for, front, save, load, candy
import search, session

class Pass(Exception):
    """leave this one alone"""


class Again(Exception):
    """the screen was still settling: read it again"""


# ---------- tapping ----------

def press(t, bounds, hold=None):
    """one tap in the middle of an OCR box (never go(): a 2nd tap after PURIFY lands on POWER UP).
    hold: ms, a long press"""
    if hold is None:
        base.tap_box(t, bounds, spread=0.15)
    else:
        base.tap_box(t, bounds, spread=0.15, ms=hold)


def exact(texts, word):
    """boxes whose text is exactly this word, case and all ('TRANSFER' button, not the 'transfer.' line)"""
    return [t for t in texts if t[4].strip() == word]


def yes_no(texts, words):
    """a YES / NO box that says `words` (any case): where YES and NO are, (yes y, no y) rounded, for base.steady()
    to wait on until it's done growing. None while it isn't there yet (exactly one YES and one NO, and the words)"""
    yes, no = exact(texts, "YES"), exact(texts, "NO")
    if len(yes) != 1 or len(no) != 1 or words.upper() not in ui.joined(texts):
        return None
    return round(yes[0][1], 2), round(no[0][1], 2)


def swipe_next(bounds):
    """swipe left across the Pokémon's picture: the next one in the list opens"""
    front()
    y = 0.33 + random.uniform(-0.02, 0.02)
    if ui.ANDROID:  # a quick plain swipe: android.drag's pause before lifting kills the fling
        x1, y1 = ui.android.own_px(random.uniform(0.85, 0.89), y, False, "detail")
        x2, y2 = ui.android.own_px(random.uniform(0.08, 0.12), y + random.uniform(-0.01, 0.01), False, "detail")
        ui.by_adb(f"input swipe {x1} {y1} {x2} {y2} {random.randint(130, 175)}", "drag")
    else:
        x1, y1 = base.to_points(0.85, y, bounds)
        x2, y2 = base.to_points(0.12, y, bounds)
        ui.sh(ui.HELPER, "drag", f"{x1:.1f}", f"{y1:.1f}", f"{x2:.1f}", f"{y2:.1f}", "180")
    base.ui._seen = base.ui._older = None


def low_button(find, seen=None):
    """a button low on the detail page (POWER UP, EVOLVE, PURIFY): find(texts) -> it, or None. On a phone shorter than
    the Pixel the page's last rows are below the screen (16:9: 135 of its 857 rows), and POWER UP with them once a tag
    chip or a Mega Energy row adds one (Dragonite, 2026-12-12). There, when find gives None, the page is dragged up
    from its weight (no button there) and looked at again, once it stops gliding. The page is left scrolled. The
    Pixel's own shape and the iPhone show the whole page: no drag (a miss there is a level 50 one, with no POWER UP).
    find must take the button higher up too: the drag lifts it (POWER UP to about 0.58 of the screen, 16:9).
    seen: a look() taken where the page is now. -> (what find gave, the look it gave it on)"""
    seen = seen or look()
    got = find(seen[1])
    short = ui.android.missing_rows() if ui.ANDROID and got is None else 0
    if not short:
        return got, seen
    kg = [t for t in seen[1] if re.search(r"\d\s*kg$", t[4].strip())]
    if len(kg) != 1:
        return got, seen
    rows = LOW_DRAG + short
    fx, fy = kg[0][0] + kg[0][2] / 2, kg[0][1] + kg[0][3] / 2
    import tagsheet  # (tagsheet's page drag: its quick drag and settle)
    tagsheet.page_drag(fx, fy, fx, max(0.05, fy - rows / ui.SIZE[1]), seen[3])
    def where(s):  # (the button's height: the same twice, the page has stopped sliding. Not yet: MEGA EVOLVE
        g = find(s[1])  # slid in under the tap, Heracross 2026-12-12)
        box = g[0] if isinstance(g, tuple) and isinstance(g[0], (tuple, list)) else g
        return "none" if g is None else round(box[1], 2)  # (not there twice: a level 50 one, no 10 looks)
    y, seen = base.steady(where, tries=10, gap=0, whole=True)  # (it glides about 1 s: 0.65 to 0.58)
    got = find(seen[1]) if y not in (None, "none") else None
    log(f"  dragged the page up {rows} rows for a button low on it: {'found' if got else 'not there'}")
    if got is None:
        base.keep_capture("low button not there")
    base.proof("low-button", got is not None)
    return got, seen


LOW_DRAG = 100  # rows of 890, on top of the rows the phone is short (missing_rows). 395 on 16:9 lifted POWER UP to
# 0.37-0.45, and the page never held still for two looks in a row (Heracross 2026-12-12). 235 there: 3 of 3 found


NEXT_AT = (0.90, 0.305)  # Android: a hidden button just under the CP arc's right end opens the next Pokémon in the
# list (its left end, 0.10: the one before). The user found it, 2026-11-18: 2 of 2 taps went on by one tile
NEXT_AT_IOS = (0.89, 0.312)  # the iPhone (Mirroring window 406x890): right at the arc's right end, (362, 278) in its
# capture, measured off a detail page 2026-11-19. The user: "tap right at the end of the CP arc"


def tap_next(bounds):
    """on to the next Pokémon in the list by the hidden button at the CP arc's right end (NEXT_AT, NEXT_AT_IOS)"""
    if not ui.ANDROID:
        base.click(*NEXT_AT_IOS, bounds or look()[3])
    else:
        # (the detail page's cut: its row is top-pinned there, and on /gift's friend page, which taps it too)
        ui.by_adb("input tap {} {}".format(*ui.android.own_px(*NEXT_AT, kind="detail")))
    base.ui._seen = base.ui._older = None


def next_one(bounds, moved, poll=0.12, tap=False):
    """swipe on to the next Pokémon: True once a detail page shows one moved(texts) says is another. A swipe that does
    nothing twice, and the other way once (tap_next for a swipe), = the end of the list: a busy Pixel dropped both swipes
    mid-list (2026-11-19: dbfill's 4* walk ended at 106 of 300+, on Omastar CP955). bounds None: read them before each
    swipe. tap: tap_next instead"""
    for attempt in range(3):
        how = tap_next if tap != (attempt == 2) else swipe_next
        how(bounds or look()[3])
        for _ in range(10):
            time.sleep(poll)
            screen, texts, _, _ = look()
            if screen == "detail" and moved(texts):
                base.proof("next-moved", attempt == 0, how.__name__)
                return True
    return False


def page_who(texts):
    """base.who of a detail page's texts, or None until its HP, weight and height are all read"""
    if not ui.hp_lines(texts):  # no HP line yet (sparkles, a slide): not read
        return None
    w = base.who(ui.detail_info(texts))
    return w if None not in w[1:] else None


def moved_off(now, texts):
    """does the detail page in texts show another Pokémon than now (base.who)? By weight and height only: HP and CP
    change with a power-up, and the name and tags read differently look to look ('89 AC* X' / '89 A C* X', 'CPD' /
    '_CPD'), so a check on them saw moves that never happened (/mega 2026-11-29). -> True / False, or None when
    neither weight nor height is read on both"""
    w = base.who(ui.detail_info(texts))
    both = [(x, y) for x, y in zip(now[2:], w[2:]) if x is not None and y is not None]
    return any(x != y for x, y in both) if both else None


def next_pokemon(now=None, poll=0.12, bounds=None, unread=None):
    """on to the next Pokémon by the hidden next button at the CP arc's end (a swipe on the last try): True once the
    page shows another one (moved_off). -> False at the list's end. now: base.who of the page it's on (None, or one
    with no weight or height read: read here). unread(texts): what decides when moved_off can't (None: not moved).
    bounds: as next_one's"""
    if now is None or now[2:] == (None, None):  # steady on weight and height only: CP flickers (Chandelure)
        def size_of(t):  # weight and height, or None until one is read
            if not ui.hp_lines(t):  # no HP line yet (sparkles, a slide): not read
                return None
            w = base.who(ui.detail_info(t))[2:]
            return w if w != (None, None) else None
        size = base.steady(size_of, tries=10)[0]
        base.proof("next-size", size is not None, str(size))
        now = (None, None, *size) if size else now or base.who(base.detail_now())

    def moved(t):
        r = moved_off(now, t)
        return r if r is not None else bool(unread and unread(t))
    return next_one(bounds, moved, poll=poll, tap=True)


def by_name_cp_hp(info):
    return info["name"], info["cp"], info["hp"]


def details(key=by_name_cp_hp, read=None, poll=0.12, reswipe=False):
    """open the list's tile 1, then yield (info, texts, bounds, seen) for each Pokémon, going on by the next button
    (next_pokemon), until it goes nowhere or comes back to one already seen. key(info): what makes one "seen" (a
    renaming walk leaves out the name). read() -> (info, texts, bounds): how a page is read (default: one wait_for;
    bounds None: next_one reads them; the default read goes into the database, base.remember). The caller adds a changed one's new key to seen (a power-up changes its CP).
    reswipe: a read mid-move can look like one already seen while the page hasn't moved, so one more go first.
    Closing the page stays the caller's"""
    go("tile 1", "detail")
    seen, again = set(), False
    unseen = lambda t: key(ui.detail_info(t)) not in seen  # (when weight and height don't read)
    while True:
        if read:
            info, texts, bounds = read()
        else:
            _, texts, _, bounds = wait_for("detail")
            info = ui.detail_info(texts)
            if key(info) not in seen and None not in base.who(info):  # (a read mid-slide misses some: not saved)
                base.remember(info, texts)  # into the database (a read() of the caller's saves itself, or not)
        if key(info) in seen:
            if reswipe and not again and next_pokemon(base.who(info), poll, bounds, unseen):
                again = True
                continue
            if reswipe:
                log("back on one already seen: end of the list")
            return
        again = False
        seen.add(key(info))
        yield info, texts, bounds, seen
        if not next_pokemon(base.who(info), poll, bounds, unseen):
            log(f"  the next button and a swipe didn't move off {key(info)}: end of the list")
            keep_capture("end")
            return


def reopen_top():
    """one that was changed drops out of the search, and the swipe stops working: back to the list, open the top one
    again. False when the list is empty now"""
    texts = go("close", "list")[1]
    if not ui.tiles(texts):
        time.sleep(base.short_wait(0.4))
        if not settled_tiles():
            return False
    go("tile 1", "detail")
    return True


def select_all(button, n, poll=0.15):
    """long press the first tile (multi-select), then SELECT ALL, and wait for '<button> (n)'.
    -> (that button or None, the count it shows, texts, bounds): the caller backs out when the count is off"""
    for _ in range(20):  # the iPhone's looks are quick: one right after a search can beat the tiles to the screen
        _, texts, _, bounds = look()
        cps = ui.tile_cps(texts)  # the CP labels: a name can fail to read (HashTagAJay's Pidgeys named '0', 2026-11-05)
        if cps:
            break
        time.sleep(base.poll_gap(0.25))
    else:
        names = tile_names(texts)
        if not names:
            keep_capture("multiselect")
            raise Stop("no tile on the list to long press")
        # a tile with no CP label at all (HashTagAJay's Seedot, 2026-11-10, 13 s of looks): its name is part of the tile
        log(f"no CP label on the list: long press the name {names[0][4]!r}")
        cps = None
    if cps:
        c = min(cps, key=lambda c: (round(c[1] / 0.05), c[0]))
        x, y = c[0] + c[2] / 2, c[1] + 0.06  # the tile's picture, under its CP
        press((x - 0.03, y - 0.01, 0.06, 0.02, ""), bounds, hold=900)  # long press: multi-select
    else:
        press(names[0], bounds, hold=900)
    pat = rf"{button} \((\d+)\)"
    for _ in range(20):
        time.sleep(poll)
        _, texts, path, bounds = look()
        if not any(re.fullmatch(pat, t[4].strip()) for t in texts):
            continue
        sel = exact(texts, "SELECT ALL") or top_select_all(path)
        if sel:
            break
    else:
        base.tap_missed("long press")
        keep_capture("multiselect")
        raise Stop("long press didn't start multi-select")
    press(sel[0], bounds)
    btn = got = None
    for _ in range(20):
        time.sleep(poll)
        _, texts, _, bounds = look()
        btn = next((t for t in texts if re.fullmatch(pat, t[4].strip())), None)
        got = int(re.search(r"\d+", btn[4]).group()) if btn else None
        if got == n:
            break
    else:
        if n != 1 and got in (None, 1):  # still only the tile the long press picked
            base.tap_missed("SELECT ALL")
    return btn, got, texts, bounds


def top_select_all(path):
    """SELECT ALL read again from the top band alone -> [its box, in whole-screen fractions] or []. A sparse list
    read the whole frame half upside down at 1x and 2x ('9:21' as 'LZ:6', no SELECT ALL, no search bar) while TAG (1)
    showed multi-select was on: tradeable stopped on 20 looks of it (Pixel, CyrillJan, 2026-11-20). The band alone
    read it"""
    from PIL import Image
    y0, y1 = 0.05, 0.15
    with Image.open(path) as im:
        w, h = im.size
        im.convert("RGB").crop((0, int(y0 * h), w, int(y1 * h))).save(ZOOM_TOP)
    got = [(x, y0 + y * (y1 - y0), bw, bh * (y1 - y0), t) for x, y, bw, bh, t in ui.ocr_part(ZOOM_TOP)
           if t.strip() == "SELECT ALL"]
    if got:
        log("SELECT ALL read again from the top band")
        return got[:1]
    # the red GPS banner (location off for the run) over it: read under the banner. It runs into the banner's
    # '(11)', so only the end reads ('11) LECT ALL'), and the box ends where SELECT ALL does (Pixel, 2026-11-24)
    for x, y, bw, bh, t in ui.under_gps_banner(path, 0.6, y0, 1.0, y1):
        if re.search(r"ECT\s*ALL$", ui.norm(t)):
            log(f"SELECT ALL read under the GPS banner ({t!r})")
            return [(x + bw - 0.16, y, 0.16, bh, "SELECT ALL")]
    return []


ZOOM_TOP = f"/tmp/pogo-selectall-{os.getpid()}.png"


def tile_names(texts):
    """the tiles' name labels when no CP label reads: below SHOW EVOLUTIONARY LINE (or the #... + chip row), above the
    round buttons, with a letter, not a chip. In reading order"""
    top = [t for t in texts if t[1] < 0.4 and (ui.norm(t[4]).startswith("SHOW EVOL") or t[4].strip().startswith("#"))]
    if not top:
        return []
    floor = max(t[1] + t[3] for t in top)
    names = [t for t in texts if floor + 0.02 < t[1] < 0.9 and re.search(r"[A-Za-z]", t[4])
             and not t[4].strip().startswith("#") and not re.fullmatch(r"TAG\s*\(\d+\)", t[4].strip())]
    return sorted(names, key=lambda t: (round(t[1] / 0.05), t[0]))


# ---------- search ----------

def settled_tiles(texts=None):
    """the list's tiles [(name, cp)] once two looks in a row agree. texts: a look of this list taken just now (a
    search's results): it counts as the first, so one new look can confirm it (~0.75 s less a search, Pixel)"""
    def read(seen):
        return [(ui.tile_name(n), c) for n, c, _, _ in ui.tiles(seen[1])] if seen[0] == "list" else None

    first = read((ui.classify(texts), texts)) if texts else None
    ts, _ = base.steady(read, tries=12, gap=base.short_wait(0.25), first=first, whole=True, last=True)
    return ts or []


# ---------- one Pokémon ----------

def num(s):
    d = re.sub(r"[^\d]", "", s)
    return int(d) if d else None


def row_of(texts, button, tol=0.015, past=True, middle=True):
    """the texts on a button's row, left to right: its cost ('EVOLVE 25', 'MEGA EVOLVE  40', 'PURIFY 5,000 50').
    past: only those right of the button's end (False: from its start, the button too, for a cost glued to its label).
    middle: rows matched on their middles (False: on their tops)"""
    b = button
    y = (lambda t: t[1] + t[3] / 2) if middle else (lambda t: t[1])
    x = b[0] + b[2] if past else b[0]
    return sorted((t for t in texts if abs(y(t) - y(b)) < tol and (t[0] > x if past else t[0] >= x)),
                  key=lambda t: t[0])


def costs(texts):
    """-> (stardust owned, candy owned, purify dust cost, purify candy cost) off the detail page"""
    pur = exact(texts, "PURIFY")[0]
    row = row_of(texts, pur, tol=0.02, middle=False)
    if len(row) < 2:
        raise Pass(f"can't read the purify cost row: {[t[4] for t in row]}")
    have_dust, have_candy = owned(texts)
    dust, cnd = num(row[0][4]), num(row[-1][4])
    if dust and cnd and dust != cnd * 1000 and str(dust).endswith(str(cnd * 1000)):
        dust = cnd * 1000  # the Stardust icon read as a 1 ('15,000' for 5,000): purify costs 1000 dust per candy
    if None in (dust, cnd) or not (1000 <= dust <= 20000 and dust % 1000 == 0) or not 1 <= cnd <= 20:
        raise Pass(f"purify cost reads odd: dust {row[0][4]!r} candy {row[-1][4]!r}")
    return have_dust, have_candy, dust, cnd


def dust_owned(texts):
    """the Stardust owned off the detail page, whatever the candy next to it reads (Swablu's 'SWABLU CANDY' label didn't
    read after its power-up, and cleantrades stopped with the Stardust read right: Pixel 2026-12-24)"""
    dust_l = [t for t in texts if ui.is_word(t[4], "STARDUST")]
    if len(dust_l) != 1:
        raise Pass("can't find the STARDUST label")
    x, y, w, _ = dust_l[0][:4]
    up = [t for t in texts if 0 < y - t[1] < 0.045 and t[0] < x + w and x < t[0] + t[2]]
    if not up:
        raise Pass("can't read the Stardust owned")
    dust_n = max(up, key=lambda t: t[1])
    if (dust := num(dust_n[4])) is None:
        raise Pass(f"can't read the Stardust owned: {dust_n[4]!r}")
    return dust


def owned(texts):
    """-> (stardust owned, candy owned) off the detail page"""
    have_dust = dust_owned(texts)
    # candy owned: the number above the 'X CANDY' label. The label can wrap ('PHANTUMP' / 'CANDY'), and a family
    # that can mega evolve puts candy top right, with Candy XL and mega energy in a second row
    xl = lambda l: any(ui.norm(u[4]) == "XL" and 0 < u[1] - l[1] < 0.025 and u[0] < l[0] + l[2] and l[0] < u[0] + u[2]
                       for u in texts)  # 'SNORLAX CANDY' / 'XL' wrapped: that's Candy XL
    labs = [t for t in texts if re.search(r"(^|\s)CANDY$", ui.norm(t[4])) and t[1] < 0.8 and not xl(t)]
    labs = [max((u for u in texts if 0 < l[1] - u[1] < 0.025 and u[0] < l[0] + l[2] and l[0] < u[0] + u[2]),
                key=lambda u: u[1], default=l) if ui.is_word(l[4], "CANDY") else l for l in labs]
    labs = sorted(set(labs), key=lambda t: (round(t[1], 2), t[0]))[:1]  # the candy row is above the XL / mega energy row
    up = [t for l in labs for t in texts if 0 < l[1] - t[1] < 0.045 and t[0] < l[0] + l[2] and l[0] < t[0] + t[2]
          and ui.count_text(t[4]) is not None]  # (the candy icon can read as a '•' before it)
    if len(up) != 1:
        raise Pass(f"can't read the candy owned: {[t[4] for t in up]}")
    return have_dust, ui.count_text(up[0][4])


def purify(info, species=None):
    """PURIFY once, YES once, wait for the animation to finish. species: the speciesIds it is: a YES/NO naming one of
    them is this one too, when the page's name misread (Machop's reads 'doyew'). -> the new CP"""
    t0 = time.time()
    def page():
        seen = look()
        return seen, ui.detail_info(seen[1]) if ui.classify(seen[1]) == "detail" else {}
    # an unread CP may be the page still drawing (Qwilfish's read CPNone 1 look in 2, 2026-12-09): look again
    (_, texts, _, bounds), now = base.settle(page, lambda p: p[1].get("cp"), timeout=None, gap=0.15, tries=6)
    if not info["cp"] or (ui.alnum(now.get("name")), now.get("cp")) != (ui.alnum(info["name"]), info["cp"]):
        raise Again(f"{info['name']} CP{info['cp']} then {now.get('name')} CP{now.get('cp')}")
    pur, (_, texts, _, bounds) = low_button(lambda tx: p[0] if len(p := exact(tx, "PURIFY")) == 1 else None,
                                            (None, texts, None, bounds))
    if pur is None:
        raise Again(f"{info['name']} CP{info['cp']}: no PURIFY")
    press(pur, bounds)
    # the YES/NO box slides in: YES is tapped once two looks agree on where it is, as evolve and mega do. A YES read
    # on the first look (0.82 down, mid-slide; it settles at ~0.57) missed and the box closed (Qwilfish, 2026-12-09)
    ask_of = lambda tx: " ".join(t[4] for t in tx if "purify" in t[4].lower() or t[4].strip().endswith("?"))
    spot = lambda tx: (round(y[0][1], 2) if "want to purify" in ask_of(tx) and len(y := exact(tx, "YES")) == 1
                       else None)  # (YES only: OCR can miss the pale NO)
    got, texts, bounds = base.steady(spot, tries=25, gap=base.poll_gap(0.12))
    if got is None:
        base.tap_missed("PURIFY")
        keep_capture("nopurifydialog")
        raise Stop("no purify YES/NO after tapping PURIFY")
    ask, yes = ask_of(texts), exact(texts, "YES")
    t1 = time.time()
    named = re.search(r"purify\s+(.+?)\s*\?", ask, re.I)
    if ui.alnum(info["name"]) not in ui.alnum(ask) and named and ui.names_species(named.group(1), species):
        log(f"  name read {info['name']!r}, the purify box says {named.group(1)}: the same species")
    elif ui.alnum(info["name"]) not in ui.alnum(ask):
        no = exact(texts, "NO")
        if len(no) == 1:
            press(no[0], bounds)
        raise Stop(f"the purify dialog names someone else: {ask!r} (wanted {info['name']})")
    press(yes[0], bounds)
    end = time.time() + 40
    while time.time() < end:  # done = no PURIFY, POWER UP back, CP changed (the first frame after YES is stale)
        time.sleep(base.poll_gap(0.15))
        try:
            screen, texts, _, _ = look()
        except ui.Refused:
            continue
        if screen == "detail" and not exact(texts, "PURIFY") and any(ui.is_word(t[4], "POWER UP") for t in texts):
            cp = ui.detail_info(texts)["cp"]
            if cp and cp != info["cp"]:
                log(f"  timing: to dialog {t1 - t0:.1f}s, animation {time.time() - t1:.1f}s")
                base.proof("purify", True, f"CP{info['cp']} -> CP{cp}")
                return cp
    base.proof("purify", False)
    keep_capture("purify")
    raise Stop("purify didn't finish in 40s")
