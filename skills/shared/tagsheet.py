#!/usr/bin/env python3
"""Shared reads and taps: a search typed until the bar reads back exactly, who's on the detail page (name, CP,
HP, weight, height), its tag chips, the caught date at the bottom of the page, and the tag sheet's rows and ticks.

It used to retag Nope legendaries, Ultra Beasts, Meltan and Melmetal (Remote Trade + RT, or Spot Transfer). Nothing
tags Nope now: verdict.py gives those tags at the door, with the same rules.
"""
import datetime, os, random, re, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import ui
import base
import pages
from base import Stop, log, keep_capture, go, look, wait_for
import search
from rules import held

# ---------- search: start and end of the bar both read back ----------

_views = []
_for = [None]  # the search search_exact() is typing: only its views count


def strict(got, q):
    """the bar text vs q, symbol for symbol, and once more off a 3x look (ui.sharp). A long search shows only its
    end while typing and only its start after Return: note which part matched, search_exact() adds them up.
    The sharp read can drop a thin last letter ('...,!xx' for '...,!xxl') that the caller's read has: either read
    showing all of it counts."""
    reads = [got]
    if ("!" in q or (bar_view(got, q) or ("",))[0] != "all") and ui.near_len(got, q):  # the sharp read keeps the '!'s
        box = ui.search_box(ui.ocr(ui.sharp()))
        if box:  # (the search panel's bar isn't found that way: keep the caller's read)
            reads.insert(0, ui.search_text(box))
    views = [v for v in (bar_view(g, q) for g in reads) if v]
    if not views:
        return False
    if _for[0] in (None, q):  # (an edit also checks the bar still holds the last search: not q's view)
        _views.append(next((v for v in views if v[0] == "all"), views[0]))
    return True


def bar_whole(got, q):
    """this read of the bar is all of q, allowing for what OCR does: a '!' read as '.', ':' or 'l', a '&' as '8', a '*' as
    '"', a 0 as an o (and back), an l as '|' or '/'. It can drop a '*' with more typed after it ('683,4&shadow'), but
    a missing last one may be untyped: '3*,4' is dex 4"""
    swaps = {"!": "[!.|il1:']", "&": "[&8a]", "*": '[*"]?', "0": "[0o]", "o": "[o0]", "l": "[l|1I/]"}
    pat = lambda s: "".join('[*"]' if ch == "*" and k == len(s) - 1 else swaps.get(ch.lower()) or re.escape(ch)
                            for k, ch in enumerate(s))
    magnifier = r"(?:q|9|[^\w&!*]){0,3}?"  # the magnifier glued on in front (read as Q, 9, < or ,)
    if re.fullmatch(magnifier + pat(q), got, flags=re.I):  # ...but one that's really gone leaves nothing there
        return True
    # the bar's (x) glued on at the end, a '*' or '*,' read twice ('530&3**,4*&shadowx', '144&3*,*,4*&!galar')
    g2 = re.sub(r"(?:\*[,.])+\*,", "*,", re.sub(r"(?:\*,)+", "*,", re.sub(r"\*+", "*", re.sub(r"[x×⊗]$", "", got))))
    return got != g2 and bar_whole(g2, q)


def bar_view(got, q):
    """-> ('all' | 'end' | 'start', how many symbols) of q this read of the bar shows, or None"""
    cut = re.sub(r"\s+[x×⊗]$", "", got or "")  # a long search's start, cut off, with the bar's (x) glued on ('...,@ x')
    if cut != (got or "") and (v := bar_view(cut, q)) and v[0] == "start":
        return v
    s = re.sub(r"\s", "", got or "").lower()
    if s and bar_whole(s, re.sub(r"\s", "", q)):
        return "all", len(s)
    s = re.sub(r"^[<‹]?[q9]?(?=#)", "", s)  # the magnifier glued on
    s = re.sub(r"^[,.'`]+", "", s)  # the panel's cursor end can read as a stray ","
    s = re.sub(r"^[•·]+", "", s)  # the magnifier read as a dot, in front of a start with no last '&' (Pixel,
    # '•215&!hisui&dynamax&!gigantamax' for '...&', 2026-11-29). bar_whole allows it only on a whole read
    Q = re.sub(r"\s", "", q).lower()
    if Q.startswith("#") and s.startswith("9") and s[1:2] != "#":  # a first '#' alone can read as '9' ('9nope&#old')
        s = "#" + s[1:]
    s, Q = re.sub(r"[i|]", "l", s), re.sub(r"[i|]", "l", Q)  # OCR reads 'xxl' as 'xxI' or 'xx|': one letter here
    bang = re.sub(r"^[q9]?[il|]", "!", s)  # the end of a long search: a '!' at its start reads as 'I' or 'QI'
    if bang != s and len(s) >= 15 and Q.endswith(bang):
        s = bang
    # OCR's swaps, one symbol for one ('!shadow&llucky', '!xxl&!4"&:3"'). Only where q has that symbol: a lost one
    # still fails (shorter)
    swaps = {"!": "l.1:'", "&": "8a", "*": '"', "0": "o", "o": "0", "l": "1/"}
    same = lambda a, b: len(a) == len(b) and all(x == y or x in swaps.get(y, "") for x, y in zip(a, b))
    if same(s, Q):
        return "all", len(s)
    if 15 <= len(s) < len(Q) and same(s, Q[-len(s):]):
        return "end", len(s)
    if 15 <= len(s) < len(Q) and same(s, Q[:len(s)]):
        return "start", len(s)
    return bar_view(s[1:], q) if s[:1] in ("q", "9", "<", "‹") else None  # the magnifier glued on a long search's start


def ios_start(q):
    """iPhone: a long search shows only its end, after Return too. Open the bar, put the cursor at the start
    (cmd+Left) and read that, then Return again (the same search). A Return on a bar whose text didn't change never
    closes the panel, a 2nd one neither (iPhone 2026-12-31: 6 of 6, and /trade stopped on 'didn't come back with a
    count'): an A and a delete first (search.nudge_bar). -> False when the search isn't on the list any more"""
    bounds = look()[3]
    search.click(0.45, search.BAR_Y, bounds, gap=search.BAR_GAP)
    for _ in range(10):
        time.sleep(0.3)
        if ui.search_panel(ui.ocr(ui.capture()[0])):
            break
    else:
        return True  # (the panel never opened: the list still shows the search)
    base.key("left", cmd=True)
    for _ in range(6):
        time.sleep(0.3)
        got, _ = search.panel_text()
        if strict(got, q) and _views[-1][0] in ("start", "all"):
            break
    if not search.nudge_bar(q):  # it emptied the bar
        return False
    base.key("return")
    closed = False
    for _ in range(16):
        time.sleep(0.25)
        texts = look()[1]
        if not ui.search_panel(texts) and ui.classify(texts) == "list":
            closed = True
            break
    base.proof("start-return", closed)
    if not closed:
        log("the panel didn't close after Return")
    return closed


def search_exact(q, gap_ok=False, edit=False, live=False):
    """type q until the bar reads back all of it. -> the results' OCR texts.
    gap_ok: a search too long for its start and end to meet may leave a middle unread, if there's no '!' in it. Only
    for a search that just counts: one that tags goes through savedsearch.long_search, which checks every piece.
    edit: when the bar holds the last search, edit its end instead of typing q whole (search.edit_tail).
    live: only the count matters: read it with the keyboard up when it can (search.count_live)"""
    q = search.amp(q)  # (as start_search types it: strict checks the bar against that, and only q's views count)
    Q = re.sub(r"\s", "", q)
    _for[0] = q
    try:
        return _search_exact(q, Q, gap_ok, edit, live)
    finally:
        _for[0] = None


def count_exact(q, edit=False, live=False):
    """type q and make sure the bar holds exactly q: a lost '!' would turn '!galar' into 'galar'. -> result count.
    An unread count is looked at twice more (Android: a sharp shot), then q is typed again, 3 times in all.
    edit: when the bar holds the last search, edit its end instead of typing q whole. live: read the count with the
    keyboard up when every result shows above it (search.count_live)"""
    for attempt in range(3):
        texts = search_exact(q, gap_ok=True, edit=edit and not attempt, live=live and not attempt)
        for look_ in (lambda: texts, lambda: ui.ocr(ui.android.sharp() if ui.ANDROID else ui.capture()[0]),
                      lambda: ui.ocr(ui.capture()[0])):
            n = search.result_count(look_())
            if n is not None:
                return n
        log(f"  {q}: can't read the result count: typing it again")
    keep_capture("search")
    raise Stop(f"couldn't search exactly {q!r}")


def counter(cache, done=None, edit=False, live=False):
    """-> n(q): one search's count, kept in cache. A search that loses its way (a tap that lands on the map) goes
    back to the Pokémon list and tries again: twice per search, 20 times in all. done(q, count) runs after each new
    count. edit: each search edits the end of the last one where they share most of it ('...' -> '...&shadow').
    live: each count is read with the keyboard up when every result shows above it, and the next search is typed
    over it (search.count_live)"""
    import home  # (home is above tagsheet: only needed when a search gets lost)
    lost = [0]

    def n(q):
        for attempt in range(3):
            if q in cache:
                break
            try:
                cache[q] = count_exact(q, edit=edit and not attempt, live=live and not attempt)
            except Stop as e:
                lost[0] += 1
                if attempt == 2 or lost[0] > 20:
                    raise
                log(f"  {q}: {e}: back to the Pokémon list, again")
                home.start()
                continue
            if done:
                done(q, cache[q])
        return cache[q]
    return n


def group_hits(fams, prefix, count, n, seen):
    """group test (/cleanup read, /dex ★100%): fams [(key, its dex numbers)] -> the keys where
    prefix&<their dexes>&count finds something. Halves each group with hits, or tests each family alone once hits
    turn out common. n(query) -> result count. seen: [hits, families settled] so far in this pass, updated.
    When no two families share a dex number, the parts' counts add up to the group's: once the parts so far hold them
    all, the rest are 0 with no search, and the last part's count is what's left"""
    adds_up = len({d for _, ds in fams for d in ds}) == sum(len(set(ds)) for _, ds in fams)
    hits = []

    def test(g, known=None):
        """-> g's count (known: worked out, not searched. A lone family's is still searched, so one misread count
        can't make a hit)"""
        n_ = known
        if known is None or known and len(g) == 1:
            dexes = ",".join(search.dex_ranges({d for _, ds in g for d in ds}))
            n_ = n(f"{prefix}{dexes}&{count}")
            log(f"  {len(g)} families {g[0][0]}-{g[-1][0]}: {n_}")
        if not n_ or len(g) == 1:
            seen[0] += bool(n_)
            seen[1] += len(g)
            if n_:
                hits.append(g[0][0])
            return n_
        if len(g) <= 3 or (seen[0] + 1) / (seen[1] + 10) > 0.2:  # hits are common: halving costs more than one each
            parts = [[f] for f in g]
        else:
            parts = [g[:len(g) // 2], g[len(g) // 2:]]
        left = n_ if adds_up else None
        for i, part in enumerate(parts):
            if left == 0:
                seen[1] += len(part)
                continue
            got = test(part, left if left is not None and i == len(parts) - 1 else None)
            if left is not None:
                left -= got
                if left < 0:  # (a count was misread: no more working out in this group)
                    log(f"  {g[0][0]}-{g[-1][0]}: the parts hold more than {n_}: searching each")
                    left = None
        return n_

    if fams:
        test(fams)
    return sorted(hits)


def hits_again(fams, prefix, count, n, last, flip=None, size=20):
    """group_hits over all of fams, size at a time, with the last pass's hits (last: keys) as a first guess -> the keys.
    The ones that weren't hits are tested apart from the ones that were, so most groups come back 0 at once. flip: the
    opposite count term ('countcandyxl0-359' for 'countcandyxl360-'), for a count a whole family shares: a last hit
    stays one unless flip finds some of it. No flip: a last hit stays one unsearched (a 100: it never leaves)"""
    def passes(some, term):
        seen = [0, 0]
        return [h for i in range(0, len(some), size) for h in group_hits(some[i:i + size], prefix, term, n, seen)]
    was = [f for f in fams if f[0] in last]
    lost = set(passes(was, flip)) if flip else set()
    return sorted([k for k, _ in was if k not in lost] + passes([f for f in fams if f[0] not in last], count))


def _search_exact(q, Q, gap_ok, edit, live):
    for attempt in range(3):
        _views.clear()
        _, texts, _ = search.start_search(q, check=strict, edit=edit and not attempt, live=live and not attempt)
        def enough():
            got.update((k, max(n for v, n in _views if v == k)) for k, _ in _views)
            seen = got.get("start", 0) + got.get("end", 0)
            return "all" in got or seen > len(Q) or (
                gap_ok and seen and "!" not in Q[got.get("start", 0):len(Q) - got.get("end", 0)])
        got = {}
        if enough():
            return texts
        if not ui.ANDROID and "start" not in got and got.get("end"):
            if ios_start(q) and enough():  # (costs about 10 s)
                return texts
        log(f"only part of {q!r} read back ({got}): typing it again")
    keep_capture("search")
    raise Stop(f"couldn't read back all of {q!r} in the search bar")


# ---------- one Pokémon ----------

def who(texts):
    """name, CP, HP, weight, height: twins with the same name and CP still differ in weight and height"""
    info = ui.detail_info(texts)
    kg = next((t[4].strip() for t in texts if re.fullmatch(r"[\d.,]+\s*kg", t[4].strip())), None)
    m = next((t[4].strip() for t in texts if re.fullmatch(r"[\d.,]+\s*m", t[4].strip())), None)
    return info, ((info["name"] or "").replace(" ", ""), info["cp"], info["hp"], kg, m)  # OCR reads "80 h" or "80h"


def tag_chips(texts):
    """the tags under the name: between the HP line and the weight row (they can wrap onto two lines)"""
    hp = ui.hp_line(texts)
    kg = [t[1] for t in texts if re.fullmatch(r"[\d.,]+\s*kg", t[4].strip()) and t[1] > hp[1]]
    # the type icon sits in the weight row's middle, a little higher than the weight: a round one (Fighting) reads as
    # "O" (Mankey, Zamazenta, 2026-11-13: 0.007 above). A tag row sits ~0.07 above the weight, even wrapped onto two
    low = min(kg) - 0.02 if kg else hp[1] + 0.06
    return sorted(n for t in texts if hp[1] + 0.005 < t[1] < low - 0.005
                  and (n := re.sub(base.ICON, "", ui.norm(t[4])))  # Remote Trade's icon: "c Remote Trade"
                  and n not in ("DYNAMAX", "GIGANTAMAX") and not n.startswith("LUCKY POK"))


def tag_chips_sure(texts, known):
    """tag_chips, but a chip that isn't one of the known tag names gets the chips read again from a fresh look, 3x
    bigger (Android): the plain read gave GIV as GIVI, GIN or GI (CyrillJan's GIV pile, 2026-11-20: 7 of 160 left
    not sure), the sharp read GIV all 3 times. The page must still be at its top, as when texts was read.
    known: tag names, matched on letters only"""
    chips = tag_chips(texts)
    key = lambda s: re.sub(r"[^A-Z]", "", s.upper())
    if not ui.ANDROID or all(key(c) in {key(k) for k in known} for c in chips):
        return chips
    look()
    try:
        again = tag_chips(base.sharp_again())
    except StopIteration:  # no HP line in the sharp read: keep the plain one
        return chips
    log(f"  tags read again, sharp: {chips} -> {again}")
    return again


def favorite(info, texts, among):
    """the open detail page: favorite on, and the tags in among that it has off (sizes.py's XXL ones, raidteam.py's
    team members). -> the tags taken off"""
    off = held(tag_chips(texts), among)
    base.set_star(True)
    if off:
        base.set_tags(off=off)
    log(f"{info['name']} CP{info['cp']}: a favorite{', ' + '/'.join(off) + ' off' if off else ''}")
    return off


PAGE_SETTLE = 0.0  # Android, seconds after a drag of the detail page (0.7-0.9 by default, 0.25 till 2026-11-29): adb's
# drag pauses before it lifts, so the page hardly glides, and each caller reads until it sees the date or the top
IOS_PAGE_SETTLE = 0.4  # iPhone, the same (was 0.7-0.9): helper.swift's drag also holds still before it lifts,
# but the mirrored picture runs a little behind the phone, so a bit more than the Pixel (2026-11-10)


PAGE_DRAG_MS = (140, 190)  # Android: a detail page drag this quick (400-600 ms till 2026-11-29). adb's drag holds still
# before it lifts, so a quick one doesn't glide on either


def page_drag(fx, fy, tx, ty, bounds):
    """one drag of the detail page (window fractions), with its settle: the Pixel's is quick, the iPhone's as it was"""
    base.drag(fx, fy, tx, ty, bounds, settle=IOS_PAGE_SETTLE, android_settle=PAGE_SETTLE,
              ms=random.randint(*PAGE_DRAG_MS) if ui.ANDROID else None)


def scrolled_bottom(bounds, drags=2):
    """drag the detail page up to its bottom (caught date) -> texts seen there, both reads. drags: how many it takes
    from where the page is now"""
    for _ in range(drags):
        page_drag(0.08, 0.75, 0.08, 0.2, bounds)  # down the left edge: no buttons there
    reads = []
    for _ in range(2):
        _, texts, _, _ = look()
        reads.append(texts)
        if ui.ANDROID:
            reads.append(base.sharp_again())  # (the same screenshot, read 3x bigger)
            break
        time.sleep(0.3)
    return reads


def same_at_top(me, now):
    """two who() reads with a CP label at the top of the screen: the same one? The CP itself can't vote: sparkles or a
    moving part can cover it, in either read (Castform's bubble: 63 and 6399 for CP639, 2026-11-06). So the same HP, and
    a weight or height read in both, with neither one different. The HP can be misread too (37 for Tinkatink's 77, the
    read as the appraisal closed, 2026-12-02): then the CP, the weight and the height must all be read and the same"""
    sizes = [(a, b) for a, b in zip(me[3:], now[3:]) if a and b]
    if not sizes or any(a != b for a, b in sizes):
        return False
    return me[2] == now[2] or (me[1] is not None and me[1] == now[1] and len(sizes) == 2)


WEIGHT_AT_TOP = 0.55  # the weight row sits at ~0.6 at the top of the page, higher once the page has moved


def cancel_power_up(texts, bounds):
    """a drag of the detail page landed as a tap on POWER UP and its dialog is open: tap CANCEL, so nothing is spent
    (Slakoth, Pixel 2026-12-10: 12 looks at the dialog, then a stop). Only for drags: powerup.py opens the same dialog
    on purpose. -> True if it was open"""
    if not pages.power_dialog(texts):
        return False
    log("  a drag opened the power-up dialog: CANCEL")
    base.click(*pages.cancel(texts), bounds)
    left = base.settle(lambda: look()[1], lambda t: not pages.power_dialog(t), timeout=3)  # (a 2nd tap there, with
    # the dialog gone, would hit the page's X: only the next look's dialog gets one)
    base.proof("power-cancel", ui.classify(left) == "detail" and not pages.power_dialog(left))
    return True


def back_to_top(me, bounds, seen=None):
    """drag down until the CP shows. Only drag from labels that are never buttons (weight, candy, the caught box,
    form text), never from the top strip: a drag there pulls down the phone's notification shade.
    A drag at the top closes the page, so check a fresh read before each drag and size it from the weight row.
    seen: the texts of a look taken where the page is now, with nothing since (the page bottom's): the first read"""
    no_hold = False
    for _ in range(12):
        texts, seen = seen or look()[1], None  # the phone's own screenshot
        if cancel_power_up(texts, bounds):
            continue
        now = who(texts)[1] if ui.classify(texts) == "detail" else None
        kg = [t for t in texts if re.search(r"\d\s*kg$", t[4].strip())]
        # the top, shown by the CP label, or by the weight row where only the top has it (a Mewtwo's CP read as a bare
        # number with no label, every time: 2026-11-06)
        cp_top = any(t[1] < 0.15 and re.match(r"[cC]\s*[pP]", t[4].strip()) for t in texts) or any(t[1] >= WEIGHT_AT_TOP for t in kg)
        if now and (now[1:3] == me[1:3] and now[1] is not None  # same CP and HP (name reads can wobble). No CP read
                    # in either: not proof (half way down, 2026-10-31), the next line needs the top
                    or cp_top and same_at_top(me, now)):
            return
        if any(re.fullmatch(r"[cC]\s*[pP]\s*\d+", t[4].strip()) for t in texts):
            time.sleep(base.poll_gap(0.3))  # CP in sight: at the top, maybe still settling
            continue
        hold = [t for t in texts if 0.1 < t[1] < 0.8 and (t in kg or re.search(
            r"WEIGHT|HEIGHT|STARDUST|CANDY|CAUGHT|HATCHED|OBTAINED IN A TRADE|RECEIVED|MAX MOVES|WITH YOUR PARTY|THIS POK|BECOME|CAN USE|CAN FUSE|ADVENTURE EFFECT|DISTORTS", ui.norm(t[4])))]
        if hold:
            x, y = hold[0][0] + hold[0][2] / 2, hold[0][1] + hold[0][3] / 2
            # at the top the weight sits at ~0.6: move it to just short of there, any more and the page closes
            far = random.uniform(0.56, 0.58) - kg[0][1] if kg else random.uniform(0.4, 0.45)
            # (no CP in sight, so not at the top yet: a drag under 0.06 can leave it a hair short, the CP under the clock)
            page_drag(x, y, x, min(y + max(far, 0.06), 0.92), bounds)  # (the loop reads again)
            no_hold = False
        elif no_hold and now:  # twice with no label in reach, no CP in sight: a tall page's middle. The left edge has no buttons
            page_drag(0.08, 0.35, 0.08, 0.35 + random.uniform(0.4, 0.45), bounds)
            no_hold = False
        else:
            no_hold = True
            time.sleep(base.poll_gap(0.3))
    keep_capture("top")
    raise Stop(f"couldn't get back to the top of the detail page (wanted {me}, read {now})")


def caught(texts):
    ds = {m for t in texts for m in re.findall(r"\b(\d{1,2}/\d{1,2}/20\d\d)\b", t[4])}
    if len(ds) != 1:
        return None
    try:
        return datetime.datetime.strptime(ds.pop(), "%m/%d/%Y").date()
    except ValueError:
        return None


# ---------- the tag sheet ----------

# (with the misreads of TAG and POKÉMON the kept pngs have: 'TAB 1 POKÉMON', 'FAC 1 POREMON'. Not a glued 'TAB 3POKEMON':
# that was a 1, with the page's CP317 still fading out behind it)
SHEET_COUNT = re.compile(r"\b(?:(?:TA|A)?G|[TF]A[BC](?=\s*\d+\s))\s*(\d+)\s*PO[KR]")


def sheet_count(texts, path=None):
    """how many Pokémon the tag sheet's title says ('TAG 1 POKÉMON'), or None if it can't be read. The red GPS banner
    can hide the title's start: 'G 1 POKÉMON' stopped /leftovers (Pixel 2026-12-21). The G has to show, so a number
    cut short by the banner never counts. With path, a title that's all under the banner is read from under it"""
    m = SHEET_COUNT.search(" ".join(t[4] for t in texts if t[1] < 0.15).upper())  # (ui.norm drops digits)
    if not m and path and ui.gps_banner():
        m = SHEET_COUNT.search(" ".join(t[4] for t in ui.under_gps_banner(path, 0.1, 0.06, 0.9, 0.16)).upper())
    return int(m.group(1)) if m else None


def still_sheet():
    def ys(texts):
        return [(t[4], round(t[1], 2)) for t in texts]  # (boxes jitter a little between reads of a still screen)

    _, texts, _, _ = wait_for("tags")
    # two reads in a row must agree, 10 at most (this one the first), 0.25 s apart: then the last one
    _, (_, texts, path, bounds) = base.steady(lambda s: ys(s[1]), tries=9, gap=0.25, look=lambda: wait_for("tags"),
                                              first=ys(texts), whole=True, last=True)
    return texts, path, bounds

