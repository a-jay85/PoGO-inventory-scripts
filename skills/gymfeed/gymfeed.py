#!/usr/bin/env python3
"""Feed berries to the Pokémon in the gyms you're defending, from the gym badge list.

  POGO_PHONE=android python3 gymfeed.py [--limit N] [--gold]   the Android phone
  python3 gymfeed.py [--limit N] [--gold]                      the iPhone

--gold is for tests (the user, 2026-11-30): gold badges are fed too, so a phone test runs when every gym of yours is
gold. It leaves the timer as it is.

- Profile (ME tab), down to GYM BADGES, LIST. Sorts the badges by Defending (shield, arrow down): the gyms you're
  in come first. The list forgets its sort each time it opens, so it sorts every time.
- Opens the first badge that isn't gold and wasn't done this run. A gold badge has no meter under it and a gold
  frame. Only badges with the small defender bubble at their top left count: the first one without it ends the
  run (the sort puts the gyms you're in first). A first page with no bubble at all ends it with no scroll (looked at
  again for up to 2 s first, so a bubble still drawing isn't missed).
- Taps TIME DEFENDING on the badge to go into the gym. A badge with no TIME DEFENDING: none of yours left in a gym,
  so the run ends. A gym with a raid on is skipped: the tap shows a message ('Raid in progress! ...') for a few
  seconds, which it reads for while it waits for the gym view, and the next run is 45 min away (a raid's length).
- Opens one Pokémon with a tap in the gym view, feeds it, then flicks left from the shield at the top middle of its
  page to the next one, and on, until the first comes back: the pages go round, so that counts the gym exactly
  (backlog #14). Only a quick flick moves (120 ms, let go while moving); a slow drag never did. iPhone only for now:
  the Pixel's shield spot isn't measured.
- If no flick moves (3 tries) or the page goes away, it goes back to the gym view and taps for the rest: each
  Pokémon, right-most first, lower if nothing new opens (a back-row one shows only a bit).
  On its page, a heart less than 1/3 full (GOLDEN_UNDER, by the height of its pink) gets one Golden Razz first (the
  user, 2026-12-22). Then it feeds the first of FEEDABLE the bag can spare (Razz, Nanab, Pinap, each down to a floor;
  never Silver Pinap). The berry fed last stays picked on the next Pokémon, so the berry menu only opens when the one
  floating is another kind, or a bag count isn't known yet (the user, 2026-12-31). It taps the floating berry each time it floats again (2.6-3.6 s after a tap) until it stays gone for 2 s (full for now: the
  game takes 10 per Pokémon per 30 min; a picture is kept), then the round X back to the gym view. No berry to spare: the run ends. It looks again right before each
  tap: a tap with no berry there hits the faint Pokémon behind and jumps to its page. If the page did change, feeding
  stops (a picture is kept) and that one gets its turn later.
- The CP labels undercount a gym (one in the back row may have none), so after the taps, while fewer than 6 are seen,
  it taps around each heart (or label) for the rest: just under it, to its sides, on it. A hidden one often shows only
  its face between two in front. A spot that already opened one is skipped. Swipes on the Pokémon's body never moved
  to another one and once left the page (backlog #14).
- Back to the badge list, sorted again, the next badge. It ends after N berries (--limit, default 100) or when no
  gym is left.

A berry counts when it's tapped while floating. Whether one floats is read from its colours, not from the number
beside it: that number is how many berries the Pokémon got since it went into the gym (the user, 2026-11-08). The
bag counts come from the berry menu. Log in runs/<time>-<phone>/log.txt.

First it reads the trainer off the profile. The game takes 10 berries per Pokémon per 30 min from each trainer, and
either account can be on either phone, so the wait goes by the account: a run the timer started less than 29 min
after the account's last berry (on any phone) feeds nothing and sets its timer to then (the user, 2026-12-07: the
iPhone fed 6 min after the Pixel, same account, and found all 6 full).

At the end of a run that wasn't stopped, it tells the shared timer (skills/shared/timer.py) whether any gym is left
to feed, on the timer of the phone it ran on (gymfeed-pixel or gymfeed-iphone): "on" (a gym of yours that isn't
gold: fed, full, or a raid on: next run 29 min after the account's last berry, or 30-32 min from now if that's past;
a raid, 45 min at the soonest) or "off" (every badge gold, or none of yours in a gym). A gym that didn't open leaves
the timer as it is. A berry fed also pushes the other phone's timer to the same time, if that phone's last run read
the same account, even after a stop.

A run that hit --limit or ran out of spare berries also says "on". The timer only turns back on through a run that
finds a gym: switching accounts doesn't. The berry menu was measured on the Pixel only.
"""
import argparse, os, re, sys, time
from difflib import SequenceMatcher

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import ui
import base
from base import Stop, log, keep_capture
import home, session, pages, popups, timer

PHONE = "android" if ui.ANDROID else "iphone"
SORT_BUTTON = (0.85, 0.93)  # the badge list's sort button, bottom right; its menu's X sits in the same spot
BERRY = (0.5, 0.80)  # the floating berry on a gym Pokémon's page
BERRY_MENU = (0.12, 0.90)  # the round berry button at its lower left: opens the BERRIES menu (Pixel, 2026-10-28)
OFF_MENU = (0.5, 0.30)  # a tap above the BERRIES menu shuts it with nothing picked
# the berries fed, in this order, and how many of each to leave in the bag. Silver Pinap: never. Golden Razz: only the
# one a low heart gets first (GOLDEN).
FEEDABLE = {"RAZZ": 1, "NANAB": 1, "PINAP": 30}
GOLDEN = {"GOLDEN": 0}  # the kind a low heart gets first, down to its last one
GOLDEN_UNDER = 1 / 3  # a heart filled less than this (the pink's height) gets one Golden Razz first
HEART_BOX = (0.3, 0.2, 0.7, 0.6)  # where the big heart sits on a gym Pokémon's page: middle 0.46-0.47 across, top 0.31-
# 0.46 down, by the Pokémon's height (505 saved pages, both phones, 2026-11 to 12-22: found on 502)
HEART_W = (40, 75)  # its width at 406 px wide: 53-55
# how far below its CP label to tap a Pokémon in the gym view. A back-row one shows only a bit between the ones in
# front: the Dragonite behind a Blissey opened at 0.125, not at 0.08 (2026-10-28)
TAP_DROPS = (0.08, 0.125, 0.165)  # under a CP label
# under a heart's bottom: 0.045 opened each of 6 every time, 3 rounds (Oracle Park, iPhone, 2026-11-23). 0.06 missed
# Jigglypuff (small, in front); 0.02 opened the one behind
HEART_DROPS = (0.045, 0.03, 0.065)
HEART_PX = (80, 1200)  # a heart's size in pixels, on the capture made 406 px wide
BERRY_WAIT = 1.1  # seconds from a berry tap to the look before the next. The screenshot must come about 2 s after the
# tap: at 1.3 s the number still showed on a full Pokémon, then the next tap hit no berry and jumped (2026-11-06)
LIMIT = 100
PROFILE_DRAG_LOW = 0.65  # the low end of a profile scroll. A friend level card can come up over the profile between a
# look and the drag, and its USE LUCKY EGG sits at 0.85 (2026-11-23: a drag from 0.85 almost used an egg). 0.9 is on
# the bottom banner and doesn't scroll
LIST_TOP_MIN = 0.2  # the badges' LIST higher than this sits under the profile's tabs (or the GPS bar): a tap
# there did nothing, 12 times (Pixel set to 1080x2400, 2026-12-12). Past taps on it were all at 0.21 or lower
BODY_SPOTS = ((0, 0.015), (0.03, 0.02), (-0.03, 0.02), (0, 0.0), (0.05, 0.045), (-0.05, 0.045))  # (dx, dy) from
# a heart's bottom, for the ones the first taps missed. Snorlax behind Blissey showed only its face, right under its
# heart: the drops of HEART_DROPS hit Blissey's head (Oracle Park, iPhone, 2026-11-23)
LABEL_TO_HEART = 0.04  # a CP label's centre to its heart's bottom, about (Oracle Park, iPhone, 2026-11-23)
BODY_TAPS = 12  # taps at BODY_SPOTS per gym at most. Each is about 3 s
# a quick flick from the shield at the top middle of a gym Pokémon's page goes to the next one, and round: 20 of 20
# moved. A slow drag (450 ms) moved 0 of 14, one that stops before it lets go 2 of 18 (iPhone, Mission Creek
# Park, 2026-11-28, backlog #14). The Pixel's shield sits a little higher (0.118 on full_Snorlax.png, 2026-11-30)
SHIELD = (0.5, 0.12) if ui.ANDROID else (0.5, 0.13)
FLICK_TO = 0.12  # x the flick goes to (left: the next one)
FLICK_MS, FLICK_HOLD = 120, 30
FLICK_TRIES = 3  # flicks that stay on the same page before the taps take over
GYM_SIZE = 6  # the most a gym holds. The CP labels can't count them: 4 labels, 5+ Pokémon on 2026-11-06
BERRY_BOX = (0.36, 0.72, 0.64, 0.88)  # where the floating berry is looked at to tell its kind (berry_kind)
# the quick tap: right as the berry floats back in, if it sits in the middle, where BERRY taps. A tap on a berry not
# there yet lands on the Pokémon round it, and that one's page opens. Magenta or yellow fills 38-72 % of MID_BOX with
# a berry, 0-17 % of each SIDE_BOX. With none: Metagross 19-21 % (its sides 27 %), Empoleon's feet 6 % (sides 16 %).
# Jigglypuff's pink fills the sides as much as the middle. A Nanab on 84_H: 24-30 %, too dark (no quick tap: the
# whole look takes it). 322 saved pages, both phones, 2026-11-08 to 11-30
MID_BOX = (0.44, 0.76, 0.56, 0.90)
SIDE_BOXES = ((0.30, 0.76, 0.40, 0.90), (0.60, 0.76, 0.70, 0.90))
MID_SHARE = 0.35  # berry colour in MID_BOX, at least
SIDE_GAP = 0.2  # ... and this much more than in either SIDE_BOX
TAP_BOX = (0.46, 0.77, 0.54, 0.83)  # round BERRY: a berry at rest fills 52-97 % of it, none 0-16 %. A berry still
TAP_SHARE = 0.4  # rising into MID_BOX doesn't reach it yet
OLD_BERRY = 2.0  # seconds after a tap: a berry seen later is the next one. The one tapped shows up to 1.3 s on a
# full Pokémon; the next comes 2.3 s after at the soonest (both phones, 2026-11-06 to 11-30)
QUICK_SHOTS = 3  # the first quick taps of a run keep the look that set them off (quick-*.png), to check the spot
QUICK_BAND = (0.68, 0.95)  # the rows the quick look takes (phone fractions on the Pixel, capture ones on the iPhone)
QUICK_GAP = 0.03  # seconds between quick looks. An iPhone one takes 0.0-0.1 s, a Pixel one 0.3-0.55 s
MAX_TAPS = 14  # taps on one Pokémon at most: the game takes 10 per 30 min, so more means the taps aren't feeding
FULL_WAIT = 2.0  # seconds a berry must stay gone to call a Pokémon full
COVER_WAIT = 8.0  # seconds to wait for a page hidden under floating stardust or the badge to read as the page again
BACK_POLL = 0.1  # seconds between looks while the berry is gone. It comes back 2.6-3.6 s after a tap (every
# berry of 13 iPhone runs, 2026-11-24): looks 1 s apart (0.6 s here) saw it up to 1 s late. The iPhone keeps looks
# ui.LOOK_PERIOD apart anyway

PROFILE_WORDS = {"SOCIAL", "LEVEL", "BUDDY", "SCRAPBOOK", "JOURNAL", "TOTAL ACTIVITY", "STYLE"}  # the profile's ME tab
CP_RE = pages.CP_RE
# a gym view's CP label as OCR reads it over the busy gym: 'CP2407', 'P633', '฿633', 'GP2940', 'g2855', '2833'
LABEL_RE = re.compile(r"^\W*[^\W\d]{0,2}\W?\s*\d{2,4}\W*$")  # and 'c*1677' (iPhone, 2026-11-08)
DEFEND_RE = pages.DEFEND_RE  # '0d 3h 7m' on a gym Pokémon's page


# ---------- reading ----------

def where(path, texts):
    """profile, badgelist, sortmenu, badge, gymview, feed, or what home.where says (map, mainmenu, exit ...)"""
    words = ui.Words(texts)
    if pages.gym_sortmenu(texts):
        return "sortmenu"
    if pages.gym_badge(texts):
        return "badge"
    if pages.friend_page(texts):  # its 'Level 78' and TOTAL ACTIVITY passed for the profile: to_badge_list scrolled it
        return home.where(path, texts)  # 23 times and stopped (Pixel, 2026-11-24: /gift left it there). home.unstick
        # knows its way out
    if "ME" in words and "FRIENDS" in words or len(words & PROFILE_WORDS) >= 2 or no_location(texts) or badges_row(texts):  # (scrolled down, its
        return "profile"  # GYM BADGES can sit near the top too). Its level ('80') passes for a CP label: with
        # FRIENDS hidden it read as a gym view, and to_badge_list tapped X on it, 15 times in 30 s (iPhone, 2026-11-24)
    if pages.gym_badgelist(texts):
        return "badgelist"
    if pages.gym_berrymenu(texts):
        return "berrymenu"
    if pages.gym_feed(texts):
        return "feed"
    if gym_view(texts):
        return "gymview"
    return home.where(path, texts)


def badges_row(texts):
    """the profile scrolled down to its GYM BADGES row: the badges' LIST > with MEDALS under it, tabs and the ME rows
    gone off the top -> the LIST text box, or None. Read as an unknown screen, it got a Back, which shut the profile,
    and the walk went round map -> profile -> Back till it stopped (backlog #18, Pixel 2026-11-28 05:35)"""
    medals = [t for t in texts if ui.is_word(t[4], "MEDALS")]
    lst = [t for t in texts if ui.is_word(t[4], "LIST") and medals and t[1] <= medals[0][1] + 0.01]
    return lst[0] if lst else None


def profile_drag_low(texts):
    """where a profile scroll starts: PROFILE_DRAG_LOW, or just under the LEVEL line when that sits lower. On a 16:9
    phone (Pixel set to 1080x1920, 2026-12-12) LEVEL sits at 0.75, the trainer stands over 0.65, and a drag there
    turned the trainer round: 11 drags and the profile never moved. On the Pixel's own shape LEVEL is at 0.68"""
    lv = [t[1] for t in texts if ui.norm(t[4]).startswith("LEVEL")]
    return min(lv[0] + 0.03, 0.8) if lv and lv[0] > 0.7 else PROFILE_DRAG_LOW


def no_location(texts):
    """the profile under the game's red 'Failed to detect location. (12)' bar (the phone lost its GPS). The bar hides
    its SOCIAL and FRIENDS tabs, not ME. Mid-scroll (its Adventure Sync part, 'EGGS') nothing else says profile, and
    it read as an unknown screen: the hatch code closed it (iPhone, 2026-11-24 09:55). ui.ocr drops the bar's words
    and notes it in ui.gps_banner(), as gift, trade, dex and home.profile read it"""
    return ui.gps_banner() and any(ui.norm(t[4]) == "ME" and t[1] < 0.15 for t in texts)


def look():
    return base.look(where)


def cp_labels(texts):
    """the gym view's CP labels over its Pokémon -> [(cx, cy)]"""
    return [ui.center(t) for t in texts
            if LABEL_RE.match(t[4].strip()) and 0.3 < t[1] < 0.66 and t[3] < 0.04]


def all_labels():
    """the gym view's CP labels from two looks (OCR misses one now and then: the Pokémon bob) -> [(cx, cy)]"""
    labels = cp_labels(look()[1])
    time.sleep(0.5)
    for c in cp_labels(look()[1]):
        if all(abs(c[0] - o[0]) > 0.06 or abs(c[1] - o[1]) > 0.03 for o in labels):
            labels.append(c)
    return labels


def is_heart(p):
    """a pixel of the pink motivation heart over a gym Pokémon (iPhone, a red gym, 2026-11-23: about 245,95,125)"""
    r, g, b = p[:3]
    return r > 200 and 60 < g < 130 and 90 < b < 160 and r - b > 80


def hearts(path):
    """the gym view's pink hearts, one over each Pokémon -> [(cx, the heart's bottom y)], left to right. OCR missed 2 of
    6 CP labels in a crowded gym, where the hearts showed all 6, even one half hidden (Oracle Park, 2026-11-23)"""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im = im.resize((406, round(406 * im.height / im.width)))  # the Pixel's full-size capture: same work as the iPhone's
    w, h = im.size
    px = im.load()
    pts = {(x, y) for y in range(int(0.3 * h), int(0.75 * h)) for x in range(w) if is_heart(px[x, y])}
    out = []
    for blob in ui.blobs(pts):
        if HEART_PX[0] <= len(blob) <= HEART_PX[1]:  # a whole heart is about 410 px, a half-hidden one 240
            out.append((sum(x for x, _ in blob) / len(blob) / w, max(y for _, y in blob) / h))
    return sorted(out)


def page_heart(path):
    """the big heart on a gym Pokémon's page -> how full it is, 0.0-1.0 (the height of its pink over the heart's), or
    None: no heart read. Its white rim keeps the pink and the black part apart from what's behind; the shape (wide top,
    a point at the bottom middle) tells it from a pink or black Pokémon"""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im = im.resize((406, round(406 * im.height / im.width)))
    w, h = im.size
    px = im.load()

    def pink(p):
        r, g, b = p
        return r > 200 and g < 140 and 70 < b < 175 and r - g > 90 and b > g

    def black(p):  # the empty part, and the blend where it meets the pink
        r, g, b = p
        return (max(p) < 75 and max(p) - min(p) < 25) or (r - g > 20 and b > g and g < 110 and r - b > 8)

    x0, y0, x1, y1 = HEART_BOX
    pts = {(x, y) for y in range(int(y0 * h), int(y1 * h)) for x in range(int(x0 * w), int(x1 * w))
           if pink(px[x, y]) or black(px[x, y])}
    found = []
    for blob in ui.blobs(pts):
        xs, ys = [x for x, _ in blob], [y for _, y in blob]
        bw, bh = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        if not HEART_W[0] <= bw <= HEART_W[1] or not 0.7 <= bh / bw <= 1.05 or not 0.55 < len(blob) / (bw * bh) <= 0.8:
            continue
        tip = [x for x, y in blob if y >= max(ys) - 2]
        if max(tip) - min(tip) > 0.35 * bw or abs(sum(tip) / len(tip) - (min(xs) + max(xs)) / 2) > 0.1 * bw:
            continue
        rows = {}
        for x, y in blob:
            rows.setdefault(y, []).append(pink(px[x, y]))
        found.append(sum(sum(row) > len(row) / 2 for row in rows.values()) / bh)
    return found[0] if len(found) == 1 else None


def berry_up(path):
    """a berry floats on this gym Pokémon's page, where BERRY taps: it's hungry (berry_centred). Colour in a box
    alone read floors and feet as berries: Empoleon's yellow feet, 14 taps counted, 2 fed (2026-11-23); Mission Creek
    Park's green floor (23-49 % warm), 14 taps for 10 fed on 4 Pokémon (iPhone, 2026-11-30). The bag count under the
    berry can't tell: OCR misses a lone '1'"""
    from PIL import Image
    return berry_centred(Image.open(path).convert("RGB"))


def berry_share(im, box, span=(0.0, 1.0)):
    """the share of box (capture fractions) in a berry's colours, magenta or warm, on im, which shows the capture's
    rows span[0]..span[1]"""
    W, H = im.size
    x0, y0, x1, y1 = box
    row = lambda y: min(H, max(0, round((y - span[0]) / (span[1] - span[0]) * H)))
    c = im.crop((int(x0 * W), row(y0), int(x1 * W), row(y1)))
    if not c.width or not c.height:
        return 0.0
    c = c.resize((24, 24))
    px = [c.getpixel((x, y)) for y in range(24) for x in range(24)]
    return sum(1 for r, g, b in px if (r - g > 40 and b - g > 20)
               or ((r - b > 30 or g - b > 30) and max(r, g, b) > 60)) / len(px)


def berry_centred(im, span=(0.0, 1.0)):
    """a berry sits right where BERRY taps: its colours fill MID_SHARE of MID_BOX, and SIDE_GAP more than either
    SIDE_BOX, and TAP_SHARE of TAP_BOX. A pink or yellow Pokémon round it fills the sides too: then no quick tap"""
    mid = berry_share(im, MID_BOX, span)
    return mid >= MID_SHARE and berry_share(im, TAP_BOX, span) >= TAP_SHARE \
        and mid >= max(berry_share(im, b, span) for b in SIDE_BOXES) + SIDE_GAP


quick_shots = 0  # quick-*.png kept this run


def quick_berry(gone):
    """quick looks at the berry's rows alone (no OCR) for FULL_WAIT s, until a berry sits in the middle -> when the
    look that saw it began, or None. gone False: one look without it first, or OLD_BERRY s since the tap (the berry
    just tapped can still show a moment on a full Pokémon)"""
    state = {"gone": gone}

    def read():
        global quick_shots
        t, got = time.time(), ui.band(*QUICK_BAND)
        centred = bool(got) and berry_centred(*got)
        hit = centred and (state["gone"] or t - base.last_tap >= OLD_BERRY)
        state["gone"] = state["gone"] or (bool(got) and not centred)
        if hit and quick_shots < QUICK_SHOTS:
            quick_shots += 1
            got[0].save(os.path.join(base.RUN_DIR, f"quick-{quick_shots}.png"))
        return t if hit else None

    return base.settle(read, lambda t: t is not None, timeout=FULL_WAIT, gap=QUICK_GAP)


def berry_kind(im, span=(0.0, 1.0)):
    """the kind of berry floating on im (rows span[0]..span[1] of a capture): RAZZ (magenta, green leaves), NANAB (pink,
    yellow stem), PINAP (yellow, green leaves), GOLDEN (orange), or None: no berry, one half in, or not sure. On
    344 saved pictures (both phones, 2026-12-06 to 12-31) it never named a wrong kind: 10 with the berry half in, or
    gone, read None"""
    import colorsys
    W, H = im.size
    x0, y0, x1, y1 = BERRY_BOX
    row = lambda y: min(H, max(0, round((y - span[0]) / (span[1] - span[0]) * H)))
    c = im.convert("RGB").crop((int(x0 * W), row(y0), int(x1 * W), row(y1))).resize((60, 70))
    n = dict.fromkeys(("pink", "orange", "yellow", "green"), 0)
    for y in range(70):
        for x in range(60):
            h, s, v = colorsys.rgb_to_hsv(*(k / 255 for k in c.getpixel((x, y))))
            h *= 360
            if s < 0.3 or v < 0.3:
                continue
            hue = "pink" if h >= 285 or h < 8 else "orange" if h < 42 else "yellow" if h < 66 else "green" if h < 170 else None
            if hue:
                n[hue] += 1
    pink, orange, yellow, green = (n[k] / 4200 for k in ("pink", "orange", "yellow", "green"))
    if orange >= 0.1:
        return "GOLDEN"
    if orange >= 0.05:
        return None
    if pink >= 0.18 and yellow < 0.02 and green >= 0.03:
        return "RAZZ"
    if pink >= 0.12 and yellow >= 0.035 and green < 0.05:
        return "NANAB"
    if pink < 0.03 and yellow >= 0.08 and green >= 0.1:
        return "PINAP"
    return None


def berry_menu(texts):
    """the BERRIES menu -> {kind: (count or None: not read, where to tap its berry)}. kinds: RAZZ NANAB PINAP GOLDEN
    SILVER, from the names under the berries ('GOLDEN RAZZ' / 'BERRY'); the count ('x184') sits above the name"""
    out = {}
    for t in texts:
        m = re.match(r"(RAZZ|NANAB|PINAP|GOLDEN|SILVER)\b", ui.norm(t[4]))
        if not m or t[1] < 0.6:
            continue
        cx = t[0] + t[2] / 2
        num = [c for c in texts if re.fullmatch(r"[xX×]\s*\d{1,4}", c[4].strip())
               and 0 < t[1] - c[1] < 0.07 and abs(c[0] + c[2] / 2 - cx) < 0.13]
        out[m.group(1)] = (int(re.sub(r"\D", "", num[0][4])) if len(num) == 1 else None, (cx, t[1] - 0.07))
    return out


def menu_counts(menu, texts, path):
    """berry_menu() with each count it missed read again from a close crop of path. OCR of the whole screen misses a
    1-digit count ('x5' in its small bubble, the Razz at 5 on 2026-10-28). The bubble sits at the berry's lower
    left, left of its name's middle"""
    from PIL import Image
    im = Image.open(path)
    W, H = im.size
    out = dict(menu)
    for kind, (count, spot) in menu.items():
        if count is not None:
            continue
        t = next(t for t in texts if t[1] >= 0.6 and ui.norm(t[4]).startswith(kind))
        cx = t[0] + t[2] / 2
        x0, y0, x1, y1 = max(0.0, cx - 0.17), t[1] - 0.05, cx, t[1] - 0.002
        crop = im.crop((int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H)))
        crop.resize((crop.width * 2, crop.height * 2)).save("/tmp/gymfeed_menu_count.png")
        nums = [m for c in ui.ocr_part("/tmp/gymfeed_menu_count.png") for m in [re.fullmatch(r"[xX×]?\s*(\d{1,4})", c[4].strip())] if m]
        if len(nums) == 1:
            out[kind] = (int(nums[0].group(1)), spot)
    return out


hits = []  # the gym view spots that opened a Pokémon, this gym: a body scan skips them
known = []  # the (name, trainer)s met in this gym. A gym holds one of each species and one per trainer
gym_words = []  # the open gym's name in capitals, by word: its photo shows behind every page (same_trainer)


def like(a, b, enough):
    return SequenceMatcher(None, a, b).ratio() >= enough


def page_name(texts):
    """the name at the top of a gym Pokémon's page"""
    top = [t for t in texts if (0.05 if ui.ANDROID else 0.08) < t[1] < 0.13 and not re.fullmatch(r"\W*[cC][pP]?\s*\d+\W*", t[4].strip())]
    words = [w for w in " ".join(t[4].strip() for t in sorted(top, key=lambda t: t[0])).split() if not dust(w)]
    keep = []
    for w in words:
        if candy(w):
            if keep and keep[-1].isupper():  # the family's name in capitals before CANDY
                keep.pop()
            continue
        keep.append(w)
    return " ".join(keep)


def candy(word):
    """the 'CANDY' of the 'PIPLUP CANDY' a berry can give, floating over the name with the family's name before it.
    Left in, it made Empoleon's page read as another's and stopped its feeding at 7 (2026-11-23)"""
    letters = re.sub(r"[^A-Z]", "", word.upper())
    return word.upper() == word and len(letters) >= 4 and like(letters, "CANDY", 0.75)


def dust(word):
    """a word of the '+10 STARDUST' that floats over the name after each berry: 'STABEUST', 'STARNUST•', '+10'.
    Left in, it made the page read as another Pokémon's and stopped the feeding (5 of 6 on 2026-11-08)"""
    letters = re.sub(r"[^A-Z]", "", word.upper())
    return bool(re.fullmatch(r"\+\d+\W*", word)) or (len(letters) >= 6 and like(letters, "STARDUST", 0.6))


def gym_view(texts):
    """pages.gym_view, or the same with the looser CP labels OCR reads over a busy gym ('GP2008,', 'c*1677'): the
    gym's name across the top, a label in the middle. With only those, it read as an unknown screen (2026-11-08)"""
    if pages.gym_view(texts):
        return True
    return any(LABEL_RE.match(t[4].strip()) and 0.3 < t[1] < 0.66 and t[3] < 0.04 for t in texts) \
        and any(t[1] < 0.18 and t[2] > 0.15 for t in texts if not LABEL_RE.match(t[4].strip()))


def who(texts):
    """one gym Pokémon's page -> (its name, its trainer): the name at the top, the trainer beside its CP. OCR reads the
    trainer over the busy gym differently each time ('Beidoutabao', '.2196 Beidubadhr'), and a page met before keeps
    its first read. A 2nd Ampharos read that way once made 6 seen with Scizor still unfound (2026-11-06)"""
    name = page_name(texts)
    mid = [t[4].strip() for t in texts if 0.3 < t[1] < 0.5 and not LABEL_RE.match(t[4].strip())
           and not re.fullmatch(r"[\d\W]+", t[4].strip()) and len(t[4].strip()) > 2]
    trainer = " ".join(sorted(mid))
    for k in known:
        if like(k[0], name, 0.8) or same_chars(k[0].upper(), name.upper(), strict=True) or same_trainer(k[1], trainer):
            return k
    known.append((name, trainer))
    return name, trainer


def same_trainer(a, b):
    """two trainer reads with a long word alike. A gym holds one Pokémon per trainer, so it's the same page. Blissey's
    '84 H' read as 'H ₺8' made a 2nd entry with the same trainer: 6 seen, and Snorlax was never opened (Oracle Park,
    2026-11-23)"""
    words = lambda s: [w for w in (re.sub(r"[^A-Za-z0-9]", "", w).upper() for w in s.split()) if len(w) >= 6
                       and not w.isdigit() and not gym_word(w)]
    return any(like(x, y, 0.8) for x in words(a) for y in words(b))


def gym_word(w):
    """w (capitals) is a word of the gym's name: the gym's photo behind every page can show it. Sigman Field Memorial
    Plaque's plaque read as 'SIGMAS' beside Snorlax's trainer and 'SIGMAN' on Muk's page, so Muk passed for Snorlax
    and the flicks never fed it (Pixel, 2026-12-06)"""
    return any((len(g) >= 6 and g in w) or like(w, g, 0.8) for g in gym_words)


def gym_name(texts):
    top = [t for t in texts if 0.08 < t[1] < 0.17 and t[0] > 0.2]
    return " ".join(t[4].strip() for t in sorted(top, key=lambda t: (round(t[1], 2), t[0])))


# ---------- the badge list ----------

def tiles(texts):
    """the badge list's tiles -> [(name, cx, top)]: the name under each badge (its lines joined), across the
    tile's middle, the top of its first line"""
    boxes = sorted((t for t in texts if 0.15 < t[1] < 0.9 and t[2] > 0.04), key=lambda t: (t[1], t[0]))
    cols = {}
    for t in boxes:
        cx = t[0] + t[2] / 2
        col = min((0.18, 0.5, 0.82), key=lambda c: abs(c - cx))
        lines = cols.setdefault(col, [])
        if lines and t[1] - lines[-1][-1][1] < 0.025:  # the 2nd line of the name above
            lines[-1].append(t)
        else:
            lines.append([t])
    out = []
    for col, names in cols.items():
        tops = [min(p[1] for p in parts) for parts in names]
        for parts, top in zip(names, tops):
            # text on a badge's own picture, just above its name, isn't a name: Oracle Park's Giants logo read as
            # 'GANT)' (iPhone, 2026-11-08). Names in a column sit about 0.175 apart
            if any(0 < t - top < 0.1 for t in tops):
                continue
            out.append((" ".join(p[4].strip() for p in parts), col, top))
    return sorted(out, key=lambda o: (round(o[2] / 0.08), o[1]))


METER_GAP = 2  # pixels that aren't meter allowed inside one bar (see has_meter)


def is_meter(px):
    r, g, b = px
    teal = r < 140 and g > 190 and b > 180
    grey = max(px) - min(px) < 8 and 180 < r < 230
    return teal or grey


def has_meter(path, cx, top):
    """the progress meter under a badge (bronze, silver: it fills to the next one). A gold badge has none.
    A thin teal or grey bar 1-3 % of the screen above the name's first line (a one-line name sits a bit lower).
    Where the teal meets the grey sits a blended pixel, neither colour. On the small iPhone capture (406 px wide)
    that split Oracle Park's silver meter into two short pieces and it read as gold (2026-11-08): so up to
    METER_GAP pixels that aren't meter don't end the bar"""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    W, H = im.size
    for fy in range(int((top - 0.035) * H), int((top - 0.004) * H)):
        run = best = gap = 0
        for fx in range(int((cx - 0.1) * W), int((cx + 0.1) * W)):
            if is_meter(im.getpixel((fx, fy))):
                run, gap = run + 1, 0
                best = max(best, run)
            else:
                gap += 1
                if gap > METER_GAP:
                    run = 0
        if best > 0.08 * W:
            return True
    return False


def is_gold(px):
    r, g, b = px
    return r > 190 and 140 < g < 235 and b < 120 and r - b > 100


GOLD_SHARE = 0.02  # a gold badge's yellow frame: 4.3-5.6 % of the area round it; a silver one 0 % (iPhone, 2026-11-08)


def gold_frame(path, cx, top):
    """the badge above a name has a gold frame: yellow pixels make up GOLD_SHARE or more of the area round it
    (its photo sits inside the frame, so a yellow photo alone could add some)"""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    W, H = im.size
    px = [im.getpixel((fx, fy)) for fy in range(int((top - 0.16) * H), int((top - 0.03) * H))
          for fx in range(int((cx - 0.09) * W), int((cx + 0.09) * W))]
    return bool(px) and sum(map(is_gold, px)) >= GOLD_SHARE * len(px)


DEFENDER_SHARE = 0.03  # the defender bubble's dark Pokémon: 11 % of its box; a badge without one 0-0.3 % (iPhone,
# 2026-11-08)


def defended(path, cx, top):
    """the small round bubble with a dark Pokémon at a badge's top left: one of yours is in that gym"""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    W, H = im.size
    px = [im.getpixel((fx, fy)) for fy in range(int((top - 0.115) * H), int((top - 0.06) * H))
          for fx in range(max(0, int((cx - 0.13) * W)), int((cx - 0.05) * W))]
    return bool(px) and sum(1 for p in px if max(p) < 120) >= DEFENDER_SHARE * len(px)


def arrow(path, cy):
    """the sort menu's small white arrow right of a row's icon -> 'down', 'up', or None (not this row's sort)"""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    W, H = im.size
    ys = range(int((cy - 0.02) * H), int((cy + 0.02) * H))
    bright = lambda fx, fy: min(im.getpixel((fx, fy))) > 150
    cols = [fx for fx in range(int(0.86 * W), int(0.97 * W)) if any(bright(fx, fy) for fy in ys)]
    if not cols:
        return None
    # the arrow is the right-most blob of columns; the shield's edge can show at the left (Android)
    x1 = x0 = cols[-1]
    while x0 - 1 in cols or x0 - 2 in cols:
        x0 -= 1
    rows = []
    for fy in ys:
        n = sum(bright(fx, fy) for fx in range(x0, x1 + 1))
        if n:
            rows.append((fy, n))
    if len(rows) < 5:
        return None
    # the head holds most of the ink: its weight sits below the middle on a down arrow
    weight = sum(fy * n for fy, n in rows) / sum(n for _, n in rows)
    return "down" if weight > (rows[0][0] + rows[-1][0]) / 2 else "up"


def sort_defending():
    """the badge list sorted by Defending, arrow down. The menu shows DEFENDING with no arrow (another sort) or arrow
    up; one tap on it makes it arrow down and shuts the menu (every run that opened the menu again to check saw it
    down). A 2nd tap would turn it up, so: read the arrow first, tap only when it isn't down"""
    global list_sorted
    _, _, _, bounds = base.wait_for("badgelist", look=look, timeout=8)
    base.click(*SORT_BUTTON, bounds, fuzz=0.01)
    base.wait_for("sortmenu", look=look, timeout=6)

    def defending(texts):
        return next(t for t in texts if ui.is_word(t[4], "DEFENDING"))

    def read(seen):  # (no arrow is an answer too: DEFENDING shows none under another sort)
        _, texts, path, _ = seen
        hit = defending(texts)
        return arrow(path, hit[1] + hit[3] / 2) or "none"

    # the menu slides in: two reads in a row must agree, 7 at most (then the last one)
    way, (_, texts, _, bounds) = base.steady(read, tries=7, gap=0.25, look=look, whole=True, last=True)
    hit = defending(texts)
    if way == "down":
        base.click(*SORT_BUTTON, bounds, fuzz=0.01)  # its X sits where the sort button was
    else:
        base.tap_box(hit, bounds)
    base.wait_for("badgelist", look=look, timeout=6)
    list_sorted = True
    time.sleep(0.5)  # the tiles shuffle into place


list_top = False  # the badge list is at its top: opened from the profile by to_badge_list, and no drag since
list_sorted = False  # sort_defending ran since the list was last opened


def fresh_list():
    """the gym badge list, at its top. The game keeps the list's scroll while it's open, and a run that started on a
    list left scrolled down saw gyms not yours first and ended. A drag down at the top shuts the list instead of
    scrolling (2026-11-08); shut and opened again it starts at the top. So it's shut and opened again only when it
    may be scrolled: found open, or pick dragged it. Its own opening from the profile, and the X out of a badge it
    didn't scroll, leave it at the top (each pass shut it and opened it again: about 3 s)"""
    to_badge_list()
    if not list_top:
        base.tap_x(look()[3], fuzz=0.006)
        off_screen("badgelist")
        to_badge_list()
    t0 = time.time()  # a raid message left from into_gym sits over the sort button (#583): wait out what's left of it
    if base.settle(raid_look, lambda r: r[0] != "raid", timeout=6)[0] == "raid" or time.time() - t0 > 0.5:
        log(f"  waited {time.time() - t0:.1f}s on the badge list for the raid message to go")


def page_defended(seen):
    """a look at the badge list -> True if a badge on it (whole, under 0.25) has the defender bubble"""
    _, texts, path, _ = seen
    return any(defended(path, cx, top) for _, cx, top in tiles(texts) if top >= 0.25)


def first_page():
    """the sorted badge list's first look. Sorted by Defending, the gyms you're in come first, so a first page with no
    defender bubble means none (the user, 2026-12-07: no scrolling for more). A bubble not drawn yet must not read as
    none: look again for up to 2 s, until one shows -> the last look"""
    return base.settle(look, page_defended, timeout=2, gap=0.3)


def nobody_defends():
    """the --prove check of the no-scroll stop: a fresh look still shows the badge list's badges, none with a bubble"""
    seen = look()
    return seen[0] == "badgelist" and bool(tiles(seen[1])) and not page_defended(seen)


def pick(done):
    """sorted badge list -> (name, the tile to tap) of the first badge not gold and not done yet, or None.
    Gold takes both reads: no meter under it and a gold frame. A badge that fails one is opened (one open too many
    costs a few seconds; a silver badge read as gold goes unfed). None also once a badge without the defender
    bubble shows: the sort put every gym of yours before it, so a first page with no bubble at all ends it with no
    scroll. Scrolls down a screen at most twice (only while every badge seen has the bubble)"""
    global list_top
    mine = False  # a defender bubble seen: only then does a badge without one end the list. The bubble was measured
    # on the iPhone only; a badge opened without one still ends the run by its missing TIME DEFENDING
    for page in range(3):
        seen = first_page() if page == 0 else look()
        _, texts, path, bounds = seen
        shown = [t for t in tiles(texts) if t[2] >= 0.25]  # a badge above 0.25 runs off the top of the list: a scroll
        # left only part of it ('Statue')
        if page == 0 and shown and not page_defended(seen):
            keep_capture("nodefender")
            base.proof("gymfeed-nodefender", nobody_defends())
            log(f"  no defender bubble on the first {len(shown)} badges: no gym of yours, so no scroll")
            return None
        for name, cx, top in shown:
            if defended(path, cx, top):
                mine = True
            elif mine:
                keep_capture("lastgym")
                log(f"  {name}: none of yours in it, so the gyms you're in end here")
                return None
            if name in done:
                continue
            meter, frame = has_meter(path, cx, top), gold_frame(path, cx, top)
            if not meter and frame and GOLD:
                log(f"  {name}: gold, fed anyway (--gold)")
            elif not meter and frame:
                log(f"  {name}: gold, skipped")
                done.add(name)
                continue
            if meter == frame:
                log(f"  {name}: " + ("a meter but a gold frame" if meter else "no meter but not a gold frame")
                    + ", opened to be sure")
            return name, (cx, top - 0.09), bounds
        if page < 2:
            list_top = False
            base.drag(0.5, 0.8, 0.5, 0.35, bounds, android_settle=base.LIST_SETTLE)
    return None


# ---------- getting around ----------

def off_screen(screen, timeout=3.0):
    """after a tap meant to leave `screen`: look until another screen the walk knows shows. Sooner than a fixed wait,
    and no 2nd tap on the way (a blank or half-drawn screen doesn't count)"""
    end = time.time() + timeout
    while time.time() < end:
        now = look()[0]
        if now not in (screen, "blank", "unknown"):
            return
        time.sleep(0.15)


def to_badge_list():
    """from wherever (a gym, a badge, the profile, the map) to the gym badge list"""
    global list_top, list_sorted
    scrolls = 0
    for _ in range(35):
        screen, texts, path, bounds = look()
        if screen == "badgelist":
            return
        if screen in ("feed", "gymview", "badge", "sortmenu"):
            base.click(*(SORT_BUTTON if screen == "sortmenu" else base.X_BUTTON), bounds, fuzz=0.006)
            off_screen(screen)
        elif screen == "profile":
            # a box over the profile (a new Lucky Friends card) still reads as the profile: scrolling under it never
            # finds the badges (Pixel 2026-12-06, stopped after 23 scrolls). Close it first
            if popups.clear(texts, bounds):
                continue
            gb = [t for t in texts if ui.is_word(t[4], "GYM BADGES")]
            lst = [t for t in texts if gb and ui.norm(t[4]).startswith("LIST") and t[1] > gb[0][1]]
            if not lst and (row := badges_row(texts)):  # GYM BADGES scrolled off the top, its LIST still on screen
                lst = [row]
            if lst and lst[0][1] < LIST_TOP_MIN:  # LIST up under the tabs: pull it down first
                base.drag(0.5, 0.35, 0.5, 0.6, bounds, android_settle=base.LIST_SETTLE)
            elif lst and lst[0][1] < 0.85:
                base.tap_box(lst[0], bounds, dy=-0.03)  # the green diamond over LIST >
                list_top, list_sorted = True, False
                off_screen(screen)
            elif re.search(r"ADD FRIEND|SENT YOU A GIFT|DAYS AGO|HOURS? AGO|MINUTES? AGO", ui.joined(texts).upper()):
                # the FRIENDS tab (where /gift leaves it), maybe scrolled past its ADD FRIEND
                home.press_text(texts, bounds, "ME", dy=ui.TAB_DY)  # the profile opens on its last tab (under the word)
                time.sleep(1.5)
            elif gb or scrolls < 11:
                scrolls += 1
                base.drag(0.5, profile_drag_low(texts), 0.5, 0.25 if gb else 0.12, bounds,
                          android_settle=base.LIST_SETTLE)
            elif scrolls < 23:  # the profile keeps its scroll: /gift can leave it down in the medals, past the badges
                scrolls += 1
                base.drag(0.5, 0.3, 0.5, PROFILE_DRAG_LOW, bounds)
            else:
                keep_capture("nobadges")
                raise Stop("scrolled the profile and found no GYM BADGES ... LIST")
        elif screen == "map":
            base.click(*ui.PROFILE_PIC, bounds)
            off_screen(screen)
        elif screen == "mainmenu":
            base.back_or_x(bounds)
            time.sleep(1.5)
        elif screen in ("list", "tag-tab") or screen in home.OPEN:
            home.start(storage=True)  # the Pokémon screens: out to the map the known way
            base.tap_x(base.look()[3])
            time.sleep(1.5)
        elif screen == "exit":
            home.press_text(texts, bounds, "CANCEL")
            time.sleep(1.5)
        else:
            home.unstick(texts)
    keep_capture("nobadgelist")
    raise Stop("couldn't get to the gym badge list")


RAID_WORDS = ("RAID IN PROGRESS", "ONCE THE RAID IS OVER", "WILL RETURN TO THE GYM")  # a piece of it is enough:
# OCR drops words from a message over the busy gym


def raid_look():
    """look(), with the screen called "raid" while the raid message is up over it"""
    screen, texts, path, bounds = look()
    if any(w in ui.joined(texts).upper() for w in RAID_WORDS):
        screen = "raid"
    return screen, texts, path, bounds


def into_gym():
    """a badge open -> "gym" once in its gym view. "none": no TIME DEFENDING (none of yours is in it). "raid": a raid
    is on there (the tap shows 'Raid in progress! Your Pokémon will return to the Gym once the raid is over.').
    "shut": two taps and no gym view"""
    screen, texts, _, bounds = base.wait_for("badge", look=look, timeout=20)  # it loads slowly now and then
    time.sleep(0.6)  # the defender and its timer fade in
    _, texts, _, bounds = look()
    hit = [t for t in texts if ui.is_word(t[4], "TIME DEFENDING")]
    if not hit:
        return "none"
    for _ in range(2):
        base.tap_box(hit[0], bounds)
        try:
            # the raid words are a message that fades in a few seconds: read for them all through the wait, not after
            # it (2026-11-23, Oracle Park: the words had gone by the look after 8 s, so the badge was tapped again and
            # the gym called shut, the next run in 30 min instead of when the raid ends)
            screen, _, _, _ = base.wait_for("gymview", "raid", look=raid_look, timeout=8, capture=False)
            if screen == "raid":  # out at once: the X goes under it, and fresh_list waits out the rest of it
                return "raid"
            time.sleep(1.5)  # the Pokémon walk in and their CP labels settle
            return "gym"
        except base.Lost:
            _, texts, _, bounds = look()
            base.tap_missed("gym")
    keep_capture("nogym")
    return "shut"  # a raid whose words came and went, most likely: the next run tries again


# ---------- one Pokémon ----------

out_of_berries = False  # set when no FEEDABLE kind has more than its floor: the run ends
spent = set()  # kinds fed down to their floor this run: not picked again
bag = {}  # kind -> how many are in the bag: as the menu last said, less what was fed since. Empty: not read yet


def tap_to(spot, bounds, want, then):
    """a tap that should bring `want` from the `then` screen, again while `then` stays: the iPhone loses a tap now
    and then (NANAB in the menu, the berry button: two runs stopped there, 2026-11-08)"""
    for _ in range(3):
        base.click(*spot, bounds, fuzz=0.01)
        try:
            return base.wait_for(want, look=look, timeout=3, capture=False)
        except base.Lost:
            screen, _, _, bounds = look()
            if screen != then:
                break
            base.tap_missed(f"{then} to {want}")
    return base.wait_for(want, look=look, timeout=3)


def menu_tap(spot, bounds):
    """a tap in the BERRIES menu that shuts it: a berry, or above it"""
    return tap_to(spot, bounds, "feed", "berrymenu")


def to_feed(kinds):
    """by the bag counts known: the first of `kinds` with more than its floor. None: none to spare. "?": a count that
    decides it isn't known"""
    for kind, floor in kinds.items():
        if kind in spent:
            continue
        if bag.get(kind) is None:
            return "?"
        if bag[kind] > floor:
            return kind
    return None


def choose(kinds=FEEDABLE):
    """on a gym Pokémon's page: the first of `kinds` with more than its floor picked. The menu opens only if another
    berry floats, or a count isn't known (4.5-8 s saved per Pokémon)
    -> (kind, its count), "full": the berry button is grey and opens no menu (a "very happy" Pokémon, iPhone
    2026-11-23: the run stopped on 'wanted berrymenu, screen is feed'), or None: none to spare (the menu shut again,
    out_of_berries set if FEEDABLE has none)"""
    global out_of_berries
    from PIL import Image
    want = to_feed(kinds)
    if want is None:
        if kinds is not FEEDABLE:
            return None
        want = "?"  # the run would end: the menu says if more came in since (Razz 1 -> 3 in 30 s, iPhone, 2026-12-31)
    _, texts, path, bounds = look()
    if want != "?":
        def read():
            screen, _, path, _ = look()
            return berry_kind(Image.open(path)) if screen == "feed" else None
        floats = berry_kind(Image.open(path)) or base.settle(read, lambda k: k is not None, timeout=1, gap=0.1)
        if floats == want:
            keep_capture(f"kept-{want}")
            log(f"    {want} is still picked: no menu")
            base.proof("gymfeed-kept", True)
            return want, bag[want]
        log(f"    {floats or 'no berry read'} floats, {want} is next: menu")
    try:
        tap_to(BERRY_MENU, bounds, "berrymenu", "feed")
    except base.Lost:
        if look()[0] != "feed":
            raise
        return "full"
    # it slides up: two reads in a row must agree, 7 at most (then the last one)
    counts = lambda t: {k: c for k, (c, _) in berry_menu(t).items()}
    _, (_, texts, path, bounds) = base.steady(lambda s: counts(s[1]), tries=7, gap=0.4, look=look, whole=True,
                                              last=True)
    menu = menu_counts(berry_menu(texts), texts, path)
    bag.clear()
    bag.update({k: c for k, (c, _) in menu.items()})
    log("    bag: " + ", ".join(f"{k} {c}" for k, c in bag.items()))
    for kind, floor in kinds.items():
        count, spot = menu.get(kind, (None, None))
        if count is not None and count > floor and kind not in spent:
            menu_tap(spot, bounds)
            time.sleep(0.8)  # the picked berry floats in
            return kind, count
    menu_tap(OFF_MENU, bounds)
    out_of_berries = out_of_berries or kinds is FEEDABLE  # no Golden Razz left: the others still go on
    return None


def moved(screen, texts, me):
    """a page that reads as a gym Pokémon's, with another name than me's. The feeding can hide the name: not moved"""
    name, mine = (re.sub(r"\s", "", n.upper()) for n in (page_name(texts), me[0]))
    return screen == "feed" and name and not badge_over(texts) and not like(name, mine, 0.6) \
        and not same_chars(name, mine)


def badge_over(texts):
    """'BADGE PROGRESS' shows: the gym's badge floats over the name ('EnANTOn', 'Em LANT eort 10', '‹LANT': Oracle
    Park's badge). It stays for as long as the berries keep coming, past steady_look's 8 s. All 10 'page changed'
    stops in the logs had it, none a real change: Empoleon stopped at 3 berries in 2 runs (2026-11-23)"""
    return any(like(re.sub(r"[^A-Z]", "", t[4].upper()), "BADGEPROGRESS", 0.8) for t in texts if t[1] < 0.35)


def same_chars(a, b, strict=False):
    """the same letters and digits in another order: OCR read the nickname '84 H' as 'H ₺8' for 8 s, and its feeding
    stopped (2026-11-23). strict (who(): telling two Pokémon apart): one letter more or less, none swapped. The loose
    match called Tyrantrum Tyranitar, and the flicks fed one and never counted the other (Mission Creek Park,
    2026-11-28)"""
    a, b = ("".join(sorted(re.sub(r"[^A-Z0-9]", "", x))) for x in (a, b))
    if not strict:
        return bool(a) and like(a, b, 0.75)
    if not a or not b or abs(len(a) - len(b)) > 1:
        return False
    return sum(m.size for m in SequenceMatcher(None, a, b).get_matching_blocks()) >= min(len(a), len(b))


def steady_look(me):
    """look(), again if the page seems to have changed: the stardust a berry gives floats over the name ('+10',
    'Scizor STARGUSTO') and goes in a moment. It stopped Blissey at 3 berries (2026-11-06). The gym's badge icon can
    float over it longer ('Em IANT eort 10': Empoleon stopped at 8, 2026-11-23), so about 8 s of looks. A real change
    stays"""
    got = look()
    for _ in range(8):
        if not moved(got[0], got[1], me):
            break
        time.sleep(0.7)
        got = look()
    return got


def berry_back(me):
    """no berry showing: look for FULL_WAIT s (it's gone while the last one is eaten, and floats in late on a page
    just opened) -> (a berry floats, the last look: screen, texts, path, bounds)"""
    end = time.time() + FULL_WAIT
    while True:
        time.sleep(BACK_POLL)
        screen, texts, path, bounds = look()
        up = screen == "feed" and berry_up(path)
        if up or time.time() >= end or moved(screen, texts, me):
            break
    if not up and screen != "feed" and not moved(screen, texts, me):
        return uncover(me)
    return up, screen, texts, path, bounds


def uncover(me):
    """'+10 STARDUST' or BADGE PROGRESS over the defending time: the page read as the gym view (its CP label) with
    the berry still up, and 100, Metagross and Snorlax were called full at 3-4 berries (iPhone, 2026-11-30). Only a
    look that reads as the page may call it full: looks for COVER_WAIT s -> (a berry floats, screen, texts, path,
    bounds)"""
    screen, texts, path, bounds = base.settle(look, lambda g: g[0] == "feed" or moved(g[0], g[1], me),
                                              timeout=COVER_WAIT, gap=0.5)
    return screen == "feed" and berry_up(path), screen, texts, path, bounds


def feed(kind, have, left, me):
    """on `me`'s page with `kind` picked (`have` in the bag): tap the berry while one floats, the bag keeps more than
    its floor and fewer than `left` are fed -> (berries fed, why it stopped: "full", "floor", "limit", "stuck",
    "moved": another Pokémon's page, or "unread": the page never read as the page again). Each tap on a floating berry counts as one fed"""
    global last_berry
    floor = {**FEEDABLE, **GOLDEN}[kind]
    spare = min(have - floor, left)
    fed, start, why, backs, quick = 0, time.time(), "limit", [], 0
    while True:
        # a full Pokémon's berry can still show for a moment. A tap with no berry jumps to the faint Pokémon behind
        # (Blissey and Hitmonchan -> Greninja, 2026-11-06), so no tap before a look BERRY_WAIT after the last one,
        # and only on a berry in the middle (berry_up)
        screen, texts, path, bounds = steady_look(me)
        # me's page, or me's page under '+10 STARDUST' or the badge, which reads as the gym view for 2-3 s after each
        # tap (iPhone, 2026-11-30). A berry in the middle shows only on a gym Pokémon's page, and every look that
        # reads another name stops the feeding (moved)
        seen = up = False
        if not moved(screen, texts, me):
            seen = quick_berry(gone=not (fed and berry_up(path)))  # no OCR from here
        if seen:
            up = True
            quick += 1
        elif not moved(screen, texts, me):  # the quick looks watched FULL_WAIT s: one whole look says full
            screen, texts, path, bounds = look()
            up = screen == "feed" and berry_up(path)
            if not up and screen != "feed" and not moved(screen, texts, me):
                up, screen, texts, path, bounds = uncover(me)
            seen = base.LAST_LOOK[0]
        if up and fed:
            backs.append(seen - base.last_tap)  # the look that saw it began this long after the tap
        if moved(screen, texts, me):
            keep_capture(f"moved-{me[0]}")
            log(f"    the page changed from {me[0]} to {page_name(texts)}: stopping")
            why = "moved"
            break
        if not up and screen != "feed":
            keep_capture(f"unread-{me[0]}")
            log(f"    the page didn't read as {me[0]}'s for {COVER_WAIT:.0f} s: stopping")
            why = "unread"
            break
        if not up:
            keep_capture(f"full-{me[0]}")
            why = "full"
            break
        if fed >= spare:
            break
        if fed >= MAX_TAPS:
            keep_capture("berrystuck")
            log(f"    {fed} taps and the berry still floats: moving on")
            why = "stuck"
            break
        base.click(*BERRY, bounds, fuzz=0.02)
        fed += 1
        last_berry = time.time()
        time.sleep(BERRY_WAIT)
    if fed >= spare and why == "limit" and spare < left:
        why = "floor"
    if why == "floor":
        spent.add(kind)
    bag[kind] = have - fed
    log(f"    {kind}: {fed} taps in {time.time() - start:.0f}s ({quick} quick), {why}"
        + (f" (berry back {min(backs):.1f}-{max(backs):.1f}s after a tap)" if backs else ""))
    return fed, why


def golden_first(me, left):
    """on `me`'s page, its berry up: one Golden Razz if its heart is under GOLDEN_UNDER -> berries fed (0 or 1). A low
    read must come twice in a row; no heart read: no Golden Razz"""
    read = lambda s: page_heart(s[2]) if s[0] == "feed" else None
    had = base.settle(lambda: read(look()), lambda f: f is not None, timeout=1.5, gap=0.2)
    if had is None:
        keep_capture(f"noheart-{me[0]}")
        log(f"    {me[0]}'s heart didn't read: no Golden Razz")
        return 0
    if had >= GOLDEN_UNDER:
        return 0
    again = read(look())
    if again is None or again >= GOLDEN_UNDER:
        log(f"    heart read {had:.0%}, then {'nothing' if again is None else f'{again:.0%}'}: no Golden Razz")
        return 0
    keep_capture(f"lowheart-{me[0]}")
    picked = choose(GOLDEN)
    if not picked or picked == "full":
        log(f"    heart {had:.0%} full, but " + ("the berry button opens no menu" if picked else "no Golden Razz in the bag"))
        return 0
    n, _ = feed(*picked, min(1, left), me)
    now = base.settle(lambda: read(look()), lambda f: f is not None and f > had, timeout=3, gap=0.3)
    keep_capture(f"golden-{me[0]}")
    base.proof("gymfeed-golden", n == 1 and now is not None and now > had)
    log(f"    heart {had:.0%} full: {n} Golden Razz first, now {'not read' if now is None else f'{now:.0%}'}")
    return n


# ---------- one gym ----------

def wait_feed(timeout=4):
    try:
        return base.wait_for("feed", look=look, timeout=timeout, capture=False)
    except base.Lost:
        return None


def feed_here(seen, total, limit):
    """on a gym Pokémon's page: feed it if it's new -> berries fed"""
    _, texts, path, _ = look()
    me = who(texts)
    if me in seen:
        return 0
    seen.add(me)
    if total >= limit or out_of_berries:
        return 0
    if not berry_up(path) and not berry_back(me)[0]:  # it floats in late
        keep_capture(f"full-{me[0]}")
        log(f"  {me[0]} ({me[1]}): full")
        return 0
    got = golden_first(me, limit - total)
    while total + got < limit:
        picked = choose()
        if picked == "full":
            keep_capture(f"full-{me[0]}")
            log("    the berry button opens no menu: full")
            break
        if not picked:
            log(f"  no berry to spare: every kind is down to what's kept ("
                + ", ".join(f"{k} {n}" for k, n in FEEDABLE.items()) + ")")
            break
        n, why = feed(*picked, limit - total - got, me)
        got += n
        if why != "floor":
            break
    log(f"  {me[0]} ({me[1]}): fed {got}")
    return got


def open_at(cx, cy, bounds, seen, drops=TAP_DROPS, fuzz=None):
    """in the gym view: tap a Pokémon at `drops` under its CP label (or heart) until one not seen yet opens -> the drop
    that opened it, on its page. None: back in the gym view, nothing new opened. Each spot that opened one goes in hits"""
    for drop in drops:
        base.click(cx, cy + drop, bounds, fuzz=fuzz or (0.01 if drops is TAP_DROPS else 0.004))  # a heart's is tight
        if not wait_feed():
            base.tap_missed("gym Pokemon")
            log(f"    tap {cx:.2f},{cy + drop:.2f}: nothing opened")
            continue
        hits.append((cx, cy + drop))
        me = who(look()[1])
        if me not in seen:
            return drop
        log(f"    tap {cx:.2f},{cy + drop:.2f}: {me[0]} again")
        base.tap_x(look()[3], fuzz=0.006)  # one already fed: the tap went to the one in front
        _, _, _, bounds = base.wait_for("gymview", look=look, timeout=8)
        time.sleep(0.8)
    return None


def gym(total, limit):
    """in a gym's view: feed every Pokémon in it -> berries fed here"""
    known.clear()
    hits.clear()
    labels = sorted(all_labels(), key=lambda c: -c[0])
    _, _, path, bounds = look()
    keep_capture("gymview")
    pinks = hearts(path)
    log(f"  {len(labels)} CP labels and {len(pinks)} hearts in the gym view")    # the hearts count the gym and show where each one stands. Fewer hearts than labels: they misread, use the labels
    by_heart = len(pinks) >= max(len(labels), 1)
    # a heart whose motivation is all gone is dark grey, and hearts() misses it (Snorlax's, 2026-11-23): a gym
    # with fewer than 6 hearts still gets the body scan (BODY_TAPS caps it)
    size = GYM_SIZE
    drops = HEART_DROPS if by_heart else TAP_DROPS
    if by_heart:
        labels = sorted(pinks, key=lambda c: -c[0])
    seen, fed, todo = set(), 0, labels
    fed, whole = flick_round(labels, drops, bounds, seen, total, limit)
    if whole or len(seen) >= size or total + fed >= limit or out_of_berries:
        return fed
    log(f"  {len(seen)} reached by flicks: tapping in the gym view for the rest")
    _, _, _, bounds = look()
    # right-most first. A label whose first tap opened nothing new may have opened the one in front of it (not seen
    # yet then): a 2nd pass over those, with the front ones seen, reaches the one behind
    for _ in range(2):
        missed = []
        for cx, cy in todo:
            if total + fed >= limit or out_of_berries:
                return fed
            drop = open_at(cx, cy, bounds, seen, drops)
            if drop is None:
                missed.append((cx, cy))
                continue
            if drop != drops[0]:
                missed.append((cx, cy))  # unsure it's this label's one
            fed += feed_here(seen, total + fed, limit)
            base.tap_x(look()[3], fuzz=0.006)
            _, _, _, bounds = base.wait_for("gymview", look=look, timeout=8)
            time.sleep(0.8)
        if len(seen) >= size or not missed:
            break
        todo = missed
    if len(seen) >= size or total + fed >= limit or out_of_berries:
        return fed
    log(f"  {len(seen)} opened on a tap: tapping around the {'hearts' if by_heart else 'labels'} for the rest")
    used = len(seen)
    fed += body_scan(missed + [c for c in labels if c not in missed], 0 if by_heart else LABEL_TO_HEART,
                     seen, size, bounds, total + fed, limit)
    log(f"  {len(seen) - used} more around them, {len(seen)} in all: " + ", ".join(k[0] for k in seen))
    return fed


def flick_next(me):
    """on me's page: flick left from the shield to the next Pokémon's page -> True once another name shows. False:
    FLICK_TRIES flicks and still me, or the page went away"""
    for _ in range(FLICK_TRIES):
        steady_look(me)  # the stardust over the name goes first: it reads as a move
        # the gym's badge floats near the shield while berries land: wait for it to go
        screen, _, _, bounds = base.settle(look, lambda g: g[0] != "feed" or not badge_over(g[1]), timeout=8, gap=0.5)
        if screen != "feed":
            return False
        before = open(ui.CAP, "rb").read() if os.path.exists(ui.CAP) else None  # kept only if it stays
        base.drag(*SHIELD, FLICK_TO, SHIELD[1], bounds, ms=FLICK_MS, hold=FLICK_HOLD, fling=True, settle=1.0)
        for _ in range(2):  # a page still sliding in can read as me: look once more before the next flick
            got = wait_feed(3)
            if got is None:
                return False
            if moved(got[0], got[1], me):
                return True
            time.sleep(0.7)
        # both looks, for why: on the iPhone a flick from the first page stayed 3 of 3 in 12 of 13 runs at Sigman Field
        # (2026-12-07 00:00-08:07) and moved 4 of 4 at 08:17, with nothing in the logs to tell them apart
        if before and (shot := keep_capture(f"stayed-{me[0]}")):
            with open(os.path.join(os.path.dirname(shot), os.path.basename(shot).replace("stayed", "preflick", 1)), "wb") as f:
                f.write(before)
        log(f"    a flick from the shield stayed on {me[0]}")
    return False


def flick_round(labels, drops, bounds, seen, total, limit):
    """in the gym view: open one Pokémon by a tap, feed it, then flick from the shield to each next one and feed it,
    until the first comes back (the pages go round), then the X -> (berries fed, True when the round closed: every
    one seen). False: no tap opened one, or a flick stopped moving; the taps in the gym view do the rest"""
    for cx, cy in labels:
        if open_at(cx, cy, bounds, seen, drops) is not None:
            break
    else:
        return 0, False
    fed, first, whole, merged = 0, None, False, False
    for _ in range(GYM_SIZE * 2):
        texts = look()[1]
        me = who(texts)
        if first is None:
            first = me
        elif me == first:
            whole = not merged
            break
        elif me in seen and not merged:
            # the pages go round, so a flick lands on a new one or the first. A seen one: who() took this page for
            # another one (a word behind both read as the trainer), and this Pokémon would go unfed
            merged = True
            keep_capture("merged")
            log(f"    {page_name(texts)} reads as {me[0]} ({me[1]}), met already: the taps check the gym after")
        if total + fed >= limit or out_of_berries:
            break
        fed += feed_here(seen, total + fed, limit)
        me = who(steady_look(me)[1])  # a tap with no berry can jump to another page: flick on from there
        if not flick_next(me):
            break
    log(f"  {len(seen)} by flicks: " + ", ".join(k[0] for k in seen) + ("" if whole else " (the round didn't close)"))
    if look()[0] == "feed":
        base.tap_x(look()[3], fuzz=0.006)
    base.wait_for("gymview", look=look, timeout=8)
    time.sleep(0.8)
    return fed, whole


def body_scan(points, drop, seen, size, bounds, total, limit):
    """in the gym view: tap BODY_SPOTS around each point (a heart's bottom, or a label with `drop` down to where its
    heart ends), missed ones first, until `size` are seen, BODY_TAPS are used, or no spot is left. A spot near one that
    already opened a Pokémon is skipped: that one stands in front there -> berries fed"""
    fed, used = 0, 0
    for cx, cy in points:
        for dx, dy in BODY_SPOTS:
            if len(seen) >= size or used >= BODY_TAPS or total + fed >= limit or out_of_berries:
                return fed
            x, y = cx + dx, cy + drop + dy
            if any(abs(x - hx) < 0.02 and abs(y - hy) < 0.015 for hx, hy in hits):
                continue
            used += 1
            if open_at(x, y, bounds, seen, (0,), fuzz=0.004) is None:
                continue
            log(f"    tap {x:.2f},{y:.2f}: {who(look()[1])[0]}")
            fed += feed_here(seen, total + fed, limit)
            base.tap_x(look()[3], fuzz=0.006)
            _, _, _, bounds = base.wait_for("gymview", look=look, timeout=8)
            time.sleep(0.8)
    return fed


# ---------- the run ----------

feedable = None  # after a run: True, a gym is left to feed; False, none; None, not sure (timer left alone)
GOLD = False  # --gold: gold badges are fed too (tests only)
raided = False  # after a run: a gym had a raid on (its Pokémon are out of it till the raid ends: the timer waits for that)
trainer = None  # the trainer signed in, read off the profile at the start
last_berry = None  # when this run's last berry was tapped (epoch), or None


def script(limit):
    global feedable, raided, trainer
    total, done, t0 = 0, set(), time.time()
    found, unsure = False, False  # a gym to feed seen; a gym that didn't open
    home.start(storage=False)
    trainer = home.trainer(fast=False, close=False)  # the profile stays open: the badge list is under it
    ready = timer.gymfeed_ready(trainer)
    if timer.by_timer() and not GOLD and ready > time.time() + 60:  # fed on the other phone, same account
        log(f"{trainer} fed its last berry {(time.time() - ready) / 60 + timer.FED_WAIT:.0f} min ago (maybe on the other"
            f" phone): next run after {time.strftime('%H:%M', time.localtime(ready))}")
        feedable = True
        return
    while total < limit:
        fresh_list()
        if not list_sorted:  # it keeps its sort while it's open
            sort_defending()
        got = pick(done)
        if not got:
            log("no gym of yours left that isn't gold")
            break
        name, (fx, fy), bounds = got
        done.add(name)
        base.click(fx, fy, bounds, fuzz=0.01)
        inside = into_gym()
        if inside == "none":
            log(f"{name}: no TIME DEFENDING, so no gym of yours is left")
            break
        found |= inside in ("gym", "raid")
        raided |= inside == "raid"
        unsure |= inside == "shut"
        if inside != "gym":
            log(f"{name}: " + ("a raid is on there" if inside == "raid" else "the gym didn't open") + ", skipped")
            continue
        log(f"--- {name}")
        gym_words[:] = [w for w in re.sub(r"[^A-Z0-9 ]", " ", name.upper()).split() if len(w) >= 4]
        total += gym(total, limit)
        log(f"  {total} berries so far")
        if out_of_berries:
            break
    if total >= limit:
        log(f"--limit {limit} reached")
    feedable = True if found else (None if unsure else False)
    log("gyms to feed: " + {True: "yes", False: "none", None: "not sure"}[feedable])
    log(f"done: {total} berries fed, {time.time() - t0:.0f}s")
    to_badge_list()  # out of the gym
    for _ in range(4):  # badge list -> profile -> map: the next script starts from the map
        screen, _, _, bounds = look()
        if screen not in ("badgelist", "profile"):
            break
        base.tap_x(bounds, fuzz=0.006)
        time.sleep(1.5)


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--limit", type=int, default=LIMIT, help=f"at most N berries this run (default {LIMIT})")
    ap.add_argument("--gold", action="store_true", help="feed gold badges too, and leave the timer alone (tests)")
    a = ap.parse_args()
    global GOLD
    GOLD = a.gold
    base.new_run_dir(os.path.join(HERE, "runs"), suffix=PHONE)
    try:
        session.main(script, a.limit)
    finally:  # after the phone is closed
        if (feedable is not None or last_berry) and not GOLD:
            timer.gymfeed(feedable, PHONE, raided, trainer, last_berry)


if __name__ == "__main__":
    main()
