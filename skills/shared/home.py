#!/usr/bin/env python3
"""Start from anywhere: every script calls start() first, so the phone can be on any screen, or Pokémon GO not open.

- First session.ready(): iPhone Mirroring open and connected, or the Pixel awake and unlocked (its PIN from a file).
- Android: opens Pokémon GO if it isn't in front, waits out the loading screens, and presses Back
  on popups and on screens the scripts don't know until the map or the Pokémon screens show.
  Back on the map asks "exit Pokémon GO?": that's answered CANCEL.
- iPhone: brings iPhone Mirroring forward (opened again once if it loses the iPhone). On the iPhone's home screen, or a screen it doesn't know, it goes to the
  home screen and taps the game in the dock, which opens it or brings it back. No Back key there, so a popup it
  still doesn't know after that stops the run.
- A tag sheet or a nickname box left open by an earlier run: the nickname box is canceled (nothing saved). The tag
  sheet keeps the rule to_search_list() always had: DONE if something is ticked, stop if nothing is.
- start() ends on the Pokémon screens (list, Tags tab or a Pokémon), where to_top() and to_search_list() take over.
  start(storage=False) (for /trade): with the game already open it ends right there, on any screen (trade.py knows
  screens this doesn't). With the game just opened it ends on the map.

  POGO_PHONE=android python3 home.py             get to the Pokémon screens from wherever the phone is
  POGO_PHONE=android python3 home.py --trade     the same with start(storage=False): stop on any screen
  POGO_PHONE=android python3 home.py --trainer   only print the trainer name read off the profile
"""
import difflib
import os, random, re, sys, time

import ui
import base
from base import Stop, log, keep_capture
import search, session, popups, pages, pokedb, settings

STORAGE = ("list", "tag-tab", "detail", "menu", "appraisal", "gym")
OPEN = ("detail", "menu", "appraisal", "gym")  # a Pokémon open: back_to_list() closes it
LOAD_TIMEOUT = 150  # seconds for the game to open and get past its loading screens
MAX_BACKS = 12  # Back presses (Android) on screens it doesn't know before it gives up
IOS_OPEN_TRIES = 3  # iPhone: tries at opening the game from the home screen before it gives up
APP_NAME = "Pokemon GO"  # iPhone: typed into Spotlight, whose Top Hit is then the game wherever its icon sits
PILL = (0.5, 0.84)  # iPhone: the home screen's Search pill, if its text isn't read


main_menu = ui.main_menu  # (trade.py imports it from here)


def home_search(texts):
    """iPhone: the home screen's own 'Q Search' pill, bottom middle just above the dock. The game never has text
    there (its search bar is at the top; the keyboard's search key is at the right). Goes by text, so a new event
    icon for the game (2026-11-01: purple and orange, no red top) doesn't hide the home screen"""
    return any(ui.is_word(t[4], "SEARCH") and 0.75 < t[1] < 0.9 and 0.4 < t[0] + t[2] / 2 < 0.6
               for t in texts)


def spotlight(texts):
    """iPhone: Spotlight is open (its 'Top Hit' heading). A run left there counts as the home screen"""
    return any(ui.is_word(t[4], "TOP HIT") for t in texts)


def top_hit(texts):
    """iPhone: Spotlight's Top Hit, upper case (the row just under the 'Top Hit' heading), None if none.
    Pokémon HOME can be in the same list, so only POKÉMON GO opens anything. One letter of the name may be misread:
    'PAKMON GO' three tries in a row stopped leftovers (iPhone, 2026-12-02 02:35), so a name within one letter of
    POKMON with GO after it counts as POKEMON GO. HOME never ends in GO. The row's letters, squeezed and without E, are
    held to POKMONGO as a whole: 'PAKMAN GO' (2026-12-03 16:50) and then 'POKMON CO' (16:51) each left the iPhone on
    its home screen, one misread letter at a time. A row ending in HOME never counts"""
    head = ui.label(texts, "TOP HIT")
    if not head:
        return None
    below = [t for t in texts if head[1] + head[3] < t[1] < head[1] + 0.2]
    if not below:
        return None
    hit = ui.norm(min(below, key=lambda t: t[1])[4])
    flat = hit.replace("E", "").replace(" ", "")
    if not flat.endswith("HOM") and 7 <= len(flat) <= 9 and difflib.SequenceMatcher(None, flat, "POKMONGO").ratio() >= 0.7:
        return "POKEMON GO"
    return hit


def splash(texts):
    """the game's loading picture ('SCOPELY  The Pokémon Company' at the bottom): Back there closes the game
    (2026-10-28), so it's waited out"""
    return "POKÉMON COMPANY" in ui.joined(texts) or "POKEMON COMPANY" in ui.joined(texts)


MAP_TEXTS = 12  # the map has few words. A busy night map (raid/Rocket timers, the friends bar) can pass this and
# read unknown: #404 raised it to 20 (closed for its phone test, not for the cap). One line here fixes it everywhere


def map_or_blank(path, texts):
    """the end of every screen classify (home.where, gift's, trade's): the map (few words, the Poké Ball at the
    bottom middle), blank (only the status bar, or nothing: the game is loading), else unknown. The words are counted
    under the top strip (ui.below_banners), so a banner over the map never makes it unknown"""
    if len(ui.below_banners(texts)) <= MAP_TEXTS and path and search.pokeball(path):
        return "map"
    if all(t[1] < 0.08 for t in texts):
        return "blank"
    return "unknown"


def still_words(texts):
    """a screen's words with every digit taken out, sorted: what the 'same screen, look after look' checks compare.
    A clock or countdown changes each look (the map's event countdown 15:03 -> 12:08 under a box still loading: the
    words never matched, so no Back came, and gift and hatch waited 150 s each and stopped, Pixel 2026-12-01)"""
    return sorted(re.sub(r"\d", "", t[4]) for t in texts)


def where(path, texts):
    """the screens start() cares about: a storage screen, tags/rename, map, mainmenu, exit, signin, anr, ios-home,
    mirroring, blank, unknown"""
    if not ui.ANDROID and (home_search(texts) or spotlight(texts)):
        return "ios-home"
    screen = ui.classify(texts)
    if screen != "unknown":
        return screen
    j = ui.joined(texts)
    if splash(texts):
        return "blank"
    if "EXIT POK" in j:
        return "exit"  # Android: "Do you want to exit Pokémon GO?"
    if "RETURNING PLAYER" in j or "NEW PLAYER" in j or "SIGN IN WITH" in j:
        return "signin"
    if "ISN'T RESPONDING" in j or "KEEPS STOPPING" in j:
        return "anr"
    if not ui.ANDROID and "CONNECTING" in j:
        return "blank"  # iPhone Mirroring on its way to the iPhone
    if not ui.ANDROID and any(w in j for w in session.TROUBLE):
        return "mirroring"  # iPhone Mirroring can't reach the phone
    if main_menu(texts):
        return "mainmenu"
    return map_or_blank(path, texts)


def look():
    got = base.look(where)
    note_storage(got[1])
    return got


def note_storage(texts):
    limit = storage_limit(texts)
    if limit is not None:
        SEEN_LIMIT.update(n=limit, twice=limit == SEEN_LIMIT["n"])
        if SEEN_LIMIT["twice"] and by_storage(limit):
            pokedb.set_account(by_storage(limit), sure=False)


def press_text(texts, bounds, word, dy=0.0):
    """tap a button by its label (exit dialog's CANCEL: not a target ui.plan knows), dy under its middle"""
    hit = ui.label(texts, word)
    if not hit:
        return False
    base.tap_box(hit, bounds, dy=dy)
    return True


# ---------- getting the game in front ----------

def android_launch():
    """Pokémon GO the app in front (opened if it wasn't). session.ready() has woken and unlocked the phone.
    True if it had to open it."""
    a = ui.android
    if a.game_in_front():
        return False
    log("Pokémon GO isn't in front: opening it")
    a.shell(f"monkey -p {a.PKG} -c android.intent.category.LAUNCHER 1")
    for i in range(40):  # a cold start takes a few seconds to put the game in front
        time.sleep(1)
        if a.game_in_front():
            return True
        if i == 15:  # (right after a Back closed it, the first launch can go nowhere: 2026-10-28)
            a.shell(f"monkey -p {a.PKG} -c android.intent.category.LAUNCHER 1")
    raise Stop("opened Pokémon GO but it never came to the front")


def android_restart(why="the game takes no taps"):
    """force-stop the Pixel's game and open it again, back once it's in front (not loaded yet). A game left running
    for hours can stop taking taps while its page looks normal (/trade's dead spells, PR #311; 2026-11-09 /ivc: 16 h
    up, no X or tag tap took for 4 min). why: the log line's reason"""
    a = ui.android
    log(f"  {why}: restarting it")
    a.shell(f"am force-stop {a.PKG}")
    time.sleep(1.0)
    android_launch()


def game_restart(why):
    """force-close the game and open it again on this phone (not loaded yet). why: the log line's reason"""
    if ui.ANDROID:
        return android_restart(why)
    # iPhone, through iPhone Mirroring's own shortcuts: cmd+2 the App Switcher, cmd+1 the home screen
    base.key("2", cmd=True)
    time.sleep(2)
    bounds = ui.capture()[1]
    x1, y1 = base.to_points(0.5, 0.6, bounds)  # Pokémon GO's card, in the middle: swipe it off the top
    x2, y2 = base.to_points(0.5, 0.05, bounds)
    base.front()
    ui.sh(ui.HELPER, "drag", f"{x1:.1f}", f"{y1:.1f}", f"{x2:.1f}", f"{y2:.1f}", "250")
    time.sleep(1.5)
    iphone_open()


def keyboard_up():
    return "mInputShown=true" in ui.android.shell("dumpsys input_method | grep mInputShown=")


def iphone_open():
    """the game in front on the iPhone, wherever its icon sits (dock, any page, a folder, the App Library):
    iPhone Mirroring's cmd+1 goes to the home screen, its Search pill opens Spotlight, 'Pokemon GO' typed there
    makes the game the Top Hit, and Return opens it (or brings it back where it was). Return is only pressed when
    the Top Hit reads POKÉMON GO. -> True if it pressed Return"""
    base.key("1", cmd=True)
    _, texts, _, bounds = base.settle(look, lambda got: home_search(got[1]), timeout=4)
    pill = next((t for t in texts if home_search([t])), None)
    if pill:
        base.tap_box(pill, bounds)
    else:
        base.click(*PILL, bounds)
    base.settle(look, lambda got: not home_search(got[1]), timeout=3)  # the pill goes when Spotlight opens
    base.key("a", cmd=True)  # (a query left from last time would get the name added to it)
    base.key("delete")
    base.type_text(APP_NAME)
    for again in (True, False):
        hit = top_hit(base.settle(look, lambda got: top_hit(got[1]) == "POKEMON GO", timeout=4)[1])
        if hit != "POKEMON GO":
            log(f"  Spotlight's Top Hit is {hit!r}, not Pokémon GO: back to the home screen")
            base.key("1", cmd=True)
            return False
        try:
            base.key("return")
            return True
        except base.Lost:
            # a pause for the Mac came first, and Spotlight filled in more rows meanwhile (2026-11-24 11:56: Suggestions
            # under the same Top Hit). Lost comes before the key is sent, so the Top Hit is read again
            if not again:
                raise
            log("  Spotlight changed during the pause: reading its Top Hit again")


# ---------- start ----------

backs, reopened, restarted = 0, False, False  # this run's steps out of screens nobody knows
BACKS_BEFORE_RESTART = 6  # Pixel: Backs on unknown screens before the game gets one restart. A dimmed map (a box over
# it that never drew: a sponsored one, 2026-12-01) ate Back after Back; only a restart gets past it
load_waits, LOAD_WAITS, LOAD_WAIT = 0, 6, 5.0  # iPhone: waits on a screen with nothing to tap, before the Stop
banner_seen = 0  # when unstick started waiting on the gift banner that's up now
BANNER_WAIT = 15  # seconds a gift banner gets to go away before its screen counts as unknown
hatched_at = [0.0]  # when an egg's 'Oh?' was last seen (safe_step, reach): one clock for every walk
HATCH_SCREENS = 40  # seconds after an egg's "Oh?" when an unknown screen is its rewards, its Pokémon or the eggs


scopely_taps = 0  # this run's taps on Scopely Explore's 'Return to Pokémon GO'
SCOPELY_TRIES = 3


def leave_scopely(texts):
    """the Scopely Explore page (the profile's EXPLORE button opens it): Back does nothing there, its 'Return to
    Pokémon GO' link at the top goes back to the game. On the Pixel the link sits under the status bar: the tap goes
    just below that (2026-11-03). -> True if it tapped"""
    global scopely_taps
    hit = next((t for t in texts if ui.scopely([t])), None)
    if not hit:
        return False
    if scopely_taps >= SCOPELY_TRIES:
        keep_capture("start")
        raise Stop("on the Scopely Explore page and 'Return to Pokémon GO' doesn't close it: tap it by hand")
    scopely_taps += 1
    log("  on the Scopely Explore page: tapping 'Return to Pokémon GO'")
    bounds = ui.capture()[1]
    fx = hit[0] + hit[2] * random.uniform(0.4, 0.6)
    fy = hit[1] + hit[3] * random.uniform(0.4, 0.6)
    if ui.ANDROID:  # the link's text sits under the Pixel's status bar (top 98 px), which takes the tap: just
        fy = max(fy, (random.randint(118, 142) - bounds[1]) / bounds[3])  # below it still opens it (y 137, 2026-11-03)
    base.click(fx, fy, bounds)  # (bounds are phone pixels with the adb capture)
    time.sleep(2.5)
    return True


def safe_step(texts, path, bounds, leave_pages=True):
    """one sure step out of a screen the caller doesn't know, with no Back, no guess and no reopen: a size record
    card's X, an egg hatch tapped through (through_hatch), a box popups.py knows, a list left in multi-select, a
    screen pages.py knows (another script's: only when leave_pages), Scopely's way back. A walk calls it on its first
    unknown look, and unstick (the last resort) when it's out of looks. -> True if it took a step"""
    if base.size_title(texts):  # a New Size/Height/Weight Record card over a Pokémon (a trade's result: no Back on
        if not base.close_size_record(texts, path, bounds):  # the iPhone, 2026-11-14): its own X
            time.sleep(0.5)  # only its title so far: its lines and X are fading in, so look again
            return True
        time.sleep(1.0)
        return True
    if (step := through_hatch(texts, bounds, hatched_at[0])) is not None:  # an egg hatch mid-run: Back does
        hatched_at[0] = step  # nothing on its 'Oh?' (2026-11-13: /trade pressed Back on '2 Eggs ready to hatch!')
        return True
    if popups.clear(texts, bounds):  # a box another script knows (a trade's late 'expired'...): its button
        return True
    if search.leave_multiselect(texts, bounds):  # a list left in multi-select (TAG (1), TRANSFER (1)), read half
        return True  # upside down: it looked like a gym, and the gym's way out (bottom middle) hit TRANSFER (1).
        # Pixel 2026-11-20, after tradeable stopped in multi-select; the game's 'transfer 1?' box was backed out of
    if leave_pages and pages.step_out(texts, bounds):  # a whole screen another script knows (a trade's lobby, a
        return True  # gym...): its way out
    return leave_scopely(texts)


def unstick(texts):
    """one step out of a screen the scripts don't know. First a safe_step (a box, a hatch, another script's page...).
    Then Android:
    Back. iPhone: a button that only leaves (CANCEL, NO, TRY AGAIN...), the round X it sees, then the game opened
    again from the home screen once, then a short wait (it may be loading). Raises Stop when out of steps. -> True if
    the game was (re)opened"""
    global backs, reopened, restarted, banner_seen, load_waits
    seen = ui.summary(texts, 200)
    if ui.ANDROID and (ago := ui.android.touched_mid_run()) is not None:  # a person on the Pixel mid-run: every
        raise Stop(f"someone touched the Pixel {ago:.0f}s ago, mid-run: stopped so it doesn't tap over what "  # Back
                   f"you're doing: {seen[:80]}")  # below would land on their screen (a raid, 2026-11-27)
    if ui.gift_banner(texts):  # it goes by itself, and the screen under it may be one everyone knows
        now = time.time()
        if now > banner_seen + 4 * BANNER_WAIT:
            banner_seen = now
            log(f"  a gift banner is up: waiting for it to go: {seen[:80]}")
        if now < banner_seen + BANNER_WAIT:
            time.sleep(2.0)
            return False
    path, bounds = ui.capture()
    if safe_step(texts, path, bounds):
        return False
    if not ui.ANDROID and ui.search_panel(texts) and backs < MAX_BACKS:  # the search panel a stopped search left
        # open (iPhone 2026-11-19: /trade stopped on it, 'don't know this screen'). Counted with the
        # Backs, so a panel that stays ends in the Stop below. The Pixel's Back below closes it: a Return there left
        # an empty-bar panel up 12 times and /tradeable stopped (2026-11-19)
        backs += 1  # Return did nothing with the keyboard down (iPhone 2026-11-30: 12 Returns, then /gift stopped):
        log("  the search panel is open: closing it")  # leave_panel's (x), or its < on an empty bar
        search.leave_panel(texts, bounds)
        time.sleep(0.3)
        return False
    if ui.ANDROID:
        if not reopened and android_launch():  # the phone's home screen (the game went to the back): Back won't help
            reopened = True
            return True
        if backs >= BACKS_BEFORE_RESTART and not restarted:
            restarted = True
            android_restart(f"pressed Back {backs} times and still don't know this screen")
            return True
        if backs >= MAX_BACKS:
            keep_capture("start")
            raise Stop(f"pressed Back {backs} times and still don't know this screen: {seen}")
        backs += 1
        log(f"  unknown screen, pressing Back: {seen[:120]}")
        ui.android.key("back")
        time.sleep(1.5)
        return False
    if iphone_way_out(texts, path, bounds, seen):
        return False
    if reopened:
        if load_waits < LOAD_WAITS:  # nothing to tap, and opening the game again brought back the same screen: it
            load_waits += 1  # may be loading (a tip over a bar, 'Quickly discard your entire stock...', 2026-10-27)
            log(f"  unknown screen with no way out: waiting, it may be loading: {seen[:120]}")
            time.sleep(LOAD_WAIT)
            return False
        keep_capture("start")
        raise Stop(f"don't know this screen (no Back key on the iPhone), close it by hand: {seen}")
    reopened = True
    log(f"  unknown screen, opening Pokémon GO from the home screen: {seen[:120]}")
    iphone_open()
    time.sleep(3)
    return True


def iphone_way_out(texts, path, bounds, seen):
    """the iPhone's steps out of a screen nobody listed (it has no Back key): a button that only leaves
    (popups.SAFE_WORDS: CANCEL, CLOSE, NO, TRY AGAIN...), else the round X seen at the bottom middle (ui.round_x:
    the profile, the friends list, the main menu, the Nearby panel, a PokéStop's page; 6 of the 9 screens past iPhone
    runs stopped on, 2026-10-27 to 11-28). Counted with the Backs, so a screen they don't leave ends in a Stop.
    -> True if it tapped"""
    global backs
    if ui.ANDROID or backs >= MAX_BACKS:
        return False
    if got := popups.safe_button(texts):
        word, (fx, fy) = got
        log(f"  unknown screen, its {word} button: {seen[:120]}")
    elif got := ui.round_x(path):
        fx, fy = got
        log(f"  unknown screen, its round X: {seen[:120]}")
    else:
        return False
    backs += 1
    base.click(fx, fy, bounds, fuzz=0.004)
    time.sleep(1.5)
    return True


def hatch_timer_on():
    """a hatch frees an incubator: an off hatch timer comes back on (due now), so the next tick puts an egg in. On
    2026-12-03 a hatch run stopped (timer off), then goplus tapped through two hatches at 11:32 and the ∞ incubator
    sat empty. The Pixel only (hatch is Pixel only); an on timer is left as it is, and a charging Pixel sets none"""
    if not ui.ANDROID:
        return
    import timer
    try:
        if "hatch" not in timer.due():
            if timer.pixel_charging():  # hatch's timer is set on battery only (eggs.py)
                log("  an egg hatched; the hatch timer stays off: the Pixel is charging")
                return
            timer.at("hatch", time.time())
            timer.note("hatch on: an egg hatched in another run, so its incubator is free")
            log("  the hatch timer was off: on again, so an egg goes in")
    except OSError as e:
        log(f"  couldn't turn the hatch timer on: {e}")


def egg_kms(texts):
    """an egg's 'walked / km' reads ('0 / 5 km'): the Eggs tab, or an egg's own page"""
    return bool(re.search(r"\b\d+(\.\d+)?\s*/\s*\d+\s*km\b", " ".join(t[4] for t in texts)))


def closed_to_eggs(texts):
    """a Pokémon's page just closed, and the Eggs tab is under it, not the list: an egg had hatched and nobody saw its
    'Oh?' (Pixel 2026-12-20: a gift banner was up, the page passed for a trade's result, and /trade stopped waiting
    for the list). Notes the hatch, so the walk's next look leaves the eggs (through_hatch). -> True if so"""
    if not egg_kms(texts):
        return False
    log("  that page closed to the Eggs tab: an egg had hatched")
    hatched_at[0] = time.time()
    hatch_timer_on()
    return True


def through_hatch(texts, bounds, hatched):
    """one step through an egg hatching (on the way to the map): its 'Oh?' gets a tap, the screens after it (its
    Pokémon's page, the eggs) an X. hatched: when the last 'Oh?' was seen (0: never). -> the new hatched time when a
    step was taken, None when this unknown screen is neither"""
    if any(t[4].strip() == "Oh?" for t in texts):
        log("  an egg is hatching: tapping through it")
        hatch_timer_on()
        hatched = time.time()
        search.click(0.5 + random.uniform(-0.02, 0.02), 0.6 + random.uniform(-0.02, 0.02), bounds)
        time.sleep(2.0)
        return hatched
    if time.time() < hatched + HATCH_SCREENS or egg_kms(texts):
        log(f"  after the hatch: closing {ui.summary(texts, 60)}")
        base.tap_x(bounds)
        time.sleep(2.0)
        return hatched
    return None


def start(storage=True):
    """from wherever the phone is to the Pokémon screens. storage=False (/trade): the game open and loaded, on any
    screen it knows or trade.py might (friend page, trade lobby...). -> the screen it ended on. Then the Pixel's
    location goes off for the run (session.gps_off), unless the script needs it"""
    screen = reach(storage)
    session.gps_off()
    return screen


def reach(storage):
    """start()'s walk to the screens it wants, from wherever the phone is"""
    session.ready()  # iPhone Mirroring open and connected, or the Pixel awake and unlocked
    if ui.ANDROID and ui.android.game_running():  # already loaded: location off before it's in front
        session.gps_off()
    opened = android_launch() if ui.ANDROID else False
    if ui.ANDROID:
        try:
            ui.android.ready(force=True)
        except ui.android.NotReady as e:
            raise Stop(str(e))
    else:
        base.front()
    t_open = time.time()
    end = t_open + LOAD_TIMEOUT
    prev, same, unknowns, reconnected, home_taps, restarted = None, 0, 0, False, 0, False
    first = True
    while True:
        try:
            screen, texts, path, bounds = look()
            if first:  # the clock starts once the first look is back: a run's first read has taken 46-270 s while
                first, t_open, end = False, time.time(), time.time() + LOAD_TIMEOUT  # the Mac's text reader was
                # down (e5rt, ui.ocr_lines waits it out; 2026-12-03 13:20, 46 s here)
        except ui.Refused as e:  # window gone for a moment
            screen, texts = "blank", []
            log(f"  can't see the phone yet: {e}")
        if screen != "unknown":
            unknowns = 0
        if screen == "detail" and time.time() < hatched_at[0] + HATCH_SCREENS:
            log("  the hatched Pokémon's page: its X, to the map")  # (its X goes to the map, never the list:
            base.tap_x(bounds)  # back_to_list waited for a list that never came, Pixel 2026-11-16). Before the
            time.sleep(2.0)  # storage=False return: trainer() took it for a storage page, the same stop, 2026-11-16 23:03)
            continue
        if not storage and screen in STORAGE:
            return screen  # trade.py closes a trade's result screen itself
        if screen in ("list", "tag-tab"):
            if search.leave_panel(texts, bounds) or search.leave_multiselect(texts, bounds):
                continue
            if ui.ANDROID and keyboard_up():  # typing into the bar left the keyboard over the list: Back hides it
                log("  the keyboard is up: hiding it")
                ui.android.key("back")
                time.sleep(1.0)
                continue
            return screen
        if screen in OPEN:
            try:
                base.back_to_list()  # the known-safe way out
                continue
            except Stop as e:  # not a storage Pokémon after all (a trade's result screen): out the other way
                log(f"  couldn't close the Pokémon the usual way: {e}")
                if isinstance(e, base.Lost):
                    now, under = look()[:2]
                    if now in ("map", "mainmenu") or closed_to_eggs(under):
                        continue  # its X went to the map (a hatched egg's page, Pixel 2026-11-28) or the Eggs tab:
                        # that screen's way in next
                if ui.ANDROID and not restarted:  # its X took no tap at all: a stuck game, a restart fixes it
                    restarted = True
                    android_restart()
                    opened, t_open, end = True, time.time(), time.time() + LOAD_TIMEOUT
                    continue
                unstick(texts)
        elif screen in ("map", "mainmenu"):
            if not storage:
                return screen
            search.off_map()
            try:
                got = base.wait_for(*STORAGE, timeout=8)
                if got[0] in OPEN:  # a Pokémon's page from the map is an egg that hatched under the tap (its 'Oh?'
                    # unseen): its X goes to the map, never the list. Pixel 2026-11-28, right after an account switch
                    log("  a Pokémon's page came up instead of the list (an egg hatched): its X, to the map")
                    hatched_at[0] = time.time()  # (trainer() reads hatched_at for the page's next look)
                    base.tap_x(got[3])
                    time.sleep(2.0)
                    continue
                if got[0] == "list":  # opened from the map: at the top (seen on the iPhone, 2026-11-02)
                    search.scrolled = False
                    note_storage(got[1])  # the bar is empty only now: two reads here spare trainer() clearing it later
                    look()
                return got[0]
            except Stop:
                base.tap_missed("main menu Pokemon")
                log("  the Pokémon list didn't open from the map: trying again")
        elif screen == "exit":  # Back on the map asks this: so it's the map under it
            if not (press_text(texts, bounds, "CANCEL") or press_text(texts, bounds, "NO")):
                unstick(texts)
                continue
            time.sleep(1.5)
            if not storage:
                return "map"
            # the map can carry too much text to be told apart (a banner): its Poké Ball opens the menu
            search.click(0.5 + random.uniform(-0.01, 0.01), 0.928 + random.uniform(-0.004, 0.004), ui.capture()[1])
            time.sleep(1.5)
        elif screen == "rename":  # an earlier run cut off mid-name: nothing's saved until OK
            if ui.ANDROID and keyboard_up():  # the keyboard hides CANCEL (a stop mid-typing, 2026-11-21): Back hides
                log("a nickname box was left open with its keyboard up: hiding the keyboard")  # only the keyboard
                ui.android.key("back")
                time.sleep(1.0)
                continue
            log("a nickname box was left open: canceling it")
            base.go("CANCEL", "detail")
        elif screen == "tags":
            search.to_search_list()  # its own rule for a tag sheet left open
            return base.look()[0]
        elif screen == "ios-home":
            if popups.clear(texts, bounds):  # an iOS box over the home screen (an update that failed, 2026-11-24)
                continue  # blocks Spotlight: close it first, so it doesn't use up a try
            if home_taps:
                base.tap_missed("app icon")
            if home_taps >= IOS_OPEN_TRIES:  # each tap gives LOAD_TIMEOUT again: without this it never ends
                keep_capture("start")  # (2026-11-01: 300 taps in 35 min, the game wouldn't open from any icon)
                raise Stop(f"tapped Pokémon GO on the iPhone's home screen {home_taps} times and it didn't open: "
                           f"open it once on the iPhone itself, then run again")
            home_taps += 1
            log("on the iPhone's home screen: opening Pokémon GO")
            iphone_open()
            opened, t_open, end = True, time.time(), time.time() + LOAD_TIMEOUT
            time.sleep(3)
        elif screen == "mirroring":
            if reconnected:
                raise Stop("iPhone Mirroring can't reach the iPhone: lock it and leave it alone, then run again")
            reconnected = True
            log("iPhone Mirroring lost the iPhone: opening it again")
            session.quit_mirroring()
            time.sleep(2.0)
            session.connect()
            end = time.time() + LOAD_TIMEOUT
        elif screen == "signin":
            keep_capture("signin")
            raise Stop("Pokémon GO wants you to sign in: do that by hand")
        elif screen == "anr":
            keep_capture("anr")
            raise Stop("the phone says Pokémon GO isn't responding: close it by hand")
        elif screen == "unknown" and popups.clear(texts, bounds):  # a box any script may meet (popups.py)
            pass
        elif screen == "unknown" and storage and close_profile(texts, bounds):
            pass
        elif screen == "unknown" and not storage and (profile(texts) or ui.profile_tabs(texts)
                                                      or pages.friend_page(texts)):
            return screen  # /trade goes on from the profile or a friend's page itself (2026-11-12: a game reopened
            # on the profile got reopened again and stopped. Pixel 2026-11-22: the game, brought back to the front,
            # was on a friend's page; its words changed between looks, so it waited there 150 s and stopped)
        elif screen == "unknown" and safe_step(texts, path, bounds, leave_pages=storage or opened):
            pass  # a hatch, a record card, another script's page...: its way out now. (The wait for a still screen
            # below never ended on a friend's friendship meter, its top line changing every look: 150 s, then a
            # stop, iPhone 2026-11-26. Pages not for a game already up with no storage wanted: /trade goes on from
            # its own pages, as below)
        elif screen == "unknown" and storage and search.sort_menu(texts):  # a stop left the sort menu up (a slow
            log("  the sort menu is open: closing it")                 # iPhone opened it after giving up)
            search.click(search.SORT_BUTTON[0], search.SORT_BUTTON[1], bounds)  # its X sits where the button was
            time.sleep(1.5)
        elif screen == "unknown" and storage and ui.search_panel(texts):  # left with the panel open
            search.leave_panel(texts, bounds)  # (an empty bar shows tags and Recommended, no tiles: no list). The Pixel
            # too: it waited out 20 s, then its Back sent the game away (its Recent page, 2026-11-24)
        elif screen == "unknown":
            if not storage and not opened:
                return screen  # the game was up already: trade.py knows screens this doesn't
            words = still_words(texts)
            same = same + 1 if words == prev else 0
            prev, unknowns = words, unknowns + 1
            # just opened: wait out the loading screens (they sit still a while), then Back on a screen that stays
            # put three looks running. Already open: two unknown looks in a row is a popup or a screen nobody uses
            if (same >= 2 and time.time() > t_open + 20) if opened else unknowns >= 2:
                same = unknowns = 0
                if unstick(texts):
                    opened, t_open, end = True, time.time(), time.time() + LOAD_TIMEOUT
        if time.time() > end:
            keep_capture("start")
            raise Stop(f"couldn't get to the {'Pokémon screens' if storage else 'game'} in {LOAD_TIMEOUT}s "
                       f"(screen: {screen})")
        time.sleep(1.0)


# ---------- who's signed in ----------

TRAINERS = settings.TRAINERS  # the player's two accounts (taker first)
START = 7  # a name start this long, one trainer's only, is that trainer (clipped_names)
CLIP = 3  # letters OCR can drop off the end of a trainer name (clipped_names): each start left is still one trainer's


def squash(s):
    """OCR mixes up I, l, 1 and | in names: one letter for all of them, spaces out"""
    return re.sub(r"[IL1|!]", "I", re.sub(r"\s+", "", s.upper()))


UNDER_PIC = lambda t: 0.18 <= t[1] < 0.28 and t[0] < 0.35  # a name under the top left picture on the friend list (Pixel,
# 2026-11-30: y 0.24, x 0.1. It takes turns with ONLINE / OFFLINE, and a typed search hides it). Not always ours (the
# user, 2026-11-30): /trade read the other account's there. trainer() reads the ME tab instead


def name_in(texts, keep):
    """the one trainer whose name is in the texts keep(t) passes, or None. Whole in a text first, then a loose read
    of a small name ('CyrilJan', 'CyrilJaı': the map's, Pixel 2026-11-10)"""
    from difflib import SequenceMatcher
    near = lambda a, b: SequenceMatcher(None, squash(a), squash(b)).ratio() >= 0.8
    ts = [t for t in texts if keep(t)]
    for match in (lambda n, s: squash(n) in squash(s), near):
        got = [n for n in TRAINERS if any(match(n, t[4]) for t in ts)]
        if got:
            return got[0] if len(got) == 1 else None
    return None


# which account, by the storage limit (settings.py's storage: HashTagAJay's 12900, CyrillJan's 7875): the nearer one.
# Under LEAST_STORAGE is a misread
STORAGE_LIMITS = settings.S["storage"]  # (named STORAGE, it hid the screens tuple above: account stuck on the list, 2026-12-13)
LEAST_STORAGE = 5_000
SEEN_LIMIT = {"n": None, "twice": False}  # the limit in the Pokémon screen's header, as look() last read it


def by_storage(limit):
    """the trainer a storage limit belongs to, or None if it can't be either's"""
    if limit < LEAST_STORAGE:
        return None
    return min(STORAGE_LIMITS, key=lambda n: abs(STORAGE_LIMITS[n] - limit))


def forget_storage():
    """the account is changing"""
    SEEN_LIMIT.update(n=None, twice=False)
    pokedb.set_account(None)


def storage_limit(texts):
    """the Pokémon screens' header count 'N / LIMIT' (TAGS / POKÉMON / EGGS showing) -> LIMIT, or None"""
    if not ui.full_list(texts):
        return None
    for t in texts:
        if m := re.search(r"\b\d[\d,]*\s*/\s*(\d{1,2},?\d{3})\b", t[4]):
            return int(m.group(1).replace(",", ""))
    return None


def count_of(texts):
    """a storage page's own count at the top, 'HAVE / LIMIT' (the Pokémon screen's or the Items page's) -> (have,
    limit), or None. The EGGS tab's '11/12' isn't one (storages start at 300), nor is a read with HAVE half over LIMIT
    again: a digit of LIMIT was lost ('3745/375'). A bag can be a little over its limit"""
    for t in texts:
        m = re.search(r"(?<![\d,])(\d[\d,]*)\s*/\s*(\d[\d,]*)(?![\d,])", t[4]) if t[1] < 0.15 else None
        if m:
            have, limit = (int(n.replace(",", "")) for n in m.groups())
            if limit >= 300 and have <= 1.5 * limit:
                return have, limit
    return None


def storage_count(timeout=6):
    """the count on the storage page that's open now (count_of), the same in two looks running, or None: not read.
    The GPS banner sits right over it (Pixel, 2026-12-31), so then it's read from under the banner"""
    last = [None]

    def read():
        _, texts, path, _ = base.look()
        got = count_of(texts)
        if got is None and ui.gps_banner():
            got = count_of(ui.under_gps_banner(path, 0.38, 0.1, 0.62, 0.125))
        same, last[0] = got is not None and got == last[0], got
        return got if same else None
    return base.settle(read, lambda got: got is not None, timeout=timeout)


def close_profile(texts, bounds):
    """-> True after closing a friend's page or the profile (any of its tabs) with its X. /trade and /gift can end on
    a friend's page (the iPhone has no Back key: its X, then the profile's X on the next look). A stop or a reopen can
    leave the profile up (Pixel 2026-11-23: /goplus stopped there, then /hatch waited 150 s on it and stopped)"""
    if "SEND GIFT" in ui.joined(texts):
        log("  on a friend's page: closing it")
    elif profile(texts) or ui.profile_tabs(texts):
        log("  on the profile: closing it")
    else:
        return False
    base.tap_x(bounds)
    time.sleep(1.5)
    return True


def profile(texts):
    """the profile's ME tab. A friend's banner ('... opened your Gifts!') can cover its tabs: then the trainer name
    with LEVEL and BUDDY under it tells it. A friend's page isn't it: its 'FRIENDSHIP LEVEL' holds 'FRIENDS' and it
    has TOTAL ACTIVITY too (2026-11-17: /gift ended on RipVanWinkle70's page, /leftovers read it as the profile).
    The red 'GPS signal not found' banner (location off for the run) hides the FRIENDS tab: then the rows tell it
    (Pixel, 2026-11-22: /dex stopped, 'couldn't get to the profile')"""
    j = ui.joined(texts)
    if pages.friend_page(texts):
        return False
    if ("FRIENDS" in j or "FRIENDS" in ui.tab_words(texts) or ui.gps_banner()) and ("TOTAL ACTIVITY" in j or "SCRAPBOOK" in j or "JOURNAL" in j):
        return True
    words = ui.Words(texts)
    return "LEVEL" in words and "BUDDY" in words and any(squash(n) in squash(" ".join(t[4] for t in texts)) for n in TRAINERS)


def clipped_names(texts, below):
    """OCR can drop the last letters of a name that's all there ('HashTagAJa' for HashTagAJay, iPhone, 2026-11-10,
    on the profile under a gift banner and on /gift's ME tab; 'HashTagA' with the buddy's art over 'Jay', Pixel,
    2026-11-19; 'HashTagA®' the same day, the art read as a mark): the trainers one line above `below` is the start
    of, all but up to CLIP letters, or split in two (split_name), or with one letter gone inside it. Marks that aren't letters or digits are dropped first"""
    raw = [t[4] for t in texts if t[1] < below]
    ws = [re.sub(r"[^A-Z0-9]", "", squash(r)) for r in raw]
    # art over a letter can read as a mark inside one text ('HashTag, Jay' for HashTagAJay, Pixel, 2026-11-21):
    # its pieces count as split words too
    parts = [p for r in raw for p in (squash(x) for x in re.split(r"[^A-Za-z0-9|!]+", r)) if p]
    # the buddy's art can hide the whole end ('HashTag' and the buddy line, Kingambit over 'AJay', Pixel,
    # 2026-11-21): a start of START letters or more that only one trainer has is that trainer
    alone = [n for n in TRAINERS if any(len(w) >= START and squash(n).startswith(w) and
                                        sum(squash(m).startswith(w) for m in TRAINERS) == 1 for w in ws)]
    # one letter read wrong in a name that's all there ('HashTagi Jay' for HashTagAJay, Pixel, 2026-11-22): the one
    # trainer that every other letter fits
    off_by_one = lambda n, w: len(w) == len(n) and sum(a != b for a, b in zip(squash(n), w)) == 1
    one_off = [n for n in TRAINERS if any(off_by_one(n, w) and sum(off_by_one(m, w) for m in TRAINERS) == 1
                                          for w in ws)]
    # one letter dropped inside a name that's all there ('CyrilJan' for CyrillJan, Pixel, 2026-12-04, 12-06 and
    # 12-07: the double l reads as one): the one trainer it is with a letter taken out
    dropped = lambda n, w: len(w) == len(n) - 1 and any(squash(n)[:i] + squash(n)[i + 1:] == w for i in range(len(n)))
    one_gone = [n for n in TRAINERS if any(dropped(n, w) and sum(dropped(m, w) for m in TRAINERS) == 1 for w in ws)]
    return [n for n in TRAINERS if any(len(n) - CLIP <= len(w) < len(n) and squash(n).startswith(w) for w in ws)
            or split_name(n, ws + parts) or n in alone or n in one_off or n in one_gone]


def split_name(n, ws):
    """art over the middle of the name splits it in two ('HashTag', '& 91 AD D', 'Jay', iPhone /gift ME tab,
    2026-11-21): one word is its start, of 5 letters or more, and another its end, of 3 or more. The end can lose
    letters too ('HashTag', '& 91 AD DA', 'Ja', Pixel, the same day): then 2 or more letters of what's left after
    the start do"""
    sq = squash(n)
    return any(len(a) >= 5 and sq.startswith(a) and any(
        b != a and (len(b) >= 3 and sq.endswith(b) or len(b) >= 2 and b in sq[len(a):]) for b in ws) for a in ws)


def to_map():
    """from anywhere to the map -> its texts"""
    start(storage=False)
    for _ in range(MAX_BACKS + 2):  # (10 looks ran out before unstick's restart: goplus, a dimmed map, 2026-12-01)
        screen, texts, path, bounds = look()
        if screen == "map":
            return texts
        if screen in STORAGE:
            start()  # the known way to the Pokémon list, then its X
            base.tap_x(base.look()[3])
        elif screen == "mainmenu":
            base.back_or_x(bounds)
        elif screen == "exit":  # Back on the map asks this
            press_text(texts, bounds, "CANCEL")
        elif unstick(texts):  # the game reopened: its loading screens waited out, never Backed (Back closes it)
            base.settle(look, lambda got: got[0] not in ("unknown", "blank"), timeout=45, gap=1.0)
        time.sleep(1.5)
    keep_capture("nomap")
    raise Stop("couldn't get to the map")


def trainer(fast=True, close=True):
    """the signed-in trainer's name. fast: the storage limit tells it, read twice the same. The header only shows it
    over an empty search ('Q (33)' over any other), so a look on the way in counts, and otherwise the bar gets cleared
    (ends on the Pokémon screen). Else read off the profile (ME tab) from the map, ending on the map. close False:
    the profile stays open on its ME tab (/trade taps FRIENDS next, with no trip to the map and back). Starts anywhere"""
    session.ready()  # the first look needs the phone: iPhone Mirroring open (2026-11-18: closed, the look crashed)
    if fast and not profile(look()[1]):  # (on the profile: the name is right there)
        start()
        cleared = False
        for _ in range(6):
            if SEEN_LIMIT["twice"]:
                who = by_storage(SEEN_LIMIT["n"])
                if who:
                    log(f"signed in: {who} (its {SEEN_LIMIT['n']} storage)")
                    pokedb.set_account(who)
                    return who
                break
            screen, texts, path, bounds = look()
            if storage_limit(texts) is None and not cleared and ui.full_list(texts):
                search.clear_search()
                cleared = True
            elif storage_limit(texts) is None:
                time.sleep(0.5)
    start(storage=False)
    for _ in range(12):
        screen, texts, path, bounds = look()
        j = ui.joined(texts)
        if popups.clear(texts, bounds):
            continue
        if profile(texts):
            names = lambda tx: [n for n in TRAINERS if squash(n) in squash(" ".join(t[4] for t in tx))]
            got = names(texts)
            if len(got) != 1:  # the name may still be coming in ('HashTagAJa' under a gift banner, iPhone, 2026-11-10)
                texts = base.settle(lambda: look()[1], lambda tx: len(names(tx)) == 1, timeout=3)
                got = names(texts)
            if not got:
                got = clipped_names(texts, 0.3)
            if len(got) != 1:
                keep_capture("trainer")
                raise Stop(f"can't read the trainer name on the profile: {[t[4] for t in texts if t[1] < 0.3]}")
            log(f"signed in: {got[0]}")
            pokedb.set_account(got[0])
            if close:
                base.tap_x(bounds)
                time.sleep(1.5)
            return got[0]
        tab = ui.trainer_tab(path, texts)  # (the red GPS banner hides FRIENDS, and SOCIAL has no words under it)
        # The friend list's top left isn't always our name: both /trade phones read the other one's there (2026-11-30
        # 23:20, each then searched for itself). Only the ME tab tells it
        if tab in ("FRIENDS", "SOCIAL") and not press_text(texts, bounds, "ME", dy=ui.TAB_DY):
            x0, x1 = ui.TAB_LINES["ME"]
            search.click((x0 + x1) / 2, 0.08 + ui.TAB_DY, bounds)  # (its word hidden: its spot, through the banner)
            time.sleep(1.5)
        elif tab in ("FRIENDS", "SOCIAL"):
            time.sleep(1.5)
        elif ("FRIENDS" in j and "ADD FRIEND" in j or ui.profile_tabs(texts)) and press_text(texts, bounds, "ME",
                                                                                         dy=ui.TAB_DY):
            time.sleep(1.5)  # the profile opens on its last tab: Friends after /gift. A gift banner can hide ADD FRIEND
            # (iPhone 2026-11-28, left on the friend list by /trade: ME | FRIENDS | SOCIAL read, it stopped): the tabs tell it
        elif ui.ANDROID and {"OK", "?123"} <= {t[4].strip().upper() for t in texts}:  # a run stopped while typing
            ui.android.key("back")  # (the keyboard and its own text box are up)
            time.sleep(1.0)
        elif ui.search_panel(texts):
            if ui.ANDROID:  # an empty bar has no (x): a tap there opens the keyboard again
                ui.android.key("back")
            else:
                search.close_panel(bounds)
            time.sleep(1.0)
        elif screen == "map":
            search.click(*ui.PROFILE_PIC, bounds)
            time.sleep(2.0)
        elif screen == "detail" and time.time() < hatched_at[0] + HATCH_SCREENS:
            log("  the hatched Pokémon's page: its X, to the map")  # (as start() does: back_to_list waited for a
            base.tap_x(bounds)  # list and got the EGGS tab, Pixel 2026-11-18)
            time.sleep(2.0)
        elif screen in OPEN:
            try:
                base.back_to_list()
            except base.Lost:  # a hatched Pokémon's page nobody saw hatch: its X went to the map, which is
                screen, texts = look()[:2]
                # where this is headed anyway (Pixel 2026-11-28). A stopped trade's page closes to the friend list,
                # whose ME tab is tapped next (iPhone 2026-12-16: /trade stopped on it at its start)
                if closed_to_eggs(texts):
                    continue
                if screen not in ("map", "mainmenu") and not ui.profile_tabs(texts):
                    raise
                log("  that page closed to the map or the friend list (a hatched egg's, or a stopped trade's)")
        elif screen == "list" and not ui.full_list(texts):
            base.to_tags_tab()  # a tag's list: its X isn't the Pokémon screen's (stuck 12 looks, 2026-11-02)
        elif screen in ("list", "tag-tab"):
            base.tap_x(bounds)
            time.sleep(1.5)
        elif screen == "mainmenu":
            base.back_or_x(bounds)
            time.sleep(1.5)
        elif screen == "exit":
            press_text(texts, bounds, "CANCEL")
            time.sleep(1.5)
        elif screen == "ios-home":  # the game went to the back (a laggy iPhone, 2026-11-02): open it again
            start(storage=False)
        else:
            unstick(texts)
            time.sleep(1.0)
    keep_capture("trainer")
    raise Stop("couldn't get to the profile to read the trainer name")


if __name__ == "__main__":
    base.new_run_dir(base.RUNS)
    if "--trainer" in sys.argv[1:]:
        try:
            print(trainer())
        except Stop as e:
            sys.exit(f"STOPPED: {e}")
        sys.exit(0)
    try:
        print(start("--trade" not in sys.argv[1:]))
    except Stop as e:
        sys.exit(f"STOPPED: {e}")
