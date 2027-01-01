#!/usr/bin/env python3
"""Boxes the game pops up over any screen, by itself or left over from another script, that one safe tap closes.
Every script gets past them the same way, from two places:

- base.wait_for: a box over the screen it waits for is closed, and the wait goes on.
- home.unstick: the step out of a screen a script doesn't know tries these first, before Back (Android) or opening
  the game again (iPhone; before that, any SAFE_WORDS button or the round X it sees). Every script's "unknown screen" path ends in unstick, so all of them know every box here.

Only safe taps: OK on a box that only tells something, CANCEL, NO, X, MAYBE LATER, LATER, I'M A PASSENGER, and the one
button of a box that has nothing else (CLAIM REWARD, LET'S GO!, EQUIP), a catch screen's running man and the YES on 'leave this encounter?'
(a Party Play encounter stays on the party page). Never CONFIRM, EVOLVE, or a trade's YES.

A script that handles a box itself puts its name in HANDS_OFF (trade/phone.py: the trade boxes, since trade.py
starts the round over on them). A box that comes back right after each close stops the run instead of looping.

  python3 popups.py <png>     which box this screenshot shows, and where its tap would go (nothing is tapped)
"""
import os, re, sys, time

import ui
import base

HANDS_OFF = set()  # box names the running script handles itself
AGAIN_WINDOW, MAX_AGAIN = 60, 6  # the same box closed (or pages.py page left) this many times within this many seconds: it isn't closing
closed = {}  # box name -> the times it was closed lately

MANAGE_X = (0.5, 0.906)  # the round X that closes the Manage Favorite Search box
FRIEND_CARD_X = (0.5, 0.918)  # its round X, in the same spot on both phones: higher than X_BUTTON, which grazes its edge
SAFETY_TO_OK = 0.08  # the safety warning: its OK this far under 'playing Pokémon GO.' (iPhone 0.645 -> 0.723)
WALK_X = (0.5, 0.86)  # the weekly walk reward's round X after CLAIM REWARD (Pixel 2026-11-16: where the button was)
PARTY_START = (0.5, 0.898)  # the party challenge picker's START (Pixel 2026-12-20 png)
RUN_ICON = (0.086, 0.09)  # the running man top left on a catch screen: leave the encounter (Pixel 2026-11-28 png)
SAVE_TO_X = 0.082  # a share card (Gym Badge Earned!): its round X sits this far under SAVE IMAGE's middle (Pixel 0.848 -> 0.930)
EGG_TO_X = 0.082  # a friend card with USE LUCKY EGG: its X sits this far under the button's middle (Pixel 0.849 -> 0.931)
EGG_SETTLED = 0.88  # the egg's middle sits under this once the friend card stops sliding (Pixel 0.849)


# ---------- what each box is, and where its tap goes ----------
# each: texts -> (fx, fy) to tap (screen fractions), or None when it isn't up

def trade_box(texts):
    """a trade's info box, with OK: 'range' ('... is out of range for trading') or 'expired' (a trade left open too
    long, the other side left, or the trading service lost it). It can come up late, after the trade screens are
    gone (2026-11-07: over the Pokémon screens, /cleantrades stopped on it). -> the kind, or None"""
    j = ui.joined(texts)
    if "OUT OF RANGE" in j:
        return "range"
    if any(w in j for w in ("TRADE EXPIRED", "TRADE WAS CANCELED", "HAS EXPIRED", "ERROR FETCHING TRADE",
                            "TRADING SERVICE")):
        return "expired"
    return None


TRADE_LINES = 0.065  # two lines of a trade box's message are at most this far apart (0.058 at most; its OK is 0.077+ down)
TRADE_TO_OK = 0.089  # the middle of a trade box's OK, this far under the top of its message's last line (every kept
# png with the OK read, both phones: 0.085-0.089. The green button is about 0.06 tall)


def trade_ok(texts):
    """the trade box's OK. OCR can miss its white-on-green word (both phones): it sits just under the message's last
    line then. The last one: 'HashTagAJay is out of range for / trading.' runs over two, and a tap measured from the
    first went just above the button, 40 times (Pixel, 2026-12-27). 'Trading service temporarily / unavailable. Try
    again later.' on two lines is a box too (Pixel, 2026-12-17: waited on 60 s as if it were the toast). On one line
    it's a toast with no OK: None"""
    if not trade_box(texts):
        return None
    ok = ui.label(texts, "OK")
    if ok:
        return ui.center(ok)
    down = sorted((t for t in texts if ui.up(t).startswith("UNAVAILABLE")), key=lambda t: t[1])
    msg = [t for t in texts if any(w in ui.up(t) for w in ("EXPIRED", "OUT OF RANGE", "CANCELED"))] or down[:1]
    if not msg:
        return None
    last = max(t[1] for t in msg)
    for t in sorted(texts, key=lambda t: t[1]):
        if last < t[1] <= last + TRADE_LINES and abs(ui.center(t)[0] - 0.5) < 0.1:
            last = t[1]
    return 0.5, last + TRADE_TO_OK


def trade_limit(texts):
    """the account has made the game's 100 trades today: the Pixel's "<trainer> has reached the daily trading limit
    for today." box (its OK), or the iPhone's "Daily trading limit reached. Come back tomorrow to trade more." (a
    message with no button, which goes by itself: None). -> True when either is up"""
    return "TRADING LIMIT" in ui.joined(texts)


def trade_limit_ok(texts):
    """the daily trading limit box's OK (Pixel), or None"""
    if not trade_limit(texts):
        return None
    ok = ui.label(texts, "OK")
    return ui.center(ok) if ok else None


def manage_favorite(texts):
    """the Manage Favorite Search box (a saved-search tap that landed as a long press): its round X"""
    return MANAGE_X if "MANAGE FAVORITE" in ui.joined(texts) else None


def search_name(texts):
    """the Set Search Name box, left open by a run that stopped mid-Rename (favorites.rename, HashTagAJay 2026-12-14):
    CANCEL keeps the old name"""
    if "SET SEARCH NAME" not in ui.joined(texts):
        return None
    hit = ui.label(texts, "CANCEL")
    return ui.center(hit) if hit else None


def exit_box(texts):
    """Android: 'Do you want to exit Pokémon GO?' (Back on the map): CANCEL"""
    if "EXIT POK" not in ui.joined(texts):
        return None
    hit = ui.label(texts, "CANCEL") or ui.label(texts, "NO")
    return ui.center(hit) if hit else None


def evolve_box(texts):
    """'Do you want to evolve ...?': a late tap landed on EVOLVE. Never evolve here: NO"""
    no = [t for t in texts if ui.up(t) == "NO"]
    return ui.center(no[0]) if no and "WANT TO EVOLVE" in ui.joined(texts) else None


def friend_card(texts):
    """'... and you became Lucky Friends! New Bonus Unlocked', with SHARE and SAVE IMAGE under it: only news.
    Its X, because the iPhone has no Back key. 'You and X are now Great Friends! 3 NEW BONUSES UNLOCKED!' (Pixel,
    2026-11-10) has USE LUCKY EGG over its X instead, which puts the X lower: the X, never the egg. The card slides up from the
    bottom: with the egg still under EGG_SETTLED its X is off the screen, so wait for it (Pixel CyrillJan 2026-12-17:
    the egg at 0.98 sent a tap under the screen and /pvpc crashed)"""
    j = ui.joined(texts)
    if "FRIENDS" not in j or not ("AND YOU BECAME" in j or "NEW BONUS" in j):
        return None
    egg = ui.label(texts, "USE LUCKY EGG")
    if egg and ui.center(egg)[1] > EGG_SETTLED:
        return None
    return (0.5, ui.center(egg)[1] + EGG_TO_X) if egg else FRIEND_CARD_X


def badge_card(texts):
    """'Gym Badge Earned!' with SHARE and SAVE IMAGE under it: only news (Pixel CyrillJan 2026-12-07, up when the game
    opened after a gymfeed run: cleantrades stopped on it, 150 s of 'unknown'). Its round X under SAVE IMAGE, because
    the iPhone has no Back key. Never SHARE or SAVE IMAGE"""
    if "BADGE EARNED" not in ui.joined(texts):
        return None
    save = ui.label(texts, "SAVE IMAGE")
    return (0.5, ui.center(save)[1] + SAVE_TO_X) if save else None


def passenger(texts):
    """'You're going too fast!' (the phone moving): I'M A PASSENGER. OCR runs the words together ('I'M APASSENGER',
    2026-10-28). The box on a fresh start says 'Pokémon GO should not be played while driving' (Pixel, 2026-12-12)"""
    j = ui.joined(texts)
    if "TOO FAST" not in j and "WHILE DRIVING" not in j:
        return None
    hit = next((t for t in texts if "PASSENGER" in ui.up(t)), None)
    return ui.center(hit) if hit else None


def challenge(texts):
    """a Weekly Challenge box. A friend's invite over the profile: its X is greyed out and Back does nothing, so only
    its two buttons get past it. The user's rule (2026-11-03): MAYBE LATER, so a run never sticks here. The "You've
    completed 77%" box over the map (2026-11-04) has one button, LET'S GO!. A finished one ('Hatch 20 Eggs', Pixel
    CyrillJan 2026-11-24, after a restart: hatch stopped on it) has CLAIM REWARDS! and SHARE: CLAIM REWARDS, as a
    finished Party Challenge's CLAIM REWARD"""
    if "WEEKLY CHALLENGE" not in ui.joined(texts):
        return None
    hit = ui.label(texts, "MAYBE LATER") or ui.label(texts, "LETS GO") or ui.label(texts, "CLAIM REWARDS")
    return ui.center(hit) if hit else None


def party_done(texts):
    """a finished Party Challenge over the map (2026-11-04): Back does nothing there, and it comes back each time the
    map does, so CLAIM REWARD"""
    hit = ui.label(texts, "CLAIM REWARD")
    return ui.center(hit) if hit and "PARTY CHALLENGE" in ui.joined(texts) else None


def walk_reward(texts):
    """Adventure Sync's weekly reward on Monday ('You walked 390.9 km last week!', Pixel HashTagAJay, 2026-11-16:
    the account switch's egg check and /leftovers stopped on it): CLAIM REWARD, its only button. Then the same card
    stays up with a round X where the button was (WALK_X, higher than base.X_BUTTON, which misses it)"""
    if "LAST WEEK" not in ui.joined(texts) or not ui.label(texts, "REWARDS"):
        return None
    hit = ui.label(texts, "CLAIM REWARD")
    return ui.center(hit) if hit else WALK_X


def party_pick(texts):
    """'Choose a Party Challenge' (the party's leader picks one): Back does nothing, and its countdown on START ran
    out without closing it (Pixel, 2026-11-07). START is grey and does nothing until a challenge is picked (Pixel
    2026-12-20: 6 taps on it, /trade stopped). The user's rule: START. So the top challenge first, then clear() taps
    START (party_start). -> the top challenge's spot"""
    if "CHOOSE A PARTY CHALLENGE" not in ui.joined(texts):
        return None
    head = max((t[1] for t in texts if "EARN A REWARD" in ui.up(t) or "CHOOSE A PARTY" in ui.up(t)), default=None)
    cards = [t for t in texts if head and head + 0.04 < t[1] < 0.8 and re.search(r"[A-Za-z]{3}", t[4])]
    return (0.5, ui.center(min(cards, key=lambda t: t[1]))[1]) if cards else None


def party_start(texts):
    """the challenge picker's START. OCR glues its countdown on ('58  START') and can misread it: any text that ends
    in START, else its fixed spot. -> its spot, or None when the picker isn't up"""
    if "CHOOSE A PARTY CHALLENGE" not in ui.joined(texts):
        return None
    hit = next((t for t in texts if t[1] > 0.8 and ui.up(t).strip().endswith("START")), None)
    return (0.5, ui.center(hit)[1]) if hit else PARTY_START


def party_rejoin(texts):
    """'Continue Party Play?' after signing in (Pixel, 2026-11-14: CyrillJan, after the switch from HashTagAJay):
    REJOIN PARTY or LEAVE PARTY, and Back opens 'leave your party?'. REJOIN PARTY, so nothing the user set up is
    lost; leaving disbands the party and loses its rewards"""
    hit = ui.label(texts, "REJOIN PARTY")
    return ui.center(hit) if hit and "CONTINUE PARTY PLAY" in ui.joined(texts) else None


def party_leave(texts):
    """'Are you sure you want to leave your party? If you leave, your party will disband.' (what Back on 'Continue
    Party Play?' opens): NO, which goes back to that box"""
    hit = ui.label(texts, "NO")
    return ui.center(hit) if hit and "PARTY WILL DISBAND" in ui.joined(texts) else None


def party_ended(texts):
    """'The party has ended' (a party lasts 3 hours): OK"""
    hit = ui.label(texts, "OK")
    return ui.center(hit) if hit and "THE PARTY HAS ENDED" in ui.joined(texts) else None


CATCH_CP = re.compile(r"C[PR]\s*\d{2,4}")


def encounter(texts):
    """a wild Pokémon's catch screen: the name and CP pill mid-screen, the ball count at the bottom, little else.
    Party Play leaves one up after REJOIN PARTY and CLAIM REWARD (Pixel 2026-11-28, Magnemite 'CR575' / 'CP 575',
    ball count '648'), and the game reopens straight into it, so every script stopped on it (backlog #34). The
    running man top left leaves it: it asks 'leave this encounter?' (encounter_leave)"""
    if len(texts) > 10:
        return None
    pills = [t for t in texts if CATCH_CP.fullmatch(t[4].strip()) and 0.25 < t[1] < 0.5]
    if len(pills) != 1 or sum(bool(CATCH_CP.search(t[4])) for t in texts) != 1:  # a gym shows many CPs
        return None
    pill = pills[0]
    name = any(abs(t[1] - pill[1]) < 0.02 and t[0] < pill[0] and any(c.isalpha() for c in t[4]) for t in texts)
    balls = any(re.fullmatch(r"\d{1,4}", t[4].strip()) and t[1] > 0.9 for t in texts)
    return RUN_ICON if name and balls else None


def encounter_leave(texts):
    """'Are you sure you want to leave this encounter? Only one Pokémon encounter can be kept on the party page at a
    time.' (what Back or the running man on a Party Play catch screen opens, Pixel 2026-11-28): YES. The encounter
    stays on the party page, so nothing is lost (backlog #34)"""
    hit = ui.label(texts, "YES")
    return ui.center(hit) if hit and "LEAVE THIS ENCOUNTER" in ui.joined(texts) else None


def party_summary(texts):
    """the party's summary after it: only its round X closes it"""
    return base.X_BUTTON if "TOTAL KM EXPLORED" in ui.joined(texts) else None


def rocket_radar(texts):
    """a new Rocket Radar (2026-11-05): Back does nothing, no X. EQUIP, its only button"""
    hit = ui.label(texts, "EQUIP")
    return ui.center(hit) if hit and "ROCKET RADAR" in ui.joined(texts) else None


def safety(texts):
    """the game's 'Stay Aware of Your Surroundings' warning as it loads (iPhone, 2026-11-13: /trade stopped on it):
    OK, its only button. OCR can miss its white-on-green OK: it sits SAFETY_TO_OK under the message's last line"""
    if "STAY AWARE OF YOUR SURROUNDINGS" not in ui.joined(texts):
        return None
    hit = ui.label(texts, "OK")
    if hit:
        return ui.center(hit)
    last = next((t for t in texts if "PLAYING POK" in ui.norm(t[4])), None)
    return (0.5, last[1] + last[3] / 2 + SAFETY_TO_OK) if last else None


def weather(texts):
    """the game's 'Weather warning' box over the map ('... be aware of your surroundings! Check your local weather
    service'), I AM SAFE its only button (Pixel, 2026-11-23: /hatch waited 150 s under it and stopped)"""
    if "WEATHER WARNING" not in ui.joined(texts):
        return None
    hit = next((t for t in texts if ui.norm(t[4]).endswith("AM SAFE")), None)  # OCR: 'I AM SAFE' or 'LAM SAFE'
    return ui.center(hit) if hit else None


def news(texts):
    """an event's news card as the game loads ('Dynamax Trails', SEE DETAILS and DISMISS; iPhone, 2026-11-13: /trade's
    restart stopped on it): DISMISS"""
    hit = ui.label(texts, "DISMISS")
    return ui.center(hit) if hit and ui.label(texts, "SEE DETAILS") else None


def mysterious(texts):
    """'A mysterious Pokémon has appeared!' (START ENCOUNTER, LATER) as the game comes back to the front (iPhone
    CyrillJan 2026-12-02, after a Weekly Challenge and a friend level card: /ivc stopped on it): LATER, which leaves
    the encounter for later and spends nothing"""
    hit = ui.label(texts, "LATER")
    return ui.center(hit) if hit and "MYSTERIOUS" in ui.joined(texts) else None


def battery_saver(texts):
    """Android's own 'Turn on Extreme Battery Saver?' box at 10% battery, over any screen (Pixel, 2026-11-13: over a
    hatched egg's rewards): No thanks"""
    hit = ui.label(texts, "NO THANKS")
    return ui.center(hit) if hit and "BATTERY SAVER" in ui.joined(texts) else None


def mirroring_welcome(texts):
    """iPhone Mirroring's own 'iPhone on Your Mac' welcome page as it opens ('Stay up to date', Learn More... / Not Now
    / Continue; iPhone, 2026-11-18: home.start stopped on it as an unknown screen): Not Now, which changes nothing"""
    hit = ui.label(texts, "NOT NOW")
    return ui.center(hit) if hit and "IPHONE ON YOUR MAC" in ui.joined(texts) else None


def fitness_off(texts):
    """the game's 'Adventure Sync: Fitness not enabled. Try again through your Trainer profile or Settings.' box, OK its
    only button. advsync.py's switch tap leaves it up when the phone's fitness link is off (Pixel, 2026-11-24: a killed
    account.py run left it over SETTINGS, and home.start read it as a tag's list): OK, which changes nothing"""
    hit = ui.label(texts, "OK")
    return ui.center(hit) if hit and "FITNESS NOT ENABLED" in ui.joined(texts) else None


def ios_update(texts):
    """iOS's own 'iOS 27.3 Beta 2 Not Installed / The update will try again later.' box over the home screen, OK its
    only button (iPhone, 2026-11-24 05:25: Spotlight wouldn't open under it, and /gymfeed stopped after 3 tries): OK"""
    if ui.ANDROID:
        return None
    j = ui.joined(texts)
    hit = ui.label(texts, "OK")
    return ui.center(hit) if hit and ("NOT INSTALLED" in j or "TRY AGAIN LATER" in j) else None


def stop_photos(texts):
    """a PokéStop's photo page: its name across the top left, its photo in the middle, '2 PHOTOS' bottom right and the
    round X bottom middle. A late tap that landed on the map opens it (iPhone, 2026-11-26: /gift stopped on '24 Hour
    Fitness', and opening the game again came back to it). The photo's own text reads different each time: never
    used. -> the X"""
    photos = any(re.fullmatch(r"\d*\s*PHOTOS?", ui.norm(t[4])) and t[0] > 0.6 and t[1] > 0.88 for t in texts)
    title = any(t[0] < 0.2 and 0.09 < t[1] < 0.2 and any(c.isalpha() for c in t[4]) for t in texts)
    return base.X_BUTTON if photos and title and len(texts) <= 10 \
        and not any("SEARCH" in ui.up(t) for t in texts) else None


# name, where its tap goes, what the log says, seconds the box takes to go
BOXES = (
    ("trade box", trade_ok, "a trade's box is up ({}): tapping OK", 1.5),
    ("trade limit", trade_limit_ok, "the daily trading limit box is up: tapping OK", 1.5),
    ("manage favorite", manage_favorite, "the Manage Favorite Search box is up: its X", 1.0),
    ("search name", search_name, "the Set Search Name box is up: CANCEL", 1.0),
    ("exit", exit_box, "'exit Pokémon GO?' is up: CANCEL", 1.5),
    ("evolve", evolve_box, "an 'evolve?' box came up: NO", 1.0),
    ("friend card", friend_card, "a new friend level card is up: closing it", 1.0),
    ("badge card", badge_card, "a 'Gym Badge Earned!' card is up: its X", 1.0),
    ("passenger", passenger, "'going too fast' popup: tapping I'M A PASSENGER", 1.5),
    ("challenge", challenge, "a Weekly Challenge box is up: {}", 1.5),
    ("party done", party_done, "a finished Party Challenge is up: tapping CLAIM REWARD", 2.5),
    ("walk reward", walk_reward, "Adventure Sync's weekly reward is up: CLAIM REWARD, then its X", 2.5),
    ("party pick", party_pick, "the party's challenge picker is up: its top challenge, then START", 1.0),
    ("party rejoin", party_rejoin, "'Continue Party Play?' is up: tapping REJOIN PARTY", 2.5),
    ("party leave", party_leave, "'leave your party?' is up: tapping NO", 1.5),
    ("party ended", party_ended, "the party has ended: tapping OK", 1.5),
    ("party summary", party_summary, "the party's summary is up: closing it", 1.5),
    ("leave encounter", encounter_leave, "'leave this encounter?' is up: YES (it stays on the party page)", 2.0),
    ("encounter", encounter, "a catch screen is up (Party Play): the running man to leave it", 2.0),
    ("news", news, "an event's news card is up: tapping DISMISS", 1.5),
    ("weather", weather, "a Weather warning is up: tapping I AM SAFE", 1.5),
    ("safety", safety, "the 'Stay Aware of Your Surroundings' warning is up: tapping OK", 1.5),
    ("rocket radar", rocket_radar, "a new Rocket Radar is up: tapping EQUIP, its only button", 2.5),
    ("mirroring welcome", mirroring_welcome, "iPhone Mirroring's welcome page is up: tapping Not Now", 2.0),
    ("fitness off", fitness_off, "'Adventure Sync: Fitness not enabled' is up: tapping OK", 1.5),
    ("ios update", ios_update, "iOS's 'update not installed' box is up: tapping OK", 1.0),
    ("mysterious", mysterious, "'A mysterious Pokémon has appeared!' is up: tapping LATER", 1.5),
    ("battery saver", battery_saver, "Android asks to turn on Extreme Battery Saver: tapping No thanks", 1.0),
    ("stop photos", stop_photos, "a PokéStop's photo page is up (a tap landed on the map): its X", 1.5),
)


# buttons that leave a box or screen nobody listed here, without doing anything: home.unstick taps one on the iPhone
# (no Back key) when no box or page above knows the screen. First found in this order. Never YES, OK, CONFIRM, EXIT
# (a raid lobby's), or anything that spends or changes. TRY AGAIN: 'Error: An error occurred' (iPhone 2026-11-11)
SAFE_WORDS = ("CANCEL", "CLOSE", "NO", "NOT NOW", "MAYBE LATER", "NO THANKS", "DISMISS", "TRY AGAIN")


def safe_button(texts):
    """a button that only leaves (SAFE_WORDS), read as the whole text and nothing more ('No. 25' on a Pokédex page
    isn't NO), under the status bar. -> (word, (fx, fy)), or None"""
    for word in SAFE_WORDS:
        t = next((t for t in texts if t[1] > 0.1 and re.sub(r"[^A-Z ]", "", t[4].upper()).strip() == word
                  and not re.search(r"\d", t[4])), None)
        if t:
            return word, ui.center(t)
    return None


def which(texts):
    """the box up on this screen -> (name, (fx, fy), log line, wait), or None"""
    for name, where, say, wait in BOXES:
        if name in HANDS_OFF:
            continue
        at = where(texts)
        if at:
            detail = trade_box(texts) if name == "trade box" else \
                ui.summary([t for t in texts if ui.is_word(t[4], "MAYBE LATER", "LETS GO", "CLAIM REWARDS")], 30)
            return name, at, say.format(detail), wait
    return None


def over_any(texts):
    """a box that can come up over any screen, in any loop, while the screen under it still reads as itself: Android's
    battery saver, 'You're going too fast!' or a 'Weather warning' (iPhone 2026-12-31: over the list, it ate every tap
    on the search bar, and the run stopped). -> where its button is, or None"""
    return battery_saver(texts) or passenger(texts) or weather(texts)


def once_more(hist, name, texts, kind, did):
    """note one more time `name` was left or closed. Raises Stop (with a `kind` capture) when that makes more than
    MAX_AGAIN times in AGAIN_WINDOW seconds: its way out doesn't work. hist: the caller's {name: [times]}"""
    now = time.time()
    if hist.get(name) and now - hist[name][-1] < 8:  # back so soon: most likely the tap that closes it did nothing
        base.tap_missed(f"{kind} {name}")
    hist[name] = [t for t in hist.get(name, []) if now - t < AGAIN_WINDOW] + [now]
    if len(hist[name]) > MAX_AGAIN:
        base.keep_capture(kind)
        raise base.Stop(f"{did} {MAX_AGAIN} times in {AGAIN_WINDOW}s and it keeps coming back: {ui.summary(texts, 120)}")


def clear(texts, bounds):
    """close the box up on this screen, if one is. -> its name, or None when no box is up. Raises Stop when the same
    box keeps coming back"""
    got = which(texts)
    if not got:
        return None
    name, (fx, fy), say, wait = got
    once_more(closed, name, texts, "popup", f"closed the {name} box")
    base.log(f"  {say}")
    base.click(fx, fy, bounds, fuzz=0.004)
    time.sleep(wait)
    if name == "party pick":  # its START only works once a challenge is picked
        _, texts, _, bounds = base.look()
        start = party_start(texts)
        if start:
            base.click(*start, bounds, fuzz=0.004)
            time.sleep(2.5)
    if os.environ.get("POGO_PROVE") == "box-closed":  # (a fresh look only in a --prove run for it)
        left = which(base.look()[1])
        base.proof("box-closed", not left or left[0] != name, name)
    return name


if __name__ == "__main__":
    for png in sys.argv[1:]:
        got = which(ui.ocr(png))
        print(f"{png}: {got[0]} at {got[1][0]:.3f},{got[1][1]:.3f}" if got else f"{png}: no box")
