#!/usr/bin/env python3
"""The search list's saved searches: read their labels, run one, add to it, type a long search, and tag everything a
search finds (tag_pile: long press, SELECT ALL, tag)."""
import os, re, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import ui
import base
from base import Stop, log, keep_capture, look, wait_for
import search
from taps import press, select_all, settled_tiles
from tagsheet import still_sheet, search_exact, sheet_count
from rules import CLEAN, TRANSFER
import pokedb

UNTAGGED_ONLY = {"PvpC1", "PvpC2", CLEAN}  # their own search already has !# (and on the Pixel PvpC1 fills the bar)


def key(s):
    """'Clean Trades' / 'CleanTrades' / 'Clean' + 'Trades' -> 'cleantrades'. 'PvpC1' read as 'PvpCl' still matches"""
    return re.sub(r"[il1|]", "l", re.sub(r"[^a-z0-9|]", "", s.lower()))


def same_l(s):
    """OCR mixes up l, i, I, 1 and | ('countcandyx10-359'), and reads '!' as ':', and sees a dot for it or next to it
    ('&.!ultrabeast'). The iPhone read a comma as a dot ('13.143.202.242.289.977&costume', /cleantrades stopped,
    2026-11-19): no search has a dot"""
    return re.sub(r"[il1|!:]", "l", re.sub(r"&\.!?", "&!", re.sub(r"\s", "", s.lower()))).replace(".", ",")


# ---------- the saved searches ----------

def panel():
    """the search panel with an empty bar and the shortcuts showing -> texts, bounds. Android: the shortcuts show
    above the keyboard too, so it stays up (the texts on and just above it are left out)"""
    for attempt in range(3):
        if search.clear_search() == "list":
            search.open_panel(look()[3])
        for _ in range(8):
            time.sleep(search.POLL)
            path, bounds = ui.capture()
            texts = ui.ocr(path)
            fav = any(ui.is_word(t[4], "FAVORITE") for t in texts)
            if less := ui.see_less(texts):  # left on its Recent page: back to the shortcuts
                search.click(*ui.center(less), bounds)
                continue
            kb =next((t[1] for t in texts if ui.ANDROID and t[4].strip() == "?123" and t[1] > 0.5), None)
            if kb is not None:
                if fav:
                    return [t for t in texts if t[1] < kb - 0.3], bounds  # (its suggestion strip too)
                base.key("back")  # hides the keyboard only: the panel stays
                continue
            if fav:
                return texts, bounds
    keep_capture("panel")
    raise Stop("the search panel with the saved shortcuts didn't show")


def labels(texts):
    """shortcut labels on the panel -> {key: (top line's box, count under it or None)}. A label can wrap ('Clean' /
    'Trades'), and the count sits under the last line"""
    fav = next(t[1] for t in texts if ui.is_word(t[4], "FAVORITE"))
    rec = min([t[1] for t in texts if ui.is_word(t[4], "RECOMMENDED")] or [1.0])
    boxes = sorted((t for t in texts if fav + 0.03 < t[1] < rec), key=lambda t: t[1])
    mid = lambda t: t[0] + t[2] / 2
    under = lambda t, u: 0.005 < u[1] - t[1] < 0.04 and abs(mid(t) - mid(u)) < 0.05
    out, used = {}, set()
    for t in boxes:
        if id(t) in used or re.fullmatch(r"[\d,]+", t[4].strip()):
            continue
        lines = [t]
        while (nxt := next((u for u in boxes if under(lines[-1], u) and id(u) not in used
                            and not re.fullmatch(r"[\d,]+", u[4].strip())), None)):
            lines.append(nxt)
            used.add(id(nxt))
        n = next((u for u in boxes if under(lines[-1], u) and re.fullmatch(r"[\d,]+", u[4].strip())), None)
        out[key("".join(l[4] for l in lines))] = (t, int(n[4].replace(",", "")) if n else None)
    return out


def find_label(labs, name):
    """name's label in labels() -> (its middle x, its top y, count or None), or None. Android OCR can read a
    whole row of labels as one box ('1 years old IV Check Need Candy Lucky Dex'): then the name's middle x is
    guessed from where its letters sit in the box, and its count is unknown. The name must start a word in the box:
    100+km is no match for a 0-100km label"""
    k = key(name)
    if k in labs:
        t, n = labs[k]
        return t[0] + t[2] / 2, t[1], n
    for t, _ in labs.values():
        raw = t[4]
        keyed = [(i, key(c)) for i, c in enumerate(raw) if key(c)]  # the raw index of each key letter
        letters = "".join(c for _, c in keyed)
        at = letters.find(k)
        while at >= 0:
            first, last = keyed[at][0], keyed[at + len(k) - 1][0]
            if first == 0 or raw[first - 1].isspace():
                return t[0] + t[2] * (first + last + 1) / 2 / len(raw), t[1], None
            at = letters.find(k, at + 1)
    return None


def results(texts=None):
    """the search ran: panel closed, list showing. -> its count (0 when no tiles). texts: a look taken after
    the search, read first"""
    for _ in range(16):
        if texts is None:
            time.sleep(search.POLL)
            _, texts, _, _ = look()
        if not ui.search_panel(texts) and ui.classify(texts) == "list":
            n = search.result_count(texts)
            if n is not None:
                if ui.gps_banner_solid():  # (read from under it, ui.solid_ink)
                    base.proof("solid-count", True, str(n))
                return n
            if not ui.tiles(texts) and n is None:
                if not settled_tiles():
                    return 0
        texts = None
    keep_capture("results")
    raise Stop("the search didn't come back with a count")


# seconds a tap on a shortcut gets to close the panel. The game counts every shortcut's search as the panel opens, and a
# tap in that time runs only once it's done: 6-10 s on a slow Pixel. At 3 s the script called it missed, cleared the
# search that then ran, and opened the panel (and the counting) again, 3 times over (/cleantrades, PvpC1, 2026-12-24)
TAP_LATE = 12


def run_shortcut(name, suffix=""):
    """tap a saved search, then add suffix to its end. -> the count, or None if this account has no such shortcut"""
    for attempt in range(3):
        texts, bounds = panel()
        lab = find_label(labels(texts), name)
        if not lab:
            log(f"no {name!r} shortcut on this account: {sorted(labels(texts))}")
            search.close_panel(bounds)
            return None
        x, y, n = lab
        if n == 0:  # (a suffix only narrows it)
            log(f"{name}: 0")
            search.close_panel(bounds)
            return 0
        search.click(x, y - 0.055, bounds)  # the round button above the label
        long_press = lambda texts: any("MANAGE FAVORITE" in ui.norm(u[4]) for u in texts)
        _, texts, _, bounds = base.settle(look, lambda v: long_press(v[1]) or not ui.search_panel(v[1]), timeout=TAP_LATE)
        base.proof("shortcut-tap", not ui.search_panel(texts), name)
        if long_press(texts):  # the tap landed as a long press
            log(f"{name}: the shortcut tap was a long press: again")
            base.tap_x(bounds)  # the box's X
            time.sleep(1.0)
            continue
        if ui.search_panel(texts):  # still up after all that: the tap never landed (Pixel, the first search after
            base.tap_missed("saved search")
            log(f"{name}: the shortcut tap didn't take: again")  # the sign-in check, 2026-11-06 and 2026-11-12)
            continue  # panel() looks again before the next tap: a late tap that ran the search gets cleared first
        got = results(texts)
        if got == 0 and n is None:  # no count on its label. A tap types nothing, so this is a real 0. A nudge here could
            log(f"{name}: 0")  # change it: a bar the search fills loses its last character (PvpC1 0 -> 1182, 2026-11-06)
            return 0
        if got == 0:  # its label says there are some: the game didn't run it
            if search.rerun_blank(None, bounds) is None:
                continue
            got = results()
            if got != n:  # the nudge changed the search, or the label is old: nothing may act on this list
                raise Stop(f"{name}: its label says {n}, but after a nudge the search shows {got}")
        if not suffix:
            log(f"{name}: {got}")
            return got
        if append(suffix, bounds):
            got2 = results()
            log(f"{name} {suffix}: {got2} (of {got})")
            if got2 > got:
                raise Stop(f"{name}{suffix} shows {got2}, more than {name}'s {got}: the suffix didn't land as an AND")
            return got2
    keep_capture("shortcut")
    raise Stop(f"couldn't run the {name!r} shortcut{' + ' + suffix if suffix else ''}")


BAR_SEEN = [None]  # bar_end's last look at the panel (append reads the bar from it: no look more)


def panel_up():
    BAR_SEEN[0] = ui.ocr(ui.capture()[0])
    return ui.search_panel(BAR_SEEN[0])


def bar_end(bounds=None, taps=2):
    """tap the filled bar until the panel opens (the iPhone drops a bar tap now and then, and a tap while the list
    still loads does nothing), then put the cursor at its end. -> False if the panel never opened"""
    bounds = bounds or look()[3]
    for tap in range(taps):
        search.click(0.45, search.BAR_Y, bounds, gap=search.BAR_GAP)
        if base.settle(panel_up, bool, timeout=3):
            break
        base.tap_missed("search bar")
        if tap < taps - 1:
            log("  the tap on the search bar didn't open it: tapping it again")
    else:
        return False
    if ui.ANDROID:
        ui.android.shell("input keyevent KEYCODE_MOVE_END")
    else:
        base.key("right", cmd=True)
    return True


def append(suffix, bounds=None, before=None):
    """tap the filled bar, type suffix at the end, Return. False if the bar doesn't end with it (cleared after).
    before: the search already in the bar. When the bar still ends with it, nothing landed (the iPhone has lost a
    whole typed piece now and then): it types the piece once more"""
    search.LAST["q"] = None  # (the bar won't hold start_search's last one)
    if before and before.endswith("&") and suffix.startswith("&"):
        suffix = suffix[1:]  # a typed search ends in '&' already (search.amp): no '&&'
    suffix = search.amp(suffix)  # (its own end: no autocomplete chips over the top row either)
    bounds = bounds or look()[3]
    if not bar_end(bounds):
        return False
    want = same_l(suffix)
    if len(want) > 24:  # a long one doesn't fit in the bar: only its end shows
        want = want[-24:]
    ends = (want, want[:-1])  # (OCR can drop the last '&': the rest showing is the piece landed)
    if not before and BAR_SEEN[0]:  # what the bar held when the panel opened: a saved search's. When nothing typed
        # lands, it still ends with that, and the piece is typed once more (iPhone 2026-11-19: no key of a Clean Trades
        # suffix landed, the panel up, and /cleantrades stopped on 'couldn't run the shortcut')
        box = ui.search_box(BAR_SEEN[0])
        before = box and ui.search_text(box)
    old = same_l(before.rstrip("&"))[-16:] if before else None  # (its last '&' may not read)
    for attempt in range(2):
        base.type_text(suffix)
        for i in range(6):
            time.sleep(search.POLL)
            texts = ui.ocr(ui.android.sharp()) if ui.ANDROID and i % 2 else ui.ocr(ui.capture()[0])
            if any(same_l(ui.search_text(t)).endswith(ends) for t in texts):  # (search_text drops the bar's (x),
                # read as ' (x' or ' *' after the piece: /leftovers stopped with the piece in the bar, iPhone 2026-12-16)
                base.key("return")
                return search.unblank(suffix, bounds)
        if attempt or not old or not any(o_as_0(same_l(ui.search_text(t))).rstrip("&").endswith(o_as_0(old)) for t in texts):  # (the bar's read
            # ends in the '&' old was cut from: 'w&!shiny&!costume&!background&', iPhone 2026-12-09)
            break
        log(f"  {suffix!r} didn't land in the bar: typing it again")
        if not ui.ANDROID:  # the panel can be up with no keyboard (a late 2nd bar tap): a tap in the bar brings it back
            search.click(0.45, search.BAR_Y, bounds, gap=search.BAR_GAP)
            time.sleep(0.8)
            base.key("right", cmd=True)
    keep_capture("append")
    log(f"the bar doesn't end with {suffix!r}: {[t[4] for t in texts if t[1] < 0.62 and '&' in t[4]]}")
    search.close_panel(bounds)
    return False


def append_all(pieces, before):
    """the Pixel: append() for many pieces at once, the bar opened once and Return pressed once, after the last (each
    piece's end is still read back before the next one goes in). False if one didn't land (the bar is emptied)"""
    search.LAST["q"] = None
    bounds = look()[3]
    if not bar_end(bounds):
        return False
    for piece in pieces:
        piece = search.amp(piece[1:] if before.endswith("&") and piece.startswith("&") else piece)
        want = same_l(piece)[-24:]  # (a longer end doesn't fit in the bar)
        base.type_text(piece)
        looks = iter(range(100))

        def landed():
            texts = ui.ocr(ui.android.sharp() if next(looks) % 2 else ui.capture()[0])
            return any(same_l(ui.search_text(t)).endswith((want, want[:-1])) for t in texts)
        if not base.settle(landed, bool, timeout=5):
            keep_capture("append")
            log(f"the bar doesn't end with {piece!r}")
            search.close_panel(bounds)
            return False
        before += piece
    base.key("return")
    return search.unblank(piece, bounds)


def o_as_0(s):
    """the iPhone reads a 0 in the bar as an O ('#Rero||&O*,1*,2*&', 2026-12-09): an o made a 0, on both sides of a check"""
    return s.replace("o", "0")


HEAD_MAX, PIECE_MAX = 28, 24  # what the Pixel's bar shows of a whole search, and what append() checks of its end


def long_search(q):
    """search_exact for a search too long to read back from the bar (it shows ~30 characters): type a head short
    enough to read back whole, then append the rest a few '&' terms at a time, each one's end checked, and none may
    grow the count. -> the count"""
    if len(q) <= 2 * HEAD_MAX:
        search_exact(q)
        return results()
    terms = re.split(r"(?=&)", q.rstrip("&"))  # (no lone '&' piece: search_exact and append end each piece with one)
    head = terms.pop(0)  # (an AND's order doesn't matter: the terms that narrow it go first, then the count terms,
    terms = sorted(dict.fromkeys(terms), key=lambda t: (t.startswith("&!"), t.startswith("&count")))  # the `&!` ones
    # last, so an empty one stops early: a count term is often what empties it (specieswise, 2026-11-25: about 45 s a
    # search with it last). No repeats. A count term works anywhere in a search: SEARCH.md, tried 2026-11-23)
    if len(head) >= HEAD_MAX and (short := next((t for t in terms if len(t) <= HEAD_MAX), None)):  # too long to read
        # whole (its '&' too): a shorter term goes first, and this one after it, its end checked (append). The iPhone
        # had to scroll the bar to read such a head's start, and that worked once a session (tagsheet.ios_start,
        # 2026-12-31: 'cp173,cp383,cp470,cp692,cp1184' in /trade's tags)
        terms.remove(short)
        terms.insert(0, "&" + head)
        head = short[1:]
    while terms and len(head + terms[0]) <= HEAD_MAX:
        head += terms.pop(0)
    for again in (False, True):  # a piece that won't go in (the iPhone's check that a blank search really ran, its A
        # unseen, empties the bar: 2026-12-09) gets the whole search typed once more, from its head
        left = list(terms)
        search_exact(head)
        n = results()
        done = search.amp(head)  # (as typed)
        if ui.ANDROID and not again and n and left:  # all the pieces, one Return
            pieces = []
            while left:
                pieces.append(left.pop(0))
                while left and len(pieces[-1] + left[0]) <= PIECE_MAX:
                    pieces[-1] += left.pop(0)
            if not append_all(pieces, done):
                log("  typing the whole search again, a piece at a time")
                continue
            n2 = results()
            if n2 > n:
                raise Stop(f"adding {''.join(pieces)!r} showed {n2}, more than {n}: it didn't land as an AND")
            n = n2
        while left and n:  # (0 stays 0: an AND only narrows it)
            piece = left.pop(0)
            while left and len(piece + left[0]) <= PIECE_MAX:
                piece += left.pop(0)
            if not append(piece, before=done):
                if again:
                    raise Stop(f"couldn't add {piece!r} to the search {q!r}")
                log(f"  couldn't add {piece!r}: typing the whole search again")
                break
            done += search.amp(piece[1:] if piece.startswith("&") else piece)  # (as append typed it)
            n2 = results()
            if n2 > n:
                raise Stop(f"adding {piece!r} showed {n2}, more than {n}: it didn't land as an AND")
            n = n2
        else:
            break
    log(f"{q}: {n}")
    return n


# ---------- tagging a whole search ----------

def tag_pile(name, tag, suffix=None, off=(), query=None):
    """tag everything in a shortcut's search + suffix (default: the ones that don't have the tag yet), and take the
    off tags away from them. query: a typed search instead of the shortcut. tag None: only take the off tags away. The
    search must leave out the tag itself (or have the off tags): afterwards the same search has to come back empty.
    -> how many it tagged, None when this account has no such shortcut"""
    if suffix is None:
        suffix = "" if name in UNTAGGED_ONLY else f"&!#{tag}"
    find = (lambda: long_search(query)) if query else (lambda: run_shortcut(name, suffix))
    n = find()
    if not n:
        return n
    btn, got, texts, bounds = select_all("TAG", n, poll=search.POLL)
    if got != n:
        keep_capture("count")
        search.leave_multiselect(texts, bounds)
        raise Stop(f"{name}: SELECT ALL picked {got}, but the search shows {n}: nothing tagged")
    press(btn, bounds)
    wait_for("tags")
    texts, path, bounds = still_sheet()
    if sheet_count(texts, path) != n:
        head = " ".join(t[4] for t in texts if t[1] < 0.15)
        keep_capture("sheet")
        close_sheet(texts, bounds)
        raise Stop(f"the tag sheet says {head!r}, wanted {n}")
    def give_up(why):
        texts, _, bounds = still_sheet()
        close_sheet(texts, bounds)
        raise Stop(why)
    # (ui.norm drops digits: 2XL is XL on the sheet)
    for t, v in [*((t, False) for t in off), *([(tag, True)] if tag else [])]:
        T = ui.norm(t)
        ticks = base.show_tag(T)
        if ticks is None:
            give_up(f"no {t} tag on this account: nothing tagged")
        if ticks.get(T) is v:  # the search said none have tag and all have off: a tick here is a misread or a partial mark
            give_up(f"{t} already shows {'a' if v else 'no'} tick for this lot: nothing tagged")
        if base.set_tick(T, v, t, ticks).get(T) is not v:
            keep_capture("tick")
            give_up(f"tapped {t} but its tick didn't change: nothing tagged")
    texts, _, bounds = still_sheet()
    if tag == TRANSFER:  # never opened, so their records stay: dbsweep.py deletes them (cleantrades.py runs it next)
        pokedb.sweep_due(due=True)
    press(next(t for t in texts if ui.is_word(t[4], "DONE")), bounds)
    wait_for("list", timeout=8)
    rest = results() and find()  # the list may drop them on its own: then no need to type the search again
    if rest:
        raise Stop(f"{name}: tagged {n} {tag or ''}, but {rest} are still in the search")
    log(f"{name}: tagged {n} {tag or ''}" + "".join(f", took off {t}" for t in off))
    return n


def tag_shortcuts(pairs, must=False):
    """tag_pile for each (saved search, tag). One this account doesn't have is skipped, or stops the run (must)
    -> {saved search: how many it tagged}"""
    out = {}
    for name, tag in pairs:
        n = tag_pile(name, tag)
        if n is None and must:
            raise Stop(f"no {name!r} saved search on this account: can't tell which ones need {tag}")
        out[name] = n or 0
    return out


def close_sheet(texts, bounds):
    """leave the tag sheet unsaved by the round X under DONE (the iPhone has no CANCEL either, 2026-11-20), then
    multi-select"""
    d = next(t for t in texts if ui.is_word(t[4], "DONE"))
    press((d[0] + d[2] / 2 - 0.03, d[1] + 0.075, 0.06, 0.03, ""), bounds)
    _, texts, _, bounds = wait_for("list")
    search.leave_multiselect(texts, bounds)
