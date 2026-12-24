#!/usr/bin/env python3
"""/gift: send gifts to every friend who can take one, the most useful first.

  python3 gift.py [--limit N]                       the iPhone
  POGO_PHONE=android python3 gift.py [--limit N]    the Android phone
  POGO_PHONE=both python3 gift.py [--limit N]       both phones at once
  [POGO_PHONE=android] python3 gift.py look                           what the script reads now; taps nothing
  [POGO_PHONE=android] python3 gift.py open [--limit N]   only the open pass, any time of day
  add --in-state: hold every gift from outside the home state, send only the rest.
  add --dry-run: everything but SEND, OPEN and the nickname's OK.
  add --dry-run --walk: a speed test that works after every gift is sent: each friend's page, always its friendship screen, no gift list.

HashTagAJay is on the iPhone (iPhone Mirroring: a touch on the Mac pauses it), CyrillJan on the Android phone (adb).
Each phone runs in its own process (ui.py keeps one phone's state in module globals).

Order: the "iii" search (no gift from me, not played with today) before "lll" (opened my gift or played with me
today). Inside each, the time zones farthest ahead first: lasia, leuro, latam, ea, ce, mo, then the rest. The list
is sorted "Can receive a gift", arrow down: friends who can take a gift come first, so the first row with the grey
already-sent badge ends that search. A friend with a Remote Trade sits on top whatever the sort (their row says Remote Trade, or shows its countdown), so their badge doesn't count.
Both searches hold "giftable": only friends who can take a gift today, so the counts are the friends left to gift. Each
pass searches its whole list first: nobody there skips its zones, and once everyone there is reached the zones left
are skipped. On the Pixel the run goes from one friend's page straight to the next by the hidden next button (the
spot a Pokémon page has, at the right edge level with the CP arc), back to the list only when the list ends or
something goes wrong. The iPhone does the same (2026-11-29).

Before each gift the friendship screen is checked. When the next heart is the 3rd, 4th or 5th, or it's the Forever
Friends bar: 1 point to go -> no gift, nickname "WAIT <old>"; 2 points -> gift, nickname "SENT <old>".
On an account in GIFT_WAIT (HashTagAJay: it needs no level-up XP) the tags are the same, but every friend gets a gift,
tagged WAIT or not.
A WAIT or SENT friend who is no longer close to a level-up loses the tag, and keeps the rest of the nickname (the user,
2026-12-21). Each run, before it sends or opens, searches TAGGED (the other searches leave WAIT friends out) and reads
the friend list's small hearts: one clearly still close is left alone, any other has their page opened, and its hearts
decide. A friend whose tag came off is then sent to and opened like anyone else. Hearts that don't read, or a level
below WATCH_FROM (the script never tags those), keep the tag.
Gifts from any city are sent (the user, 2026-12-23). --in-state holds every gift from outside the home state
(settings.py's home_state, California), by the city line under the title. Never one with "lion", "tree" or "rock" in its title, and never with a sticker. When a phone has none left it stops; the other phone carries on. At the end the iPhone quits iPhone Mirroring and the Pixel locks.
Log and captures go in runs/<time>-<phone>/.

--limit N: at most N gifts per phone. --dry-run still taps the phone.
Whose account it is is read once at the start: off the ME tab if the way to the friend list passes it, else under our
picture on the friend list (no search on), else from the ME tab, tapped. Which tab is open comes from the dark line
under it, which the red GPS banner doesn't hide. Each gift is
judged by the title and city on its own card, wherever it sits in the list. The preview must read the same before SEND.
Nicknames hold 12 characters: the space goes first, then letters off the end. One it can't type or read back is left
alone, and the log says to tag it by hand.
If Mirroring froze and the same preview is still there after the wait, it taps SEND once more, never a third time.
One friend never gets a gift from this script, on any account: NEVER_NAME / NEVER_NICK.
Take over mid-run and close the gift list, and it goes back to the friend list, searches again and goes on.

"interactable" resets at midnight, so an "iii" search that's finished stays finished for the day. It's remembered per
account in ~/.config/pogo/gift_iii_<trainer>.json, and later runs that day skip it. Finished means the list ran out (or
two searches read 0) with every friend dealt with. A grey SEND GIFT, a misread page, a lost screen, a raid, --limit,
no gifts left or a stop leave it unfinished, and so does --dry-run. An unread trainer name remembers nothing. "lll" is
always searched: friends move into it during the day. So is "iii" + rest: a friend just added has no zone yet, so that's
where they land. A friend with a zone who rejoins a finished "iii" search today (WAIT taken off) waits for midnight, or
delete that file.
A finished "iii + rest" or "lll + rest" (the whole search, no zone) is remembered the same way. Later runs that day skip
that search's zones and go straight to its rest, which holds every zone: most gifts are sent by then, and the zone order
matters less than the minutes its searches take. The rest itself is still searched every run.

Opening (the user, 2026-11-25): a run that's done sending at 23:00 or later opens the gifts friends sent me, till
midnight. Search "!OPEN&!WAIT&interactable&" (OPEN: CyrillJan's hand-made XP batch, opened by hand. WAIT: wait to open,
literally: the script never opens one while the tag is on, the user 2026-12-07), the list sorted GIFT
(gifts to me first, so the first row with no "sent you a Gift!" ends a search). No time zones (the user, 2026-11-25:
a gift's opening day doesn't follow the sender's zone). The searches go in this order:
not lucky with a remote trade (a new Lucky Friend), lucky Forever, lucky Best (they'll want a Lucky Trade once a remote
trade is possible, the user 2026-12-09), not lucky Forever, not lucky Best (those four with no remote trade), then Ultra, Great, Good, none. Lucky with a remote trade: left out. ?, $ and SENT friends are opened too.
Each one's friendship screen is read as for a gift. 1 point to go: left unopened (tagged WAIT if it isn't). Tagged
WAIT (a garbled row the search let through): left, never opened. Tagged SENT or EGG with 2 points to go: left. Tagged
SENT or EGG and no longer close: they leveled up, so the tag comes off and the gift is opened.
The friend list's own small hearts are read first (the user, 2026-12-10): a friend clearly far from a level-up, with
no tag, is opened with one tap on the list and OPEN. Only one too close to call has their page read, and the gift box
shows only from the list's tap: tap, X, their page, back, tap again, OPEN.
It stops at midnight, at a full item bag, or at the game's daily limit. --limit N: at most N opened too.
"""
import argparse, difflib, json, os, random, re, subprocess, sys, time, unicodedata
from PIL import Image

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import ui
import base
from base import Stop, keep_capture
import session, pages, settings
from search import amp, nudge_bar

KEEP = re.compile(r"\b(lion|tree|(?<!mission )rock)", re.I)  # titles that are kept, whatever the city (Lions, Trees, Rocky too; Mission Rock is sent)
GIFT_WAIT = set(settings.S["gift_wait"])  # these accounts still tag WAIT and SENT, but send a WAIT friend a gift too.
# An unread account holds back, as before
trainer = None  # this phone's account, read by whose(). None: unread, so no "iii" memory
STATE = [n.upper() for n in settings.S["home_state"]]  # the home state's names on a city line ("CALIFORNIA", "CA")
FIRST = "!?&!$&!WAIT&!OPEN&interactable&!EGG&"  # iii: no gift from me yet, not played with today
THEN = "!WAIT&!OPEN&!interactable&!EGG&"  # lll: played with me today / opened my gift
# (on a GIFT_WAIT account both go without their "!WAIT&": wait_ok())
GIFTABLE = "giftable&"  # put in front of both: only friends who can take a gift today (Pixel, CyrillJan 2026-11-29: iii 461 -> 10,
# lll -> 17). Not on --walk, the speed test on friends already gifted
OPENS = "!OPEN&!WAIT&interactable&"  # the open pass: gifts to me from friends not played with today. OPEN is CyrillJan's
# hand-made XP batch tag (opened by hand). WAIT means wait to open: never opened by a script (the user, 2026-12-07).
# ?, $, SENT and EGG friends are in: their gifts get opened when not close
OPEN_FROM = 23  # the hour (local) from which a run opens gifts after sending them, till midnight
TAGGED = "WAIT,SENT&friendlevel2-5"  # check_tags' search. (friendlevel: only levels that are watched, WATCH_FROM. It also
# makes the box long enough for blank_list to know a 0)
HELD = re.compile(r"^(WAIT|SENT|EGG)\s*")  # nickname tags of a friend close to leveling up: their gift waits
LUCKY = [  # the open pass's searches, in the user's order (2026-11-25, lucky ones moved up 2026-12-09).
    ("not lucky, remote trade", "!lucky&remotetrade"),  # (lucky and remote trade: left out, the user's call)
    # (already lucky: they're the surest to want a Lucky Trade once a remote trade is possible, the user 2026-12-09)
    ("lucky, forever", "lucky&!remotetrade&friendlevel5"),
    ("lucky, best", "lucky&!remotetrade&friendlevel4"),
    ("not lucky, forever", "!lucky&!remotetrade&friendlevel5"),
    ("not lucky, best", "!lucky&!remotetrade&friendlevel4"),
    ("ultra", "!remotetrade&friendlevel3"),
    ("great", "!remotetrade&friendlevel2"),
    ("good", "!remotetrade&friendlevel1"),
    ("none yet", "!remotetrade&friendlevel0"),
]
ZONES = [  # farthest ahead of Pacific time first; "" (no zone) last picks up everyone else
    ("asia", "Japan:South Korea:Taiwan:Indonesia:Thailand:Singapore:Hong Kong&"),
    ("europe", "UK:Spain:Germany:Denmark:Sweden:France:Portugal:Norway:Poland:Italy:Netherlands&"),
    ("latam", "Brazil:Argentina:Chile:Atlantic:Peru&"),
    ("eastern", "ea"),
    ("central", "ce"),
    ("mountain", "mo"),
    ("rest", ""),
]
NICK_MAX = 12  # the game keeps the first 12 characters of a friend nickname
TYPEABLE = re.compile(r"[A-Za-z0-9 .,&!#+/*^=?$:;-]*")  # what the helper's keyboard (and adb) can type
SORT_BUTTON = (0.85, 0.935)
CLEAR_SEARCH = (0.86, 0.22) if ui.ANDROID else (0.85, 0.235)  # the X at the search box's right end. iPhone: the X
# spans y 0.221-0.247 (2026-12-02) and 0.225-0.247 (2026-12-03), so 0.22 missed it on every try and the run stopped
HEART_Y = 0.384 if ui.ANDROID else 0.397  # the five big hearts on the friendship screen
HEART_X = (0.222, 0.362, 0.50, 0.64, 0.778) if ui.ANDROID else (0.234, 0.369, 0.505, 0.635, 0.768)
LEVELS = {"GOOD": 1, "GREAT": 2, "ULTRA": 3, "BEST": 4, "FOREVER": 5}  # ribbon -> hearts filled
WATCH_FROM = 2  # hearts index (0-based) from which a level-up is watched: the 3rd, 4th and 5th heart
HEART_NEAR = {2: 0.75, 3: 0.9, 4: 0.9, 5: 0.9}  # by hearts full: open the friendship screen only when the next one is this full
# (2026-11-07 layout, iPhone). 4th/5th heart: 8 to go read 97%, 20 read 67%, 74 read 18%. Forever bar: 18 read 80%, 56 read 38%
PHONE = "android" if ui.ANDROID else "ios"
DRY = False  # --dry-run: everything but SEND and the nickname box's OK
IN_STATE = False  # --in-state: gifts from outside the home state are held
WALK = False  # --walk: a speed test on friends already gifted (see main)
typed = ""  # the last search typed: the box shows its end ('ea', 'mo')
LAG = 1 if ui.ANDROID else 2.5  # iPhone Mirroring now and then freezes for several seconds: wait longer there
CARD_DY = 0.08  # a gift card's tap: this far above its title's first line, the middle of its postcard. The card spans
# 0.144-0.015 above the title, the bow above it (Pixel capture 2026-12-03, the same 0.429 title row as the iPhone's).
# It was 0.11, near the card's top edge
CARD_TOP_ROW = 0.4  # a card whose tap is above this is in the list's top row, where the list comes to rest: tapped
# on the first look. Lower ones wait for two looks to agree (iPhone 2026-12-03: 0.319 took 40 of 40 taps, while
# 0.69-0.84 missed 8 times, the list still sliding in, or opened the card next to it 3 times)
CARD_MAX_Y = 0.75  # never tap a card lower than this: the list scrolls it up first. Clear of the preview's SEND
# (0.853), where a late tap could land if the preview opened under it
CARD_OPEN = 3.0  # seconds a card tap gets to open the preview while the list stays as it was: then a miss (a preview
# showed 1-2 s after a good tap; the miss used to wait 15 s, 6 * LAG)
PICKER_DRAG = (0.85, 0.25)  # a scroll down the gift list: long, to pass other cities fast, but no longer than the
# cards on screen (0.2-0.85) and no faster, so no card scrolls past between two looks
NEVER_NAME = "playharder"  # a friend who never gets a gift from this script, on any account (the user's rule): trainer
NEVER_NICK = "CPD"  # names start with this (the game shows playhardererer), or this nickname. Sent by hand only
MAX_LOST = 3  # lost screens in a row (each on a friend's page, backed out of) before the run stops


def log(msg):
    base.log(f"{PHONE:7} {msg}")  # the two phones print to the same terminal


class OutOfGifts(Exception):
    pass


class Unsure(Exception):
    """SEND was tapped, the preview came back, and their SEND GIFT still reads coloured: whether it went is unknown.
    The friend page is open: the friend is left for the next run"""


# ---------- screen ----------

texts, path, bounds = [], None, None


def words():
    return ui.Words(texts)


def joined():
    return " ".join(ui.up(t) for t in texts)


def find(pred):
    return [t for t in texts if pred(t)]


def label(name, lo=0.0, hi=1.0):
    return ui.label(find(lambda t: lo <= t[1] <= hi), name)


def search_button():
    """the friend list's SEARCH button line, or None. OCR can read its edge as one more letter ('SEARCHI', the same on
    every look, Pixel 2026-12-18): missed, the tap meant for an empty box opened ADD FRIEND, 23 of 23 times"""
    hits = find(lambda t: re.fullmatch(r"SEARCH[IL]?", ui.norm(t[4])) is not None and 0.18 <= t[1] <= 0.28)
    return hits[0] if hits else None


def menu_label(name):
    """a sort menu row's label, or None. Its round pick button sits right before it, and OCR can read that as a
    letter glued on ('OCAN RECEIVE A GIFT', 2026-11-07 Pixel: the run crashed on it)"""
    hits = find(lambda t: re.fullmatch(r"[OQCD]? ?" + re.escape(name), ui.norm(t[4])) is not None)
    return hits[0] if hits else None


SEND_W = 0.22  # SEND GIFT's widest box (Pixel 0.197 from x 0.089): its middle stays left of TRADE's (x 0.43-0.57)


def send_gift_label():
    """the SEND GIFT label's box, or None. OCR can tack a letter on ('SEND GIFTI') or glue the buttons beside it
    onto the same line ('SEND GIFTI  LOCAL  REMOTE  BATTLE', 2026-11-03 iPhone): then the box is cut to its SEND GIFT part.
    The box is never wider than SEND_W: the gap before TRADE makes the cut by letters too wide (2026-12-04 Pixel: one
    tap at x 0.357 opened a trade with the friend; 185 other taps were all at 0.146-0.201)"""
    narrow = lambda t, w: (t[0], t[1], min(w, SEND_W), t[3], "SEND GIFT") + tuple(t[5:])
    for t in texts:
        if ui.is_label(t[4], "SEND GIFT"):
            return narrow(t, t[2])
    for t in texts:
        m = re.match(r"\s*SEND GIFT\S*", t[4].upper())
        if m and len(t[4].rstrip()) > m.end():
            return narrow(t, t[2] * m.end() / len(t[4].rstrip()))
    return None


SEND_H = 0.015  # SEND GIFT's one line of words (a raid bonus line can glue on under it: a box 0.027 tall, 2026-12-15)


def send_dy(t):
    """how far off the box's middle the words SEND GIFT are: the spot to tap. The gift picture above them stopped taking
    taps on the 4-button page (LOCAL and REMOTE TRADE) with game 0.441.2 (Pixel 2026-12-15: picture 0 of 2, words 4 of
    4). The words work on the 3-button page too"""
    return (min(t[3], SEND_H) - t[3]) / 2


def summary():
    return ui.summary(texts)


def classify():
    j, w = joined(), words()
    for name, test in (("picker", pages.gift_picker), ("preview", pages.gift_preview), ("giftpopup", pages.gift_popup),
                       ("luckytrade", pages.lucky_trade), ("raid", pages.raid), ("buddy", pages.buddy),
                       ("trainercode", pages.trainer_code)):
        if test(texts):
            return name  # (pages.py has each one, so every script can leave it the way this one does)
    if "SET NICKNAME" in j and ui.has_word(texts, "OK", "CANCEL"):
        return "nickname"
    if pages.gift_list_scrolled(texts):
        return "picker"
    if pages.gift_sortmenu(texts):
        return "sortmenu"
    if pages.friend_page(texts):
        return "friend"
    if pages.friend_meter(texts):
        return "meter"
    if "EXIT POK" in j:
        return "exit"
    tab = ui.trainer_tab(path, texts) if path else None  # the dark line under the open tab: the GPS banner can't hide it
    if tab:
        return {"ME": "profile", "FRIENDS": "friends", "SOCIAL": "social"}[tab]
    if ("FRIENDS" in w or "FRIENDS" in ui.tab_words(texts)) and ("ME" in w or "SOCIAL" in w):  # ('RIENDS' on the
        # iPhone, 2026-11-28: its ME tab read as unknown, the game got reopened, then a stop)
        if "TOTAL ACTIVITY" in j or "START DATE" in j or ui.has_word(texts, "SCRAPBOOK", "JOURNAL", "GYM BADGES", "RECENTLY VISITED"):
            # the ME tab: its trainer name sits where the search box would be. Scrolled down it still shows
            # the friend search's '(34)' under FRIENDS, and 'Start Date:' in the box's spot (2026-10-28)
            return "profile"
        if ui.has_word(texts, "ADD FRIEND", "INVITE", "TRAINER NICKNAME") or search_line() or count() is not None:
            return "friends"
        return "profile"
    if ui.gift_banner(texts) and "ADD FRIEND" in w and "INVITE" in w:  # a friend's banner over the tabs: the row under
        return "friends"  # them still tells it (iPhone, 2026-11-19: read as unknown, the game got reopened)
    if ui.gps_banner():  # the red 'GPS signal not found' banner over the tabs (location off for the run): FRIENDS
        # doesn't read, so the rows under the tabs tell the two apart (Pixel, 2026-11-22)
        if "TOTAL ACTIVITY" in j or ui.has_word(texts, "SCRAPBOOK", "JOURNAL", "GYM BADGES") or "LEVEL" in w and "BUDDY" in w:
            return "profile"  # (first: its '& 91 AD' line reads as a search. Its FRIENDS tap falls back to where
            # the tab is, and that goes through the banner)
        if ui.has_word(texts, "ADD FRIEND", "INVITE", "TRAINER NICKNAME") or search_line() or count() is not None:
            return "friends"  # (count: the list scrolled past its search box keeps the '(515)' under FRIENDS. With
            # no count check it read as unknown after every scroll, Back, search again, and 6 stopped the run, Pixel 2026-11-23)
        if trainer_tabs() and rows():
            return "friends"  # (scrolled past its box, the banner on the '(7)' too: read as unknown, Back went to the
            # map and wiped the search, 6 times, Pixel 2026-11-25)
    from home import splash, map_or_blank
    if splash(texts):
        return "blank"  # the game still loading: wait, no Back
    return map_or_blank(path, texts)


def look():
    """run.look with gift's own screens, kept in the module globals texts/path/bounds (run.look writes steps.txt)"""
    global bounds

    def where(p, t):
        global texts, path
        texts, path = t, p  # classify() reads them
        return classify()

    s, _, _, bounds = base.look(where, remember=False)
    if session.unbanner():  # (the solid banner hides the list's tabs and count: 6 scrolls read as unknown, Pixel 2026-11-26)
        s, _, _, bounds = base.look(where, remember=False)
    return s


def wait(*screens, timeout=10):
    """run.wait_for with gift's screens: a Refused look is raised, no capture kept (as gift always had it).
    Between looks: POLL on the iPhone, none on Android"""
    return base.wait_for(*screens, timeout=timeout, look=lambda: (look(), texts, path, bounds),
                         poll=base.poll_gap(POLL), catch=False, capture=False, detail=True)[0]


TAP_REST = 0.03  # after a tap: a moment only, as the wait after it looks for the next screen (was 0.25-0.4 s)
NAME_WAIT = 3.0  # seconds a friend page may take to show its trainer name
ZONES_MIN = 30  # a whole search with fewer friends than this skips its zones: they'd all get a gift anyway, and each
# zone search costs ~20 s (Pixel 2026-11-29: lll 17, its 4 zones read (0) for ~75 s)
NEXT_WAIT = 4.0 if ui.ANDROID else 5.0  # seconds the next friend's page may take to show after the next tap (Pixel
# 2026-11-29: 2-3.4 s. iPhone: 0.6-2.5 s, but Mirroring's picture can freeze, and a 2nd tap after a late page skips one)
CHAIN = True  # the send pass goes friend to friend by the next tap (next_friend). iPhone 2026-11-29: 16 of 16 in list order
ICON_WAIT = 5.0  # seconds a friend the list shows as able to take a gift may take to colour their SEND GIFT icon
ROW_X, ROW_DY = 0.15, 0.025  # a friend row's tap: on their picture, left of and just under the name. The "Gift sent!" pill
# in the middle swallows a tap on the name for a few seconds after a gift (the user, 2026-11-29). Both phones
SENT_X_WAIT = 0.4  # seconds from SEND's change to the X that skips the gift's animation: the game takes the X only
# once the server says the gift went (the user, 2026-11-29: an X right away was missed, 0.25-0.5 s more is enough)
POLL = 0.1  # iPhone: seconds between two looks while waiting for a screen (a look takes 0.1-0.3 s; was 0.4)


def tap(fx, fy, fuzz=0.008, rest=None):
    """rest: seconds to wait after the tap (default TAP_REST)"""
    base.click(fx, fy, bounds, fuzz=fuzz, rest=TAP_REST if rest is None else rest)


def tap_text(t, dy=0.0, rest=None, x=None):
    """x: tap at that x, level with t, instead of t's middle"""
    if x is not None:
        tap(x, t[1] + t[3] / 2 + dy, rest=rest)
        return
    base.tap_box(t, bounds, dy=dy, fuzz=min(0.008, t[2] / 4), rest=TAP_REST if rest is None else rest)


def tap_into(t, *screens, dy=0.0, timeout=8, on="friends", x=None):
    """tap a word that opens another screen. iPhone Mirroring now and then drops a tap (the row lights up, or the
    button just sits there): when the screen is still `on`, with that word in the same spot, tap it again, twice at
    most. (A tap that only landed late at worst opens a gift's preview or a friend page: nothing is sent by it)"""
    for attempt in range(3):
        if attempt == 0 and t[1] > 0.25 and classify() == on and dimmed():  # (the capture t came from: no new look)  # (the tabs up top work under the veil)
            s = undim(*screens)  # (a tap on a greyed-out screen does nothing, or lands late)
            if s in screens:
                return s
        tap_text(t, dy=dy, x=x)
        try:
            return wait(*screens, timeout=timeout)
        except base.Lost:
            time.sleep(1.0)  # a fresh look: Mirroring's picture can freeze for a few seconds while the phone moved on
            s = look()
            if s in screens:
                return s
            if s == on and t[1] > 0.25 and dimmed():
                s = undim(*screens)
                if s in screens:
                    return s
            same = find(lambda u: clean(u[4]) == clean(t[4]) and abs(u[0] - t[0]) < 0.02 and abs(u[1] - t[1]) < 0.01)
            if s == on and same:
                base.tap_missed(f"a tap on the {on} screen")
            if attempt == 2 or s != on or not same:
                raise
            log(f"  tap on {t[4].strip()!r} didn't land: again")
            t = same[0]


def dimmed():
    """the last capture is greyed all over: the game is busy behind a dark veil (2026-11-02: 30 s after a gift,
    the friend list at grey 198 where it's white). Taps on it do nothing. The rows read are ones every phone shape
    shows: on a 16:9 phone the friend list's capture has blank rows at 0.3 and 0.7 (android.runs)"""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    ps = [im.getpixel((int(W * fx), int(H * fy))) for fx in (0.06, 0.94) for fy in (0.4, 0.5, 0.6, 0.8)]
    return all(180 <= p[0] <= 215 and max(p) - min(p) < 8 for p in ps)


def undim(*screens, timeout=45):
    """wait, without tapping, for the grey veil to lift -> the screen then"""
    log("  the screen is greyed out: waiting for it, no taps")
    lifted = lambda s: s in screens or not dimmed()
    time.sleep(1.0)
    s = base.settle(look, lifted, timeout - 1.0, gap=1.0)  # a look a second, for timeout s
    if lifted(s):
        return s
    raise base.Lost(f"the screen stayed greyed out {timeout}s: {summary()}")


def drag(fy1, fy2, ms=500, x=None, settle=0.7):
    """scroll by dragging from fy1 to fy2. x: where to grab (the gift list: the gap between its two columns, as a
    drag that starts on a card can land as a tap on it)"""
    x = x if x is not None else random.uniform(0.4, 0.6)
    base.drag(x, fy1, x + random.uniform(-0.005, 0.005), fy2, bounds, ms=ms, settle=settle,
              android_settle=base.LIST_SETTLE)


def close():
    """the X. No pause after it: every caller waits for the screen it opens (to_list won't X twice within 3 LAG)"""
    tap(*base.X_BUTTON, fuzz=0.004)  # (the preview's SEND sits just above: keep the X tap tight)


def close_popup(*screens, timeout=6, also=()):
    """X on a gift or Lucky Trade popup over a friend page -> one of the screens. The X can miss (a dropped tap, or
    the popup still sliding in): while the popup still shows, X again, twice at most. also: more screens whose X
    may be tapped again (only after the full wait and a fresh look still show them)"""
    for attempt in range(3):
        close()
        try:
            return wait(*screens, timeout=timeout)
        except base.Lost:
            time.sleep(1.0)  # a fresh look, as in tap_into
            s = look()
            if s in screens:
                return s
            if s in ("giftpopup", "luckytrade", *also):
                base.tap_missed(f"{s} X")
            if attempt == 2 or s not in ("giftpopup", "luckytrade", *also):
                raise
            log(f"  the {s} popup's X didn't land: again")


# ---------- the friend list ----------

def trainer_tabs():
    """the ME / FRIENDS / SOCIAL tabs are under the GPS banner (ui.banner_tabs reads ME and SOCIAL from under it)"""
    found = ui.banner_tabs(path, texts, tabs=ui.TRAINER_TABS)
    return all(ui.tab(texts + found, w) for w in ("ME", "SOCIAL"))


def count():
    """the '(N)' under FRIENDS while a search is on. Under the GPS banner (location off) it reads only from a
    contrast-boosted crop"""
    for t in texts if not ui.gps_banner() else ui.under_gps_banner(path, 0.3, 0.08, 0.7, 0.13):
        m = re.fullmatch(r"\((\d[\d,]*)\)", re.sub(r"\s", "", t[4]))
        if m and t[1] < 0.14:
            return int(m.group(1).replace(",", ""))
    return None


def search_line():
    """the search box's text, when it's on screen (it scrolls away with the list)"""
    if any(0.18 < t[1] < 0.26 and ui.is_word(t[4], "ADD FRIEND", "INVITE") for t in texts):
        return None  # the button row: no search on, and under the picture sits the trainer's name or OFFLINE
    clear_x = any(0.18 < t[1] < 0.26 and t[0] > 0.75 and t[4].strip() in ("X", "x", "×") for t in texts)
    tail = lambda t: len(t[4].strip()) >= 2 and typed.lower().rstrip("&").endswith(t[4].strip().lower().rstrip("&"))
    for t in texts:
        if 0.18 < t[1] < 0.26 and t[0] < 0.25 and ui.norm(t[4]) not in ("ADD FRIEND", "SEARCH", "INVITE", "OFFLINE") \
                and (re.search(r"[&!:?$]", t[4]) or ui.is_word(t[4], "TRAINER NICKNAME") or clear_x or tail(t)):
            return t  # (a search has '&' '!' ':', or the X that clears it. At the list's bottom a friend's row sits here: a tap opens its gift)
    return None


MAX_BOUNCED = 6  # scrolls in a row that land off the list with no friend reached: stop, don't loop forever
REOPEN_LOAD = 45  # seconds the game gets to load after home.unstick reopened it (its loading tips read unknown)


def search_gone():
    """the friend list's button row under the picture (ADD FRIEND, INVITE) shows only with no search on. Passing
    through the map wipes the search (2026-11-03: a friend-row tap opened a raid): the whole list shows, unfiltered"""
    return any(0.18 < t[1] < 0.26 and ui.is_word(t[4], "ADD FRIEND", "INVITE") for t in texts)


def to_list():
    import home
    unknown, acted, end = 0, (None, 0.0), time.time() + 90
    loading = 0.0  # until when unknown screens are the game loading after a reopen
    while time.time() < end:
        s = look()
        if s == "friends":
            return
        if s == acted[0] and s != "unknown" and time.time() - acted[1] < 3 * LAG:
            time.sleep(POLL)  # the last tap hasn't shown yet: look again, don't tap twice
            continue
        unknown = unknown + 1 if s == "unknown" else 0
        if s == acted[0] and s != "unknown":
            base.tap_missed(f"leaving {s}")
        acted = (s, time.time())
        if s == "profile" and find(lambda u: "SENT YOU A GIFT" in ui.up(u) or "DAYS AGO" in ui.up(u)):
            drag(0.35, 0.8, 350)  # the friend list, scrolled down past its search box: back up to it
        elif s in ("profile", "social"):
            if s == "profile" and not trainer:
                seen_me()  # the ME tab is open on the way: its name says whose account, with no tap back to it
            t = label("FRIENDS")
            tap_text(t, dy=ui.TAB_DY) if t else tap(0.5, 0.1 + ui.TAB_DY)  # (under the word, as every tab tap)
        elif s == "map":
            tap(*ui.PROFILE_PIC)
        elif s in ("friend", "meter", "picker", "preview", "giftpopup", "luckytrade", "trainercode", "buddy", "raid"):
            close()
        elif s == "nickname":
            cancel_nickname()
        elif s == "sortmenu":
            t = menu_label("CAN RECEIVE A GIFT")
            tap_text(t) if t else time.sleep(POLL)  # set_sort() checks the arrow after (unread: look again)
        elif s == "exit":
            t = label("CANCEL")
            tap_text(t) if t else time.sleep(POLL)
        elif s == "unknown" and home.safe_step(texts, path, bounds):  # a box any script may meet, a hatch, another
            unknown = 0  # script's page (a trade's, a gym...): its way out on the first look, not after 3
        elif s == "unknown" and ui.classify(texts) in ("list", "tag-tab", "detail"):
            close()  # Pokémon storage: its X goes back to the map
        elif s == "unknown" and unknown > 2 and time.time() > loading:
            keep_capture("lost")
            if home.unstick(texts):  # (raises Stop when it's out of steps)
                loading = time.time() + REOPEN_LOAD  # the game reopened: wait out its loading screens
                end = max(end, loading + 30)
            unknown = 0
        time.sleep(POLL if s in ("friend", "meter", "giftpopup") else 0.5)  # (a friend page's X: the list comes fast)
    keep_capture("lost")
    raise Stop(f"couldn't get to the friend list: {summary()}")


def arrow():
    """the sort button's arrow: 'down' / 'up' / None"""
    return ui.sort_arrow(path, right_most=True)


SORT_ICON = os.path.join(HERE, "gift_sort_icon.png")  # the sort button's gift-and-arrow, green on teal (406 x 890 capture)
SORT_ICON_AT = (336, 813) if ui.ANDROID else (330, 815)  # its top left in the capture


OPEN_SORT_ICON = os.path.join(HERE, "gift_open_sort_icon.png")  # the GIFT sort's picture (gifts to me first), same spot
CAN_RECEIVE, GIFTS_TO_ME = "CAN RECEIVE A GIFT", "GIFT"  # the two sorts' rows in the sort menu
sort_name = CAN_RECEIVE  # the sort this pass wants: sending, Can receive a gift; the open pass, GIFT


def sort_label():
    return "Can receive a gift" if sort_name == CAN_RECEIVE else "Gift"


def sorted_gift():
    """the sort button already shows the sort this pass wants (sort_name) -> its arrow 'down' / 'up', else None.
    Other sorts' icons and other screens read 0.4 or less. The two gift sorts' pictures look alike (the GIFT sort read
    0.68 on the Can receive one, Pixel 2026-11-25), so the one wanted must also beat the other"""
    mine, other = (SORT_ICON, OPEN_SORT_ICON) if sort_name == CAN_RECEIVE else (OPEN_SORT_ICON, SORT_ICON)
    score = ui.icon_score(path, mine, SORT_ICON_AT, slack=2) or 0
    return arrow() if score >= 0.6 and score > (ui.icon_score(path, other, SORT_ICON_AT, slack=2) or 0) else None


def set_sort():
    """sort_name (Can receive a gift, or GIFT for the open pass), arrow down. Picking the sort that's already on flips its arrow: pick, read, again.
    The sort button's picture shows when it's on already: nothing to tap, or one pick when only the arrow is up"""
    if look() == "friends":
        way = sorted_gift()
        if way == "down":
            log(f"already sorted {sort_label()}, arrow down")
            return
        if way == "up":
            log(f"sorted {sort_label()}, arrow up: picking it once to flip it")
    for attempt in range(4):
        if look() != "sortmenu":
            tap(*SORT_BUTTON, fuzz=0.004)
            wait("sortmenu", timeout=6 * LAG)
        t = menu_label(sort_name)
        if not t:
            log(f"the sort menu's {sort_label()} wasn't read: looking again")
            time.sleep(0.5)  # (the menu may still be sliding in)
            continue
        tap_text(t)
        time.sleep(1.2)
        if wait("friends", "sortmenu", timeout=6 * LAG) == "sortmenu":
            base.tap_missed("sort row")
            log("the sort menu is still open: picking again")
            continue  # (a lagging tap missed)
        way = arrow()
        if way == "down":
            log(f"sorted {sort_label()}, arrow down")
            return
        log(f"sort arrow reads {way}: again")
    keep_capture("sort")
    raise Stop(f"couldn't get the list sorted {sort_label()}, arrow down")


def sort_to_top():
    """a new sort puts the list back at its top, so this beats dragging up through hundreds of friends (the user's
    tip, 2026-11-07): pick Name, then set_sort() picks sort_name again"""
    tap(*SORT_BUTTON, fuzz=0.004)
    wait("sortmenu", timeout=6 * LAG)
    name = menu_label("NAME")
    if name:
        tap_text(name)
        time.sleep(1.2)
        wait("friends", "sortmenu", timeout=6 * LAG)
    set_sort()  # (from the menu too, when Name wasn't read: the sort stays right, and the caller drags)


def to_top():
    global typed
    before, shortcut = None, True
    for _ in range(15):
        if look() != "friends":
            to_list()  # (a drag can land as a tap and open a friend's gift)
        if search_line() or search_button():
            return
        if shortcut:
            shortcut = False
            sort_to_top()
            continue
        rows_now = [r["name"] for r in rows()]
        box = [t for t in texts if 0.18 < t[1] < 0.26 and t[0] < 0.25 and len(t[4].strip()) >= 2]
        if rows_now == before and count() is not None and box:
            typed = box[0][4].strip()  # a scroll up moved nothing: the top, so this is the box (an older search's end, 'ea')
            return
        before = rows_now
        drag(0.35, 0.8, 350)
    raise Stop(f"couldn't scroll back to the search box: {summary()}")


def whole(box, q):
    """False when the box clearly holds less than the search: the box shows the last ~40 letters of a long
    search, so a short read (no '&' in it) is all there is. 2026-11-02: the 'iii' was lost and 'mo' alone ran.
    The read has no marks, so it's held to the search without them too (2026-11-25: '!OPEN&interactable&!EGG&', the
    search with no '!WAIT&', read back whole as 19 letters, under 20, four times, and the run stopped)"""
    if not box:
        return True
    # (a box with no letters, only marks: iPhone 2026-12-03, the box held a lone '&' after europe's keys were lost.
    # That's a search of nobody's name: it ran as the whole list (623), so it would have walked everyone as europe)
    t = ui.norm(box[4]).replace(" ", "").rstrip("X")
    return bool(t) and ("&" in t or len(t) >= min(len(ui.norm(q).replace(" ", "")), 20))


HIDDEN = "?"  # box_end's mark for a last letter the clear X sits on


def full_box(box, q):
    """the box shows only the start of a search too long for it, so its end can't be read: the read is q's start
    (its last 2 letters may be misread, or sit under the X) and runs to the box's right edge. Pixel, 2026-11-29: about
    41 letters, '...!EGG&gifyo' for '...!EGG&giftable&', to x 0.91. A box that lost its last keys ends short of the
    edge, so it still fails the end checks. '!$' read as '!S' is one letter too many for it ('!?&!S&!WAIT', Pixel
    2026-12-18: typed right twice, refused twice, and the run stopped)"""
    if not box or box[0] + box[2] < 0.85:
        return False
    t, w = ui.norm(re.sub(r"!S(?=&)", "!$", box[4])).replace(" ", ""), ui.norm(q).replace(" ", "")
    return 20 <= len(t) < len(w) and w.startswith(t[:-2])  # (letters only: ui.norm drops the marks)


def box_end(box):
    """the search box's read, squeezed, without the clear X it can end with. A wide zone ('mo') runs under the X:
    the X and the letter under it read as one '›' right after a letter (2026-11-21 iPhone: '&!EGG&m›' four times,
    the list all Mo... friends, and the run stopped). That letter ends in HIDDEN. A bare X with nothing under it
    reads as '\\' or 'X' and stays out"""
    if not box:
        return ""
    t = ui.norm(box[4]).replace(" ", "").rstrip("X")
    return t + HIDDEN if re.search(r"[A-Za-z][›>]$", box[4].replace(" ", "")) else t


def ends_like(t, want):
    """t (box_end) ends with want, one misread allowed. A HIDDEN last letter matches any, but then the rest must
    match exactly. Or the X sat on the '&' search.amp adds, and every letter before it is there (2026-11-29 Pixel:
    '...&!EGG&ce›' for '...&!EGG&ce&', 5 times in a row)"""
    if t.endswith(HIDDEN):
        return (len(t) >= len(want) and t[-len(want):-1] == want[:-1]) or ends_like(t[:-1], want)
    return len(t) >= len(want) and sum(a != b for a, b in zip(t[-len(want):], want)) <= 1


def ends_zone(t, z):
    """t (box_end) ends with the short zone z. One letter of two may be misread: OCR read 'mo' as 'mg'. One stray
    letter after it is the box's edge or cursor (2026-11-07: '&mo' read '&mol' four times and stopped the run), or the
    '&' search.amp adds, misread (2026-11-29 Pixel: '&ead' 4 times, then '&mop')"""
    if t.endswith(HIDDEN):
        return ends_like(t, z.upper())
    same = lambda t: len(t) >= len(z) and sum(a != b for a, b in zip(t[-len(z):], z.upper())) <= len(z) // 2
    return same(t) or same(t[:-1])


def leftover(t, base_q, old):
    """t (box_end) still holds the start of the short zone old right after base_q: 'EGG' + 'M' with 'mo' on its way
    out. ends_query lets one stray letter pass (the X or the '&' misread), and this one is a search of its own"""
    end = ui.norm(base_q).replace(" ", "")[-3:]
    old = ui.norm(old)
    return any(t.rstrip(HIDDEN).endswith(end + old[:k]) for k in range(1, len(old)))


def ends_query(t, q):
    """t (box_end) ends with the last letters of q: its short zone and the 3 letters before it ('EGG' + 'EA'), one
    misread allowed. 2026-11-10 iPhone: the box lost its last keys and read '...&interactable&!EG' (the eastern
    zone gone, 486 friends, not ~20). The zone alone passed: 'EG' is one letter off 'EA'. Then the swap to 'ce'
    left '...interactable&ce' with the '!EGG' gone, and that passed too. One stray letter after it is allowed, as in
    ends_zone"""
    want = ui.norm(q).replace(" ", "")
    want = want[-(len(ui.norm(q.rstrip("&").split("&")[-1]).replace(" ", "")) + 3):] if want else ""
    return not want or ends_like(t, want) or ends_like(t[:-1], want)


def box_tapped():
    """after a tap on the search box: on the Pixel, type once the keyboard is up (0.2-0.5 s, 2026-11-29; the old
    fixed rest was 1.2 s). The iPhone gets a fixed 0.25 s: Mirroring shows no keyboard to read, and the whole iii
    search typed 0.25 s after the tap read back right 6 of 6 (2026-12-03, the same count and rows as after 1.2 s)"""
    import home
    if not ui.ANDROID:
        time.sleep(0.25)
    elif not base.settle(home.keyboard_up, bool, 2.0):
        time.sleep(1.2)


def commit_search():
    """the search is typed: commit it -> its result count, or None when none shows"""
    import home
    if not ui.ANDROID:
        # iPhone: the game searches as the keys go in, so no Return (the user, 2026-12-03). Probe that day, no Return:
        # the whole iii search showed (30) and 4 rows on the first look, 0.3 s after the last key; asia and 'ea' showed
        # a blank list on the first look, still blank 6 s on and after a Return. A blank that stays EMPTY_SURE is the 0,
        # with the keyboard left up for the next search. Friends found: Return then, so walk() sees the whole list
        n = base.settle(result, lambda n: n is not None, 3)
        if n == EMPTY:
            n = base.settle(result, lambda n: n != EMPTY, EMPTY_SURE)
            if n == EMPTY:
                return 0
        if n is not None:
            base.key("return")
            time.sleep(0.8)
            # (looked at fresh, box and count in one look: the count above can be from before the last key landed. Mo...
            # deleted for the rest showed '...&!EGG&m' and (5), its M... friends, then the whole list of 50 came up:
            # 7 of 10 such swaps ended iii + rest or lll + rest 20-45 friends early, 2026-12-05 to 12-15)
            n = base.settle(result, lambda n: n is not None, 3)
            if n == EMPTY:
                n = base.settle(result, lambda n: n != EMPTY, EMPTY_SURE)
            return 0 if n == EMPTY else n
    ok = None
    if ui.ANDROID:  # (the input strip's OK shows 0.6-0.8 s after the last key, 2026-11-29)
        ok = strip_ok()
    else:
        time.sleep(0.5)
    if ok:
        tap_text(ok)  # Android: the input strip's OK commits (Back would throw the text away)
    else:
        base.key("return")
    # (Pixel: the keyboard is down 0.45-0.5 s after OK, and the count read then was already the new one, in full
    # searches and zone swaps alike, 2026-11-29. The old fixed rest was 0.8 s)
    if not (ui.ANDROID and base.settle(lambda: not home.keyboard_up(), bool, 2.0)):
        time.sleep(0.8)  # (then the result count is polled)
    # a search that finds nobody shows no '(0)': only its box over a blank list (Pixel 2026-11-29, banner or not;
    # iPhone the same, still blank 5 s on). One that finds friends showed its count and rows on the first look (Pixel
    # 0.5 s after OK, 4 of 4; iPhone 0.2 s after Return, 2 of 2). So a blank that stays EMPTY_SURE is the 0, not 6 s
    # waited out for a count that never comes
    n = base.settle(result, lambda n: n is not None, 6)
    if n == EMPTY:
        n = base.settle(result, lambda n: n != EMPTY, EMPTY_SURE)
        if n == EMPTY:
            return 0
    if n is not None:
        return n
    n = base.settle(lambda: count() if look() == "friends" else None, lambda n: n is not None, 6)  # (8 looks 0.5 s apart)
    if n is None and ui.gift_banner(texts):  # a friend's banner over the '(N)': wait it out, then read again
        base.banner_gone()
        n = base.settle(lambda: count() if look() == "friends" else None, lambda n: n is not None, 3)
    if n is not None:
        return n
    box = search_line()
    if ui.gps_banner() and box and ui.norm(box[4]) != "TRAINER NICKNAME" and rows():
        # (the red 'GPS signal not found. (11)' banner's own text sits right on a short count: '(6)' read from neither
        # the plain png nor the contrast crop, and 4 typings in a row stopped the run, Pixel 2026-11-23. Its rows and
        # box are there: go on. The count only tells when a search is done, so such a search is never remembered)
        log("  the GPS banner hides the result count: going on with the rows")
        return UNREAD_COUNT
    if blank_list():
        return 0  # no one found: the list is empty and FRIENDS shows the total, with no '(0)'
    return None


EMPTY = "empty"  # result(): the box holds a search and the list under it is blank
EMPTY_SURE = 0.5 if ui.ANDROID else 1.0  # seconds a blank list must stay blank to be the search's 0: two looks in a row
# on the Pixel (~0.6 s a look), three on the iPhone (~0.35 s a look; Mirroring's picture can freeze)


def blank_list():
    """the latest look: the box holds a search, and nobody is on the list under it (no friend's banner over it)"""
    box = search_line()
    return bool(box and len(ui.norm(box[4])) > 12 and ui.norm(box[4]) != "TRAINER NICKNAME"
                and not any(0.26 < t[1] < 0.85 for t in texts) and not ui.gift_banner(texts))


def result():
    """one look after a search: its count, EMPTY (a blank list, no count), or None (not read yet)"""
    if look() != "friends":
        return None
    n = count()
    return n if n is not None else EMPTY if blank_list() else None


UNREAD_COUNT = float("inf")  # a search's count when the GPS banner hides it: not 0, and never 'all seen' (len(seen) >= n)
LIST_LOAD = 25  # seconds the friend list gets to show its friends before a search


def list_loaded():
    """the friend list's header shows before its friends do. A search typed then finds nobody (2026-11-05: 'iii + asia'
    read 0, it's usually 34). No search is on here, so friends will come: wait for them -> False if none did"""
    t0 = time.time()
    if not base.settle(lambda: look() == "friends" and bool(rows()), bool, LIST_LOAD, gap=base.poll_gap(0.4)):
        return False
    if time.time() - t0 > 1:
        log(f"  waited {time.time() - t0:.1f}s for the friend list to load")
    return True


def search(*parts):
    """type a search (its parts, joined) into the friend list -> its result count"""
    global typed
    q = amp("".join(parts))  # (no autocomplete chips over the list, once the friend box gets them: search.amp)
    zeros = 0
    for attempt in range(4):
        to_top()
        box = search_line()
        if box and (ui.norm(box[4]) != "TRAINER NICKNAME" or not rows()):
            # (an empty box and no friends: a stopped search can leave this. They never load until the X: 2026-11-05)
            # (the search gone: the ADD FRIEND row back (search_line None) or an empty 'Trainer Nickname' box. It was a
            # fixed 1.0 s rest. list_loaded then waits for the friends)
            cleared = lambda: (look(), not (b := search_line()) or ui.is_word(b[4], "TRAINER NICKNAME"))[1]
            for _ in range(2):  # (a fresh look still shows the search: the X tap missed or was dropped, so once more,
                tap(*CLEAR_SEARCH, fuzz=0.004)  # not 25 s of list_loaded first)
                if base.proof("clear-x", base.settle(cleared, bool, 1.5)):
                    break
                base.tap_missed("clear search X")
                log("  the search is still in the box after its X: tapping the X again")
        if not list_loaded():
            keep_capture("noload")
            log(f"no friends on the list after {LIST_LOAD}s: trying again")
            continue
        s = search_button()
        if s:
            tap_text(s, dy=-0.035)
        else:
            tap(0.45, 0.22)  # an empty box ("Trainer Nickname")
        box_tapped()
        typed = q
        base.type_text(q)
        n = commit_search()
        base.proof("search-box", n is not None, f"button {s[4] if s else None!r}")
        if n is None:
            keep_capture("nocount")
            log(f"no result count after the search (the box reads {search_line()[4] if search_line() else None!r}): typing it again")
            continue
        box = search_line()
        log(f"  search box reads {box[4] if box else None!r}")
        # (2026-11-05: the box ended '!EGG' with the '&ea' lost: (514), not (46), so every zone went as one. whole() can't
        # see that, as the box still holds '&'. Only the short zones: OCR garbles the end of a long one)
        short = len(parts[-1]) <= 2  # (a short zone, or none: the box's end is all there, so it must be the query's)
        if not whole(box, q) or (box and short and not full_box(box, q) and not ends_query(box_end(box), q)):
            log(f"the box holds only part of {q!r}: typing it again")
            continue
        if rows():
            return n
        if n == 0 and not ui.ANDROID:  # (iPhone: typed at TYPE_SPEED, no Return, a blank that stayed is a real 0:
            return 0  # no A-and-delete. That nudge failed on every short zone and cost 20-45 s, 2026-12-03)
        zeros += n == 0
        if zeros == 2:  # (typed whole twice, (0) twice, 2026-11-07: a real 0, and a long box can hide the nudge's A)
            log("  (0) again after typing it whole: nobody in this search")
            return 0
        n = rerun_search(n)  # (only a 0 after this is a real 0)
        if n is not None and (n == 0 or rows()):
            return n
        log(f"still ({n}) and no rows: typing it again")
    raise Stop(f"the search {q!r} didn't take after 4 tries: {summary()}")


def rerun_search(n):
    """a search typed too fast can land with the box right and the list blank: (n) or nothing at all. An A and a delete
    make the game run it again -> the count, or None when it needs typing again"""
    log(f"the search shows ({n}) and no rows: an A and a delete to run it again")
    box = search_line()
    tap_text(box) if box else tap(0.45, 0.22)
    box_tapped()
    nudged = nudge_bar(typed)
    n = commit_search()
    return n if nudged and whole(search_line(), typed) else None


def swap_zone(base_q, old, new):
    """the box holds base_q + a short zone ('ea') and nobody left in it can take a gift: delete just that zone
    and type the next ('ce', or nothing for the rest), rather than clearing the box and typing it all again
    -> the result count, or None when it didn't take (then search() does it the long way).
    iPhone: from a long zone (asia, europe, latam) Cmd+A selects the whole box and the new search is typed over it.
    That skips the X and the list's reload. A delete key there takes ~0.14 s, too slow for a long zone (probe,
    2026-12-03: Cmd+A then 'giftable&' replaced a search 3 of 3, with or without a Return before). From a short zone
    (ea, ce, mo) the deletes win: 2-3 keys, not ~2.5 s retyping the whole search (the user, 2026-12-03)"""
    global typed
    base_q = amp(base_q)  # (as search() typed it: the zone's own '&' goes with it, then the new one's)
    tail = typed[len(base_q):]
    if not typed.startswith(base_q) or tail.strip().rstrip("&") != old.rstrip("&"):
        return None  # the box holds something else
    to_top()
    box = search_line()
    if not box or ui.is_word(box[4], "TRAINER NICKNAME"):
        return None
    tap_text(box)  # the cursor lands at the end (as for the ghost-rows space in search())
    box_tapped()
    typed = amp(base_q + new)
    if ui.ANDROID or len(tail) <= 3:
        if not ui.ANDROID:
            base.key("right", cmd=True)  # (the cursor to the end, as savedsearch.py does: the tap may land mid-box)
        for _ in tail:
            base.key("delete")
        if new:
            base.type_text(amp(new))
    else:
        base.key("a", cmd=True)
        base.type_text(typed)
    n = commit_search()
    box = search_line()
    t = box_end(box)
    log(f"  search box reads {box[4] if box else None!r}")
    if len(new) > 2:  # (a long zone: OCR garbles its end, so only whole() can check it, as in search())
        took = True
    else:
        took = full_box(box, typed) or ((ends_query(t, typed) and not (old and t.endswith(old.upper()))) if new else
                                        (not ends_zone(t, old) and not (len(old) <= 3 and leftover(t, base_q, old))
                                         and ends_query(t, base_q)))
    if not ui.ANDROID:  # (the phone test: the box holds the new search, whole)
        base.proof("short-swap" if len(tail) <= 3 else "cmd-a-swap", n is not None and took and whole(box, typed),
                   f"{old[:8]!r} -> {new[:8]!r}")
    if n is None or not took or not whole(box, typed):
        log(f"swapping {old!r} for {new!r} didn't take: typing the search again")
        return None
    if not rows() and (n or ui.ANDROID):  # (iPhone: a 0 is real, as in search())
        n = rerun_search(n)
        if n is None or (n and not rows()):
            return None
    return n


def clean(name):
    return re.sub(r"[^A-Za-z0-9]+$", "", re.sub(r"^[^A-Za-z0-9]+", "", name.strip()))


def grey(p):
    return 135 <= p[0] <= 200 and abs(p[0] - p[1]) < 10 and abs(p[1] - p[2]) < 10


def badged(im, name_y):
    """the grey circle with a white arrow at the avatar's bottom right: a gift already sent, nothing more to send"""
    W, H = im.size
    for cy in range(int(H * (name_y + 0.03)), min(H - 7, int(H * (name_y + 0.10)))):
        for cx in range(int(W * .17), int(W * .25)):
            if min(im.getpixel((cx, cy))) < 220:
                continue
            for d in (6, 5):
                if all(grey(im.getpixel((cx + dx, cy + dy))) for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d))):
                    return True
    return False


def rows():
    """the rows on screen, top down: {name, t, badged}. A row is the trainer name at x ~0.29, the nickname just
    under it; rows too low to see their badge are left for the next scroll. Lines from 0.15 down are paired, so a
    row whose name sits just above 0.26 keeps its nickname: else the nickname reads as a name, with that row's
    badge under it, and the search ends there"""
    col = sorted((t for t in texts if 0.26 < t[0] < 0.32 and 0.15 < t[1] < 0.85 and t[4].strip()
                  and not re.search(r"SENT YOU|TRADE REQUEST|REMOTE TRADE|^REQUEST\.$|WANTS TO|^WITH YOU\.$", ui.up(t).strip())), key=lambda t: t[1])  # ('<name> sent you a Lucky Remote Trade request.', three lines; a local one: '<name> wants to Trade' / 'with you.')
    out, last = [], None
    for t in col:
        if last is not None and t[1] - last[1] < 0.035:
            if out and out[-1][0] is last:
                out[-1][1] = t[4].strip()  # the nickname line under the name
            continue
        last = t
        if len(clean(t[4])) >= 3:
            out.append([t, ""])
    im = Image.open(path).convert("RGB")
    # a Remote Trade friend: the words under the name, or (2026-11-10 iPhone) a countdown at the row's right where
    # the others read '2+ days ago' ('46:04:14'). Missed, their grey badge on top ended the search at once
    trade = lambda t: any("REMOTE TRADE" in ui.up(o) and 0 < o[1] - t[1] < 0.1
                          or o[0] > 0.6 and -0.01 < o[1] - t[1] < 0.05 and re.fullmatch(r"\d{1,3}:\d{2}:\d{2}", o[4].strip())
                          for o in texts)
    return [{"name": clean(t[4]), "nick": nick, "t": t, "badged": badged(im, t[1]), "trade": trade(t),
             "gift": (g := sent_me_gift(t)), "hearts": list_hearts(im, t) if (g or HELD.match(nick)) and t[1] < 0.8 else None}
            for t, nick in out if t[1] > 0.26]  # (hearts: for the open pass and check_tags, whose rows lie above 0.8)


def sent_me_gift(t):
    """the row whose name is t has '<name> sent you a Gift!' under it (one line, or 'sent you a' / 'Gift!' on two,
    Pixel 2026-11-25). A Lucky Remote Trade request's 'sent you a' has 'Lucky Remote Trade' under it instead"""
    for o in texts:
        if 0 < o[1] - t[1] < 0.1 and "SENT Y" in ui.up(o) and "TRADE" not in ui.up(o):
            if "GIFT" in ui.up(o) or any("GIFT" in ui.up(g) and 0 < g[1] - o[1] < 0.035 for g in texts):
                return True
    return False


def name_key(s):
    """a trainer name with the letters OCR mixes up made the same"""
    return re.sub(r"[il1|Iİı]", "l", re.sub(r"[oO0]", "0", clean(s).replace("&", "8"))).lower().replace("и", "u")
    # (и: OCR reads a u as Cyrillic и now and then: 'Xuuxu93' / 'Xuиxи93', Pixel 2026-11-29)


def same_name(a, b):
    """the row's name and the page's: OCR reads them a little differently ('lycбo' / 'lyc60'). One letter off is ok"""
    a, b = name_key(a), name_key(b)
    return a == b or len(a) == len(b) and sum(x != y for x, y in zip(a, b)) <= 1


def cut_of(short, whole):
    """short is whole cut off at the end, its last letter maybe misread: a long name on the friend page
    ('Kapselswi' / 'Kapselswirek', 'MyFairyCc' / 'MyFairyCookie', Pixel 2026-11-25). 7 letters at least"""
    a, b = name_key(short), name_key(whole)
    return 7 <= len(a) < len(b) and b.startswith(a[:-1])


def like(a, b):
    """the same friend, read in two places (one may be cut short)"""
    return same_name(a, b) or cut_of(a, b) or cut_of(b, a)


def never_gift(name, nick):
    """the friend the script must leave alone. Either read is enough: a friend skipped by mistake costs nothing"""
    bare = re.sub(r"^(WAIT|SENT)\s*", "", (nick or "").strip().strip('"“”').strip(), flags=re.I)
    return name_key(name or "").startswith(name_key(NEVER_NAME)) or bare.upper() == NEVER_NICK


# ---------- one friend ----------

def name_line():
    """the trainer name's OCR line at the page's top, or None"""
    top = [t for t in texts if 0.07 < t[1] < 0.16 and t[0] < 0.25 and '"' not in t[4]
           and not t[4].strip().startswith("&")  # (the buddy line, '& Mew': read as the name while it drew, Pixel 2026-11-29)
           and re.fullmatch(r"[\w&|]{3,}", clean(t[4]))]  # (below the status bar's clock; OCR reads an 8 as &: "Gr&estGuyEver",
    # an l as |: "dulces|79")
    return min(top, key=lambda t: t[1]) if top else None


def page_name():
    t = name_line()
    return clean(t[4]) if t else None


def page_nickname():
    """the nickname under the name, in straight quotes -> (text, its line) / ("", None) when there's none.
    The Pixel's OCR can drop the quotes ('JapanKnagawa' for MImochan221301, 'Germany' for matilda249, 2026-11-30:
    a SENT tag left to the user): then the line right under the name, if it's no buddy ('& Mew') or Lucky Friend line"""
    for t in sorted(texts, key=lambda t: t[1]):
        if t[1] < 0.2 and t[0] < 0.25 and re.match(r'^["“”]', t[4].strip()):
            return t[4].strip().strip('"“”').strip(), t
    n = name_line()
    under = sorted((t for t in texts if n and t[0] < 0.25 and 0 < t[1] - n[1] < 0.04 and t[4].strip()), key=lambda t: t[1])
    if under and not re.match(r"^[&•.]", under[0][4].strip()) and "LUCKY" not in ui.up(under[0]):
        # (the quote can read as a letter glued on: 'iJapanNagan', Pixel 2026-11-30. Zone nicknames start with a capital)
        return re.sub(r"^[\"“”'`|il](?=[A-Z])", "", under[0][4].strip().strip('"“”').strip()), under[0]
    return "", None


def gift_icon(t):
    """the SEND GIFT icon above its label: coloured (yellow box) = a gift can go; grey = sent already"""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    x0, x1 = int((t[0] + t[2] / 2 - 0.05) * W), int((t[0] + t[2] / 2 + 0.05) * W)
    y0, y1 = int((t[1] - 0.075) * H), int((t[1] - 0.005) * H)
    yellow = sum(1 for x in range(x0, x1) for y in range(y0, y1)
                 if (lambda p: p[0] > 200 and p[1] > 150 and p[2] < 110)(im.getpixel((x, y))))
    return yellow > 20


def send_button(t, p=None):
    """the preview's SEND button pixels (every 3rd), around its label t"""
    im = Image.open(p or path).convert("RGB")
    W, H = im.size
    cx, cy = (t[0] + t[2] / 2) * W, (t[1] + t[3] / 2) * H
    return [im.getpixel((x, y)) for x in range(int(cx - 0.1 * W), int(cx + 0.1 * W), 3)
            for y in range(int(cy - 0.02 * H), int(cy + 0.02 * H), 3)]


def sent_away(t, before):
    """after the SEND tap: captures (no OCR, for speed) until the SEND button changes, then SENT_X_WAIT more.
    False if it never does. The frame that showed the change is read for the error pill (send_pill) in that wait"""
    end = time.time() + 8 * LAG
    while time.time() < end:
        p, _ = ui.capture()
        now = send_button(t, p)
        diff = sum(abs(a - b) for u, v in zip(before, now) for a, b in zip(u, v)) / (3 * len(now))
        if diff > 20:
            break
    else:
        return False
    t0 = time.time()
    send_pill(ui.ocr(p))
    time.sleep(max(0.0, SENT_X_WAIT - (time.time() - t0)))  # (the X that skips the animation, right away, came
    # before the server's answer)
    return True


PILL_WORDS = re.compile(r"\bERROR\b|ALREADY|GIFT FROM YOU|NEEDS? TO OPEN|TRY AGAIN|SOMETHING WENT WRONG")  # the pink
# pill a SEND's server error shows over the preview for a moment (iPhone 2026-12-07: 'Error' after the first SEND, and
# after a 2nd SEND one like 'your friend already has a gift from you it needs to open'. Neither was read then)
GONE_WORDS = re.compile(r"ALREADY|GIFT FROM YOU|NEEDS? TO OPEN")  # the pill that says the gift went
pill = None  # this send's pill text, once read


def send_pill(ts=None):
    """the error pill's text on this look (ts: other texts than the last look's), or None. The first one read in a
    send is kept in `pill`, logged, and its capture kept"""
    global pill
    j = " | ".join(ui.up(u) for u in (texts if ts is None else ts) if PILL_WORDS.search(ui.up(u)))
    if j and not pill:
        pill = j
        keep_capture("send_pill")
        log(f"  after SEND a pill reads {j!r}")
    return j or None


def went_after_all(title):
    """after SEND the preview came back with SEND on it: the tap landed (its button changed) and the server answered
    with an error pill. Every time so far the gift had gone: the retry found the friend grey (iPhone 2026-11-24,
    11-27, 12-05), and a 2nd SEND's pill said they already have one (2026-12-07). So SEND is never tapped again here:
    X back to the friend page (the X can miss while the pill shows: X again) and read their SEND GIFT. -> True (grey:
    it went), False (still coloured: unsure, the friend is left for the next run). Raises Lost when the preview won't
    close"""
    close_popup("picker", "friend", timeout=4 * LAG, also=("preview",))
    if classify() == "picker":
        close_popup("friend", timeout=4 * LAG, also=("picker",))
    # (the icon may show coloured until the page has asked the server: look for grey up to ICON_WAIT)
    grey = poll_until(lambda: classify() == "friend" and (u := send_gift_label()) and not gift_icon(u), ICON_WAIT)
    base.proof("send-error", classify() == "friend" and bool(send_gift_label()), "grey" if grey else "coloured")
    keep_capture("after_error")
    return grey


def ribbon():
    return pages.ribbon(texts)


def points_text():
    j = joined()
    m = re.search(r"EARN (\d+) MORE FRIENDSHIP POINT", j)
    return int(m.group(1)) if m else None


def hearts_spot():
    """-> (x of the first heart's centre, y of the row, 0-1), measured from the FRIENDSHIP LEVEL label above the hearts, or None"""
    lab = next((t for t in texts if "FRIENDSHIP LEV" in ui.up(t)), None)
    return (lab[0] + 0.028, lab[1] + 0.0304) if lab else None


HEARTS_AT = (0.437, 0.572) if ui.ANDROID else (0.442, 0.567)  # hearts_spot() as the label puts it, page at its top
# (iPhone 2026-12-03: label at 0.414,0.537 on 3 of 3 pages; Pixel 2026-12-02: 0.409,0.542). For the tap when the label
# didn't read: the hearts are a big target, the spots under the name a small one


def forever_fill(im, W, H, cy, x0=0.45, x1=0.95, least=0.2):
    """a Forever Friend's bar right of the one heart -> (5, how full, 0-1), or None when there's no bar.
    It fills orange from the left over grey; each step is about 90 points. x0, x1, least: where it lies and its
    shortest length (the friend list's own: list_hearts)"""
    def kind(r, g, b):
        if r > 220 and 90 < g < 225 and b < r - 50:
            return "O"
        if abs(r - g) < 14 and abs(g - b) < 14 and 140 < r < 235:
            return "g"
        return "."

    best = None
    for y in range(cy - 4, cy + 5):
        line = "".join(kind(*im.getpixel((x, y))) for x in range(int(W * x0), int(W * x1)))
        for run in re.split(r"\.{2,}", line):  # (one stray pixel inside the bar is fine)
            if len(run) > least * W and (best is None or len(run) > len(best)):
                best = run
    if best is None:
        return None
    return 5, best.count("O") / (best.count("O") + best.count("g"))


def heart_fill():
    """the five hearts right of Level on the friend page -> (hearts full, how full the next one is, 0-1), or None when
    they can't be read. A full heart has a red ring. The next one's ring fills orange from the left, over grey.
    A Forever Friend has one heart, then a bar"""
    spot = hearts_spot()
    if not spot:
        return None
    im = Image.open(path).convert("RGB")
    W, H = im.size
    cy = round(spot[1] * H)
    bar = forever_fill(im, W, H, cy)
    if bar:
        return bar
    rings = [ring(im, round((spot[0] + i * 0.0644) * W), cy, round(0.032 * W)) for i in range(5)]
    if any(sum(x) < 150 for x in rings):
        return None  # no ring where a heart should be: the friendship screen can say
    full = next((i for i, x in enumerate(rings) if x[0] < 100), 5)
    return full, (part(rings[full]) if full < 5 else 1.0)


def ring(im, cx, cy, r, ry=None):
    """the (red, orange, grey) pixels of the heart at cx, cy: a full heart's ring is red, the next one's fills orange
    from the left over grey, an empty one's is grey"""
    ry = r if ry is None else ry
    red = orange = grey = 0
    for x in range(cx - r, cx + r + 1):
        for y in range(cy - ry, cy + ry + 1):
            p = im.getpixel((x, y))
            if p[0] > 220 and p[1] < 140 and p[2] < p[0] - 60:
                red += 1
            elif p[0] > 220 and 140 <= p[1] < 225 and p[2] < p[0] - 50:
                orange += 1
            elif abs(p[0] - p[1]) < 14 and abs(p[1] - p[2]) < 14 and 150 < p[0] < 235:
                grey += 1
    return red, orange, grey


def part(x):
    """how full a ring() that isn't red is, 0-1"""
    return x[1] / (x[1] + x[2]) if x[1] + x[2] else 0


LIST_HEART_X, LIST_HEART_GAP = (33, 13.4) if ui.ANDROID else (40, 13)  # the list's first small heart's centre, and from
# one to the next, in the 406-wide capture
LIST_HEART_DY = (46, 84)  # their row, below the middle of the friend's name: ~56 with no nickname, ~73 with one
LIST_NICK_DY = 65  # this far down or more: the row has a nickname
LIST_NEAR = 0.08  # the friend must be this much farther from HEART_NEAR: the small ones read within 0.06 of the page's
# (iPhone, 2026-12-10)


def list_hearts(im, t):
    """the five small hearts under a friend's picture on the friend list (t: their name's line) -> (hearts full, how
    full the next one is, the row has a nickname), or None when they don't read clearly: greyed out, cut off, or a
    remote trade's sign there instead. A Forever Friend has one heart, then a bar"""
    W, H = im.size
    if W != 406:
        return None
    mid = round((t[1] + t[3] / 2) * H)
    y0, y1 = mid + LIST_HEART_DY[0], mid + LIST_HEART_DY[1]
    if y1 + 8 > H:
        return None
    cut = im.crop((24, y0 - 8, 106, y1 + 8))  # (only this part: 38 rows looked at, for each friend on the list)
    cy = max(range(8, cut.height - 8), key=lambda y: sum(ring(cut, 41, y, 40, 5)))
    nick = mid + LIST_NICK_DY <= y0 - 8 + cy
    rings = [ring(cut, round(LIST_HEART_X - 24 + i * LIST_HEART_GAP), cy, 6) for i in range(5)]
    if rings[0][0] >= 35:
        bar = forever_fill(cut, cut.width, cut.height, cy, 0.25, 1.0, 0.45)
        if bar:
            return bar + (nick,)
    if any(sum(x) < 35 for x in rings):
        return None
    full = next((i for i, x in enumerate(rings) if x[0] < 20), 5)
    if any(x[0] >= 5 or x[1] >= 10 for x in rings[full + 1:]):  # (an empty heart has no red or orange)
        return None
    return full, (part(rings[full]) if full < 5 else 1.0), nick


LIST_TAGS = re.compile(r"\W*([WVM][AR4][I1L|]T|[S5]EN|[EF][GC6]+G|[O0Q]P[EF]N)", re.I)  # WAIT, SENT, EGG or OPEN, or
# a near misread: those friends' pages are read


def list_far(row, level):
    """the friend list's small hearts say opening this row's gift can't level them up to a heart that's watched. Any
    doubt is False: their page is read, as for a gift. level: the friendlevel the search asked for, or None"""
    h = row["hearts"]
    if not h or level is not None and h[0] != level:  # (the search's own word on their hearts)
        return False
    full, fill, nick = h
    if nick != bool(row["nick"]) or LIST_TAGS.match(row["nick"] or ""):
        return False  # (a nickname that didn't read, or a tag: the page's read says)
    if fill < LIST_EMPTY:  # (a row the game just drew shows its hearts or meter empty for a moment, whatever they are: iPhone
        # 2026-12-10, every friendlevel4 friend read 0 hearts + 0%, and one 42% meter 0%)
        return False
    return full < WATCH_FROM or fill < HEART_NEAR[full] - LIST_NEAR


LIST_EMPTY = 0.03  # a small heart or meter emptier than this may not be drawn yet: their page is read


def list_sure(row, level):
    """list_far on row, and again on a fresh look that reads the same: hearts still being drawn don't"""
    if not list_far(row, level):
        return False
    look()
    if classify() != "friends":
        return False
    for r in rows():
        if like(r["name"], row["name"]) and abs(r["t"][1] - row["t"][1]) < 0.01:
            return (list_far(r, level) and r["hearts"][0] == row["hearts"][0]
                    and abs(r["hearts"][1] - row["hearts"][1]) <= 0.05)
    return False


def poll_until(ok, timeout):
    """look until ok() -> True, or False once timeout seconds have passed (base.settle: a look every 0.1 s)"""
    return bool(base.settle(lambda: (look(), ok())[1], bool, timeout))


def leveled_up():
    """on a friend's page: its hearts say they're clearly far from a watched level-up, so a WAIT or SENT tag is out of
    date. Any doubt is False (hearts unread, or two looks that differ)"""
    hf, _, _ = base.steady(lambda _: heart_fill() if classify() == "friend" else None, tries=6,
                           look=lambda: (look(), texts, path, bounds))
    return bool(hf) and hf[0] >= WATCH_FROM and hf[1] < HEART_NEAR[hf[0]]


hearts_kept = 0  # captures kept of a friend page whose hearts didn't read (a few a run, to see why)


def meter():
    """-> friendship points to the next level when that level is the 3rd, 4th or 5th heart or the Forever bar,
    else None (a level-up there doesn't matter). Leaves the friend page showing again"""
    global hearts_kept
    hf = heart_fill()
    if not hf:  # (the page's lower half still drawing: 7 friendship screens opened for nothing, iPhone 2026-12-03,
        # and the hearts read fine on a capture taken a moment later, 3 of 3)
        poll_until(lambda: classify() == "friend" and heart_fill() is not None, 1.5)
        hf = heart_fill() if classify() == "friend" else None
        base.proof("hearts-relook", hf is not None, f"{hf}")
    if hf and (hf[0] < WATCH_FROM or hf[1] < HEART_NEAR[hf[0]]) and not WALK:  # (5 full hearts read 100%: always opened)
        log(f"  {hf[0]} hearts + {hf[1]:.0%} of the next: no level-up close, friendship screen not opened")
        return None
    if not hf and hearts_kept < 3:
        hearts_kept += 1
        keep_capture("hearts")
    spot = hearts_spot()
    nick, line = page_nickname()
    # always the hearts row under the pictures first (the third heart, or a Forever Friend's bar there): the big
    # target. The spots under the name are a fallback only, never kept as the first try (the user, 2026-11-29)
    spot = spot or HEARTS_AT
    spots = [("heart", (spot[0] + 2 * 0.0644, spot[1]))]
    spots += [("nick", (0.12, line[1] + line[3] / 2))] if line else []
    spots += [("top", (0.15, 0.177)), ("top2", (0.15, 0.204))]
    for kind, (fx, fy) in spots:
        tap(fx, fy, fuzz=0.004)
        try:
            wait("meter", timeout=4)
            if kind != "heart":
                log(f"  the friendship screen opened from the {kind} spot, not the hearts")
            break
        except Stop:
            if look() != "friend":
                close()
            else:
                base.tap_missed("hearts")
    else:
        keep_capture("meter")
        raise base.Lost(f"the friendship screen didn't open: {summary()}")  # (no gift yet: back to the list, as above)
    poll_until(lambda: ribbon() or points_text() is not None, 1.0)  # (still sliding in: wait() caught it early)
    level = ribbon()
    n = points_text()  # the Forever Friends bar shows its points with no tap
    if n is None and level != "GOOD":
        start = LEVELS[level] if level in LEVELS and LEVELS[level] >= WATCH_FROM else WATCH_FROM
        if level not in LEVELS and hf and WATCH_FROM <= hf[0] < 5:
            start = hf[0]  # (the ribbon unread: the small hearts say which one is next. Each wrong heart cost ~1 s)
        for i in range(start, 5):
            tap(HEART_X[i], HEART_Y, fuzz=0.004)
            poll_until(lambda: points_text() is not None, 1.0)
            n = points_text()
            if n is not None:
                break  # (counts from now, so a later heart's number is bigger: the first one is the next level)
    seen = f" (small hearts read {hf[0]} + {hf[1]:.0%})" if hf else " (small hearts not read)"
    log(f"  {level or '?'} friend, {n if n is not None else '-'} points to the next watched level{seen}")
    close()
    wait("friend", timeout=6)
    return n


def title_block(t, lines, left=False):
    """t and the lines under it in the same column (centred in the picker, left-aligned on the preview) -> (title, city), when t starts a gift's title. The
    title can wrap onto a second line; the city line ('San Francisco, CA, United') is the first one with a comma"""
    x = (lambda u: u[0]) if left else (lambda u: u[0] + u[2] / 2)
    col = sorted((u for u in lines if abs(x(u) - x(t)) < (0.03 if left else 0.08)), key=lambda u: u[1])
    if any(0 < t[1] - u[1] < 0.035 for u in col):
        return None, None  # t is the second line of a title, or the city's 'States'
    if any(0 < t[1] - u[1] < 0.035 and u[0] <= x(t) <= u[0] + u[2] for u in lines):
        return None, None  # the same, under one line OCR ran across both cards ('Olive My Love, Olive My Directional Bike Route at')
    # The preview's lines are ~0.02 apart. OCR drops a line that is one lone digit ('Water Fountain at / JFK Airport
    # Terminal / 7', Pixel 2026-12-23: a 0.040 gap to the city), so there one missing line doesn't end the block
    block, y = [t], t[1]
    for u in col:
        if 0 < u[1] - y < (0.05 if left else 0.035):
            block.append(u)
            y = u[1]
    # A title can hold a comma too ('Cable Car/ Bleachers | Section, 144', 'Toyota Fan Zone Mini | Park, Bleachers
    # Sect...': four lines, 2026-11-29 iPhone). The city line has two commas ('San Francisco, CA, United',
    # 'San Francisco, California,'): the first such line. Else the last line with a comma ('Paris, France').
    # The preview can wrap a title over 4 lines before its city ('Welcome to / Centerville / Community Park /
    # North Entrance', Pixel 2026-12-05: looking 3 lines down found no city and stopped 4 runs), so look 5 down
    commas = [i for i, u in enumerate(block[1:6], 1) if "," in u[4]]
    i = next((i for i in commas if block[i][4].count(",") >= 2), commas[-1] if commas else None)
    if i:
        return " ".join(v[4].strip() for v in block[:i]), block[i][4].strip()
    return None, None


def in_home_state(city):
    """the state is the city line's second part: 'Fremont, CA, United' or 'Fremont, California,' (OCR: 'Califomia')"""
    parts = [p.strip() for p in city.upper().split(",")]
    return len(parts) > 1 and any(parts[1] == n or (len(n) > 4 and parts[1].startswith(n[:5])) for n in STATE)


def ours(title, city):
    """a gift we may send: any city, or with --in-state only the home state's. A city line that didn't read (no comma)
    is never sent"""
    if not title or KEEP.search(title):
        return False
    return in_home_state(city) if IN_STATE else "," in city


def near(a, b):
    # An emoji reads as a symbol, as a lone letter or not at all, a new one each look: 'NY (heart) You!' was 'NY You!' and
    # 'NY V You!' on the list, 'NY © You!' on the preview, which stopped the run (iPhone 2026-12-24). So a word with no
    # letter or digit goes, and with it a lone letter in its spot on the other side.
    def sign(w):
        return not re.search(r"\w", w)

    a, b = a.lower().split(), b.lower().split()
    if len(a) == len(b):
        pairs = [(x, y) for x, y in zip(a, b)
                 if not (sign(x) and (sign(y) or len(y) == 1 and y.isalpha()) or sign(y) and len(x) == 1 and x.isalpha())]
        a, b = [x for x, _ in pairs] or a, [y for _, y in pairs] or b
    a, b = (" ".join(w for w in s if not sign(w)) or " ".join(s) for s in (a, b))
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.9  # (a letter misread: 'Lot Al')


def picker_cards():
    """the gift list's cards on screen, in its order (row by row, left then right) -> [(title, city, its first line)]"""
    found = []
    for t in texts:
        if t[1] > 0.12:
            title, city = title_block(t, texts)
            if title:
                found.append((title, city or "", t))
    found.sort(key=lambda c: c[2][1])
    rows_ = []
    for c in found:
        if rows_ and c[2][1] - rows_[-1][0][2][1] < 0.02:
            rows_[-1].append(c)
        else:
            rows_.append([c])
    return [c for r in rows_ for c in sorted(r, key=lambda c: c[2][0])]


def preview_ok(title):
    """the preview reads 'Greetings from' / the title / the city"""
    lines = sorted(texts, key=lambda t: t[1])
    for i, t in enumerate(lines):
        if "GREETINGS FROM" in ui.up(t):
            # (only 'Greetings from''s column: words printed on the postcard photo sit to its left, 'JACK LONDON')
            rest = [u for u in lines[i + 1:] if u[1] - t[1] < 0.15 and abs(u[0] - t[0]) < 0.03]
            got, city = title_block(rest[0], rest, left=True) if rest else (None, None)
            cut = title.rstrip(".… ")  # the picker cuts a long title short ('Modern spiral chandeli')
            same = got is not None and (near(got, title) or (len(cut) >= 10 and near(got[:len(cut)], cut)))
            return same and ours(got, city or "") and ours(title, city or ""), got
    return False, None


picker_drags = 0  # scrolls down the gift list the last gift took: ours sit at the same place next time


def layout():
    """where the gift list's city lines sit. OCR reads a title a little differently each look ('better tagether'),
    the lines' places don't move unless the list does"""
    return [u[1] for u in sorted(texts, key=lambda u: u[1]) if u[1] > 0.2 and "," in u[4]]


def same_list(a, b):
    """a, b: (layout(), the words) of two looks -> the same view of the gift list"""
    return a is not None and len(a[0]) == len(b[0]) and all(abs(x - y) <= 0.012 for x, y in zip(a[0], b[0])) \
        and difflib.SequenceMatcher(None, a[1], b[1]).ratio() > 0.8


picker_kept = False  # a capture of the gift list kept this run
restarted_game = False  # this run restarted a Pixel game that took no SEND taps (once a run)


def send_gift():
    """from the friend page: picker -> the first gift we may send (ours) -> SEND. Raises OutOfGifts when there's none"""
    global restarted_game, pill
    global picker_drags, picker_kept
    t = send_gift_label()
    if not t:  # (not read on this look: the page may still be drawing it)
        t = base.settle(lambda: (look(), send_gift_label())[1], bool, timeout=3)
    if not t:
        raise Stop(f"no SEND GIFT on the friend page: {summary()}")
    four, t0 = "LOCAL" in joined(), time.time()  # (the page whose gift picture is dead)
    try:
        tap_into(t, "picker", dy=send_dy(t), on="friend")
    finally:
        if four:
            base.proof("send-gift-tap", classify() == "picker" and time.time() - t0 < 8, f"{time.time() - t0:.1f}s")
    blind = max(0, picker_drags - 1)  # where the last gift was found, less one scroll (a sent gift can shift the list up)
    drags = 0
    retaps = 0  # taps on a postcard that didn't open it (at most 2 a send)
    lifts = 0  # short scrolls that brought a low card up to tap it
    seen, dragged = None, None  # seen: the last look's layout; dragged: the layout and titles when it last scrolled
    for i in range(200):  # (about 3 looks a scroll: the first look after one still catches the list moving)
        if drags >= 60:  # (a full bag is a long list: 12 scrolls weren't enough on 2026-10-26)
            break
        if i:  # (the first pass reads the capture wait() just took)
            time.sleep(0.6 if ui.ANDROID else 0.3)  # (iPhone: a look takes 0.3-0.9 s itself; two looks must agree anyway)
            look()
        here = layout(), " ".join(u[4] for u in sorted(texts, key=lambda u: u[1]) if u[1] > 0.2)
        if i == 1 and not picker_kept:  # (one gift list a run, to check CARD_DY against)
            picker_kept = True
            keep_capture("picker")
        cards = []
        for title, city, t in (picker_cards() if classify() == "picker" else []):
            if ours(title, city) and t[1] > 0.2 and t[1] - CARD_DY > 0.18:
                cards.append((title, t))
        if cards:
            picker_drags = drags
            title, t = cards[0]
            y = t[1] - CARD_DY
            still = same_list(seen, here)
            if y > CARD_MAX_Y and still and lifts < 2:  # (the list's end can't scroll: then tapped where it is)
                drag(0.7, 0.45, x=0.5 + random.uniform(-0.005, 0.005))  # (a short scroll: the card up into the band)
                lifts += 1
                seen = None
                continue
            if y > CARD_TOP_ROW and not still:
                seen = here  # (the list may still be sliding in: look again before the tap)
                continue
            tap(t[0] + t[2] / 2, y)  # the postcard above its title
            opened = poll_until(lambda: classify() == "preview", CARD_OPEN)
            base.proof("card-tap", opened, f"y {y:.3f}")
            if not opened:
                if classify() == "picker" and same_list(here, (layout(), " ".join(
                        u[4] for u in sorted(texts, key=lambda u: u[1]) if u[1] > 0.2))):
                    base.tap_missed("gift card")
                    keep_capture("missed_card")
                    if retaps >= 2:
                        raise base.Lost(f"3 taps on {title!r} didn't open it")
                    retaps += 1  # (the list held still and nothing opened: the tap missed)
                    log(f"  the tap on {title!r} (y {y:.3f}) didn't open it: looking again")
                    seen = None
                    continue
                try:
                    wait("preview", timeout=6 * LAG)  # (blank or moving: Mirroring may be slow, the long wait)
                except base.Lost:
                    if retaps >= 2 or classify() != "picker":
                        raise
                    base.tap_missed("gift card")
                    retaps += 1  # (the list was likely still moving: the tap missed)
                    keep_capture("missed_card")
                    log(f"  the tap on {title!r} (y {y:.3f}) didn't open it: looking again")
                    seen = None
                    continue
            ok, got = preview_ok(title)
            if not ok:  # (caught mid-animation: looks for 1.5 s more)
                poll_until(lambda: classify() == "preview" and preview_ok(title)[0], 1.5)
                ok, got = preview_ok(title)
            base.proof("preview-read", ok, repr(got))
            if not ok and got and retaps < 2:
                # (the list was still moving: the tap opened the card next to it, 2026-11-07 'Mission Creek Park'
                # for 'Mission Walk'). Back to the list, nothing sent, and look again
                keep_capture("preview")
                retaps += 1
                log(f"  the tap on {title!r} opened {got!r}: back to the list, looking again")
                close()
                wait("picker", timeout=6 * LAG)
                continue
            if not ok:
                keep_capture("preview")
                close()
                raise Stop(f"the gift preview reads {got!r}, wanted {title!r}: nothing sent")
            title = got  # (the full title, when the picker cut it short)
            if find(lambda u: "STICKER" in ui.up(u) and u[1] < 0.7):
                keep_capture("sticker")
                close()
                raise Stop("a sticker seems attached: nothing sent")
            send = label("SEND", 0.78, 0.9)
            if not send:
                # (a toast can slide over SEND for a few seconds: '2 Pass Tasks Updated' left 'SEN', 2026-11-10
                # Pixel). Look again until it slides away, no taps
                send = base.settle(lambda: look() == "preview" and label("SEND", 0.78, 0.9), bool, timeout=6)
                if send:
                    log("  SEND was covered: found it once the screen cleared")
            if not send:
                raise Stop(f"no SEND on the preview: {summary()}")
            if DRY:
                log(f"  DRY RUN: would SEND {title}")
                close()
                wait("picker", timeout=6)
                close()
                wait("friend", timeout=6)
                return title
            button = send_button(send)
            retapped = False
            pill = None
            for tries in range(2):
                tap_text(send, rest=0)
                went = sent_away(send, button)
                if went:  # SEND is gone and the gift flies off: an X skips the animation
                    tap(*base.X_BUTTON, fuzz=0.004, rest=0)
                with base.changing("sending a gift"):  # (the gift may be gone: an unknown screen stops the run)
                    s = wait("friend", "picker", "preview", "unknown", "blank", "friends", "map", "profile",
                             timeout=8 * LAG)
                if s == "friend":
                    return title
                if s in ("friends", "map", "profile"):
                    # (a person tapped mid-send, 2026-12-07 iPhone: the friend list). Whether it went is unknown, and
                    # safe to find out: walk goes back to the list and tries this friend once more. A gift that went
                    # takes them off the giftable search or greys their SEND GIFT, and the game takes one gift a day
                    keep_capture("send_left")
                    raise base.Lost(f"after SEND on {title!r} the screen is {s}")
                # (the error pill shows for a moment only: looks close together, each read for it)
                if went and s in ("blank", "unknown") and look() == "blank":
                    # (the X came before the server's answer and did nothing: the animation ran on 2-3 s more, 6 of 29
                    # sends on the iPhone 2026-12-10. After one that worked, the 2nd look reads the friend page. Only
                    # on a blank screen: an X on the friend page closes it)
                    tap(*base.X_BUTTON, fuzz=0.004, rest=0)
                    back = poll_until(lambda: (send_pill(), classify())[1] == "friend", 1.0)
                    base.proof("send-x-again", back, classify())
                left = ("friend", "friends", "map", "profile")
                if not (send_pill() and s == "preview"):  # (the wait's own look first)
                    poll_until(lambda: (send_pill(), s := classify())[1] in left or pill and s == "preview", 9 * LAG)
                s = classify()
                if s == "friend":
                    return title
                if s in ("friends", "map", "profile"):
                    keep_capture("send_left")
                    raise base.Lost(f"after SEND on {title!r} the screen is {s}")
                if s == "preview" and (went or pill):
                    # the tap landed (its button changed, or a pill came) and the preview came back: a server error.
                    # Never SEND again on it: back to the friend page, and their SEND GIFT says whether it went
                    keep_capture("send_error")
                    gone = pill and GONE_WORDS.search(pill)
                    log(f"  SEND on {title!r} came back to the preview ({'pill ' + repr(pill) if pill else 'pill not read'}):"
                        " no 2nd SEND, back to the friend page to check")
                    if went_after_all(title) or gone:
                        log(f"  their SEND GIFT is grey{' and the pill says so' if gone else ''}: the gift went")
                        return title
                    raise Unsure(title)
                # iPhone Mirroring now and then drops the SEND tap (2026-11-02). The same preview after the full
                # wait, its SEND untouched and it never changed: tap it once more (the user's call). Never a third time
                again = label("SEND", 0.78, 0.9)
                untouched = s == "preview" and again and preview_ok(title)[0] and abs(again[1] - send[1]) <= 0.01 \
                    and sum(abs(a - b) for u, v in zip(button, send_button(again))
                            for a, b in zip(u, v)) / (3 * len(button)) <= 20
                if untouched:
                    base.tap_missed("SEND")
                if tries or not untouched:
                    break
                retapped = True
                keep_capture("send_again")
                log(f"  SEND on {title!r} didn't land: the same preview after the full wait, tapping it once more")
                send = again
            keep_capture("after_send")
            if s == "picker":
                # the preview closed back to the gift list without the gift flying off: after a second SEND tap
                # (2026-11-17 iPhone, 2026-11-20 Pixel), or after the first one, its button changed and the X that
                # skips the animation closed the preview (2026-11-22 Pixel, game up 3.6 h). Most likely nothing went.
                # run_searches goes back to the list and tries this friend once more: a gift that went after all
                # reads grey there, and a friend takes one gift a day. On the Pixel a game that sat on a tap is
                # restarted first, once a run
                taps = "SEND twice" if retapped else "SEND"
                log(f"  {taps} on {title!r}, then the gift list: back to the friend list to check")
                if ui.ANDROID and not restarted_game:
                    restarted_game = True
                    import home
                    log("  the game sat on a tap: restarting it")
                    ui.android.shell(f"am force-stop {ui.android.PKG}")
                    time.sleep(1.0)
                    home.start(storage=False)
                raise base.Lost(f"{taps} on {title!r} ended on the gift list")
            if ui.ANDROID and untouched and not restarted_game:
                # two SEND taps on the Pixel, both untouched: a game up for hours that takes no taps while its page
                # looks normal (2026-11-10: up 3.5 h, PR #311's dead spell). Nothing went. Restart it once a run, then
                # run_searches goes back to the list and tries this friend once more (a gift that went after all
                # reads grey there, and a friend takes one gift a day)
                restarted_game = True
                import home
                log("  the game takes no taps: restarting it")
                ui.android.shell(f"am force-stop {ui.android.PKG}")
                time.sleep(1.0)
                home.start(storage=False)  # (opens it and waits out its loading screens)
                raise base.Lost(f"two SEND taps on {title!r} didn't land: restarted the game")
            if s == "preview" and preview_ok(title)[0]:
                # two SEND taps, neither changed the button: nothing went. Not a third: back to the friend page,
                # and the friend is left for the next run (or counted, should their SEND GIFT read grey after all)
                log(f"  two SEND taps on {title!r} didn't land: back to the friend page to check")
                if went_after_all(title):
                    log("  their SEND GIFT is grey: the gift went")
                    return title
                raise Unsure(title)
            raise Stop(f"after SEND the screen is {s}: {summary()}")
        if not pages.gift_picker(texts):  # (scrolled past its header: the city lines alone say it's the gift list)
            base.proof("picker-scrolled", classify() == "picker", summary()[:80])
        if classify() != "picker":
            # (the user took over and closed it, or a tap went astray. No SEND was tapped: run_searches goes back to the
            # list and tries this friend once more. One the user gifted by hand reads grey by then)
            keep_capture("not_picker")
            raise base.Lost(f"left the gift list while looking for our gifts: {summary()}")
        if not same_list(seen, here):
            seen = here  # still loading or still moving: look again before scrolling
            continue
        if same_list(dragged, here):
            if blind:  # (the scrolls without a look went past ours?) once more from the top
                log("  no gift of ours below the remembered spot: looking from the top")
                picker_drags = 0
                close()
                wait("friend", timeout=6 * LAG)
                return send_gift()
            close()  # a scroll moved nothing: the end of the gifts, and none of ours
            raise OutOfGifts()
        dragged = here
        if drags == 0 and blind:  # the list has loaded: scroll down to where the last gift was, no looks between
            for _ in range(blind - 1):
                drag(*PICKER_DRAG, x=0.5 + random.uniform(-0.005, 0.005))
            drags = blind - 1
            dragged = None  # (these scrolls weren't checked: the next one mustn't read as the list's end)
        drag(*PICKER_DRAG, x=0.5 + random.uniform(-0.005, 0.005))
        drags += 1
    raise Stop(f"scrolled the gift list {drags} times without reaching its end")


def is_tagged(tag, nick):
    """the nickname already reads new_nickname(tag, ...) of itself: renaming it would change nothing"""
    f = lambda x: re.sub(r"\s", "", x).lower()
    return bool(nick) and f(new_nickname(tag, nick)) == f(nick)


def new_nickname(tag, old):
    old = re.sub(r"^(WAIT|SENT)\s*", "", old)  # tagged on an earlier day: swap the tag, don't stack them
    if not old:
        return tag
    s = f"{tag} {old}"
    return s if len(s) <= NICK_MAX else (tag + old)[:NICK_MAX]


def strip_ok():
    """Android: the OK of the keyboard's own text strip, looked for until it reads (it shows 0.6-0.8 s after the last
    key), or None. Not the dialog's OK, which sits in the middle"""
    ok = base.settle(lambda: (look(), find(lambda t: ui.norm(t[4]) == "OK" and t[0] > 0.75
                                          and 0.5 < t[1] < 0.65))[1], bool, 1.0)
    return ok[0] if ok else None


def cancel_nickname():
    if not label("CANCEL"):
        if ui.ANDROID:
            ui.android.key("back")  # hides the keyboard; CANCEL shows under it
        time.sleep(1)
        look()
    c = label("CANCEL")
    if c:
        tap_text(c)
        time.sleep(1)


def rename(tag, old, listed, new=None):
    """listed: the nickname as the friend list showed it. The box opens empty, so the old nickname is typed back
    from what was read: both reads must agree, or a misread would wipe the user's zone tag. new: the nickname to give
    (the open pass takes a tag off), else old with tag put on"""
    import home
    if re.sub(r"\s", "", old) != re.sub(r"\s", "", listed):  # (the list's OCR drops spaces: 'WAITLocal')
        log(f"  the nickname reads {old!r} on the page, {listed!r} in the list: tag it {tag} by hand")
        return False
    new = new_nickname(tag, old) if new is None else new
    if not TYPEABLE.fullmatch(new):
        log(f"  can't type nickname {new!r}: rename it to {tag} by hand")
        return False
    for i in range(5):  # the read after the last drag counts too (2026-11-14 Pixel: the 4th drag showed it, unread)
        t = label("SET NICKNAME", 0.3, 0.95)
        if t:
            break
        if i == 4:
            raise Stop(f"no SET NICKNAME on the friend page: {summary()}")
        drag(0.75, 0.3)
        look()
    global scrolled
    scrolled = True  # (next_friend flicks the page back to its top)
    tap_text(t)  # (REMOVE FRIEND is right under it: the label itself, never below)
    wait("nickname", timeout=6)
    tap(0.5, 0.455, fuzz=0.004)
    time.sleep(0.6)
    base.key("a", cmd=True)
    base.key("delete")
    base.type_text(new)
    time.sleep(0.6)
    if ui.ANDROID:
        ok = strip_ok()  # (looked for once, it went unread and the keyboard kept the dialog's OK and CANCEL hidden:
        # the run stopped on "no OK on the nickname box", Pixel 2026-12-18)
        if ok:
            tap_text(ok)  # back to the dialog with the text kept
        elif home.keyboard_up():  # still unread: Return commits too, as commit_search does
            log("  the input strip's OK didn't read: Return instead")
            base.key("return")
        time.sleep(1)
    look()
    field = [t for t in texts if 0.42 < t[1] < 0.5 and "NICKNAME" not in ui.up(t)]
    got = field[0][4].strip() if field else ""
    if re.sub(r"\s", "", got).lower() != re.sub(r"\s", "", new).lower():
        keep_capture("nickname")
        cancel_nickname()
        log(f"  the nickname box reads {got!r}, wanted {new!r}: canceled, rename it to {tag} by hand")
        return False
    ok = label("OK", 0.5, 0.6)
    cancel = label("CANCEL", 0.55, 0.7)
    base.proof("nick-ok", bool(cancel), got)  # (the keyboard is down, the box has its text: OK can be tapped)
    if not ok and cancel:  # OCR misses the OK (white on green) on the Android: it sits 0.073 above CANCEL
        ok = (cancel[0], cancel[1] - 0.073, cancel[2], cancel[3], "OK")
    if not ok:
        cancel_nickname()
        raise Stop(f"no OK on the nickname box: {summary()}")
    if DRY:
        log(f"  DRY RUN: the box reads {got!r}: would rename {old!r} -> {new!r}, CANCEL instead")
        cancel_nickname()
        wait("friend", timeout=8)
        return False
    tap_text(ok)
    wait("friend", timeout=8)
    log(f"  nickname {old!r} -> {new!r}")
    return True


def grey_check(t):
    """tap a grey SEND GIFT anyway. -> "picker" (the gift list opened: the grey read was wrong, now closed again),
    "empty" (the game says I have no gifts) or None (nothing opened: that friend just can't take one now)"""
    tap_text(t, dy=send_dy(t))
    s = wait("picker", "friend", "unknown", timeout=4)
    if s != "picker":
        time.sleep(1.0)
        s = look()
    if s == "picker":
        close()
        wait("friend", timeout=6)
        return "picker"
    j = joined()
    log(f"  tapped the grey SEND GIFT: {s}: {summary()}")
    keep_capture("grey_tap")
    if s != "friend":
        close()
        wait("friend", timeout=6)
    if "NO GIFT" in j or "DON'T HAVE" in j or "DO NOT HAVE" in j:
        return "empty"
    return None


othernames_kept = 0  # captures kept of a friend page whose name didn't match the list's (a few a run, to see why)


def name_again(row, name):
    """the page's name read is the list's nickname, with no nickname in quotes on the page, or the GPS banner is up:
    the line under the name was read as the name (the nickname with its quotes lost: 'TaIwan' for FuFu7878, Pixel,
    2026-11-29 and 2026-11-28: the banner over the name). Under the banner first, then a few looks more -> the name"""
    global othernames_kept
    if othernames_kept < 3:
        othernames_kept += 1
        keep_capture("othername")
    want = lambda n: bool(n) and like(n, row["name"])
    again = None
    if ui.gps_banner():  # (its words glue onto the name: 'FuFu787g GPS signal not fou')
        under = [clean(t[4].split()[0]) for t in ui.under_gps_banner(path, 0.0, 0.05, 0.6, 0.16) if t[4].split()]
        again = next((n for n in under if want(n)), None)
    if not want(again):
        again = base.settle(lambda: (look(), page_name())[1], want, timeout=None, tries=3)
    if want(again):
        log(f"  the page read {name!r} first, then {again!r}: the list's {row['name']!r}")
        return row["name"]
    return again or name


def whose_page(row, done):
    """the friend page that opened from row's tap -> (row, name), name None when it's no one to go on with.
    A page that isn't the row's name but no one done yet is a friend from the same list (OCR garbles some rows'
    names each look, 2026-11-07: '1234Lo', '1234) Jading'): it goes on with them (row gets their name)"""
    name = page_name()
    if not name:
        # the page can count as open before its name loads (iPhone, 2026-11-07: 5 friends skipped as 'opened None')
        w0 = time.time()
        if poll_until(page_name, NAME_WAIT):
            log(f"  the name showed after {time.time() - w0:.1f}s")
        name = page_name()
    if not name and session.unbanner(solid=False):
        # either GPS banner can sit on the name: 3 friends at the list's top skipped each run (Pixel, 2026-11-26)
        poll_until(page_name, NAME_WAIT)
        name = page_name()
        log(f"  the name under the GPS banner reads {name!r}")
    if name and not like(name, row["name"]) and (ui.gps_banner() or (
            row["nick"] and like(name, row["nick"]) and not page_nickname()[0])):
        name = name_again(row, name)  # (only then: a list row OCR garbled, 'MyFlas', needs no second look)
    if name and not like(name, row["name"]) and done is not None and name_key(name) not in done:
        log(f"  opened {name!r}, the list read {row['name']!r}: going on with them")
        row = dict(row, name=name, nick="")  # (the list's nickname is unknown: a rename is left to the user)
    elif not name or not like(name, row["name"]):
        if not name:
            keep_capture("noname")
        log(f"  opened {name!r}, wanted {row['name']!r}: skipped")
        return row, None
    if cut_of(name, row["name"]):
        name = row["name"]  # (the page's read cut short while it drew: 'Mimocha' for MImochan221301, Pixel
        # 2026-11-30. The list's whole read, for the log and the CPD check)
    if done is not None:
        done.add(name_key(name))
        done.add(name_key(row["name"]))  # (the list's read too, when the page cut it short)
    return row, name


def listed_nick(row):
    """the nickname rename() checks the page's read against: the list's read, or for a friend reached by the next tap
    (no list read) a fresh look at their page, after the friendship screen or the gift went by. Two reads of two
    drawings, so a misread one still can't wipe a zone tag"""
    if row["nick"] is not None:
        return row["nick"]
    look()
    return page_nickname()[0] if classify() == "friend" else ""


scrolled = False  # a rename scrolled the friend page down to its SET NICKNAME


def flick_top():
    """a friend page scrolled down (a rename's SET NICKNAME): a hard flick down puts it back at its top, where the
    next button is. -> the page's name once it reads there, or None. It was back to the list and a search again,
    ~30 s a rename (iPhone 2026-12-03). The drag starts at the right edge, clear of the page's buttons, and low, in
    TOTAL ACTIVITY: up on the avatar a drag spins the avatar and the page stays put (Pixel 2026-12-03)"""
    for i in range(3):  # (the edge flick did nothing on 1 friend's page of 4: a plain drag from the middle moved it.
        # Pixel 2026-12-03)
        if i == 0:
            base.drag(0.93, 0.52, 0.93, 0.98, bounds, ms=150, settle=0.3, fling=True)
        else:
            base.drag(0.5, 0.36, 0.5, 0.95, bounds, ms=300, settle=0.3)
        if poll_until(lambda: classify() == "friend" and page_name(), 1.5):
            base.proof("flick-top", True)
            return page_name()
        if classify() != "friend":
            break
    keep_capture("flick_miss")
    base.proof("flick-top", False, classify())
    return None


def next_friend():
    """on a friend page, not scrolled: the hidden next button (taps.tap_next, the one a Pokémon page has) opens the
    search list's next friend (Pixel, 2026-11-29: 17 of 17 in the list's order; on the last one the page stays put).
    Their gift to me or a Lucky Trade request may pop up first: X. -> a row for the new page ({name, nick None, here}),
    or None: the list's end, two taps that moved nothing, or any screen but a friend page"""
    import taps
    global scrolled
    old = page_name() if look() == "friend" else None
    if (scrolled or not old) and classify() == "friend":
        # (a rename scrolls the page: the button goes up with it, and the name too, or not quite: the Pixel read the
        # name after a rename and its next tap did nothing, 2026-12-03)
        old = flick_top()
    scrolled = False
    if not old:
        return None
    pops = ("giftpopup", "luckytrade")
    new = lambda n: bool(n) and not like(n, old) and name_key(n) not in name_key(old)  # (a piece of the old name
    # read while the page turns is no new friend: 'orges' after JorgeLuizBorges, '000' after TeamTSA2000, and the
    # next friend's gift box then sat over a 'grey' page. Pixel, 2026-11-30)
    for _ in range(2):  # (a dropped tap looks like the list's end: once more)
        taps.tap_next(bounds)
        if poll_until(lambda: classify() in pops or classify() == "friend" and new(page_name()), NEXT_WAIT):
            break
    else:
        return None
    if classify() in pops:
        close_popup("friend")  # (their gift: the open pass opens it later. A Lucky Trade request: left for the user)
        poll_until(page_name, NAME_WAIT)
    name = page_name() if classify() == "friend" else None
    if not new(name):
        return None
    return {"name": name, "nick": None, "t": None, "badged": False, "trade": False, "here": True}


def one_friend(row, check=False, done=None):
    """open the row's friend page, check, gift and/or tag. -> the gift sent, None (no gift, on purpose), "grey",
    "misread" (a friend already dealt with opened), "empty", "raid" or "unsure" (SEND came back to the preview and
    their SEND GIFT still reads coloured).
    check: on a grey SEND GIFT, tap it anyway to see whether my bag is empty. done: name_keys dealt with this run.
    A row from next_friend ("here") is their page, open already"""
    t0 = time.time()
    s = "friend" if row.get("here") else tap_into(row["t"], "friend", "giftpopup", "luckytrade", "raid", dy=ROW_DY, x=ROW_X)
    if s == "raid":
        keep_capture("raid")
        log(f"  tapping {row['name']!r} opened a raid: left it")
        return "raid"  # (run_searches' to_list() closes it, and tries this friend once more)
    if s in ("giftpopup", "luckytrade"):
        close_popup("friend")  # their gift to me: X (the open pass opens it later). A Lucky Trade request: X, left for the user
    row, name = whose_page(row, done)
    if not name:
        return "misread"
    nick, _ = page_nickname()
    if re.match(r"WAIT", nick) and not wait_ok():
        log(f"{name} ({nick}): tagged WAIT, skipped")  # (the list's WAIT check, for a page opened by a garbled row)
        return None
    if never_gift(name, nick):
        log(f"{name} ({nick}): never gets a gift from the script: left alone")
        return None
    if re.match(r"EGG", nick):  # (the searches leave EGG out, but the Pixel's box can't show a long search's end)
        log(f"{name} ({nick}): tagged EGG, skipped")
        return None
    t = send_gift_label()
    if not t or not gift_icon(t):
        # (or a Lucky Trade request fading in over the page: it pales the icon)
        # The list showed no sent badge, so they can take one: the icon is grey only till the game has asked the
        # server (iPhone, 2026-11-07). Look again every POLL till it colours, up to ICON_WAIT
        wait_s, w0 = 0.8 if WALK or row["badged"] else ICON_WAIT, time.time()
        poll_until(lambda: classify() == "luckytrade" or ((u := send_gift_label()) and gift_icon(u)), wait_s)
        if (u := send_gift_label()) and gift_icon(u):
            log(f"  SEND GIFT coloured after {time.time() - w0:.1f}s")
        if classify() == "luckytrade":
            close_popup("friend")
        t = send_gift_label()
    if not t or not gift_icon(t):
        if WALK:  # (a speed test: the friendship screen as for a gift, then back. Never the gift list)
            n = meter()
            log(f"{name} ({nick}): walked, {n if n is not None else '-'} points ({time.time() - t0:.1f}s)")
            return "walked"
        keep_capture("grey")
        got = grey_check(t) if t and check else None
        if got == "empty":
            return "empty"
        if got != "picker":
            log(f"{name} ({nick}): their SEND GIFT is grey: skipped")
            return "grey"
        log(f"{name} ({nick}): SEND GIFT read grey, but the gift list opened: going on")
    n = meter()
    if n == 1 and not wait_ok():
        if is_tagged("WAIT", nick):
            log(f"{name} ({nick}): 1 point to level up: no gift, already tagged WAIT")
            return None
        log(f"{name} ({nick}): 1 point to level up: no gift, tagging WAIT")
        rename("WAIT", nick, listed_nick(row))
        return None
    try:
        title = send_gift()
    except Unsure as e:
        log(f"{name} ({nick}): unsure whether {e} went (their SEND GIFT still coloured): left for the next run")
        return "unsure"
    log(f"{name} ({nick}): {'would send' if DRY else 'sent'} {title} ({time.time() - t0:.0f}s)")
    if n in (1, 2) and not is_tagged(tag := "WAIT" if n == 1 else "SENT", nick):  # (1: a GIFT_WAIT account)
        try:
            rename(tag, nick, listed_nick(row))
        except base.Lost as e:  # (the gift went: count it, run_searches' to_list() takes it from wherever this is)
            keep_capture("lost_rename")
            log(f"  lost while tagging {tag} ({e}): tag it by hand")
    return title


# ---------- a run ----------

def wait_ok():
    """a friend tagged WAIT gets a gift anyway on this account (GIFT_WAIT). An unread account: no"""
    return trainer in GIFT_WAIT


def my_name(keep):
    """our trainer name in the texts keep(t) passes, or None. OCR mixes up I, l, 1 and | (home.squash) and can drop a
    name's last letters (home.clipped_names: 'HashTagAJa', iPhone 2026-11-10)"""
    import home
    me = home.name_in(texts, keep)
    if me:
        return me
    clipped = home.clipped_names([t for t in texts if keep(t)], 1.0)
    return clipped[0] if len(clipped) == 1 else None


ON_ME = lambda t: t[1] < 0.4  # the ME tab's top, where its trainer name is


seen = {"me": None}  # our trainer name, read on the ME tab on the way to the friend list (to_list)


def seen_me():
    """on the ME tab: its trainer name, kept for whose() (this look only: a miss costs nothing, whose() reads again)"""
    seen["me"] = seen["me"] or my_name(ON_ME)


def list_name():
    """on the friend list with no search on: our trainer name under our picture, top left, by the ADD FRIEND row. It
    takes turns with ONLINE / OFFLINE there (Pixel, 2026-11-30: 'CyrillJan', then 'ONLINE' 2 s later), so a few looks"""
    import home

    def read():
        look()
        return my_name(home.UNDER_PIC) if search_gone() else "none"
    got = base.settle(read, lambda n: n is not None, timeout=3 * LAG)
    return got if got != "none" else None


def tap_me():
    """the ME tab from the friend list -> True when it opened. Its word, else its spot: the red GPS banner can hide the
    word, and a tap there goes through the banner (ui.gps_banner)"""
    t = label("ME", 0.0, 0.13)
    if not t:
        sp = ui.TAB_LINES["ME"]
        t = (sp[0] + (sp[1] - sp[0]) / 2 - 0.03, 0.075, 0.06, 0.015, "ME")  # (the word's box from a clean read)
        log("  no ME read at the top: its spot")
    try:
        return tap_into(t, "profile", dy=ui.TAB_DY, timeout=6 * LAG) == "profile"
    except base.Lost:
        return False


def whose():
    """from the friend list: our trainer name -> trainer (None when it can't be read). First what the way here read (the ME tab,
    seen_me), then the name under our picture on the friend list, and last the ME tab, tapped"""
    global trainer
    me, how = seen["me"], "the ME tab on the way"
    if ui.gift_banner(texts):  # a friend's banner hides the tabs: wait for it to go (base.banner_gone)
        base.banner_gone()
        look()
    if not me:
        me, how = list_name(), "under our picture"
    if not me and tap_me():
        how = "the ME tab"
        # the name can show a moment after the tab (2026-10-27: one look 0.7 s in read none)
        me = base.settle(lambda: (look(), my_name(ON_ME))[1], lambda n: n is not None, timeout=2 * LAG)
        if not me:
            keep_capture("whose")
            log(f"  can't read the trainer name on the ME tab: {[u[4] for u in texts if u[1] < 0.4]}")
        to_list()
    elif not me:
        keep_capture("whose")
        log(f"  the ME tab didn't open: {[u[4] for u in texts if u[1] < 0.3]}")
        to_list()
    trainer = me
    log(f"account {me or 'unread'}{' (' + how + ')' if me else ''}: "
        f"{settings.S['home_state'][0] + ' gifts only' if IN_STATE else 'gifts from any city'}")


def today():
    return time.strftime("%Y-%m-%d")


def iii_file():
    return os.path.expanduser(f"~/.config/pogo/gift_iii_{trainer}.json")  # (one per account: two phones never share one)


def iii_finished():
    """the "iii" zones this account has finished today, and "iii rest" / "lll rest" for a whole search finished"""
    if not trainer:
        return []
    try:
        with open(iii_file()) as f:
            d = json.load(f)
        return d["zones"] if d["day"] == today() else []
    except (OSError, ValueError, KeyError, TypeError):
        return []


def iii_remember(zone, day):
    """zone: an "iii" zone, or "iii rest" / "lll rest". day: when this zone's search started. A search that ran past midnight proves nothing about the new day"""
    if DRY or not trainer or day != today() or zone in iii_finished():
        return
    base.write_json(iii_file(), {"day": day, "zones": iii_finished() + [zone]})
    if zone.endswith(" rest"):
        log(f"  {zone.replace(' ', ' + ')}: finished, its zones skipped for the rest of {day}")
    else:
        log(f"  iii + {zone}: finished, skipped for the rest of {day}")


class Done(Exception):
    """a pass is over: why (None: --limit). The limit, no gifts left, midnight, a full item bag"""
    def __init__(self, why):
        super().__init__(why)
        self.why = why


def walk(base_q, zq, n, act, done, retried, todo_ok, ends, end_note, chain=False):
    """walk the list of the search just typed (base_q + zq, (n) friends) from its top, and act(row) on each friend
    todo_ok(row) lets through, top down, till the first one left ends(row) on a list as the search sorted it, or the
    list runs out. -> (finished, missed): finished, the whole list was dealt with; missed, a friend on it wasn't.
    act(row) -> "done" (sent or opened: their row keeps its place till a new search), None (nothing changed), "skip"
    (not opened: the list still shows), "missed" (try them another run) or "raid" (a raid popped up under the tap:
    they get one more try). It raises Done to end the pass. done: name_keys reached this pass. retried: name_keys
    already given a 2nd try. end_note: why ends(row) ends the list, for the log. chain: after each friend, on to the
    next by the next tap on their page (next_friend), back to the list only when it ends or goes wrong"""
    lost = 0  # act's lost screens in a row
    if arrow() != "down":
        set_sort()
    stale, fresh = 0, True  # fresh: the last capture is the friend list as it is now (no look needed)
    top = True  # the list is as a search sorted it: nothing done since (scrolled or not)
    bounced = 0  # scrolls that landed off the list since the last friend reached
    finished, missed, seen = False, False, set()  # missed: a friend here wasn't dealt with; seen: names on the list
    tapped = []  # where rows were tapped since the list last moved: done, whatever OCR reads there next
    pinned = set()  # rows skipped for their spot alone (logged once)
    pending = None  # chain: the next friend's row, their page open
    from_top, reached = False, 0  # chain: it began at a fresh search's top row; friends reached since a list tap

    def chain_on():
        try:
            return next_friend()
        except base.Lost as e:
            log(f"  lost after the next tap ({e}): back to the list")
            return None

    def all_reached():
        """the chain went through the whole list: from its top row, as many friends as the search found"""
        return from_top and reached >= n

    def list_ended():
        """back to the list after all_reached: does its count still say n? A higher one means n was read too early (the
        list filled in after), so n becomes it and the rest of the list is walked. The next tap used to find those"""
        nonlocal n
        to_list()
        now = base.settle(result, lambda c: c is not None, 2)
        if now in (None, EMPTY, UNREAD_COUNT) or now <= n:
            base.proof("last-friend", look() == "friends", f"{reached} of {n}, the list says {now}")
            return True
        log(f"  {reached} friends reached, but the list says ({now}), not ({n}): going on down the list")
        n = now
        return False

    while True:
        if pending:  # a friend the next tap reached (next_friend): their page is open already
            row, pending = pending, None
            seen.add(row["name"])
            reached += 1
            if reached > n:
                # more friends than the search found: the next tap stayed put on the list's last friend, and OCR read
                # their name another way each look ('VicsInteri', 'VicsInferr', 'VicsInfer'), so each read looked new.
                # The chain went round and round on them till the user stopped it (Pixel, 2026-12-01)
                log(f"  the next tap reached more than the search's {n}: {row['name']} is the list's last one read another way")
                if from_top:
                    finished = True
                    to_list()
                    break
                fresh = False  # (the list part below goes back to the list)
                continue
            if name_key(row["name"]) in done:  # (dealt with earlier this run, in another search: on past them)
                log(f"  {row['name']}: dealt with already: on to the next")
                last = all_reached()
                if last and list_ended():
                    finished = True
                    break
                pending = None if last else chain_on()
                if not pending:
                    fresh = False  # (the list part below goes back to the list)
                continue
        else:
            if not fresh and look() != "friends":  # a drag that landed as a tap opened something: back first
                bounced += 1
                if bounced >= MAX_BOUNCED:
                    raise Stop(f"{bounced} scrolls in a row left the friend list: {summary()}")
                to_list()
            fresh = False
            if search_gone():
                # with no search on, a scrolled list has no '(N)' and reads as the profile: every scroll would
                # come back to the top of the same page, forever (2026-11-03). Type it again
                log("  the search is gone: searching again")
                n = search(base_q, zq)
                if not n:
                    break
                if arrow() != "down":
                    set_sort()
                stale, fresh, top, tapped = 0, True, True, []
                continue
            on_screen = rows()
            seen |= {r["name"] for r in on_screen}
            todo = [r for r in on_screen if name_key(r["name"]) not in done and todo_ok(r)]
            spot = [r for r in todo if any(abs(r["t"][1] - y) < 0.012 for y in tapped)]
            for r in spot:  # (a row already tapped, its name read another way: not opened again, but not proven done)
                if r["name"] not in pinned:
                    pinned.add(r["name"])
                    log(f"  {r['name']!r} sits where a friend was tapped: skipped as done")
            missed = missed or bool(spot)
            todo = [r for r in todo if r not in spot]
            if todo and ends(todo[0]):
                if top:
                    finished = True
                    break  # sorted with the friends to act on first, and the first one not done ends it: nobody left
                # the list re-sorts only on a new search: the friends done this run keep their place, arrow
                # and all. Search again, then look at the top
                log(f"  {todo[0]['name']} {end_note}: searching again to re-sort")
                n = search(base_q, zq)
                if not n:
                    break
                if arrow() != "down":
                    set_sort()
                stale, fresh, top, tapped = 0, True, True, []
                continue
            if not todo:
                before = [r["name"] for r in rows()]
                # (a scroll leaves top alone: the sort holds below too. 2026-10-31: friends gifted this run sat
                # unarrowed at the top after the new search, so every re-search scrolled past them to the same
                # arrow, and searched again, forever)
                drag(0.75, 0.4, settle=0.35)  # (a slow drag barely glides on: the list holds still soon)
                tapped = []
                look()
                stale = stale + 1 if [r["name"] for r in rows()] == before else 0
                if stale:
                    finished = len(seen) >= n  # (a drag that didn't move the list looks like the bottom too)
                    break  # the bottom of the list
                fresh = classify() == "friends"
                continue
            row = todo[0]
            tapped.append(row["t"][1])
            from_top, reached = top and row is on_screen[0], 1  # (a chain from a fresh search's top row walks it all)
        bounced = 0
        done.add(name_key(row["name"]))  # (I and l, O and 0 alike: OCR reads them either way)
        try:
            got = act(row)
        except base.Lost as e:
            # a late iPhone tap (two X's landing at once closed the friend page, 2026-10-28) left a screen
            # nobody expected. Nothing was sent unseen: after SEND a lost screen is a Stop (but a Pixel game that
            # took neither SEND tap gets restarted, send_gift; a friend list or map after SEND is a Lost too: a gift
            # that went greys them, and the game takes one a day). Back to the list, the search typed again (the way
            # back can pass the map), and this friend tried once more
            lost += 1
            missed = True
            if lost >= MAX_LOST:
                raise Stop(f"lost {lost} times in a row: {e}") from e
            keep_capture("lost_friend")
            log(f"  lost on {row['name']!r} ({e}): back to the list")
            time.sleep(2 * LAG)  # (a tap still on its way lands before the next look)
            to_list()
            if name_key(row["name"]) not in retried:  # (the key: the 2nd look read 'Gabinatoro' as 'Gabinator0', 2026-11-16)
                retried.add(name_key(row["name"]))
                done.discard(name_key(row["name"]))  # (dealt with after all: their row reads so next time)
            n = search(base_q, zq)
            if not n:
                break
            if arrow() != "down":
                set_sort()
            stale, fresh, top, tapped = 0, True, True, []
            continue
        lost = 0
        if got == "skip":
            fresh = True
            continue
        missed = missed or got in ("missed", "raid")
        if got == "raid":  # (a raid invite popped up under the tap: not this friend's fault)
            if name_key(row["name"]) not in retried:
                retried.add(name_key(row["name"]))
                done.discard(name_key(row["name"]))
                if tapped and not row.get("here"):
                    tapped.pop()  # (its spot too: the second try taps it again)
        if got == "done":
            top = False  # their row changes, but they keep their place until the next search
        if chain and got != "raid":
            # (no list in between: the next friend's page straight from this one. None after the list's last friend: the
            # next tap stays put there, and two taps waited out cost ~11 s a search, 34 s of a 3 min run, 2026-12-15)
            last = all_reached()
            if last and list_ended():
                finished = True
                break
            pending = None if last else chain_on()
            if pending:
                continue
        to_list()
        # the next friend is already known (rows keep their place until a new search): tap it the moment
        # the list shows. Only its rows may lag a moment behind the header
        if not rows():
            poll_until(lambda: classify() != "friends" or rows(), 2.0)
        fresh = classify() == "friends"
    return finished, missed


def short_count(n, left):
    """a rest search's count n is far under the friends left (the whole search's count less the gifts sent since): a
    misread or half-typed search. The 11 good ones on the iPhone matched exactly, the 7 bad read 1-5 for 21-50
    (2026-12-02 to 12-15). An unread count (UNREAD_COUNT) says nothing"""
    return left != UNREAD_COUNT and left - n > max(2, left / 2)


def run_searches(limit):
    """the send pass -> (gifts sent, why it ended)"""
    done, retried = set(), set()  # retried: name_keys of friends already given a 2nd try
    st = {"sent": 0, "greys": 0, "opened": 0}  # opened: friend pages opened

    def send(row):
        if re.match(r"WAIT", (row["nick"] or "").strip()) and not wait_ok():  # (a chained row: one_friend reads it)
            log(f"  {row['name']} ({row['nick']}): tagged WAIT, skipped")  # (1 point to level up: no gift)
            return "skip"
        st["opened"] += 1
        # a grey SEND GIFT alone proves nothing (that friend may not take one now). Every 3rd grey in a row,
        # tap it anyway: the gift list opening, or send_gift's OutOfGifts, tells whether the bag is empty
        got = one_friend(row, check=st["greys"] % 3 == 2, done=done)
        if got == "empty":
            log(f"the game says I have no gifts: out of gifts, done ({st['sent']} sent)")
            raise Done("out of gifts")
        st["greys"] = st["greys"] + 1 if got == "grey" else 0
        if st["greys"] >= 9:
            log(f"9 grey SEND GIFTs in a row: likely out of gifts, done ({st['sent']} sent)")
            raise Done("likely out of gifts (9 grey SEND GIFTs in a row)")
        if got in ("grey", "misread", "unsure"):  # (a grey one can take a gift minutes later. unsure: never
            return "missed"  # a 2nd SEND on one whose gift may have gone: the next run's giftable search decides)
        if got == "raid":
            return "raid"
        if got:
            st["sent"] += 1
            if st["sent"] >= limit:
                log(f"{st['sent']} gifts: the limit for this run")
                raise Done(None)
            return "done"
        return None

    # a Remote Trade friend stays at the top whatever the sort: their arrow says nothing about the rest
    # (never_gift here too: OCR can read a name differently each look, so done alone could reopen them)
    todo_ok = lambda r: not (r["trade"] and r["badged"]) and not never_gift(r["name"], r["nick"])
    ends = lambda r: r["badged"] and not WALK  # sorted can-receive first: the first one with the arrow ends it
    to_list()
    whose()
    set_sort()
    try:
        for first, base_q in (("iii", FIRST), ("lll", THEN)):
            if wait_ok():
                base_q = base_q.replace("!WAIT&", "")
            if not WALK:
                base_q = GIFTABLE + base_q  # (first: the Pixel's box shows only a long search's first ~41 letters, full_box)
            prev = None
            # a whole "rest" search finished earlier today: it holds every zone, so go straight to it. Late in the day
            # most gifts are sent, and the zone order matters less than the time the zone searches take
            straight = f"{first} rest" in iii_finished()
            if straight:
                log(f"{first} + rest: finished earlier today: its zones skipped, straight to {first} + rest")
            else:
                # the whole search first: with giftable most zones hold nobody, and each (0) costs ~20 s (its nudge).
                # Nobody here: the zones are skipped. Everyone here reached cleanly: the zones left are too
                t0, day = time.time(), today()
                n_all = search(base_q, "")
                prev = ""
                log(f"{first}, every zone: ({n_all}) ({time.time() - t0:.0f}s)")
                if not n_all:
                    log(f"  nobody in {first} can take a gift: its zones skipped")
                    iii_remember(f"{first} rest", day)
                    continue
                if n_all < ZONES_MIN:
                    log(f"  only {n_all} in {first}: its zones skipped, straight to the whole list")
            opened0, sent0, clean = st["opened"], st["sent"], True  # clean: every zone walked so far finished, nobody missed
            few = not straight and n_all < ZONES_MIN
            for zone, zq in ZONES:
                if few and zone != "rest":
                    continue  # (prev stays "": the box still holds the whole search)
                if not straight and clean and st["opened"] - opened0 >= n_all:
                    log(f"  all ({n_all}) in {first} reached: {first} + {zone} and the zones after it skipped")
                    iii_remember(f"{first} rest", today())
                    break
                remembered = first == "iii" and zone != "rest"  # (rest: where a friend added today lands)
                if straight and zone != "rest":
                    continue  # (prev stays: the box still holds that search)
                if remembered and zone in iii_finished():
                    log(f"iii + {zone}: finished earlier today: skipped")
                    continue
                t0 = time.time()
                day = today()
                n = None
                if not zq and prev == "" and not straight:
                    n = n_all  # (every zone skipped: the box still holds the whole search, its list untouched)
                elif prev is not None and (not ui.ANDROID or (len(prev) == 2 and len(zq) <= 2)):
                    n = swap_zone(base_q, prev, zq)  # ea -> ce -> mo -> (none): change just the end (iPhone: any zone)
                if n is None:
                    n = search(base_q, zq)
                if zone == "rest" and not straight and short_count(n, n_all - (st["sent"] - sent0)):
                    log(f"  {first} + rest reads ({n}), but {n_all} - {st['sent'] - sent0} sent are left: searching again")
                    n = search(base_q, zq)
                prev = zq
                log(f"{first} + {zone}: ({n}) ({time.time() - t0:.0f}s)")
                if n == 0 and remembered:
                    # (no second search: search() waits for the list's rows before typing, and a 0 only counts after
                    # its nudge or a 2nd typing. A false 0 loses nobody: iii + rest, searched every run, holds every zone.
                    # The second search cost ~20 s per empty zone, 5 of them on the iPhone 2026-12-03)
                    iii_remember(zone, day)
                    look()  # (the phone test: one search, and the screen shows it took: the search in the box, no rows)
                    base.proof("empty-zone", bool(b := search_line()) and whole(b, typed) and not rows(), zone)
                if not n:
                    continue
                finished, missed = walk(base_q, zq, n, send, done, retried, todo_ok, ends, "has the arrow", chain=CHAIN)
                clean = clean and finished and not missed
                if finished and not missed and (remembered or zone == "rest"):
                    iii_remember(zone if remembered else f"{first} rest", day)  # (rest: still searched, its zones not)
    except Done as e:
        return st["sent"], e.why
    return st["sent"], "nobody left who can take one"


# ---------- the open pass ----------

def open_time():
    """late enough to open gifts: from OPEN_FROM till midnight"""
    return time.localtime().tm_hour >= OPEN_FROM


def box_from(*names):
    """the gift box showing is from one of names (its sender's name sits under the city, Pixel 2026-11-25: 'alestarSK')"""
    return any(like(clean(t[4]), n) for t in texts if 0.4 < t[1] < 0.8 for n in names)


def untag(nick, listed):
    """take the WAIT / SENT / EGG tag off a friend who leveled up -> True when the nickname changed"""
    # (an accent the script can't have typed is OCR's: 'WAITSouth Kơ' for 'WAITSouth Ko', iPhone 2026-12-21)
    plain = lambda x: "".join(c for c in unicodedata.normalize("NFKD", x) if not unicodedata.combining(c))
    nick, listed = plain(nick), plain(listed)
    new = HELD.sub("", nick).strip()  # ("": the nickname was only its tag, and an empty box's OK takes it off)
    return rename(HELD.match(nick).group(1), nick, listed, new=new)


def still_close(row):
    """the friend list's small hearts say this tagged row is still about to level up: no need for their page"""
    h = row["hearts"]
    return bool(h) and h[0] >= WATCH_FROM and h[1] >= HEART_NEAR[h[0]] - LIST_NEAR


def check_tag(row, done):
    """a row of TAGGED: take the WAIT or SENT off when they're no longer close to a level-up (leveled_up) -> as walk's
    act: "skip" (left, their page not opened), "done" (the tag came off), None (left), "missed" or "raid" """
    if not re.match(r"WAIT|SENT", row["nick"]):
        return "skip"  # (a trainer whose own name starts so)
    if still_close(row):
        log(f"  {row['name']} ({row['nick']}): {row['hearts'][0]} hearts + {row['hearts'][1]:.0%}: still close, tag kept")
        return "skip"
    s = tap_into(row["t"], "friend", "giftpopup", "luckytrade", "raid", dy=ROW_DY, x=ROW_X)
    if s == "raid":
        keep_capture("raid")
        log(f"  tapping {row['name']!r} opened a raid: left it")
        return "raid"
    if s in ("giftpopup", "luckytrade"):
        close_popup("friend")
    listed = row["nick"]
    row, name = whose_page(row, done)
    if not name:
        return "missed"
    nick, _ = page_nickname()
    if never_gift(name, nick) or not re.match(r"WAIT|SENT", nick):
        log(f"{name} ({nick}): left alone")
        return None
    if not leveled_up():
        log(f"{name} ({nick}): their page's hearts read {heart_fill()}: tag kept")
        return None
    hf = heart_fill()
    log(f"{name} ({nick}): {f'{hf[0]} hearts + {hf[1]:.0%}' if hf else 'hearts read'}: no level-up close, taking the tag off")
    return "done" if untag(nick, listed) else None


def check_tags():
    """before a run sends or opens: take WAIT and SENT off the friends no longer close to a level-up (the user,
    2026-12-21). The send and open searches leave WAIT friends out, so this is the one place that sees them all"""
    t0, off, done = time.time(), 0, set()

    def act(row):
        nonlocal off
        got = check_tag(row, done)
        off += got == "done"
        return got

    to_list()
    n = search(TAGGED, "")
    if n:
        walk(TAGGED, "", n, act, done, set(), lambda r: r["t"][1] < 0.8 and not never_gift(r["name"], r["nick"]),
             lambda r: False, "")
    log(f"WAIT and SENT tags: ({n}) checked, {off} taken off ({time.time() - t0:.0f}s)")


def held(name, nick, listed):
    """a friend whose gift waits: OPEN, or close to leveling up. Reads the friendship screen as for a gift (meter():
    only when the small hearts say it may be close). Takes the tag off one who leveled up -> True: leave it"""
    if nick.startswith("OPEN"):
        log(f"{name} ({nick}): tagged OPEN, opened by hand: left")
        return True
    if re.match(r"WAIT", nick):  # (the search has !WAIT: this is a garbled row. WAIT = wait to open, the user's call)
        log(f"{name} ({nick}): tagged WAIT, wait to open: left")
        return True
    tag = HELD.match(nick)
    n = meter()
    if n == 1:  # (both accounts: opening it would level them up. GIFT_WAIT is about sending)
        if tag:
            log(f"{name} ({nick}): 1 point to level up, tagged {tag.group(1)}: gift left unopened")
        else:
            log(f"{name} ({nick}): 1 point to level up: gift left unopened, tagging WAIT")
            rename("WAIT", nick, listed)
        return True
    if tag and n == 2:
        log(f"{name} ({nick}): 2 points to level up, tagged {tag.group(1)}: gift left unopened")
        return True
    if tag:
        log(f"{name} ({nick}): tagged {tag.group(1)}, {n if n is not None else 'no level-up close'}: leveled up, "
            f"taking the tag off")
        untag(nick, listed)
    return False


def open_one(row, done, anytime, level=None):
    """open the gift row's friend sent me, unless held() -> "opened", None (left on purpose), "missed" or "raid".
    The list's small hearts say they're far from a level-up (list_far): tap, OPEN. Else their page has to say, and the
    gift box shows only from the list's tap: tap, X, their page and friendship screen, back, tap, OPEN.
    level: the search's friendlevel, or None. Raises Done when the day's opens are over (midnight, a full item bag, the game's limit)"""
    t0 = time.time()
    far = list_sure(row, level)
    s = tap_into(row["t"], "giftpopup", "friend", "luckytrade", "raid")
    if s == "raid":
        keep_capture("raid")
        log(f"  tapping {row['name']!r} opened a raid: left it")
        return "raid"
    if s == "luckytrade":
        s = close_popup("friend", "giftpopup")  # (a Lucky Trade request over it: left for the user)
    if s == "friend" and not poll_until(lambda: classify() == "giftpopup", 1.5):
        log(f"  {row['name']}: no gift box came up: skipped")
        return "missed"
    if far:
        # (their name can draw a moment after the box. Another friend's box: their page says, as without the hearts)
        mine = poll_until(lambda: classify() == "giftpopup" and box_from(row["name"]), 1.5)
        base.proof("list-hearts", mine, f"{row['name']}: {row['hearts']}")
        if mine:
            log(f"  the list shows {row['hearts'][0]} hearts + {row['hearts'][1]:.0%} of the next: no level-up close, opened from the list")
            return take(row["name"], row["nick"], t0, anytime)
        log(f"  {row['name']}: the gift box doesn't read their name yet: looking at their page")
    close_popup("friend")
    row, name = whose_page(row, done)
    if not name:
        return "missed"
    nick, _ = page_nickname()
    if held(name, nick, row["nick"]):
        return None
    to_list()
    again = [r for r in rows() if like(r["name"], name) or like(r["name"], row["name"])]
    if not again:
        log(f"  {name}: their row is gone from the list: skipped")
        return "missed"
    s = tap_into(again[0]["t"], "giftpopup", "friend", "luckytrade", "raid")
    if s != "giftpopup" and not poll_until(lambda: classify() == "giftpopup", 1.5):
        log(f"  {name}: the second tap opened {s}, no gift box: skipped")
        return "raid" if s == "raid" else "missed"
    if not box_from(name, row["name"]):
        keep_capture("box_from")
        log(f"  {name}: the gift box doesn't read their name ({summary()}): left")
        close_popup("friend")
        return "missed"
    return take(name, nick, t0, anytime)


def take(name, nick, t0, anytime):
    """the gift box from name is up and may be opened -> "opened". Raises Done past midnight"""
    if not anytime and not open_time():
        close_popup("friend")
        raise Done("midnight: the day's opens are over")
    if DRY:
        log(f"{name} ({nick}): DRY RUN: would open their gift ({time.time() - t0:.0f}s)")
        close_popup("friend")
        return "opened"
    return opened(name, nick, t0)


LIMIT_WORDS = re.compile(r"DAILY LIMIT|LIMIT REACHED|TOMORROW TO OPEN|LIMIT|MORE GIFTS|CAN.?T OPEN|CANNOT OPEN")  # the daily
# open limit: a pink pill in the middle, over the friend page: 'Daily limit reached. Come back tomorrow to open more |
# Gifts.' (iPhone 2026-11-25). Nothing gets past it till the day resets


def open_button():
    """the gift box's OPEN, low on the screen, or None ('OPENI' too: pages.gift_open)"""
    o = pages.gift_open(texts)
    return o if o and 0.7 <= o[1] <= 0.95 else None


def opened(name, nick, t0):
    """tap OPEN on the box from name and wait for their page -> "opened". The box goes, the screen is blank while the
    items fly (about 5 s, iPhone 2026-11-25), then the friend page shows by itself. At the game's daily open limit the
    box goes straight back to the friend page (under 1 s, no blank, no items) with a pink pill over it: Done"""
    o = open_button()
    tap_text(o) if o else tap(0.44, 0.85, fuzz=0.004)
    w0, st = time.time(), {"retapped": False, "said": set(), "lucky": False, "went": False}

    def step():
        s = look()
        j = joined()
        if pages.gift_bag_full(texts):
            keep_capture("bag_full")
            close_popup("giftpopup", "friend")
            close_popup("friend")
            raise Done("the item bag is full: make space, then open the rest")
        st["went"] |= s not in ("giftpopup", "friend")  # the box went: blank, or the items flying in
        if LIMIT_WORDS.search(j):  # (on every look, the friend page too: the pill shows over it)
            keep_capture("open_limit")
            log(f"  after OPEN: {s}: {summary()}")
            if s != "friend":
                close()
            raise Done(f"the game's daily gift limit: {summary()}")
        if s != "friend" and "LUCKY" in j and not st["lucky"]:  # (a lucky friend's own page says '• Lucky Friend •':
            # read as a new one, Pixel 2026-11-25)
            st["lucky"] = True
            keep_capture("lucky")
            log(f"  LUCKY: {summary()}")
        if s == "giftpopup" and not st["retapped"] and time.time() - w0 > 3 * LAG:
            st["retapped"] = True  # (the box still there: the OPEN tap didn't land)
            base.tap_missed("OPEN")
            log("  the gift box is still there: OPEN again")
            o = open_button()
            tap_text(o) if o else tap(0.44, 0.85, fuzz=0.004)
        elif s == "unknown" and (any(re.fullmatch(r"\+\s?\d[\d,]*", t[4].strip()) for t in texts)
                                 or "GREETINGS FROM" in j) and not re.search(r"LEVEL|FRIENDS", j):
            pass  # the box going (OPEN gone first) or the items flying in: '+1 | Egg | +200 | Stardust' (Pixel,
            # 2026-11-25). Wait, no capture. (A level-up screen, which may show '+N' too, still gets one)
        elif s not in ("friend", "giftpopup", "blank") and summary() not in st["said"]:
            st["said"].add(summary())
            keep_capture("after_open")
            log(f"  after OPEN: {s}: {summary()}")
        return s

    if base.settle(step, lambda s: s == "friend", 25, gap=0.5) == "friend":
        if not st["went"]:  # straight back with nothing opened: the daily limit's pill (iPhone 2026-11-25: 3 friends
            # logged as opened this way). Look a moment more for its words, for the log; it fades by itself
            keep_capture("open_limit")
            base.settle(step, lambda s: False, 2, gap=0.4)  # (step raises Done if it reads them)
            raise Done(f"{name}'s gift box closed with nothing opened: the game's daily gift limit, likely "
                       f"(the pill not read: {summary()})")
        lucky = " (lucky!)" if st["lucky"] else ""
        log(f"{name} ({nick}): opened their gift{lucky} ({time.time() - t0:.0f}s)")
        return "opened"
    keep_capture("open_end")
    raise base.Lost(f"after OPEN their page never came back: {summary()}")


def open_searches(limit, anytime=False):
    """the open pass -> (gifts opened, why it ended). Each search in LUCKY's order (no time zones), the list
    sorted GIFT (gifts to me first). anytime: the open cmd, by hand (else it ends at midnight)"""
    global sort_name
    done, retried = set(), set()
    st = {"opened": 0}
    level = None  # this search's friendlevel

    def act(row):
        got = open_one(row, done, anytime, level)
        if got == "opened":
            st["opened"] += 1
            if st["opened"] >= limit:
                log(f"{st['opened']} gifts opened: the limit for this run")
                raise Done(None)
            return "done"
        return got

    # rows too low to read their whole gift line wait for the next scroll (a cut 'sent y' would end the list).
    # A Remote Trade friend sits on top whatever the sort
    todo_ok = lambda r: r["t"][1] < 0.8 and not (r["trade"] and not r["gift"])
    ends = lambda r: not r["gift"]  # sorted GIFT: the first one with no gift for me ends it
    sort_name = GIFTS_TO_ME
    try:
        to_list()
        set_sort()
        for kind, q in LUCKY:
            if not anytime and not open_time():
                raise Done("midnight: the day's opens are over")
            level = int(m.group(1)) if (m := re.search(r"friendlevel(\d)", q)) else None
            t0 = time.time()
            n = search(OPENS, q)
            log(f"open + {kind}: ({n}) ({time.time() - t0:.0f}s)")
            if n and os.environ.get("POGO_PROVE") == "open-nowait":  # (no WAIT friend on the list: !WAIT took them out)
                waits = [r["name"] for r in rows() if re.match(r"WAIT", (r["nick"] or "").strip())]
                base.proof("open-nowait", not waits, f"{n} rows, WAIT ones: {waits}")
            if n:
                walk(OPENS, q, n, act, done, retried, todo_ok, ends, "has no gift for me")
    except Done as e:
        return st["opened"], e.why
    finally:
        sort_name = CAN_RECEIVE
    return st["opened"], "every search walked"


def one_phone(a):
    ui.CAP = f"/tmp/gift_{PHONE}.png"
    base.new_run_dir(os.path.join(HERE, "runs"), suffix=PHONE)
    global DRY, WALK, IN_STATE
    DRY, WALK, IN_STATE = a.dry_run, a.walk, a.in_state
    if a.cmd == "look":
        s = look()
        print(f"{PHONE}: {s}  rows: {rows() if s == 'friends' else '-'}  arrow: {arrow()}  gift sort: {sorted_gift()}")
        print("   ", summary())
        if s == "friend":
            print("    hearts:", heart_fill())
        return
    session.main(script, a.limit, a.cmd)


def script(limit, cmd="run"):
    import home
    session.ready()  # iPhone Mirroring up (or the Pixel unlocked) before the first look
    try:
        s = look()
    except ui.Refused:  # Android: another app in front
        s = "unknown"
    if s in ("unknown", "blank", "map"):
        s = home.start(storage=False)
    session.gps_off()  # (home.start does it too, but a run that starts on the friend list skips home.start)
    log(f"Pokémon GO up, on {s}")
    if not WALK:
        check_tags()
    if cmd == "run":
        try:
            sent, why = run_searches(limit)
            log(f"done: {sent} gifts {'would be sent (dry run)' if DRY else 'sent'}" + (f", {why}" if why else ""))
        except OutOfGifts:
            log("done: out of gifts (none we may send left)")
    if not WALK and (cmd == "open" or open_time()):
        log("opening gifts" + (" (the open cmd: any time)" if cmd == "open" else f" (it's past {OPEN_FROM}:00)"))
        got, why = open_searches(limit, anytime=cmd == "open")
        log(f"done opening: {got} gifts {'would be opened (dry run)' if DRY else 'opened'}" + (f", {why}" if why else ""))
    to_map()


END_TRIES = 4  # X taps from the friend list to the map at a run's end: one does it, the rest cover a dropped tap


def to_map():
    """the end of a run: out to the map, so the next script starts from a screen every script knows (the user,
    2026-12-06: /gift ended on the friend list or a friend's page, and other scripts got confused there). The friend
    list first (to_list knows every gift screen's way out), then the profile's X. Never raises: the run's work is
    done, and the next script's home.start still copes with whatever is left"""
    try:
        to_list()
        for _ in range(END_TRIES):
            close()  # the profile's X (any tab) goes to the map
            try:
                wait("map", timeout=5)
            except base.Lost:
                s = look()
                if s != "map":
                    base.tap_missed("profile X")
                    log(f"  still on {s} after the profile's X: again")
                    if s not in ("friends", "profile", "social"):
                        to_list()
                    continue
            ok = look() == "map"
            base.proof("gift-map", ok, summary()[:80])
            if ok:
                log("ended on the map")
                return
        log(f"couldn't get to the map at the end: {summary()}")
    except (Stop, ui.Refused) as e:
        log(f"couldn't get to the map at the end: {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=("run", "look", "open"))
    ap.add_argument("--limit", type=int, default=1000, help="at most N gifts sent, and N opened, per phone this run")
    ap.add_argument("--in-state", action="store_true", help="hold every gift from outside the home state")
    ap.add_argument("--dry-run", action="store_true", help="everything but SEND, OPEN and the nickname's OK")
    ap.add_argument("--walk", action="store_true", help="speed test, with --dry-run: friends already gifted too; "
                    "opens each one's page and friendship screen as for a gift, never the gift list")
    a = ap.parse_args()
    if a.walk and not a.dry_run:
        ap.error("--walk needs --dry-run")
    if os.environ.get("POGO_PHONE", "").lower() != "both":  # ui read POGO_PHONE on import: android, else the iPhone
        return one_phone(a)
    ui.ensure_helper()  # built once here, so the two phones don't both compile it
    procs = []
    for phone in ("ios", "android"):
        env = dict(os.environ, POGO_PHONE=phone)
        cmd = [sys.executable, os.path.realpath(__file__), a.cmd, "--limit", str(a.limit)]
        cmd += ["--dry-run"] if a.dry_run else []
        cmd += ["--in-state"] if a.in_state else []
        cmd += ["--walk"] if a.walk else []
        procs.append(subprocess.Popen(cmd, env=env))
    codes = [p.wait() for p in procs]
    sys.exit(max(codes))


if __name__ == "__main__":
    main()
