#!/usr/bin/env python3
"""Pins what every text reader says today: the search-bar checks, the result counts and the name matchers.
They take OCR text and give an answer, no phone. A refactor that merges or moves one must give the same answers.

  python3 tests/readers.py            check every reader against tests/readers.json
  python3 tests/readers.py --record   write readers.json from today's code (after a change you meant)

The cases are the real misreads from the run logs, plus the kinds of misread the code's comments name: the
magnifier glued on in front, a long search cut off at one end, a '!' lost or read as 'l', a '&' read as '8'.
Search strings and made-up names only: the repo is public.
"""
import importlib.util, json, os, sys
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "skills")
GOLD = os.path.join(ROOT, "tests", "readers.json")
os.environ.pop("POGO_PHONE", None)  # the iPhone path: every reader stays on the text it's given (no screenshot)
for d in ("shared", "cleanup", "dex", "trade", "gift", "mega", "ivc"):
    sys.path.append(os.path.join(SKILLS, d))

import base, home, search, ui  # noqa: E402
import pagefacts, tagsheet, savedsearch, dex, trade, gift, mega, popups, pages, taps  # noqa: E402


def by_path(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SKILLS, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ivc_names = by_path("ivcnames", "ivc/names.py")
ivc_run = by_path("ivc_run", "ivc/run.py")
assert not ui.ANDROID
ui.sharp = lambda: None  # the 3x look takes a real screenshot: here it reads nothing (ui.ocr(None) -> no texts)
_ocr = ui.ocr
ui.ocr = lambda path: [] if path is None else _ocr(path)

# ---------- cases ----------

REAL = [  # (bar read, search typed): straight from the run logs
    (",lucky&320&!costume", "lucky&320&!costume"),
    (",82-983,999-1000,1011-1013,1019", "#GIV&!legendary&!mythical&!ultrabeasts&!gigantamax&!#IVC&!#PvpC&" +
     ",876-877,884-887,899,901,904,906-911,915-945,948-950,955-956,960-962,968,971-975,977-980,982-983,999-1000,1011-1013,1019"),  # the cut-off 9
    ("#Nope&shadow&!shiny&!costume&!", "#Nope&shadow&!shiny&!costume&!xxl&!xxs"),
    ("1-26,172&countcandyx|360-", "1-26,172&countcandyxl360-"),
    ("144&3*,*,4*&!galar", "144&3*,4*&!galar"),
    ("150&3*,4*&@flamethrower,@focus", "150&3*,4*&@flamethrower,@focus blast,@hyper beam,@ice beam,@psycho cut,"
                                         "@shadow ball,@thunderbolt"),
    ("483*,", "4&3*,4*&shadow"),
    ("530&3**,4*&shadowx", "530&3*,4*&shadow"),
    ("giv,xl&distanceo-1i0&conntcandy", "giv,xlx&distance0-100&countcandy0-2499"),
    ("050,51,56,57,209,210,303,731,732,7", "50,51,56,57,209,210,303,731,732,733,777,926,927,979&pvp&costume"),
    ("•215&!hisui&dynamax&!gigantamax", "215&!hisui&dynamax&!gigantamax&"),  # the magnifier as a dot, no last &
]

QUERIES = [q for _, q in REAL] + [
    "#Nope&!shadow&4attack,4defense&4attack,4hp&4defense,4hp",
    "#Nope&shadow&3*,4*",
    "#Nope&!traded&!shiny&!costume&legendary",
    "#Nope&!traded&!shiny&!costume&793-806,808,809",
    "#Nope&purified",
    "#Transfer,#Nope&!traded&xxl",
    "&!#&!favorite&!traded&!shadow&!shiny&!XXL&!4*&!3*&",
    "giv&distance100-&countcandy0-2499",
    "giv&distance0-100&countcandy2500-",
    "1-151&countcandyxl0-359",
    "PvpC",
]


def nth(s, ch, new, n=0):
    """s with its n-th ch swapped for new (s itself if there's none)"""
    i = -1
    for _ in range(n + 1):
        i = s.find(ch, i + 1)
        if i < 0:
            return s
    return s[:i] + new + s[i + 1:]


def digit_amp_8(s):
    return "".join("8" if c == "&" and i and s[i - 1].isdigit() else c for i, c in enumerate(s))


def variants(q):
    """the misreads the code's comments name"""
    flat = q.replace(" ", "")
    out = [q, flat, "Q" + flat, "9" + flat, "<" + flat, "," + flat, flat + "x", flat.upper(),
           nth(flat, "!", ""), nth(flat, "!", "l"), nth(flat, "!", "|"), nth(flat, "!", "."), nth(flat, "!", "", 1),
           digit_amp_8(flat), flat.replace("&", "8"), flat.replace("0", "o"), flat.replace("l", "1"),
           flat.replace("*", '"'), flat.replace("-", ""),
           flat[:28], flat[:20], flat[-20:], flat[-28:], "Q" + flat[:28], nth(flat[:28], "!", ""),
           nth(flat[-20:], "!", "I"), flat[:-1], flat[1:], ""]
    return list(dict.fromkeys(out))  # (in order, no repeats)


PAIRS = list(dict.fromkeys(REAL + [(g, q) for q in QUERIES for g in variants(q)]))
WRONG = [(QUERIES[i], QUERIES[i + 1]) for i in range(len(QUERIES) - 1)]  # another search left in the bar
PAIRS += [p for p in WRONG if p not in PAIRS]

NAMES = [  # (read, wanted)
    ("PvpL Medi", "PvpL Medi"), ("PypL Medi", "PvpL Medi"), ("PУpL Medi", "PvpL Medi"), ("PvPL Medi", "PvpL Medi"),
    ("PvpL Medi ", "PvpL Medi"), ("PvpL Medl", "PvpL Medi"), ("PvpGU 1Eaf", "PvpGU lEaf"), ("PvpGU IEaf", "PvpGU lEaf"),
    ("PvpL Med", "PvpL Medi"), ("Pvp Medi", "PvpL Medi"), ("XvpL Medi", "PvpL Medi"),
    ("40 a", "40 a"), ("40 al", "40 a"), ("40 aI", "40 a"), ("40 ax", "40 a"), ("84/9", "84/9"), ("849", "84/9"),
    ("xXS 96", "XXS 96"), ("SXX", "xxs"), ("LXX", "xxl"), ("96^", "96"), ("96*", "96"), ('96"', "96*"), ("96|", "96"), ("96…", "96"), ("9", "96"),
    ("", ""), ("", "96"), ("lyc60", "lycбo"), ("lycбo", "lycbo"), ("Fr1endly", "Friendly"), ("Frlendly", "Friendly"),
    ("Frien", "Friendly"), ("Ab&c", "Ab8c"), ("Abcd", "Abxy"), (None, "PvpL Medi"),
    ('84 A 0"', "84 A 0*"), ("84|A 0*", "84 A 0*"), ("84 A. 0*", "84 A 0*"), ("Mr Mime", "Mr. Mime"), ("Nidoran ·.", "Nidoran"),
    ("Nidoran f", "Nidoran +"), ("Nidoran 7", "Nidoran 9"), ("Nidoran f", "Nidorina"),
    ("Pvp Gm38 Um9 •Pvp Gn50U26+", "Pvp Gn50U26+"), ("0-100kml", "0-100km"), ("0-100km", "100+km"), ("100+km", "0-100km"), ("100+kml", "100+km"), ("0-100k", "0-100km"),
    ("Pvp G04", "Pvp Go4"), ("Pvp GO4", "Pvp Go4"), ("Pvp G10", "Pvp G10"), ("Pvp G14", "Pvp Go4"),
]

ONE = sorted({g for g, _ in PAIRS} | {q for _, q in PAIRS} | {"PvpC1", "PvpCl", "Clean Trades", "CleanTrades",
                                                               "xix", "countcandyx10-359", "!x", "a:b"})


def texts(*lines):
    """OCR boxes (x, y, w, h, text) at these heights"""
    return [(0.3, y, 0.4, 0.03, s) for y, s in lines]


COUNTS = {
    "Q (7)": texts((0.12, "Q (7)")),
    "9 (1,234)": texts((0.12, "9 (1,234)")),
    "(12)": texts((0.12, "(12)")),
    "(O)": texts((0.12, "(O)")),
    "a (O)": texts((0.087, "POKÉMON"), (0.115, "a (O)")),
    "a (5)": texts((0.12, "a (5)")),
    "(0)": texts((0.12, "(0)")),
    "too low": texts((0.16, "Q (7)")),
    "between": texts((0.145, "Q (7)")),
    "words": texts((0.12, "POKEMON (7)")),
    "none": texts((0.5, "CP 1234")),
    "two": texts((0.12, "Q (3)"), (0.13, "(9)")),
    "battery over the tabs": texts((0.065, "(100)"), (0.087, "POKÉMON"), (0.09, "TAGS"), (0.115, "Q (0)")),
    "battery, no count": texts((0.065, "(100)"), (0.087, "POKÉMON")),
    "battery by the clock, no tabs": texts((0.064, "19:39 1"), (0.065, "(100)"), (0.12, "Q (4)")),
}

TITLE, CANCEL = (0.3842, 0.382, 0.2315, 0.0157, "Set Nickname"), (0.4235, 0.611, 0.153, 0.0185, "CANCEL")
OK = (0.468, 0.5416, 0.064, 0.0157, "OK")
STRIP_OK = (0.852, 0.578, 0.064, 0.0157, "OK")  # the Pixel keyboard's own OK, at the right edge of its text strip
RENAMES = {  # the Set Nickname dialog's OCR boxes, from run captures
    "OK read": [TITLE, (0.1625, 0.4493, 0.1726, 0.0228, "Pvp U87"), OK, CANCEL],
    "OK not read": [TITLE, (0.1625, 0.4493, 0.1726, 0.0228, "Pvp U87"), CANCEL],  # Ralts 2026-10-25
    "empty, OK not read": [TITLE, CANCEL],
    "item behind it": [TITLE, (0.6798, 0.4112, 0.1823, 0.0135, "GREAT BALL"),
                       (0.1576, 0.4494, 0.0985, 0.018, "87 A"), (0.798, 0.4899, 0.069, 0.0112, "GIFT"), OK, CANCEL],
    "no CANCEL either": [TITLE, (0.1625, 0.4493, 0.1726, 0.0228, "Pvp U87")],
    "empty, the keyboard strip's OK first": [TITLE, STRIP_OK, OK],  # Pixel 2026-12-19
    "empty, the keyboard strip's OK, the dialog's misread": [TITLE, (0.468, 0.5393, 0.064, 0.018, "0K"), STRIP_OK],
    "empty, only the keyboard strip's OK": [TITLE, STRIP_OK],
}

SHEETS = {  # the Mega level page and the Mega Evolve box, from the Pixel 2026-10-26 (rows as OCR read them)
    "base, 2 more": texts((0.27, "6 Days 2 Hours"), (0.30, "REST PERIOD"), (0.33, "100's Mega Level"),
                          (0.38, "Base Level"), (0.54, "To Reach High Level:"),
                          (0.57, "Mega Evolve Manectric 2 more times."), (0.62, "MEGA EVOLVE"), (0.78, "LEVEL UP")),
    "high, 13 more": texts((0.33, "100's Mega Level"), (0.39, "High Level"), (0.53, "To Reach Max Level:"),
                           (0.57, "Mega Evolve Camerupt 13 more times."), (0.62, "MEGA EVOLVE")),
    "high, 1 more": texts((0.33, "100's Mega Level"), (0.39, "High Level"),
                          (0.57, "Mega Evolve Camerupt 1 more time."), (0.62, "MEGA EVOLVE")),
    "done today": texts((0.33, "100's Mega Level"), (0.38, "Base Level"),
                        (0.57, "Mega Evolve Manectric 1 more time."),
                        (0.61, "Daily level limit met. You can make additional progress"), (0.63, "tomorrow.")),
    "mega now": texts((0.27, "07:59:23"), (0.30, "REMAINING MEGA EVOLUTION PERIOD"), (0.33, "100's Mega Level"),
                      (0.38, "Base Level")),
    "max": texts((0.27, "100's Mega Level"), (0.32, "MEGA RAICHU X"), (0.40, "Max Level"),
                 (0.55, "To Reach Super Max Level:"), (0.63, "LEVEL UP")),
    "detail page": texts((0.5, "CP 1234"), (0.6, "MEGA EVOLVE")),
}
SHEETS["base, 2 more"].append((0.75, 0.615, 0.06, 0.02, "• 18"))  # the cost, right of the button
SHEETS["high, 13 more"].append((0.75, 0.615, 0.06, 0.02, "17"))
ASKS = {
    "x18": texts((0.32, "Do you want to Mega Evolve 100?"), (0.43, "x18"), (0.66, "YES"), (0.72, "NO")),
    "no cost": texts((0.32, "Do you want to Mega Evolve 100?"), (0.66, "YES"), (0.72, "NO")),
    "x7,500": texts((0.32, "Do you want to Mega Evolve 100?"), (0.43, "x7,500")),
    "not the box": texts((0.39, "Do you really want to Mega"), (0.48, "Your 100 will no longer be Mega Evolved!")),
}
BANNERS = {  # OCR from run captures: the banner over the ME tab, and the same words as Friends tab rows
    "over the ME tab": texts((0.04, "10:00"), (0.12, "playhardererer sent you a Gift!"), (0.18, "CyrillJan"),
                             (0.59, "LEVEL")),
    "two lines": texts((0.11, "EXGunstarHero sent you a"), (0.14, "Gift!"), (0.19, "CyrillJan")),
    "opened": texts((0.10, "RINRINRINSORA and 10 other"), (0.13, "friends have opened your"), (0.16, "Gifts!")),
    "friend rows": texts((0.09, "ME"), (0.09, "FRIENDS"), (0.09, "SOCIAL"), (0.31, "1738Sanmiggz"),
                         (0.36, "1738Sanmiggz sent you a"), (0.38, "Gift!"), (0.52, "1D13GOD sent you a Gift!")),
    "the list": texts((0.18, "Q Search"), (0.3, "CP 1234")),
    "friendship level": texts((0.04, "14:41 1"), (0.10, "Friendship level with"), (0.13, "TheHighDude increased!"),
                              (0.20, "Hash TagAJay"), (0.59, "LEVEL"), (0.59, "BUDDY")),
    "received items": texts((0.07, "21:52 1"), (0.12, "StealthShampoo received 5 items"), (0.14, "from your Gift!"),
                            (0.24, "HashTagAJay"), (0.24, "ADD FRIEND"), (0.24, "INVITE"), (0.36, "1738Sanmiggz sent you a")),
}
BOX_ENDS = [  # the friend search box's read, and the search typed (gift.ends_query)
    ("!?&!$&!WAIT&!OPEN&interactable&!EGG&m›", "!?&!$&!WAIT&!OPEN&interactable&!EGG&mo"),  # the X on the o, 2026-11-21
    ("!?&!$&!WAIT&!OPEN&interactable&!EGG&m\\", "!?&!$&!WAIT&!OPEN&interactable&!EGG&mo"),  # the o really lost
    ("!?&!$&!WAIT&!OPEN&interactable&!EGG›", "!?&!$&!WAIT&!OPEN&interactable&!EGG&mo"),  # the zone lost
    ("!?&!$&!WAIT&!OPEN&interactable&!EG", "!?&!$&!WAIT&!OPEN&interactable&!EGG&ea"),  # 2026-11-10
    ("!?&!$&!WAIT&!OPEN&interactable&!EGG&ea\\", "!?&!$&!WAIT&!OPEN&interactable&!EGG&ea"),
    ("!?&!$&!WAIT&!OPEN&interactable&!EGG&mol", "!?&!$&!WAIT&!OPEN&interactable&!EGG&mo"),  # 2026-11-07
    ("!?&!$&!WAIT&!OPEN&interactable&!EGG&c›", "!?&!$&!WAIT&!OPEN&interactable&!EGG&mo"),  # a wrong zone, X on its end
]
BOX_FULL = [(g, "giftable&!?&!$&!WAIT&!OPEN&interactable&!EGG&") for g in (  # a Pixel box shows only a long search's start
    "giftable&!?&!$&!WAIT&!OPEN&interactable&!FG", "giftable&!?&!S&!WAIT&!OPEN&interactable&!FG",  # '$' read as S, 2026-12-18
    "giftable&!?&!WAIT&!OPEN&interactable&!EGG", "giftable&!?&!S&!OPEN&interactable&!EGG",  # no !WAIT
    "table&!?&!S&!WAIT&!OPEN&interactable&!EG&&")]
BUTTONS = ["SEARCH", "SEARCHI", "Search", "SEARCHING", "ADD FRIEND", "INVITE"]  # gift.search_button, SEARCHI 2026-12-18
BOX_LEFT = [("!?&!$&!WAIT&!OPEN&interactable&!EGG" + end, "!?&!$&!WAIT&!OPEN&interactable&!EGG&", "mo")
            for end in ("&m", "&m/", "&m›", "&mo&", "&ma&", "& X", "&", "&\\", "& \\")]  # "m": a delete not landed, 2026-12-15
GIFTS = [("Mission Walk", "San Francisco, California,"), ("Mission Walk", "San Francisco, CA, United"), ("Mural", "Chicago, IL, United States"),
         ("Hydrant", "Raleigh, NC, United"), ("Mural", "Fremont, CA, United"), ("Mural", "Fremont, California,"), ("Mural", "Fremont, Califomia,"),
         ("Park", "Reno, NV, United"), ("Park", "Toronto, Canada"), ("Park", "Charlotte, North Carolina,"), ("Sea Lion", "San Francisco, CA, United"),
         ("Sea Lion", "Oakland, CA, United"), ("Tree", "Oakland, California,"), ("Mission Rock", "San Francisco, CA, United"), ("Rocky", "Fremont, CA, United"),
         ("Olive My Love, Olive My Heart", "San Francisco, CA, United"), ("Mural", "California"), ("Mural", ""),
         ("NY © You!", "New York, United States"), ("Voice of Tomorrow", "New York, NY, United"), ("Mural", "Chlcago, IL, United"),
         ("Mural", "Chicago. IL, United"), ("Mural", "Charlotte, NC, United"), ("Mural", "Durham, North Caroiina,"),
         ("Mural", "Charleston, South Carolina,"), ("Mural", "Ralelgh, NC, United")]
PREVIEWS = {  # the gift preview's lines, and (after the tab) the title the gift list read
    "2 lines\tMission Walk": texts((0.37, "Greetings from"), (0.39, "Mission Walk"), (0.41, "San Francisco, CA, United"),
                                  (0.43, "States"), (0.51, "TrainerOne")),
    "4 lines, cut on the list\tWelcome to Centerville Commun...": texts(
        (0.37, "Greetings from"), (0.39, "Welcome to"), (0.41, "Centerville"), (0.43, "Community Park"),
        (0.45, "North Entrance"), (0.47, "Fremont, California,"), (0.49, "United States"), (0.51, "TrainerOne")),
    "4 lines, another gift\tWelcome to Fremont Hub": texts(
        (0.37, "Greetings from"), (0.39, "Welcome to"), (0.41, "Centerville"), (0.43, "Community Park"),
        (0.45, "North Entrance"), (0.47, "Fremont, California,"), (0.49, "United States")),
    "a lone digit's line not read\tWater Fountain at JFK Airport Terminal 7": texts(  # (Pixel 2026-12-23)
        (0.38, "Greetings from"), (0.397, "Water Fountain at"), (0.416, "JFK Airport Terminal"),
        (0.456, "New York, United States")),
    "a lone digit's line not read, another gift\tTWA Historic uniforms": texts(
        (0.38, "Greetings from"), (0.397, "Water Fountain at"), (0.416, "JFK Airport Terminal"),
        (0.456, "New York, United States")),
    "a heart the list dropped\tNY You!": texts(  # (iPhone 2026-12-24)
        (0.38, "Greetings from"), (0.397, "NY © You!"), (0.43, "New York, United States"), (0.501, "TrainerOne")),
    "a heart the list read as a letter\tNY V You!": texts(
        (0.38, "Greetings from"), (0.397, "NY © You!"), (0.43, "New York, United States"), (0.501, "TrainerOne")),
    "a heart the list dropped, another gift\tVoice of Tomorrow": texts(
        (0.38, "Greetings from"), (0.397, "NY © You!"), (0.43, "New York, United States"), (0.501, "TrainerOne")),
    "no city line\tSF Association for The Blind": texts(
        (0.38, "Greetings from"), (0.397, "SF Association for The"), (0.416, "Blind"), (0.501, "TrainerOne")),
}
NICKS = ["98 AD C* X", "93 D PsyS* Y", "GGB X", "Mewtwo", "100", "OpenGiftOnCD", "Max", "X", ""]
BADGES = {k: texts((0.69, v)) for k, v in {"days": "5 DAYS", "1 day": "1 DAY", "left": "07:59 left",
                                           "none": "WEIGHT", "hours": "6 HOURS"}.items()}

# ---------- readers ----------


def strict(got, q):
    tagsheet._views.clear()
    return [tagsheet.strict(got, q), list(map(list, tagsheet._views))]


def in_bar(phone):
    def f(got, q):
        p = SimpleNamespace(name=phone, texts=texts((0.1, got)))
        return trade.in_bar(p, q)
    return f


PAIRED = {
    "search.same_query": search.same_query,
    "search.lost_tail": search.lost_tail,
    "search.bar_shows": search.bar_shows,
    "search.amp_as_8": search.amp_as_8,
    "tagsheet.bar_whole": lambda g, q: tagsheet.bar_whole(g.replace(" ", ""), q),
    "search.bar_read": lambda g, q: search.bar_read(texts((0.1, g))),
    "trades.strict": strict,
    "trade.in_bar ios": in_bar("ios"),
    "trade.in_bar android": in_bar("android"),
}
SINGLE = {
    "trade.same_l": trade.same_l,
    "trade.pile": trade.pile,
    "cleantrades.same_l": savedsearch.same_l,
    "cleantrades.key": savedsearch.key,
    "run.short": base.short,
    "ivc.short": ivc_run.short,
}
NAMED = {
    "run.same_name": base.same_name,
    "names.same_name": ivc_names.same_name,
    "ivc.same_name": ivc_run.same_name,
    "gift.same_name": gift.same_name,
    "base.opened_right name": lambda g, w: base.opened_right({"cp": 1, "name": g}, w, 1),  # (same CP, iPhone: no look)
}
COUNTERS = {
    "search.result_count": lambda ts: search.result_count(ts, sharp=False),
    "trade.results": lambda ts: trade.results(SimpleNamespace(texts=ts, name="", call=lambda **req: {"n": None})),
}
DIALOGS = {
    "ui.nickname_field": lambda ts: ui.nickname_field(ts)[4],
    "ui.dialog_ok": lambda ts: (lambda b: b and round(b[1], 4))(ui.dialog_ok(ts)),
}


def box(x, y, s):
    return (x, y, 0.1, 0.02, s)


LISTS = {  # the list's tiles: normal ones count once, and a list of only shinies has no real CP to go by
    "plain": [box(.15, .3, "CP2554"), box(.45, .3, "CP 300"), box(.15, .4, "96 HA"), box(.45, .4, "Zubat")],
    "a shiny by a plain one": [box(.15, .3, "CP2554"), box(.45, .3, "2168"), box(.15, .4, "96 HA"), box(.45, .4, "Zubat")],
    "only shinies, from the Pixel 2026-11-03": [box(.15, .3, "2554"), box(.45, .3, "1283"), box(.15, .4, "80 def"),
                                               box(.45, .4, "• Gardevoir"), box(.15, .5, "€2050,"), box(.15, .6, "• Kartana")],
    "shiny labels": [box(.15, .3, "c2554,"), box(.45, .3, "-2050"), box(.15, .4, "80 def"), box(.45, .4, "• Kartana")],
    "a sparkle after the CP, from the Pixel 2026-11-20": [box(.15, .3, "c2696к"), box(.15, .4, "RayAreaaaaaa")],
    "a favorite's star after the CP, from the Pixel 2026-11-20": [box(.15, .3, "CP 2186K"), box(.15, .4, "98 AD")],
    "a number with no name": [box(.15, .3, "2554"), box(.8, .1, "9/12")],
    "an empty list, the iPhone's battery over the bar's (×), 2026-12-15": [box(.83, .064, "(951"), box(.45, .126, "Q (0)"),
                                                                           box(.83, .19, "(×)")],
}


BARS = {  # the search bar's box, left edge and width too: the box can take in the bar's round (x) at its right end
    "the (x) read as ' (x', iPhone 2026-12-16": (.18, .18, .74, .02, "Q tamax&113,143,202,242,289,977& (x"),
    "the (x) read as ' *', iPhone 2026-12-16": (.18, .18, .74, .02, "Q tamax&113,143,202,242,289,977& *"),
    "the (x) after a real *": (.18, .18, .74, .02, "Q &!lucky&!favorite&!3*&!4* (x"),
    "a real * at the end": (.18, .18, .68, .02, "Q &!lucky&!favorite&!3*&!4*"),
    "a search ending in xx": (.18, .18, .3, .02, "Q #IVC&xx"),
}


BAR_LINES = {  # the bar's line in more than one box: a long search's two halves join, the round (x)'s own box doesn't
    "the (x) in a box of its own, iPhone 2026-12-16": [(.1913, .1862, .6419, .0293, "Q &pvp&113,143,202,242,289,977&"),
                                                       (.8719, .1888, .0493, .0202, "(×)")],
    "two halves": [(.18, .187, .2, .02, "Q 483*,"), (.4, .187, .3, .02, "4*&shadow")],
    "two halves, the 2nd with the (x)": [(.18, .187, .2, .02, "Q 483*,"), (.4, .187, .52, .02, "4*&shadow (x")],
    "two halves, the 2nd ends in xx": [(.18, .187, .2, .02, "Q 483*,"), (.4, .187, .3, .02, "4*&xx")],
}


MENUS = {  # the main menu: the iPhone read POKEMON with a plain E, and /mega stuck on it (2026-12-02)
    "plain E": [box(.06, .08, "14:30 1"), box(.6, .14, "SETTINGS"), box(.4, .19, "IN-PERSON EVENT TICKETS"),
                box(.2, .57, "POKÉDEX"), box(.7, .57, "BATTLE"), box(.7, .67, "SHOP"), box(.2, .78, "POKEMON"),
                box(.7, .78, "SWELI")],
    "accented": [box(.2, .57, "POKÉDEX"), box(.7, .67, "SHOP"), box(.2, .78, "POKÉMON")],
    "map, no menu": [box(.06, .04, "11:17"), box(.02, .962, "CyrilJan"), box(.4, .9, "POKEMON GO")],
}

SCREENS = {  # the map's friend row must not read as the list's search bar: the Pixel 2026-11-03
    "map, friend row": [box(.06, .038, "11:17"), box(.23, .133, "Me"), box(.23, .155, "10"), box(.46, .133, "CPD"),
                        box(.69, .133, "HashT..."), box(.44, .2, "NEW!"), box(.02, .962, "CyrilJan")],
    # a trade's waiting screen: its 'Waiting for ...' line sits where the search bar does (Pixel 2026-11-30, /gift)
    "trade waiting": [box(.06, .04, "2:32"), box(.48, .09, "SiriusNova Lv. 72"), box(.21, .1978, "Waiting for SiriusNova to be"),
                      box(.29, .22, "available for trading."), box(.22, .36, "Please wait for your friend to connect."),
                      box(.18, .91, "Me Lv. 76"), box(.18, .93, "} 12,779,751")],
    "trade waiting, no Me line": [box(.48, .09, "SiriusNova Lv. 72"), box(.21, .1978, "Waiting for SiriusNova to be"),
                                  box(.29, .22, "available for trading.")],
    "typed number, tabs showing": [box(.1, .079, "TAGS"), box(.45, .079, "POKÉMON"), box(.8, .079, "EGGS"), box(.23, .17, "113")],
    "typed number and letters, no tabs": [box(.23, .17, "113&shadow")],
    "weekly challenge progress box": [box(.31, .196, "WEEKLY CHALLENGE"), box(.2, .3, "Catch 500 Pokémon"),
                                      box(.2, .33, "387 / 500"), box(.4, .8, "LET'S GO!")],
    "iPhone home screen, weather widget": [box(.11, .14, "Mission Bay 1"), box(.1, .164, "52°"), box(.66, .17, "Partly Cloudy"),
                                           box(.66, .19, "H:57° L:46°"), box(.15, .23, "Coastal Flood Warning & 1 More"),
                                           box(.12, .3, "21"), box(.12, .34, "51°"), box(.1, .4, "Tue"), box(.3, .58, "Mon"),
                                           box(.31, .6, "23"), box(.34, .94, "T3")],
    "a trade's confirm screen, left up": [box(.08, .11, "CyrillJan Lv. 76"), box(.07, .194, "Frigibax"),
                                          box(.08, .23, "CP 644 - 748"), box(.08, .26, "HP 102 - 108"),
                                          box(.08, .5, "WAITING..."), box(.08, .55, "CONFIRM  100^  +2"),
                                          box(.4, .6, "0.5 km"), box(.08, .8, "Lampent O"), box(.08, .84, "CP 1247 - 1415"),
                                          box(.08, .95, "Me Lv. 80")],
    "a party's summary":[box(.2, .14, "Total KM Explored"), box(.4, .21, "1.3 km"), box(.1, .18, "Me & HashTagAJay"), box(.4, .64, "SHARE")],
}

_LIST = [box(.1, .079, "TAGS"), box(.8, .079, "EGGS"), box(.23, .17, "Search")] + [box(.1 + i / 20, .3, f"CP {i}00") for i in range(1, 7)] + \
        [box(.1, .4 + i / 50, n) for i, n in enumerate(("Bulbasaur", "Ivysaur", "Pidgey", "Rattata", "Zubat", "Geodude"))]
_POPUP = [box(.1, .4, "Your party completed"), box(.1, .5, "Claim your reward"), box(.4, .8, "CLAIM REWARD"), box(.1, .6, "Spin stops")]
CHANGES = {  # (before a pause, after it): another screen, or the same one?
    "the same": (_LIST, _LIST),
    "one word misread": (_LIST, _LIST[:-1] + [box(.1, .5, "Geodudee")]),
    "another number": (_LIST, _LIST[:3] + [box(.1, .3, "CP 999")] + _LIST[4:]),
    "a popup over it": (_LIST, _LIST + _POPUP),
    "two unknown screens": (_POPUP, _LIST[-6:]),
    "the screen can't be seen": (_LIST, None),
}


def row_of(y, *tiles):
    return [(.17 + i * .32, y, cp) for i, (_, cp) in enumerate(tiles)], [(n, cp, .17 + i * .32, y + .065) for i, (n, cp) in enumerate(tiles)]


def screen(top, *rows):
    made = [row_of(top + i * .165, *r) for i, r in enumerate(rows)]
    return [c for m in made for c in m[0]], [t for m in made for t in m[1]]


def places(screens):
    grid = []
    for cps, tiles in screens:
        search.add_to_grid(grid, search.screen_rows(cps, tiles))
    return search.grid_tiles(grid)


_A, _B, _C, _D = [("96 HA", 398), ("Pikachu", 379), ("Pikachu", 384)], [("Pikachu", 379), ("Pichu", 255), ("Lego", 512)], \
    [("Pikachu", 121), ("Pikachu", 379), ("Pichu", 90)], [("Pikachu", 379), ("Pikachu", 200), ("Lego", 77)]
_TWIN = [("Pikachu", 379)] * 3
GRIDS = {  # what full reads make of made-up screens. The answer is used only when its count is the game's
    "twins on two screens stay two": [screen(.3, _A, _B), screen(.3, _B, _C), screen(.3, _C, _D)],
    "one CP misread once": [screen(.3, _A, _B), screen(.3, [("96 HA", 398), ("Pikachu", 379), ("Pikachu", 334)], _B, _C), screen(.3, _A, _B, _C)],
    "a name cut short once": [screen(.3, _A, [("Pik", 379), ("Pichu", 255), ("Lego", 512)]), screen(.3, _A, _B)],
    "a screen that didn't move": [screen(.3, _A, _B), screen(.35, _A, _B)],
    "nothing but twins (lines up short: not used)": [screen(.3, _TWIN, _TWIN), screen(.3, _TWIN, _TWIN), screen(.3, _TWIN, _TWIN)],
}


def _caught_box(label="CAUGHT IN THE WILD", date="11/3/2026", date_y=0.735, rows=()):
    rows = [(0.658, label), (date_y, date), *rows]
    return [(0.1, y, 0.5, 0.02, t) for y, t in rows]


STORAGE_COUNTS = {k: [(0.39, y, 0.2, 0.02, t)] for k, y, t in (  # home.count_of: a storage page's 'HAVE / LIMIT'
    ("items", 0.128, "5587 /6400"), ("pokemon", 0.126, "13489 /13500"), ("commas", 0.104, "8,557 / 8,575"),
    ("full", 0.104, "3750/3750"), ("over", 0.104, "3762/3750"), ("the EGGS tab", 0.128, "11/12"),
    ("limit's last digit lost", 0.104, "3745/375"), ("lower down the page", 0.3, "3750/3750"), ("no count", 0.1, "ITEMS"))}


_PILE = trade.TRANSFERS + trade.LEAVE_OUT
EMPTY_IN = {  # trade.known_empty: ({search: count read}, a search)
    "the same": ({"giv&distance0-100": 0}, "giv&distance0-100"), "not read": ({}, "giv&distance0-100"),
    "its plain one": ({"giv&distance100-": 0}, "giv&distance100-&countcandy0-2499"),
    "only its needy one": ({"giv&distance100-&countcandy0-2499": 0}, "giv&distance100-"),
    "the whole pile": ({f"{_PILE}&distance0-99999": 0}, f"distance0-10&countcandy2500-&{_PILE}"),
    "far too": ({f"{_PILE}&distance0-99999": 0}, f"{_PILE}&distance100-"),
    "the whole pile has some": ({f"{_PILE}&distance0-99999": 3}, f"{_PILE}&distance0-100"),
    "another pile": ({f"{_PILE}&distance0-99999": 0}, "giv&distance0-100"),
    "mid in near": ({"giv&distance0-100": 0}, "giv&distance20-100"), "near not in far": ({"giv&distance100-": 0}, "giv&distance20-100"),
}


CAUGHT_READ = {  # pagefacts.caught_read: the page's lower rows after a drag, heights as read on the Pixel
    "at the bottom": _caught_box(rows=[(0.829, "SWAP BUDDIES")]),
    "a drag short, date on screen": _caught_box(date_y=0.87),
    "date just clear of the edge": _caught_box(date_y=0.9),
    "date too near the edge (its place misread once)": _caught_box(date_y=0.977),
    "your buddy's page: no button": _caught_box(),
    "date not read": _caught_box(date="11/3/20"),
    "only the trade box's date, above the label": _caught_box(date_y=0.6),
    "caught box not read": _caught_box(label="San Francisco"),
    "two labels": _caught_box(rows=[(0.7, "HATCHED")]),
    "hatched": _caught_box(label="HATCHED FROM A 5 KM EGG"),
}

_ME = ("Castform", 639, 94, "0.84kg", "0.31m")
AT_TOP = {  # tagsheet.same_at_top: the first read, then a later one, with a CP label at the top
    "same": (_ME, _ME),
    "bubble: extra digits": (("Castform", 63, 94, "0.84kg", "0.31m"), ("Castform", 6399, 94, "0.84kg", "0.31m")),
    "CP not read": (_ME, ("Castform", None, 94, "0.84kg", "0.31m")),
    "weight covered": (_ME, ("Castform", 639, 94, None, "0.31m")),
    "weight and height covered": (_ME, ("Castform", 639, 94, None, None)),
    "other HP": (_ME, ("Castform", 639, 95, "0.84kg", "0.31m")),
    "other weight": (_ME, ("Castform", 639, 94, "0.85kg", "0.31m")),
    "other HP, other CP": (_ME, ("Castform", 640, 95, "0.84kg", "0.31m")),
    "other HP, height covered": (_ME, ("Castform", 639, 95, "0.84kg", None)),
    "other HP, CP not read": (_ME, ("Castform", None, 95, "0.84kg", "0.31m")),
    "HP misread (2026-12-02)": (("Tinkatink", 346, 37, "11.71kg", "0.46m"), ("Tinkatink", 346, 77, "11.71kg", "0.46m")),
}
SHEET_TITLES = {  # tagsheet.sheet_count: the tag sheet's top line, a number of Pokémon or None
    "whole": ["9:46", "TAG 1 POKÉMON"], "many": ["9:46", "TAG 118 POKÉMON"], "in pieces": ["TAG", "12", "POKEMON"],
    "GPS banner over its start (2026-12-21)": ["9:46 P", "0 100%", "G 1 POKÉMON"], "AG": ["AG 2 POKEMON"],
    "no G: the number may be cut": ["1 POKÉMON"], "another word's G": ["BUG 1 POKÉMON"], "no title": ["9:46", "100%"],
    "misread": ["TAB 1 POKÉMON"], "misread more": ["FAC 1 POREMON"], "glued": ["TAG 1POREMON"], "no number": ["TAER POKÉMON"],
    "a CP fading out behind it": ["TAB 3POKEMON"],
}
TOP_HITS = {  # home.top_hit: the row under Spotlight's Top Hit heading (iPhone)
    "game": "Pokémon GO", "one letter misread (2026-12-02)": "PAKMON GO", "two letters misread (2026-12-03)": "PAKMAN GO",
    "two letters, no GO": "PAKMAN", "another app ending GO": "Tango",
    "GO read as CO (2026-12-03)": "POKMON CO", "HOME two letters": "PAKMAN HOME", "HOME no E": "POKMON HOME",
    "cut reads": "PEKNOY", "cut read 2": "PORNOV", "HOME": "Pokémon HOME",
    "HOME misread": "PAKMON HOME", "another app": "Photos",
}
NAME_READS = {  # home.clipped_names: the profile's texts over the name line, from Pixel run captures
    "art over the end": ["10:43", "ME", "+ F64%", "SOCIAL", "FRIENDS", "613", "HashTag", "& 91 AD DA"],
    "start too short": ["ME", "FRIENDS", "HashTa", "& 91 AD DA"],
    "the other trainer's start": ["ME", "FRIENDS", "CyrillJ"],
    "start of nobody": ["ME", "FRIENDS", "HashTig"],
    "one letter wrong (2026-11-22)": ["3:20", "ME", "• + 1 100%", "SOCIAL", "FRIENDS", "613", "HashTagi Jay",
                                      "& 91 AD Dik"],
    "two letters wrong": ["ME", "FRIENDS", "HashTigi Jay"],
}


SAME = {  # base.same_pokemon: two who() reads
    "same": ((639, 94, 0.84, 0.31), (639, 94, 0.84, 0.31)),
    "dropped digit, size unread": ((63, 94, None, None), (639, 94, None, None)),
    "other CP, size unread": ((629, 94, None, None), (639, 94, None, None)),
    "digit misread, all else agrees": ((629, 94, 0.84, 0.31), (639, 94, 0.84, 0.31)),
    "other HP": ((639, 94, 0.84, 0.31), (639, 95, 0.84, 0.31)),
    "other height": ((639, 94, 0.84, 0.31), (639, 94, 0.84, 0.32)),
}


# boxes over any screen (popups.py): real OCR where there is one, and screens that must not count as a box
POPUPS = {
    "trade expired, Pixel over the Pokémon screens (2026-11-07)": [
        (0.064, 0.038, 0.079, 0.013, "7:06"), (0.34, 0.425, 0.325, 0.022, "Trade expired."),
        (0.256, 0.481, 0.488, 0.022, "This trade was canceled."), (0.463, 0.562, 0.074, 0.02, "OK")],
    "trade expired, iPhone, OK not read": texts((0.45, "This trade with TrainerOne has expired.")),
    "out of range": texts((0.45, "TrainerTwo is out of range for trading."), (0.55, "OK")),
    "out of range on two lines, OK not read (Pixel, 2026-12-27)": [
        (0.064, 0.0382, 0.0739, 0.0157, "2:37"), (0.1866, 0.4343, 0.6316, 0.0271, "TrainerTwo is out of range for"),
        (0.4165, 0.4625, 0.1625, 0.0284, "trading.")],
    "trading service down, a box on two lines, OK not read (Pixel, 2026-12-17)": [
        (0.235, 0.438, 0.53, 0.018, "Trading service temporarily"),
        (0.235, 0.465, 0.53, 0.025, "unavailable. Try again later.")],
    "trading service down, a toast on one line: no OK": texts(
        (0.503, "Trading service temporarily unavailable. Try again later.")),
    "trading service down": texts((0.45, "Trading service temporarily unavailable"), (0.55, "OK")),
    "manage favorite": texts((0.3, "Manage Favorite Search"), (0.5, "Edit")),
    "exit": texts((0.45, "Do you want to exit Pokémon GO?"), (0.55, "CANCEL"), (0.6, "YES")),
    "evolve": texts((0.45, "Do you want to evolve Eevee?"), (0.55, "YES"), (0.6, "NO")),
    "friend card": texts((0.4, "You and Bob and you became Great Friends!"), (0.6, "SHARE")),
    "friend card with a lucky egg": texts((0.56, "Great Friends!"), (0.6, "3 NEW BONUSES UNLOCKED!"),
                                          (0.835, "USE LUCKY EGG")),
    "friend card still sliding up (2026-12-17)": texts((0.56, "Great Friends!"), (0.6, "3 NEW BONUSES UNLOCKED!"),
                                                       (0.965, "USE LUCKY EGG")),
    "passenger": texts((0.4, "You're going too fast!"), (0.6, "I'M APASSENGER")),
    "weekly invite": texts((0.2, "Weekly Challenge"), (0.7, "ACCEPT"), (0.8, "MAYBE LATER")),
    "weekly progress": texts((0.2, "Weekly Challenge"), (0.8, "LET'S GO!")),
    "party done": texts((0.2, "Party Challenge"), (0.8, "CLAIM REWARD")),
    "party pick, countdown glued on (Pixel, 2026-11-07)": [
        box(.3, .11, "PARTY CHALLENGE"), box(.1, .19, "Choose a Party Challenge and complete it with"),
        box(.2, .21, "your party to earn a reward!"), box(.2, .31, "Make 25 Nice Throws"), box(.3, .90, "58  START")],
    "party pick, countdown done": texts((0.19, "Choose a Party Challenge and complete it with"), (0.31, "Walk 3 km"),
                                        (0.90, "START")),
    "party rejoin, Pixel after an account switch (2026-11-14)": texts(
        (0.04, "6:41"), (0.40, "Continue Party Play?"), (0.45, "You can rejoin your party and continue your"),
        (0.48, "Party Challenge."), (0.60, "REJOIN PARTY"), (0.68, "LEAVE PARTY")),
    "party leave, Pixel (2026-11-14)": texts(
        (0.04, "6:42"), (0.42, "Are you sure you want to leave"), (0.45, "your party?"),
        (0.50, "If you leave, your party will disband."), (0.53, "You will lose challenge progress and"),
        (0.56, "unclaimed rewards."), (0.63, "YES"), (0.70, "NO")),
    "party ended": texts((0.4, "The party has ended"), (0.6, "OK")),
    "party summary": texts((0.4, "Total km explored"), (0.5, "12.3")),
    "rocket radar": texts((0.4, "Rocket Radar"), (0.8, "EQUIP")),
    "friend page": texts((0.1, "TrainerOne"), (0.5, "SEND GIFT"), (0.55, "LOCAL"), (0.56, "TRADE")),
    "list": texts((0.12, "Q Search"), (0.3, "CP 120"), (0.3, "CP 431"), (0.3, "CP 99"), (0.9, "TAGS"), (0.9, "EGGS")),
    "rename OK": texts((0.3, "Set Nickname"), (0.6, "OK")),
    "evolve, no NO read": texts((0.45, "Do you want to evolve Eevee?"), (0.55, "YES")),
    "trade warning YES": texts((0.4, "Are you sure you want to trade?"), (0.6, "YES"), (0.65, "NO")),
}

# whole screens of one script that every other script can leave (pages.py), and ones that must not count as one
PAGES = {
    "trade: cancel this trade?": texts((0.45, "Do you want to cancel this trade?"), (0.55, "YES"), (0.6, "NO")),
    "trade: are you sure?": texts((0.4, "Are you sure you want to trade?"), (0.6, "YES"), (0.65, "NO")),
    "trade: confirm": [box(.1, .5, "CONFIRM"), box(.4, .56, "12 km")],
    "trade: confirm, CANCEL up": [box(.1, .5, "CANCEL"), box(.4, .56, "12 km")],
    "trade: sort menu": texts((0.6, "RECENT"), (0.65, "COMBAT POWER")),
    "trade: lobby": texts((0.1, "TrainerOne"), (0.2, "ME LV. 50"), (0.5, "Waiting for TrainerOne to select")),
    "trade: Pokémon list": texts((0.08, "POKÉMON"), (0.2, "SPECIAL TRADES REMAINING: 1")),
    "trade: Pokémon list, 2 results": texts((0.08, "POKÉMON"), (0.12, "Q(2)"), (0.16, "< Q !4*&!3*&!#&!favorite&!shiny"),
        (0.4, "CP 147"), (0.41, "CP618")),
    "trade: Pokémon list, no results, the count's icon read 'a'": texts((0.08, "POKÉMON"), (0.115, "a (0)"),
        (0.16, "Q !4*&!3*&!#&!favorite&!shiny&!lucky")),
    "trade: picked": texts((0.3, "CP 434 > "), (0.9, "NEXT")),
    "trade: result": texts((0.6, "STARDUST"), (0.65, "POWER UP")),
    "a friend's Remote Trade finished": texts((0.33, "TrainerOne completed the"), (0.37, "Lucky Remote Trade!")),
    "a friend's Remote Trade finished, Lucky misread": texts((0.34, "TrainerOne completed the"), (0.37, "Lucky emor")),
    "the trade's animation (waits, no tap)": texts((0.64, "TrainerOne sent over Pikachu.")),
    "gift: gift list": texts((0.1, "Which gift would you like to send?")),
    "gift: preview": texts((0.8, "ADD STICKER"), (0.9, "SEND")),
    "gift: gift box": texts((0.3, "Greetings fro.."), (0.8, "OPEN")),
    "gift: gift box, OPEN read 'OPENI'": texts((0.3, "Greetings from"), (0.6, "TrainerOne"), (0.8, "OPENI")),
    "gift: Lucky Trade request": texts((0.4, "Review Lucky Trade request")),
    "gift: raid": texts((0.7, "REMOTE RAID PASS"), (0.85, "BATTLE")),
    "gift: sort menu": [box(.2, .6, "OCAN RECEIVE A GIFT"), box(.2, .7, "FRIENDSHIP LEVEL")],
    "gift: friendship meter": [box(.3, .3, "GREAT FRIEND"), box(.3, .5, "TrainerTwo")],
    "gymfeed: sort menu": texts((0.6, "DEFENDING"), (0.65, "NAME"), (0.7, "RECENT")),
    "gymfeed: badge": texts((0.5, "Time defending"), (0.6, "Total gym activity")),
    "gymfeed: badge list": texts((0.08, "GYM BADGES")),
    "gymfeed: badge list under the GPS banner": [(x, y + d, .2, .02, s) for y in (.29, .47, .66, .84)
        for x, d, s in ((.07, 0, "Mission Creek"), (.39, 0, "Saint by the"), (.71, .02, "Mission Rock"))],
    "a 3x3 name grid, no GPS banner": [(x, y, .2, .02, "Mission Creek") for y in (.29, .47, .66) for x in (.07, .39, .71)],
    "a 3x3 name grid under the GPS banner, with CP labels": [(x, y, .2, .02, s) for y in (.29, .47, .66)
        for x in (.07, .39, .71) for s in ("Pikachu", "CP 120")],
    "gymfeed: defender": texts((0.15, "Od 3h 7m"), (0.5, "Chansey")),
    "tag list (a gym's CP labels, and a search bar)": [box(.1, .09, "PvpC"), box(.1, .18, "Q Search"),
        box(.1, .25, "CP 43"), box(.4, .25, "CP42"), box(.7, .25, "CP40"), box(.1, .41, "CP 38")],
    "storage list": texts((0.12, "Q Search"), (0.3, "CP 120"), (0.3, "CP 431"), (0.9, "TAGS"), (0.9, "EGGS")),
    "friend page": texts((0.1, "TrainerOne"), (0.5, "SEND GIFT"), (0.55, "LOCAL"), (0.56, "TRADE")),
    "map": texts((0.04, "7:06")),
}


# the friend list's top (Pixel, 2026-11-14; names made up): a local trade request, and Remote Trade ones never taken
def friend_rows(*rows):
    head = [box(.09, .227, "OFFLINE"), box(.29, .227, "ADD FRIEND"), box(.55, .227, "SEARCH"), box(.79, .227, "INVITE")]
    return head + [b for r in rows for b in r]


LOCAL_REQ = [box(.286, .314, "TrainerOne"), box(.286, .355, "Trainer One wants to Trade"), box(.285, .375, "with you.")]
REQUESTS = {
    "local request": friend_rows(LOCAL_REQ, [box(.281, .461, "TrainerTwo")]),
    "local request, name line missed": friend_rows(LOCAL_REQ[1:]),
    "remote request only": friend_rows([box(.286, .314, "TrainerTwo"), box(.286, .355, "TrainerTwo sent you a Lucky"),
                                        box(.286, .375, "Remote Trade request.")]),
    "remote countdown on top, local under it": friend_rows(
        [box(.286, .314, "TrainerTwo"), box(.286, .345, "Remote Trade"), box(.75, .316, "46:04:14")],
        [(x, y + .15, w, h, s) for x, y, w, h, s in LOCAL_REQ]),
    "plain list": friend_rows([box(.286, .314, "TrainerTwo"), box(.73, .316, "2+ days ago"),
                               box(.44, .36, "TrainerTwo sent you a Gift!")]),
}


# a friend page's top: the name, the nickname under it, the buddy and Lucky Friend lines (Pixel 2026-11-30; names made up)
FRIEND_TOPS = {
    "nickname in quotes": [box(.049, .092, "TrainerOne"), box(.043, .114, '"ZoneA"')],
    "nickname, quotes lost": [box(.049, .092, "TrainerOne221301"), box(.043, .114, "ZoneA")],
    "nickname, quote read as i": [box(.049, .092, "TrainerOne"), box(.043, .114, "iZoneA")],
    "nickname, lowercase start kept": [box(.049, .092, "TrainerOne"), box(.043, .114, "iphone")],
    "no nickname, a buddy": [box(.049, .092, "TrainerOne"), box(.049, .12, "& Mew")],
    "no nickname, Lucky Friend": [box(.049, .092, "TrainerOne"), box(.044, .12, ".. Lucky Friend")],
    "name not drawn yet": [box(.079, .121, "ZoneA"), box(.049, .148, "& Mew"), box(.044, .175, ".. Lucky Friend")],
}


STALE_BARS = {  # the row under the friend list's tabs, searching for TrainerOne
    "a search, its X apart": [box(.1, .225, "giftable&interactable&"), box(.84, .225, "X")],
    "a search read as one word with its X": [box(.1, .225, "giftable&!?&!$&!OPEN&interactable&!EGG&cgk")],
    "the name looked for": [box(.1, .225, "TrainerOne&"), box(.84, .225, "X")],
    "the ME tab's badge row": [box(.1, .2, "& 96 AD")],
    "the ME tab's badge row, a number": [box(.1, .2, "& 100")],
    "the box, empty": [box(.1, .225, "TRAINER NICKNAME"), box(.84, .225, "X")],
}


def stale(ts):
    hit = trade.stale_search(SimpleNamespace(friend="TrainerOne", find=lambda f: [t for t in ts if f(t)]))
    return hit and hit[4]


def friend_top(ts):
    gift.texts = ts
    return [gift.page_name(), gift.page_nickname()[0]]


BANNER_UP = ["gymfeed: badge list under the GPS banner",
             "a 3x3 name grid under the GPS banner, with CP labels"]  # PAGES keys read as if the red GPS banner were up (ocr_once drops it, ui.gps_banner says so)


def page(ts):
    ui._banner.up = any(ts is PAGES[k] for k in BANNER_UP)
    got = pages.which(ts)
    ui._banner.up = False
    return got and [got[0], got[1] and [round(got[1][0], 3), round(got[1][1], 3)]]


def popup(ts):
    got = popups.which(ts)
    return got and [got[0], round(got[1][0], 3), round(got[1][1], 3)]


def preview(ts, title):
    gift.texts = ts
    return gift.preview_ok(title)


def answer(fn, *a):
    try:
        return fn(*a)
    except Exception as e:
        return f"raises {type(e).__name__}"


ROWS = ["• Transfer", "Transter", "• Transfes", "• Spot Transfer", "Transferl", "Tronster", "GIV", "IVC", "Remote Trade", "L Remote Trade", "Cp Remote Trade", "C Remote Trade", "Evo"]  # asked: Transfer, GIV, Remote Trade


def row_name(s):
    base.ASKED.clear()
    base.ASKED.update({"TRANSFER", "GIV", "REMOTE TRADE"})
    try:
        return base.row_name(s)
    finally:
        base.ASKED.clear()


def chips_page(*extra):
    """a detail page's middle (Mankey CP518, 2026-11-13): HP line, tags, weight row"""
    return [box(.43, .488, "72 / 72 HP"), box(.14, .598, "17.47kg"), box(.73, .598, "0.41m"), *extra]


DETAILS = {  # ui.detail_info's CP: the top of a detail page (made-up numbers)
    "plain": [box(.4, .08, "CP2709"), box(.4, .51, "151 / 151 HP")],
    "small c": [box(.4, .08, "cP1426"), box(.4, .51, "151 / 151 HP")],
    "a shiny's sparkle in front": [box(.4, .08, "*CP1234"), box(.4, .51, "151 / 151 HP")],
    "a shiny's sparkle after, maybe a lost digit": [box(.4, .08, "CP573*"), box(.4, .51, "151 / 151 HP")],
    "battery is no CP": [box(.8, .06, "P 0100%"), box(.4, .51, "151 / 151 HP")],
    "lucky sparkles hide the C": [box(.4, .08, "P2709"), box(.4, .51, "151 / 151 HP")],
    "P low on the page is no CP": [box(.4, .6, "P2709"), box(.4, .51, "151 / 151 HP")],
    "P at the side is no CP": [box(.05, .08, "P2709"), box(.4, .51, "151 / 151 HP")],
    "no CP": [box(.4, .51, "151 / 151 HP")],
}


CHIPS = {
    "one tag": chips_page(box(.46, .524, "IVC")),
    "Fighting icon read as O": chips_page(box(.46, .524, "IVC"), box(.49, .591, "O")),
    "two tag rows": chips_page(box(.4, .524, "Remote Trade"), box(.6, .524, "RT"), box(.46, .56, "GIV")),
    "Remote Trade's icon as a letter": chips_page(box(.46, .524, "c Remote Trade")),
    "no tags": chips_page(),
}


DISTANCES = ["4.125.4 km", "4,125.4 km", "2,981.5 km", "2,981,5 km", "125.4 km", "87.3 km", "38533 km", "1,234 km", "no number"]


_DUST = [(0.143, 0.642, 0.267, 0.03, "123,456"), (0.212, 0.674, 0.158, 0.014, "STARDUST")]
CANDY_ROWS = {  # the detail page's candy rows, at the Pixel's heights (a Dratini page, 2026-11-15; numbers made up)
    "mega wrapped": _DUST + [
        (0.645, 0.649, 0.123, 0.02, "2,814"), (0.596, 0.674, 0.232, 0.013, "DRATINI CANDY"),
        (0.246, 0.724, 0.084, 0.02, "539"), (0.158, 0.751, 0.271, 0.013, "DRATINI CANDY XL"),
        (0.665, 0.724, 0.084, 0.02, "359"), (0.576, 0.751, 0.266, 0.013, "DRAGONITE MEGA"),
        (0.65, 0.766, 0.118, 0.012, "ENERGY")],
    "mega one line, X form": _DUST + [
        (0.645, 0.649, 0.123, 0.02, "88"), (0.596, 0.674, 0.232, 0.013, "CHARMANDER CANDY"),
        (0.246, 0.724, 0.084, 0.02, "12"), (0.158, 0.751, 0.271, 0.013, "CHARMANDER CANDY XL"),
        (0.665, 0.724, 0.084, 0.02, "1,200"), (0.576, 0.751, 0.266, 0.013, "CHARIZARD MEGA ENERGY X")],
    "no mega": _DUST + [
        (0.645, 0.649, 0.123, 0.02, "47"), (0.596, 0.674, 0.232, 0.013, "WEEDLE CANDY"),
        (0.246, 0.724, 0.084, 0.02, "3"), (0.158, 0.751, 0.271, 0.013, "WEEDLE CANDY XL")],
    "energy number missing": _DUST + [
        (0.645, 0.649, 0.123, 0.02, "2,814"), (0.596, 0.674, 0.232, 0.013, "DRATINI CANDY"),
        (0.576, 0.751, 0.266, 0.013, "DRAGONITE MEGA"), (0.65, 0.766, 0.118, 0.012, "ENERGY")],
    "primal": _DUST + [
        (0.645, 0.649, 0.123, 0.02, "300"), (0.596, 0.674, 0.232, 0.013, "KYOGRE CANDY"),
        (0.246, 0.724, 0.084, 0.02, "20"), (0.158, 0.751, 0.271, 0.013, "KYOGRE CANDY XL"),
        (0.665, 0.724, 0.084, 0.02, "400"), (0.576, 0.751, 0.266, 0.013, "KYOGRE PRIMAL"),
        (0.65, 0.766, 0.118, 0.012, "ENERGY")],
    "candy icon read as a dot": [  # a Minior page off the Pixel, 2026-11-27: cleantrades passed it
        (0.078, 0.655, 0.267, 0.026, "12,785,917"), (0.148, 0.683, 0.163, 0.014, "STARDUST"),
        (0.438, 0.656, 0.138, 0.02, "• 144"), (0.424, 0.681, 0.227, 0.016, "MINIOR CANDY"),
        (0.808, 0.658, 0.059, 0.018, "• 11"), (0.704, 0.683, 0.271, 0.013, "MINIOR CANDY XL")],
    "candy label not read": [  # Swablu's page after its power-up, Pixel 2026-12-24: only the Stardust counts there
        (0.142, 0.645, 0.263, 0.028, "12,552,692"), (0.212, 0.674, 0.158, 0.014, "STARDUST"),
        (0.227, 0.724, 0.123, 0.02, "2,855"), (0.635, 0.647, 0.128, 0.02, "9,817"),
        (0.645, 0.724, 0.118, 0.022, "9,110"), (0.537, 0.751, 0.34, 0.011, "ALTARIA MEGA ENERGY")],
    "X and Y, name over MEGA ENERGY": [  # a Charizard page off the Pixel, 2026-11-27: neither energy read
        (0.058, 0.735, 0.258, 0.025, "12,746,517"), (0.123, 0.763, 0.163, 0.015, "STARDUST"),
        (0.424, 0.737, 0.138, 0.022, "1,900"), (0.394, 0.764, 0.217, 0.011, "CHARMANDER"),
        (0.448, 0.777, 0.109, 0.014, "CANDY"), (0.749, 0.737, 0.089, 0.02, "626"),
        (0.69, 0.764, 0.212, 0.011, "CHARMANDER"), (0.719, 0.777, 0.153, 0.014, "CANDY XL"),
        (0.29, 0.809, 0.121, 0.022, "2,071"), (0.266, 0.836, 0.172, 0.011, "CHARIZARD"),
        (0.236, 0.849, 0.236, 0.013, "MEGA ENERGY X"), (0.586, 0.809, 0.118, 0.022, "1,234"),
        (0.557, 0.836, 0.177, 0.011, "CHARIZARD"), (0.532, 0.849, 0.236, 0.013, "MEGA ENERGY Y")],
}


# ui.is_word: a button or label word read with the misreads seen in runs, and near words it must not take
WORDS = [("QSearch", "SEARCH"), ("Q SEARCH", "SEARCH"), ("9 Search", "SEARCH"), ("SEND GIFTI", "SEND GIFT"),
         ("CANCE1", "CANCEL"), ("CANCFL", "CANCEL"), ("0K", "OK"), ("LET'S GO!", "LETS GO"), ("LETSGO", "LETS GO"),
         ("DISMSS", "DISMISS"), ("CLA|M REWARD", "CLAIM REWARD"), ("Transfer.", "TRANSFER"), ("STARDUST", "STARDUST"),
         ("STARDUST 1234", "STARDUST"), ("CANCEL 2", "CANCEL"), ("СANCEL", "CANCEL"), ("GYM BADGE", "GYM BADGES"),
         ("OKI", "OK"), ("NOT", "NO"), ("NO", "NOT NOW"), ("CANDY XL", "CANDY"), ("CANDY", "CANDY XL"),
         ("WEIGHT", "HEIGHT"), ("HEIGHT", "WEIGHT"), ("REWARDS", "CLAIM REWARD"), ("SENT", "SEND"), ("XXL", "XL"),
         ("CONFIRM", "CANCEL"), ("TRANSFER POKEMON", "TRANSFER"), ("POWER UP", "POWER UPS"), ("MEGA", "MEGA EVOLVE"),
         ("", "OK"), ("12", "OK"), ("10K", "OK"), ("100K", "OK"), ("OK!", "OK"), ("TRADED", "TRADE"),
         ("FAVORITES", "FAVORITE"), ("CLOSED", "CLOSE"), ("RESEARCH", "SEARCH"), ("MEIGHT", "HEIGHT"),
         ("MEIGHT", "WEIGHT"), ("HEIGHTI", "HEIGHT"), ("EGGSI", "EGGS"), ("POWER OP", "POWER UP"),
         ("CLAIM REWAR", "CLAIM REWARD"), ("ADD FRIENDI", "ADD FRIEND"), ("STARDOST", "STARDUST"),
         ("CLAIM REWARDS!", "CLAIM REWARD"), ("CLAIM REWARD", "CLAIM REWARDS"), ("WATER", "LATER"),
         ("Q 4,5,6&favorite", "FAVORITE"), ("1 POKÉMONI", "POKMON"), ("GYMS & BAIDS", "GYMS RAIDS")]


def answers():
    out = {}
    out["pagefacts.mega_energy"] = {k: answer(pagefacts.mega_energy, ts) for k, ts in CANDY_ROWS.items()}
    out["pagefacts.candy_xl"] = {k: answer(pagefacts.candy_xl, ts) for k, ts in CANDY_ROWS.items()}
    out["taps.owned"] = {k: answer(taps.owned, ts) for k, ts in CANDY_ROWS.items()}
    out["taps.dust_owned"] = {k: answer(taps.dust_owned, ts) for k, ts in CANDY_ROWS.items()}
    out["ui.is_nidoran"] = {t: answer(ui.is_nidoran, t) for t in  # (a candy row's sign, Pixel 2026-12-31)
                            ("Nidoran", "NIDORAN&'", "NIDORANo", "NIDORAN ?", "NIDORINA", "NIDORINO", "")}
    out["base.candy"] = {k: answer(base.candy, ts) for k, ts in CANDY_ROWS.items()}
    for name, fn in PAIRED.items():
        out[name] = {f"{g}\t{q}": answer(fn, g, q) for g, q in PAIRS}
    for name, fn in SINGLE.items():
        out[name] = {s: answer(fn, s) for s in ONE}
    for name, fn in NAMED.items():
        out[name] = {f"{g}\t{w}": answer(fn, g, w) for g, w in NAMES}
    for name, fn in COUNTERS.items():
        out[name] = {k: answer(fn, ts) for k, ts in COUNTS.items()}
    for name, fn in DIALOGS.items():
        out[name] = {k: answer(fn, ts) for k, ts in RENAMES.items()}
    out["mega.sheet"] = {k: answer(lambda ts: (lambda r: r and {x: r[x] for x in ("done_today", "mega_now", "level",
                                                                                 "more", "cost")} | {"button": bool(r["button"])})(mega.sheet(ts)), ts)
                         for k, ts in SHEETS.items()}
    out["ui.tiles"] = {k: answer(lambda ts: [t[:2] for t in ui.tiles(ts)], ts) for k, ts in LISTS.items()}
    out["search.grid_tiles"] = {k: answer(places, v) for k, v in GRIDS.items()}
    out["home.count_of"] = {k: answer(home.count_of, v) for k, v in STORAGE_COUNTS.items()}
    out["pagefacts.caught_read"] = {k: answer(pagefacts.caught_read, v) for k, v in CAUGHT_READ.items()}
    out["tagsheet.same_at_top"] = {k: answer(tagsheet.same_at_top, *v) for k, v in AT_TOP.items()}
    out["tagsheet.sheet_count"] = {k: answer(tagsheet.sheet_count, [(0.1 + i * 0.2, 0.08, 0.15, 0.02, t) for i, t in
                                                                    enumerate(v)]) for k, v in SHEET_TITLES.items()}
    out["home.top_hit"] = {k: home.top_hit([(0.1, 0.2, 0.2, 0.02, "Top Hit"), (0.1, 0.25, 0.3, 0.02, v)])
                           for k, v in TOP_HITS.items()}
    out["home.clipped_names"] = {k: home.clipped_names([(0, 0.1, 0, 0, t) for t in v], 0.3) for k, v in NAME_READS.items()}
    out["base.same_pokemon"] = {k: answer(base.same_pokemon, *v) for k, v in SAME.items()}
    out["ui.is_word"] = {f"{g}\t{w}": answer(ui.is_word, g, w) for g, w in WORDS}
    out["ui.classify"] = {k: answer(ui.classify, ts) for k, ts in SCREENS.items()}
    out["ui.search_text"] = {k: answer(ui.search_text, t) for k, t in BARS.items()}
    out["search.bar_read line"] = {k: answer(search.bar_read, ts) for k, ts in BAR_LINES.items()}
    out["ui.main_menu"] = {k: answer(ui.main_menu, ts) for k, ts in MENUS.items()}
    out["base.screen_changed"] = {k: answer(base.screen_changed, *v) for k, v in CHANGES.items()}
    out["mega.ask_cost"] ={k: answer(mega.ask_cost, ts) for k, ts in ASKS.items()}
    out["ui.gift_banner"] = {k: answer(ui.gift_banner, ts) for k, ts in BANNERS.items()}
    out["ui.profile_tabs"] = {k: answer(ui.profile_tabs, ts) for k, ts in BANNERS.items()}
    out["base.row_name"] = {s: answer(row_name, s) for s in ROWS}
    out["popups.which"] = {k: answer(popup, ts) for k, ts in POPUPS.items()}
    out["pages.which"] = {k: answer(page, ts) for k, ts in PAGES.items()}
    out["pages.trade_request"] = {k: answer(pages.trade_request, ts) for k, ts in REQUESTS.items()}
    out["ui.detail_info cp"] = {k: answer(lambda ts: ui.detail_info(ts)["cp"], ts) for k, ts in DETAILS.items()}
    out["ui.star_by_cp"] = {k: answer(ui.star_by_cp, ts) for k, ts in DETAILS.items()}
    out["tagsheet.tag_chips"] = {k: answer(tagsheet.tag_chips, ts) for k, ts in CHIPS.items()}
    out["mega.form_of"] = {n: answer(mega.form_of, n) for n in NICKS}
    out["trade.km"] = {s: answer(lambda s: trade.km(SimpleNamespace(texts=[box(.4, .56, s)])), s) for s in DISTANCES}
    out["mega.badge"] = {k: answer(lambda ts: (lambda b: b and b[4])(mega.badge(ts)), ts) for k, ts in BADGES.items()}
    for gift.IN_STATE in (True, False):
        out["gift.ours" + (", --in-state" if gift.IN_STATE else "")] = {f"{t} | {c}": answer(gift.ours, t, c) for t, c in GIFTS}
    out["gift.preview_ok"] = {k: answer(preview, ts, k.split("\t")[1]) for k, ts in PREVIEWS.items()}
    out["gift.page_name, page_nickname"] = {k: answer(friend_top, ts) for k, ts in FRIEND_TOPS.items()}
    out["trade.known_empty"] = {k: answer(trade.known_empty, *v) for k, v in EMPTY_IN.items()}
    out["trade.stale_search"] = {k: answer(stale, ts) for k, ts in STALE_BARS.items()}
    out["gift.ends_query"] = {f"{g}\t{q}": answer(lambda g, q: gift.ends_query(gift.box_end(box(.1, .2, g)), q), g, q)
                              for g, q in BOX_ENDS}
    out["gift.full_box"] = {f"{g}\t{q}": answer(lambda g, q: gift.full_box((.079, .207, .828, .025, g), q), g, q)
                            for g, q in BOX_FULL}
    gift.texts = []
    for b in BUTTONS:
        gift.texts = [box(.55, .227, b)]
        out.setdefault("gift.search_button", {})[b] = answer(lambda: bool(gift.search_button()))
    out["gift.leftover"] = {f"{t}\t{old}": answer(lambda t, q, old: gift.leftover(gift.box_end(box(.1, .2, t)), q, old), t, q, old)
                            for t, q, old in BOX_LEFT}
    out["gift.short_count"] = {f"{n} of {left}": answer(gift.short_count, n, left)
                               for n, left in ((5, 50), (4, 45), (2, 23), (1, 21), (45, 45), (27, 27), (0, 1), (3, 5))}
    out["gift.whole"] = {f"{g}\t{q}": answer(lambda g, q: gift.whole(box(.1, .2, g), q), g, q)
                         for g, q in BOX_ENDS + [("&", "giftable&UK:Spain:Germany&"), ("& X", "giftable&UK:Spain:Germany&")]}
    return json.loads(json.dumps(out))  # (tuples -> lists, as the file has them)


def main(a):
    now = answers()
    if a == ["--record"]:
        with open(GOLD, "w") as f:
            json.dump(now, f, indent=1, ensure_ascii=False, sort_keys=True)
            f.write("\n")
        print(f"recorded {sum(map(len, now.values()))} answers from {len(now)} readers -> {GOLD}")
        return 0
    if a:
        sys.exit(__doc__)
    gold = json.load(open(GOLD))
    bad = 0
    for reader in sorted(set(gold) | set(now)):
        if reader not in now or reader not in gold:
            print(f"{reader}: {'gone' if reader not in now else 'new'} (run --record if that's meant)")
            bad += 1
            continue
        for case in sorted(set(gold[reader]) | set(now[reader])):
            g, n = gold[reader].get(case, "(no case)"), now[reader].get(case, "(no case)")
            if g != n:
                print(f"{reader}  {case!r}: was {g!r}, now {n!r}")
                bad += 1
    total = sum(map(len, gold.values()))
    print(f"{bad} changed of {total} answers" if bad else f"all {total} answers the same")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
