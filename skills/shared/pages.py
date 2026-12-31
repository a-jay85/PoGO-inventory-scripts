#!/usr/bin/env python3
"""Whole screens that belong to one script, and the way out of each, for every other script. /trade's lobby left up,
/gift's gift list, /gymfeed's gym: whichever script runs next gets out the way the owner does.

Each screen's reader lives here, and its owner's own classify calls it, so there is one copy of each. The way out is
the tap its owner already uses to leave it. home.unstick (every script's step out of a screen it doesn't know) tries
popups.py, then these, then Back (Android) or opening the game again (iPhone). A script's own screens never get here:
its own classify knows them first.

Only taps that leave: X, the trade's exit door, NO, CANCEL, the YES on "cancel this trade?", RECENT in the trade's
sort menu, CAN RECEIVE A GIFT in the gift sort menu, a tap on the screen that says a friend's Remote Trade finished.
Never CONFIRM, never the trade warning's YES, never BATTLE.
No trade can be live on the phone: /trade holds the phone's lock (session.ready) for its whole run.

Not here: /dex's pages (Pixel only: Back leaves them), the account switch's screens (Back, and never near SIGN OUT),
the gym's berry menu (Back).

  python3 pages.py <png>...     which page each screenshot shows, and where its way out would tap (nothing is tapped)
"""
import re, sys, time

import ui
import base
import popups  # once_more: the same 'keeps coming back' rule as its boxes
import search

EXIT_DOOR = (0.09, 0.115)  # the trade's exit door, top left: leave the trade
SCREEN_MIDDLE = (0.5, 0.6)  # a tap anywhere on a full-screen card that waits for one (iPhone 2026-12-01: under the words)
GYM_SORT_BUTTON = (0.85, 0.93)  # the gym badge list's sort button, bottom right; its menu's X sits in the same spot
CP_RE = re.compile(r"^\W*[cC][pP]\s*\d{2,4}\W*$")
# '0d 3h 7m' on a gym Pokémon's page. OCR reads any 0 as O: 'Od 3h 7m.', 'Od 12h Om'
DEFEND_RE = re.compile(r"\b[0-9O]+d\s*[0-9O]+h\s*[0-9O]+m")
MOVIE = 45  # seconds a trade's animation may take, as /trade's finish waits
left = {}  # page name -> the times it was left lately


def words(texts):
    return ui.Words(texts)


# ---------- /trade's screens ----------

def trade_leave(texts):
    """'Do you want to cancel this trade?' after the exit door: YES / NO"""
    return "CANCEL THIS TRADE" in ui.joined(texts)


def trade_warning(texts):
    """'Are you sure you want to trade?' before the confirm screen"""
    return "ARE YOU SURE YOU WANT TO TRADE" in ui.joined(texts)


def confirm_label(texts):
    """the trade's CONFIRM button (CANCEL once tapped), left of the middle"""
    for t in texts:
        if t[0] < 0.3 and 0.45 < t[1] < 0.6 and ui.is_word(t[4], "CONFIRM", "CANCEL"):
            return t
    return None


def trade_confirm(texts):
    # one stray letter after KM is OCR's: the Pixel read '4,083.8 kml' (2026-11-13: /trade stopped, 'screen is lobby')
    return bool(confirm_label(texts)) and any(re.search(r"\d\s*KM[A-Z|]?$", ui.up(t)) for t in texts)


def trade_sortmenu(texts):
    """the trade picker's sort menu"""
    w = words(texts)
    return "RECENT" in w and any(x.startswith("COMBAT POWER") for x in w)


def trade_waiting(texts):
    j = ui.joined(texts)
    return "WAITING FOR" in j and "TRADING" in j


def trade_lobby(texts):
    """in the trade, nothing picked: "Waiting for ... to select their Pokémon", picker button below"""
    return bool(re.search(r"\bME LV", ui.joined(texts)))


def trade_picker(texts):
    """the trade's Pokémon list: only a POKÉMON header (storage has TAGS and EGGS tabs beside it). The SPECIAL TRADES
    REMAINING line shows only while no search is on: the picker keeps the last search between trades. A pile search can
    leave fewer than 3 tiles, or none: then the distance search in the bar vouches for it, or the count over it, '(2)'
    (Leftovers, whose start has no distance: iPhone, 2026-12-24). That count is read by search.count_read, which knows
    the icon's misreads: a copy of its pattern here didn't know 'a (0)', and /trade stopped (iPhone, 2026-12-31).
    (The iPhone can read the header POKÉMONI)"""
    raw, w, j = [ui.up(t) for t in texts], words(texts), ui.joined(texts)
    # (storage's tabs can all read with an I: 'TAGSI POKÉMONI EGGSI', Pixel 2026-11-20. ui.tab takes that)
    return "SPECIAL TRADES REMAINING" in j or bool(w & {"POKMON", "POKMONI"}) and not (
        ui.tab(texts, "TAGS") or ui.tab(texts, "EGGS")) and (
        sum(bool(re.fullmatch(r"CP\s*\d+", r.replace("С", "C"))) for r in raw) >= 3 or "FAVORITE" in w
        or "DISTANCE" in j or "COUNTCANDY" in j or search.count_read(texts)[0] is not None)


def trade_select(texts):
    """a Pokémon picked in the trade, NEXT under it"""
    return "NEXT" in words(texts) and any(re.search(r"CP\s*\d+\s*>", ui.up(t)) for t in texts)


def trade_detail(texts):
    """a Pokémon's info over the confirm screen (its card tapped): CP 434 > CP 407 - 509, no NEXT"""
    return any(re.search(r"CP\s*\d+\s*>\s*CP\s*\d+\s*-\s*\d+", ui.up(t)) for t in texts)


def trade_result(texts):
    """after a trade: the Pokémon that came, with its STARDUST and candy. (The Pixel's OCR can drop the whole
    STARDUST row: Trapinch, 2026-11-22, 35 s of looks. POWER UP and a CANDY line are enough then.)"""
    w = words(texts)
    candy = any("CANDY" in x for x in w)
    return "STARDUST" in w and ("POWER UP" in w or candy) or "POWER UP" in w and candy


def gift_open(texts):
    """a gift box's OPEN button, or None. OCR can tack a letter on ('OPENI', Pixel 2026-11-30: two friends' boxes
    read as unknown, and their friends got no gift)"""
    return next((t for t in texts if ui.is_label(t[4], "OPEN")), None)


def trade_gift(texts):
    """a friend's gift box over their page, as /trade reads it"""
    j = ui.joined(texts)
    return bool(gift_open(texts)) and ("GREETINGS FROM" in j or "SENT" in j)


# ---------- /gift's screens ----------

def gift_picker(texts):
    return "WHICH GIFT" in ui.joined(texts)


def gift_preview(texts):
    return "ADD STICKER" in ui.joined(texts) and "SEND" in words(texts)


def gift_popup(texts):
    """(a long title cuts the line short: 'Greetings fro..', crecos1's Yacht Club gift, 2026-11-07)"""
    return "GREETINGS FRO" in ui.joined(texts) and bool(gift_open(texts))


def gift_bag_full(texts):
    """'Your Item Bag is full!' over a gift box that OPEN was tapped on (MANAGE ITEMS, UPGRADE ITEM BAG, Pixel
    2026-11-25). Its X goes back to the gift box"""
    return "ITEM BAG IS FULL" in ui.joined(texts)


def lucky_trade(texts):
    """a friend's Lucky Trade request over their page: its X shows the page"""
    return "REVIEW LUCKY" in ui.joined(texts)


def remote_trade_done(texts):
    """'<friend> completed the Lucky Remote Trade!' over the whole screen (iPhone 2026-12-01: up when the game came to
    the front, the friend having finished the trade from their side). A tap on it starts the trade's animation ('<friend>
    sent over <Pokémon>.'), which ends by itself on the new Pokémon's page (trade: result, its X). OCR mangles the
    orange 'Lucky Remote Trade' ('ucky Remote Trade', 'Lucky emor'), so 'COMPLETED THE' is what's read"""
    return "COMPLETED THE" in ui.joined(texts)


def raid(texts):
    """a raid's gym screen (2026-10-27: a friend-row tap opened one). Its X leaves; never BATTLE"""
    return "REMOTE RAID PASS" in ui.joined(texts) and "BATTLE" in words(texts)


def buddy(texts):
    """the buddy's history page (a stray tap on the ME tab's buddy): its X goes back"""
    return "TOTAL DAYS SPENT TOGETHER" in ui.joined(texts)


def trainer_code(texts):
    """(a tap on our own picture in the friend list)"""
    j = ui.joined(texts)
    return "TRAINER CODE" in j and "2D CODE" in j


_CITY = r"[A-ZÀ-Þ][^,]*(?:, [A-ZÀ-Þ][^,]*){1,2}"  # (capitals: a sentence's commas don't match)
TWO_CITIES = re.compile(rf"{_CITY} {_CITY}")  # 'San Lorenzo, CA, United States San Lorenzo, CA, United States'


def gift_list_scrolled(texts):
    """the gift list scrolled past its header: two columns of city lines ('Chicago, IL, United States'). (Letters: the
    profile's ME tab has two columns of numbers like '145,619,768'). OCR can read a row's two city lines as one line
    across both columns ('San Lorenzo, CA, United States San Lorenzo, CA, United States', iPhone 2026-12-12: every
    row did, and /gift stopped thinking it had left the list): such a line counts once on each side"""
    cities = [t for t in texts if t[1] > 0.12 and t[4].count(",") >= 1 and len(t[4]) > 8
              and re.search(r"[^\W\d_]{3}", t[4])]
    sides = [side for t in cities for side in ((True, False) if t[0] < 0.4 and t[0] + t[2] > 0.6
                                                 and TWO_CITIES.fullmatch(t[4].strip()) else (t[0] < 0.4,))]
    return "SEND GIFT" not in ui.joined(texts) and set(sides) == {True, False} and len(sides) >= 3


def gift_sortmenu(texts):
    j = ui.joined(texts)
    return "CAN RECEIVE A GIFT" in j and "FRIENDSHIP LEVEL" in j


def ribbon(texts):
    """a friend's level ribbon on the friendship meter -> GOOD / GREAT / ULTRA / BEST / FOREVER, or None"""
    for t in texts:
        m = re.fullmatch(r"(GOOD|GREAT|ULTRA|BEST|FOREVER) FRIEND", ui.up(t))
        if m and 0.2 < t[1] < 0.36:
            return m.group(1)
    return None


def friend_page(texts):
    """a friend's page: SEND GIFT, LOCAL / REMOTE TRADE, BATTLE. Its X goes back to the Friends tab. A trade's late
    'expired' box lands here after its OK, over any script (2026-11-08: /cleantrades stopped on it)"""
    return "SEND GIFT" in ui.joined(texts)


COUNTDOWN = r"\d{1,3}:\d{2}:\d{2}"  # a Remote Trade friend's row: its time left, where the others say '2+ days ago'


def trade_request(texts):
    """the friend list's local trade request -> the friend's name, or None. It sits at the top of the list, the
    friend's name with 'NAME wants to Trade with you.' under it (Pixel, 2026-11-14: the name line read 'HashTagAJay',
    the request 'Hash TagAJay wants to Trade' / 'with you.'). It only shows if it came before the list was opened.
    A Remote Trade friend is pinned on top too ('sent you a Lucky Remote Trade request.', or a countdown at the
    row's right): never one of those, so the top few rows are all looked at"""
    col = sorted((t for t in texts if 0.2 < t[0] < 0.45 and 0.25 < t[1] < 0.75 and t[4].strip()), key=lambda t: t[1])
    for i, t in enumerate(col):
        if "WANTS TO" not in ui.up(t):
            continue
        row = [o for o in texts if -0.06 < o[1] - t[1] < 0.06]
        said = " ".join(ui.up(o) for o in col if -0.01 < o[1] - t[1] < 0.05)
        if "TRADE" not in said or "REMOTE" in said or "LUCKY" in said:
            continue
        if any(o[0] > 0.6 and re.fullmatch(COUNTDOWN, o[4].strip()) for o in row):
            continue
        above = [o for o in col[:i] if 0 < t[1] - o[1] < 0.06 and re.fullmatch(r"[A-Za-z0-9]{3,}", o[4].strip())]
        if above:
            return above[-1][4].strip()
        name = re.sub(r"\s+", "", re.split(r"(?i)\s*wants to", t[4])[0])  # (OCR can put a space in it)
        if len(name) >= 3:
            return name
    return None


def friend_meter(texts):
    """a friend's friendship meter (a tap on their hearts)"""
    # (BONUS exact: a Pokémon page's Mega text can read 'bonu')
    return any(ui.norm(t[4]) == "BONUS" for t in texts) or "MORE FRIENDSHIP POINT" in ui.joined(texts) or bool(ribbon(texts))


# ---------- /gymfeed's screens ----------

def gym_sortmenu(texts):
    w = words(texts)
    return "DEFENDING" in w and any(x.startswith("NAME") for x in w) and "RECENT" in w


def gym_badge(texts):
    j = ui.joined(texts)
    return "TIME DEFENDING" in j or "TOTAL GYM ACTIVITY" in j


def gym_badgelist(texts):
    """the GYM BADGES title, or under the red GPS banner (which hides it whole, even to ui.under_gps_banner) the
    badges' names in 3 columns, 3 rows or more, in lowercase (a Pokémon's page has 3 columns of capitals: WEIGHT,
    STARDUST), and no CP label (a storage list's). The run's location off left a Pixel there after gymfeed, and
    home.start pressed Back 12 times on it (2026-11-30)"""
    if any(ui.is_word(t[4], "GYM BADGES") and t[1] < 0.15 for t in texts):
        return True
    if not ui.gps_banner() or any(re.search(r"\bC[PR]\s*\d", t[4]) for t in texts):
        return False
    rows = {}  # row (a badge row is ~0.18 high) -> the columns with a name in it
    for x, y, w, h, t in texts:
        if 0.2 < y < 0.92 and re.search(r"[a-z]{3}", t):  # (a Pokémon's page has 3 columns too, in capitals)
            rows.setdefault(round(y / 0.18), set()).add(min(2, int((x + w / 2) * 3)))
    return sum(len(c) == 3 for c in rows.values()) >= 3


def gym_berrymenu(texts):
    """the BERRIES menu, slid up over a gym defender's page"""
    return "BERRIES" in words(texts) and "RAZZ BERRY" in ui.joined(texts).upper()


def gym_feed(texts):
    """a gym defender's page, its defending time at the top"""
    return any(DEFEND_RE.search(t[4]) and t[1] < 0.22 for t in texts)


def gym_view(texts):
    """inside a gym: CP labels over its Pokémon, the gym's name across the top. Or a full gym whose labels overlap and
    read as one line ('Ф25:218:2667', '©258218,2667'): with nothing else in the middle, home.start stopped on it as an
    unknown screen (iPhone, 2026-11-23)"""
    top = any(t[1] < 0.18 and t[2] > 0.15 for t in texts if not CP_RE.match(t[4]))
    return top and (any(CP_RE.match(t[4].strip()) and 0.3 < t[1] < 0.66 for t in texts) or glued_labels(texts))


def glued_labels(texts):
    """the middle holds only CP labels read glued together: few words on the whole screen, and each one in the middle
    mostly digits, 7 or more (a looser rule read 175 of 400 detail pages, lists and friend pages as a gym)"""
    mid = [t[4] for t in texts if 0.3 < t[1] < 0.66]
    return len(texts) <= 8 and bool(mid) and all(sum(c.isdigit() for c in s) >= 7 and sum(c.isalpha() for c in s) <= 1
                                                  for s in mid)  # (7: a clock's 15:04:36 has 6)


def gym_view_alone(texts):
    """a gym, for the other scripts: a Pokémon list's CP labels look the same, and a gym never has a search bar, or a
    multi-select's TAG (n) / TRANSFER (n) (a list read half upside down passed for a gym, and the X tap hit TRANSFER,
    Pixel 2026-11-20)"""
    return gym_view(texts) and not any("SEARCH" in ui.up(t) for t in texts) \
        and not any(re.fullmatch(r"(?:TAG|TRANSFER)\s*\(\d[\d,]*\)\W?", t[4].strip().upper()) for t in texts)


def power_dialog(texts):
    """the power-up dialog ('POWER UP: 93 AD', 'CP 1044 →1053', POWER UP, CANCEL) a crashed script left open over a
    Pokémon (iPhone 2026-11-25: /ivc crashed on it, the next start stopped there). Its owner is powerup.py"""
    return any(re.match(r"POWER UP\s*:", t[4].strip(), re.I) for t in texts) \
        and any(re.fullmatch(r"CP\s*\d+\D+\d+", t[4].strip()) for t in texts) \
        and any(ui.is_word(t[4], "CANCEL") for t in texts)


# ---------- the ways out ----------
# each: texts -> (fx, fy) to tap, or None when it can't be left from here (then Back / reopen, as before)

def x_button(texts):
    return base.X_BUTTON


LEAVE_YES_BELOW = 0.065  # the YES pill's middle under the bottom of the box's last line (Pixel 2026-12-04: 0.49 -> 0.556)


def leave_trade_yes(texts):
    """the YES on 'Do you want to cancel this trade?'. The Pixel's OCR never reads it (white on the green pill: 7 looks
    in a row, /gift 2026-12-04, and Back is NO, so the box came back till the run stopped). Then the spot under the
    box's last line ('with <trainer>.'), so a name that wraps moves it too"""
    t = ui.label(texts, "YES")
    if t:
        return ui.center(t)
    title = next((t for t in texts if "CANCEL THIS TRADE" in ui.up(t)), None)
    if not title:
        return None
    body = [t for t in texts if title[1] <= t[1] < title[1] + 0.15]
    last = max(body, key=lambda t: t[1] + t[3])
    return 0.5, last[1] + last[3] + LEAVE_YES_BELOW


def warning_no(texts):
    t = ui.label(texts, "NO")  # (its YES goes on to the confirm screen: never tapped here)
    return ui.center(t) if t else None


def confirm_out(texts):
    """takes back a CONFIRM that landed (CANCEL), else the exit door. (Change Pokémon went back to the list, and the
    list's X back to this screen while the pick stood: the two went round for minutes)"""
    t = confirm_label(texts)
    return ui.center(t) if t and ui.is_word(t[4], "CANCEL") else EXIT_DOOR


def cancel(texts):
    """the CANCEL button (never POWER UP)"""
    t = next((t for t in texts if ui.is_word(t[4], "CANCEL")), None)
    return ui.center(t) if t else None


def recent(texts):
    t = ui.label(texts, "RECENT")
    return ui.center(t) if t else None


def can_receive(texts):
    """the gift sort menu's row (OCR can glue its round pick button on: 'OCAN RECEIVE A GIFT')"""
    t = next((t for t in texts if re.fullmatch(r"[OQCD]? ?CAN RECEIVE A GIFT", ui.norm(t[4]))), None)
    return ui.center(t) if t else None


# order: the more particular first (a trade's warning and confirm screens show a Pokémon's CP too)
PAGES = (
    ("powerup: power-up dialog", power_dialog, cancel),
    ("trade: cancel this trade?", trade_leave, leave_trade_yes),
    ("trade: are you sure?", trade_warning, warning_no),
    ("trade: confirm", trade_confirm, confirm_out),
    ("trade: sort menu", trade_sortmenu, recent),
    ("trade: waiting", trade_waiting, lambda texts: EXIT_DOOR),
    ("trade: lobby", trade_lobby, lambda texts: EXIT_DOOR),
    ("trade: Pokémon list", trade_picker, x_button),
    ("trade: picked", trade_select, x_button),
    ("trade: Pokémon info", trade_detail, x_button),
    ("trade: result", trade_result, x_button),
    ("trade: a friend's Remote Trade finished", remote_trade_done, lambda texts: SCREEN_MIDDLE),
    ("gift: gift list", gift_picker, x_button),
    ("gift: preview", gift_preview, x_button),
    ("gift: item bag full", gift_bag_full, x_button),
    ("gift: gift box", gift_popup, x_button),
    ("trade: gift box", trade_gift, x_button),
    ("gift: Lucky Trade request", lucky_trade, x_button),
    ("gift: raid", raid, x_button),
    ("gift: buddy history", buddy, x_button),
    ("gift: trainer code", trainer_code, x_button),
    ("gift: gift list (scrolled)", gift_list_scrolled, x_button),
    ("gift: sort menu", gift_sortmenu, can_receive),
    ("gift: friend page", friend_page, x_button),
    ("gift: friendship meter", friend_meter, x_button),
    ("gymfeed: sort menu", gym_sortmenu, lambda texts: GYM_SORT_BUTTON),
    ("gymfeed: badge", gym_badge, x_button),
    ("gymfeed: badge list", gym_badgelist, x_button),
    ("gymfeed: defender", gym_feed, x_button),
    ("gymfeed: gym", gym_view_alone, x_button),
)


def which(texts):
    """the page on this screen -> (name, (fx, fy)), or None. (fx, fy) is None when it's known but has no way out here"""
    for name, test, out in PAGES:
        if test(texts):
            return name, out(texts)
    return None


def step_out(texts, bounds):
    """one tap out of another script's page, if this is one. -> its name, or None. Raises Stop when the same page
    keeps coming back"""
    got = which(texts)
    if not got or not got[1]:
        return None
    name, (fx, fy) = got
    popups.once_more(left, name, texts, "page", f"left the {name} page")
    base.log(f"  on another script's page ({name}): its way out")
    base.click(fx, fy, bounds, fuzz=0.004)
    time.sleep(1.5)
    if remote_trade_done(texts):
        trade_movie()
    return name


def trade_movie():
    """wait out the animation a tap on 'completed the Remote Trade!' starts: up to MOVIE s, till a screen someone
    knows shows (the new Pokémon's page). Callers give an unknown screen a few seconds, and a Lucky Trade's animation
    takes longer: the run stopped in the middle of it (iPhone 2026-12-15). Still the 'completed' screen after 3 s: the
    tap missed, the caller taps again"""
    t0 = time.time()

    def over(look):
        screen, texts = look[:2]
        if remote_trade_done(texts):
            return time.time() > t0 + 3
        return screen != "unknown" or bool(which(texts))
    look = base.settle(lambda: base.look(remember=False), over, MOVIE)
    base.log(f"  the trade's animation: {time.time() - t0:.0f}s" + ("" if over(look) else ", and it isn't over"))


if __name__ == "__main__":
    for png in sys.argv[1:]:
        got = which(ui.ocr(png))
        print(f"{png}: " + (f"{got[0]} -> {got[1]}" if got else "no page"))
