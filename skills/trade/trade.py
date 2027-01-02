#!/usr/bin/env python3
"""/trade: local trades between the user's two accounts, regular trades only.

  python3 trade.py [--limit N] [--done N]
  python3 trade.py look          (what the script reads on each phone; taps nothing)
  python3 trade.py restart       (force-close and reopen Pokémon GO on both phones; trades nothing)
  python3 trade.py --rehearse N  (N rounds up to the confirm screen, never confirmed: for timing)

One phone: POGO_PHONE=android (or ios) trades on that phone alone, with whoever sends it a local trade request by
hand from another phone. It opens the Friends tab until the request shows at its top (a request only shows on a list
opened after it came: up to 5 looks, out to the map and back in between; a Remote Trade request is never taken), taps
it, joins with LOCAL TRADE, offers the newest of the same piles (the species it needs candy of first), waits for the
other side's pick, and confirms only a regular cost. Anything else: it backs out and looks for the next request. It
stops when 5 looks find none. With no POGO_PHONE (or both): the two phones, as below.

HashTagAJay plays on the iPhone (iPhone Mirroring on the Mac), CyrillJan on the Android phone (adb). Each phone is
driven by its own phone.py process. A run reads who is signed in on each phone first. Both on one account: the Pixel
switches to the other one (account.py, Pixel only), so both on HashTagAJay puts CyrillJan on the Pixel, and both on
CyrillJan puts HashTagAJay on the Pixel and the phones trade the other way round (the user, 2026-11-22). A touch on the Mac pauses the iPhone's side until the Mac has been idle 5 s (base.yield_to_user).

Each round: both phones go to the other account's friend page (map -> profile -> FRIENDS -> SEARCH -> name -> X on
the gift), both tap LOCAL TRADE, each picks the newest Pokémon of a typed search (its pile and a distance, maybe
with '&countcandy0-2499' added; never a favorite or a purified one, LEAVE_OUT), NEXT, and on the confirm screen both costs must read
a regular 100 Stardust, 80 on a Friday (white on blue; a special trade shows purple on pink) and, for a far-apart pair, the catch
spots must be 100+ km apart. Then CONFIRM on both. A special trade's cost (more than a regular one, or purple on pink)
is never confirmed: pokedb says whose pick makes it special (a legendary, mythical or Ultra Beast, or a species the
other account has no read or MY RECORDS size of, like CyrillJan's Ludicolo on 2026-12-07). Both back out, and from then on that phone
(both, when pokedb can't tell: a shiny one, which pokedb doesn't know) offers the next one of its search. A purified
one makes a trade special too (the user, 2026-12-08: on 11-28 a purified Litwick or Fraxure, most likely), and
pokedb doesn't know it either: every search leaves it out (LEAVE_OUT), so it's never offered. The run goes on (the user,
2026-12-08). More than SPECIAL_SKIPS of them in one run stops it. Each phone goes at its own speed: it picks as soon as its own search
is on, and closes its result screen and taps LOCAL TRADE again as soon as its result screen shows.
Each account gets a trade's candy for the Pokémon it sends. A far-apart pair (one 0-100km, one 100+km) gives the
most, so it goes where the candy is needed (under 2,500): PLANS, first one with Pokémon left on both phones wins.
When only 0-100km ones are left on both, they're traded with each other, the species with 2,500+ candy first. Then it stops, and the 100+km ones are kept
for another day.
On a trip (away(): the Mac's clock isn't on home's time, settings.py's home_tz) the two distances swap: the ones caught
800+ km from here, around home, stand in for the 0-100km ones, and the ones caught 0-799 km from here for the 100+km
ones (the user, 2026-12-28: a run in the East stopped after one trade, with 87 East ones and about 900 San Francisco
ones left). So every far pair uses up a home one, home ones are traded with each other last, and two caught on the
trip never are: those go home, for far pairs there.
At most 99 trades a day (one is left for a special trade by hand), counted in .state.json;
--done N says N were already made today. --limit N: at most N trades this run (default 48).
When HashTagAJay has no #GIV left to trade (0-100km and 100+km both out) and CyrillJan still has some, HashTagAJay
offers its Leftovers search instead (leftover.QUERY, the user 2026-12-22), right in the open picker: no trip to the map
(the user, 2026-12-31). First each of its two piles (Leftovers, and Transfer below) is searched once whole, with no
distance or candy part (wide). One with none is out, and none of its longer searches is typed. Each Leftovers one is
judged when it's picked (the user, 2026-12-24): the appraise
button on the picked Pokémon's screen shows its IVs, and the rule book gives its tag (leftover.py). Transfer or GIV:
it's traded, unless its IVs make a PvP name: then it's PvpC. Any other tag: it goes back, and the next one is picked. A
trade can't tag, so those tags wait in .state.json and go on together when the run ends, with the PvpC tag for
everything in the saved searches PvpC1 and PvpC2. One it isn't sure of is passed over too, with no tag. When Leftovers is out too, HashTagAJay offers its Pokémon tagged Transfer that were never traded
(TRANSFERS, the user 2026-12-24): a trade pays more Candy than a transfer. These two piles go by distance, for the most
Candy and Candy XL (the user, 2026-12-24): first the pairs 100+ km apart of both piles (4 Candy, 1 Candy XL), then the
ones surely 10+ km apart (3 Candy), then the rest (2 Candy). STAGES has the order.
None of this happens on a Friendship Friday, in an event, or with one phone.
Fridays are Friendship Fridays: every trade gives 2 Candy XL and double the lucky odds, so a Friday run trades only
the ones tagged 2XL, on both phones. The rules above stay, with #2xl in place of giv, and each search keeps only
families its account is short of Candy XL of: under 360, or for a Team Future/Ideal line (its #1 non-mega raid
attacker) 360 for each 100% the account has of that pick, up to 1,800 (xl_bars). One that reaches its bar mid-run
isn't offered again. No GIV on a Friday,
and no 2XL any other day. A regular trade costs 80 Stardust on a Friday (20% off). A Friday whose confirm screen shows
100 has no Friendship Friday (Niantic skips one now and then): nothing is traded, and the run (and the rest of the
day's runs) goes on with the other days' rules. A run stops at midnight if that
changes what it may trade.
A lucky-trade event (EVENTS: its dates and each account's pile) swaps GIV for its own pile on each phone, typed: Nov
24-30 2026, HashTagAJay's '#Old&age366-730' (caught 1-2 years ago, raising the lucky odds) for CyrillJan's '#Reroll'.
The #Old pile leaves out every special trade it can search for (NOT_SPECIAL: shadow, shiny, background,
costume, Gigantamax, legendary, mythical, Ultra Beast; purified: LEAVE_OUT, in every pile). Each pile goes with its account, so with the phones the other
way round each one types the other's pile.
The same far-apart and needy-candy plans, and the run stops when either pile is out (no GIV then). A Friendship Friday
inside one still trades 2XL; a Friday with no Friendship Friday trades the event's piles. A run stops when an event
starts or ends.
Log and captures go in runs/<time>/.

Keep both phones on and both games open. A long pause on the iPhone during a trade can let the game's trade timer run
out: that round starts over. Trades made by hand aren't counted: pass --done N. Two runs of the default 48 come to 96.
The picker keeps the last search: when the bar already shows the one it wants, it isn't typed again.
A failing trading service (its box, or a CONFIRM it never answers) restarts the game on both phones and starts the
round over (the user, 2026-12-29); it stops when that comes RESTARTS + 1 times with no trade in between. An expired
trade only backs both phones out to the friend page and starts the round over; after 4 in a row it stops. If the
special trades left go down during a run, it stops.
When the game says an account has reached its daily trading limit (trades with other friends count too), the run
ends there, done for the day.
"""
import argparse, datetime, json, os, random, re, shutil, statistics, subprocess, sys, threading, time, zoneinfo
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import ui
import base
from base import Stop, log
from search import amp, amp_as_8, bar_y, count_read, dex_list, dex_outside
from home import main_menu, map_or_blank, profile as me_tab
from session import TROUBLE
import home, popups, pages, rules, pokedb, pvp, leftover, settings

STATE = os.path.join(HERE, ".state.json")
PER_DAY = 99  # the game allows 100: one is kept for a special trade made by hand
DOWN_S = 600  # a stop this soon after the trading service failed is put down to the server
RESTARTS = 2  # restarts of the game for a failing trading service, with no trade in between, before a run stops
PER_RUN = 48  # a run makes at most this many (--limit): two runs (96) stay under PER_DAY, one leaves trades for other friends
NEED = "&countcandy0-2499"  # typed after a pile: only species this account has under 2,500 candy of
BAR_A = 30  # the Pixel's bar shows about this many characters of a long search, from its start
# Every pile leaves out favorites (the user, 2026-12-01): a starred GIV Elgyem hung the iPhone's NEXT three times in a
# night (2026-11-30). And purified ones (the user, 2026-12-08): a purified one makes the trade special (800+
# Stardust, never confirmed), and pokedb can't tell it.
# On the iPhone it goes right after the pile (its bar shows a search's end), on the Pixel last
# (its bar shows a search's start): either way the part each bar shows, that tells the plans apart, stays as it was.
# So the saved 0-100km / 100+km searches (plain, the user taps them by hand) aren't used: every search is typed
LEAVE_OUT = "&!favorite&!purified"
ANYWHERE = 99999  # km: farther than any two spots on Earth. Not 20040, and not left open ('distance0-'): either is
# within 3 letters of 'distance0-100', so near_bar could take one's bar for the other's


def capped(tags, who):
    """what a pile adds to leave out families at their Candy XL bar: the 2XL pile (a Friendship Friday's 2 Candy XL)
    only the families who (the pile's account) is still short of, so one that reaches its bar mid-run isn't traded on
    (the user, 2026-12-11). GIV gets nothing: most GIVs are for other reasons (Candy, distance, medals, eggs)"""
    return xl_bars(who) if tags.lower() == "#2xl" else ""


BARS = {}  # who -> xl_bars' search part, built once a run


def xl_bars(who):
    """-> the 2XL search part for who: under rules.XL_CAP Candy XL, or (the user, 2026-12-11) a Team Future/Ideal
    line under its own bar, XL_CAP for each 100 who has of its #1 non-mega pick, up to TEAM_SLOTS (the bar
    verdict.team_short tags 2XL by: tradeable.team_xl_need, from who's newest team100 count). A line the count
    doesn't have keeps XL_CAP. Searches have no parentheses, so it's '(under XL_CAP, or a team line) and, for each
    team line, (not that line, or under its bar)', the 'not' as the dex ranges around the line"""
    if who in BARS:
        return BARS[who]
    sys.path.append(os.path.join(HERE, "..", "cleanup"))
    import tradeable
    m = tradeable.Model()
    need, f = tradeable.team_xl_need(m, m.by, who)
    lines = {}  # the line's dex numbers -> (its bar, its pick)
    for sid, v in need.items():
        if v:
            dexes = tuple(sorted({m.dex(s) for s in m.family(v[1])}))
            lines[dexes] = max(lines.get(dexes, (0, "")), (v[0], v[1]))
    q = f"&countcandyxl0-{rules.XL_CAP - 1}"
    if lines:
        q += "," + ",".join(dex_list(d) for d in sorted(lines))
        q += "".join(f"&{dex_outside(d)},countcandyxl0-{bar - 1}" for d, (bar, _) in sorted(lines.items()))
    log(f"{who}'s 2XL Candy XL bars: " + (", ".join(f"{pick} line {bar}" for bar, pick in lines.values())
                                         or f"all {rules.XL_CAP}") + f" (team100: {f or 'none'})")
    BARS[who] = q
    return q


TAIL_A = LEAVE_OUT  # the end of every Android pile: set_piles adds capped()


def needy(q):
    """q with NEED: at the end, or right after the distance when q starts with it (a long Android pile). Before a last
    TAIL_A (the Pixel's), so the Pixel's bar still shows it"""
    tail = TAIL_A if q.endswith(TAIL_A) else ""
    q = q[:len(q) - len(tail)]
    if q.startswith("distance"):
        head, rest = q.split("&", 1)
        return f"{head}{NEED}&{rest}{tail}"
    return q + NEED + tail


HOME_KM = 800  # on a trip, caught this far from here counts as caught at home (the nearest other time zone's cities are)
TRIP = False  # main() and solo_main() set it (away()) before the piles


def away():
    """on a trip? The Mac's clock isn't on home's time (settings.py's home_tz). A trip inside home's time zone doesn't
    show"""
    tz = settings.S["home_tz"]
    now = datetime.datetime.now().astimezone()
    return bool(tz) and now.utcoffset() != now.astimezone(zoneinfo.ZoneInfo(tz)).utcoffset()


def set_trip():
    """TRIP, for this run's searches: before set_piles or plain_piles"""
    global TRIP
    TRIP = away()
    if TRIP:
        log(f"on a trip (not on {settings.S['home_tz']} time): the ones caught {HOME_KM}+ km from here go first, "
            f"two caught under {HOME_KM} km from here aren't traded with each other")


def set_piles(tags, tags_a=None, ios=rules.TAKER, android=rules.GIVER):
    """what this run trades: each phone's two piles, typed, favorites and purified ones left out (LEAVE_OUT), and PLANS. tags: the iPhone's pile, tags_a the Android's (None: the same). NEAR_I, FAR_I and NEAR_A, FAR_A: 0-100 km
    and 100+ km. RICH_I, RICH_A: the 0-100km ones of species this account has 2,500+ candy of.
    A long search doesn't fit in the bar: the iPhone shows its end, the Pixel its first ~30 characters. So the candy
    part goes last on the iPhone and right after the distance on the Pixel: NEAR_A + NEED and NEAR_A +
    "&countcandy2500-" look the same for 30 characters. An Android pile too long for that (the event's #Old one, when
    the phones are the other way round) goes after the distance and NEED instead (needy), as RICH_A does.
    PLANS: (iPhone search, Android search, why: {ios} and {android} are the phones' accounts), in order: the first
    with Pokémon left on both phones is traded. Each account gets candy for the one it sends, so a needy search keeps
    the far-apart bonus for species that account needs.
    On a TRIP, NEAR_* are the ones caught around home (HOME_KM+ from here) and FAR_* the ones caught this side of that.
    0-100km with 0-100km trades the 2,500+ candy ones first: the needy 0-100km ones are kept for a far-apart pair later.
    ios, android: each phone's account (sort_accounts; one-phone mode keeps these defaults, as plain_piles does).
    The 2XL pile leaves out families its account is at its Candy XL bar of (capped: XL_CAP, or a team line's own
    bar), so a family that reaches it mid-run stops being offered: it goes with LEAVE_OUT, where each bar doesn't
    show it (TAIL_A: the Pixel's end)"""
    global NEAR_I, FAR_I, NEAR_A, FAR_A, RICH_I, RICH_A, PLANS, PARTS, TAIL_A
    tags_a = tags_a or tags
    TAIL_A = LEAVE_OUT + capped(tags_a, android)
    near, far = (f"{HOME_KM}-", f"0-{HOME_KM - 1}") if TRIP else ("0-100", "100-")
    same = "home with home" if TRIP else "0-100km with 0-100km"
    NEAR_I, FAR_I = (f"{tags}{LEAVE_OUT}{capped(tags, ios)}&distance{d}" for d in (near, far))
    NEAR_A, FAR_A = f"{tags_a}&distance{near}", f"{tags_a}&distance{far}"
    if len(f"{tags_a}&distance100-&c") > BAR_A:  # the Pixel's bar would show the pile alone: the distance goes first
        NEAR_A, FAR_A = f"distance{near}&{tags_a}", f"distance{far}&{tags_a}"
    NEAR_A, FAR_A = NEAR_A + TAIL_A, FAR_A + TAIL_A
    RICH_I = NEAR_I + "&countcandy2500-"
    RICH_A = f"distance{near}&countcandy2500-&{tags_a}{TAIL_A}"
    PLANS = [(needy(NEAR_I), needy(FAR_A), "both need the candy"), (needy(FAR_I), needy(NEAR_A), "both need the candy"),
             (needy(NEAR_I), FAR_A, "{ios} needs the candy"), (needy(FAR_I), NEAR_A, "{ios} needs the candy"),
             (NEAR_I, needy(FAR_A), "{android} needs the candy"), (FAR_I, needy(NEAR_A), "{android} needs the candy"),
             (RICH_I, RICH_A, f"{same}, both 2,500+ candy"),
             (RICH_I, NEAR_A, same + ", {ios}'s 2,500+ candy"),
             (NEAR_I, RICH_A, same + ", {android}'s 2,500+ candy"),
             (NEAR_I, NEAR_A, same)]  # no far-apart bonus: the 100+km ones are kept for another day
    # PLANS by how far apart the pair is, for STAGES. far: also when neither account needs the candy (a far pair pays a
    # Candy XL). mid: one caught 0-10 km from here and one 20-100 km are 10+ km from each other, whatever the direction.
    # On a TRIP no search tells how far apart two home ones are: no mid
    at = lambda q, d: q.replace("distance0-100", f"distance{d}")
    PARTS = {"far": PLANS[:6] + [(NEAR_I, FAR_A, "far apart"), (FAR_I, NEAR_A, "far apart")],
             "mid": [] if TRIP else [
                     (at(NEAR_I, "20-100"), at(NEAR_A, "0-10"), "10+ km apart"),
                     (at(NEAR_I, "0-10"), at(NEAR_A, "20-100"), "10+ km apart")],
             "near": PLANS[6:]}


# A lucky-trade event (the user, 2026-11-24): while one is on, CyrillJan's #Reroll pile goes to HashTagAJay, for
# HashTagAJay's Pokémon caught 366-730 days ago (an old one raises the lucky odds; a lucky Reroll has every IV 12+.
# Nothing 2 years or older is spent: the user).
# #Old is tagged by age alone, so it holds special trades the confirm screen won't take (a stop, the user 2026-11-28):
# NOT_SPECIAL leaves them out (purified: LEAVE_OUT, in every pile). It goes right after the tag: the iPhone bar shows a search's end, and the distance and
# candy terms there tell the plans apart. A run stops when either pile runs out: no GIV in an event. A Friendship
# Friday inside one still trades 2XL. (start, end, {account: its pile}), local time: each pile goes with its account,
# on whichever phone that account is (sort_accounts)
NOT_SPECIAL = "".join(f"&!{t}" for t in ("shadow", "shiny", "background", "costume", "gigantamax",
                                         "legendary", "mythical", "ultrabeast"))
# HashTagAJay's last pile, once GIV and Leftovers are out (the user, 2026-12-24). No 100% ones (rules.ALWAYS_KEEP; the
# rule book never tags a 98% or 100% one Transfer, and no search finds just the 98% ones)
TRANSFERS = f"#{rules.TRANSFER}&!traded&!4*" + NOT_SPECIAL
EVENTS = [(datetime.datetime(2026, 11, 24, 10, 0), datetime.datetime(2026, 11, 30, 20, 0),
           {rules.TAKER: "#Old&age366-730" + NOT_SPECIAL, rules.GIVER: "#Reroll"})]


def event_now():
    """the lucky-trade event on now: {account: its pile}, or None"""
    now = datetime.datetime.now()
    return next((piles for start, end, piles in EVENTS if start <= now < end), None)


def plain_piles(ios=rules.TAKER, android=rules.GIVER):
    """a day with no Friendship Friday: the event's piles while one is on, else GIV on both. -> what's traded.
    ios, android: each phone's account (sort_accounts; one-phone mode keeps these defaults), so each phone types its
    own account's event pile"""
    ev = event_now()
    if ev:
        for acct in (ios, android):
            if acct not in ev:
                raise Stop(f"the lucky-trade event has no pile for {acct}")
        set_piles(ev[ios], tags_a=ev[android], ios=ios, android=android)
        return f"the lucky-trade event: {ios}'s {ev[ios]} (iPhone) for {android}'s {ev[android]} (Android)"
    set_piles("giv", ios=ios, android=android)
    return "GIV"


def giv_out(p, specials):
    """has this phone no GIV one left to trade, 0-100km or 100+km? Both phones are in the picker (plan found no pair).
    A search read empty isn't run again; any other count can be old (a needier search traded its last one)"""
    left = specials["left"][p.name]
    for q in (NEAR_A, FAR_A) if p.android else (NEAR_I, FAR_I):
        if not known_empty(left, q):
            left[q] = max(0, search_for(p, q) - specials.get("skip", {}).get(f"{p.name}|{q}", 0))
        if left.get(q):
            return False
    return True


def wide(p, q):
    """pile q's search with every distance, no candy part: a 0 means none of its other searches finds one. The distance
    term is there because the bar's readers know a search by it (bar), at the end the phone's bar shows (set_piles)"""
    every = f"distance0-{ANYWHERE}"
    return f"{every}&{q}{LEAVE_OUT}" if p.android else f"{q}{LEAVE_OUT}&{every}"


def span(term):
    """a range term -> (its word, lowest, highest): 'distance0-100', 'distance100-' (up to ANYWHERE), 'countcandy2500-'.
    None: not one"""
    m = re.fullmatch(r"(distance|countcandy)(\d+)-(\d*)", term)
    return m and (m[1], int(m[2]), int(m[3]) if m[3] else ANYWHERE if m[1] == "distance" else float("inf"))


def inside(q, other):
    """does everything q finds show in other's results too? Yes when each of other's '&' terms is in q, as it is or as a
    narrower range. So other finding none means q finds none"""
    terms = q.split("&")
    def has(term):
        s = span(term)
        return term in terms or s and any(
            t and t[0] == s[0] and s[1] <= t[1] and t[2] <= s[2] for t in map(span, terms))
    return all(has(term) for term in other.split("&"))


def known_empty(left, q):
    """left: {search: how many} this phone read. Is q empty for sure: read empty, or inside a search read empty? Counts
    only go down in a run, and one passed over (judged, or special) in a search is passed over in the ones inside it"""
    return any(n < 1 and inside(q, other) for other, n in left.items())


def use_leftovers(phones, specials):
    """HashTagAJay is out of GIV and the other account isn't: which of its two other piles has any? Both phones stay in
    the picker. -> the STAGES worth trying, [] when there's nothing to swap for"""
    taker = next(p for p in phones if p.account == rules.TAKER)
    giver = next(p for p in phones if p is not taker)
    if not giv_out(taker, specials) or giv_out(giver, specials):
        return []
    log(f"{taker.account} has no GIV left: looking for any {' or '.join(OTHER_PILES)} first")
    left = specials["left"][taker.name]
    for q in OTHER_PILES.values():
        left[wide(taker, q)] = search_for(taker, wide(taker, q))
    stages = [s for s in STAGES if not known_empty(left, wide(taker, OTHER_PILES[s[0]]))]
    if any(name == "Leftovers" for name, _ in stages):
        taker.call(op="warm", who=taker.account)  # the rule book, now: a missing species list stops here
        specials["leftovers"] = True  # the run's end tags PvpC1 and PvpC2
    return stages


def put_tags(taker, shortcuts):
    """the run's end, HashTagAJay's phone on the friend page: out to the storage for the tags waiting in .state.json
    (to_tag). shortcuts: PvpC1's and PvpC2's too"""
    found = state().get("to_tag", [])
    to_map(taker)
    n = taker.call(op="leftovers", who=taker.account, found=found, shortcuts=shortcuts)["n"]
    base.write_json(STATE, {**state(), "to_tag": []})
    log(f"{taker.name}: tagged {n}")


OTHER_PILES = {"Leftovers": leftover.QUERY, "Transfer": TRANSFERS}  # what HashTagAJay offers once its GIV is out
# after GIV: (HashTagAJay's pile, which PARTS of the plans), best paid first. A far Transfer one comes before a near
# Leftovers one, or the near one uses up a GIV of CyrillJan's that the far one could go with
STAGES = [(name, part) for part in ("far", "mid", "near") for name in OTHER_PILES]


def use_stage(phones, specials, stage):
    """the searches and plans of one of STAGES from now on. No tap: both phones can stay in the picker"""
    name, part = stage
    q = OTHER_PILES[name]
    ios, android = (q if p.account == rules.TAKER else "giv" for p in phones)
    set_piles(ios, tags_a=android, ios=phones[0].account, android=phones[1].account)
    specials["part"] = part
    log(f"trading {rules.TAKER}'s {name} for {rules.GIVER}'s GIV, {part} pairs")


def mode():
    """what a run may trade now: "friday", "event" or "giv". A run stops when it changes (midnight, an event's end)"""
    return "friday" if friendship_friday() else "event" if event_now() else "giv"


set_piles("giv")  # main() switches a Friday run to #2xl and an event run to its piles


def friendship_friday():
    """a Friday, and no confirm screen read today's regular cost: Niantic skips one now and then (2026-11-13, GO Wild
    Area week: 100 Stardust on a Friday). The trade screen says, the calendar doesn't"""
    return datetime.date.today().weekday() == 4 and state().get("no_friday") != today()


MIN_KM = 100
EARTH_KM = 20040  # the farthest two spots on Earth can be apart
SPECIAL_SKIPS = 6  # special pairs skipped in one run before it stops
SKIPS = 3  # pairs caught under MIN_KM apart: how many of the Android's next ones to try before stopping
REGULAR_COST, REGULAR_READS = 100, {"100"}  # Stardust for a regular trade between these two accounts
RUN_MODE = None  # what this run trades (mode()), set by main(): check_confirm tells a day that changed mid-round
COST, COST_READS = REGULAR_COST, REGULAR_READS  # this run's (main() switches them on a Friday). READS: all digits, still it
FRIDAY_COST, FRIDAY_READS = 80, {"80", "180"}  # 20% off on Fridays. (The iPhone reads the Stardust icon as a 1: 180)
OK_WARNINGS = ("MAX MOVE LEVELS WILL BE RESET", "MEGA LEVEL WILL BE RESET")  # (mega level: user OK, 2026-11-07); trade warnings tapped YES; any other one stops the run
COST_BOX = (0.34, 0.49, 0.62, 0.55)  # where the confirm screen's Stardust cost is, with room on its right for a long one
X_BUTTON = (0.5, 0.935)  # the round X at the bottom middle (gift, result, friend page, picker)
APPRAISE_BUTTON = (0.867, 0.934)  # on the picked Pokémon, bottom right (iPhone, 2026-12-22; no text on it to read)
SORT_BUTTON = (0.838, 0.937)
TAPS = 9  # how many times to tap LOCAL TRADE before stopping: 5 s, then 10 s apart (~85 s in all)
HALF_MADE = ("warning", "confirm")  # a pick is made: right after LOCAL TRADE, a trade left from before
IN_TRADE = ("picker", "lobby", "sortmenu")
AFTER_PAUSE = ("friend", "friends", "lobby")  # where a trade's result screen leaves the iPhone when it showed under a pause


class Expired(Stop):
    """the game canceled the trade before both confirmed: nothing traded, the round can start over"""


class ServiceDown(Expired):
    """the trading server failed ("Trading service temporarily unavailable"): the round starts over"""


class Unanswered(ServiceDown):
    """the trading server never answered a CONFIRM: the tap landed (the round buttons at the top went grey), and the
    button never turned to CANCEL (iPhone, 2026-12-28, 21 s and 6 taps, 2 minutes after "Trading service temporarily
    unavailable"). This trade didn't go through, even when the other phone confirmed"""


class OutOfRange(Expired):
    """"... is out of range for trading" after LOCAL TRADE, with the phones side by side: nothing traded. The next
    round taps its OK and LOCAL TRADE again. main() stops the run if it keeps coming"""


class NoFriday(Stop):
    """a Friday run's confirm screen shows the regular cost: no Friendship Friday this week. Nothing traded. main()
    goes on with the other days' rules"""


class DayChanged(Stop):
    """midnight or an event's start or end came mid-round: the confirm screen shows the new day's cost (11-27, 00:00:18:
    a Thursday round's confirm showed Friday's 80). Nothing traded. main() backs both out and ends the run"""


class SpecialPair(Stop):
    """the confirm screen shows a special trade's cost: nothing traded. skip: [(phone name, its search, tile index)]
    of the picks that make it special. main() backs both out, and those tiles aren't offered again this run"""
    def __init__(self, msg, skip, pair=()):  # pair: the two picks' names
        super().__init__(msg)
        self.skip, self.pair = skip, pair


class Rejoined(Expired):
    """LOCAL TRADE took a phone back into a trade left half-made, not a new one. Nothing confirmed: main() backs both
    out of it, and the round starts over"""


class SpecialCost(Stop):
    """check_confirm read a special trade's cost: trade_once works out whose pick it is (SpecialPair)"""


class DailyLimit(Stop):
    """the game says an account has made its 100 trades today ("Daily trading limit reached", "... has reached the
    daily trading limit"): trades by hand or with other friends count too, so it can come before PER_DAY. main()
    ends the run there, done for the day"""


class Lost(ServiceDown):
    """iPhone Mirroring lost the iPhone mid-run ("Connection Interrupted"): open Mirroring again, then the round
    starts over. Before both confirmed nothing traded; after, the trade went through and is counted"""


# ---------- the two phones ----------

def paused_so_far():
    """the seconds the iPhone's process has been paused for the user (its own clock already leaves them out)"""
    try:
        with open(ui.PAUSE_FILE) as f:
            return float(f.read())
    except (OSError, ValueError):
        return 0.0


class Phone:
    def __init__(self, name, android, account, friend):
        self.name, self.account, self.friend, self.android = name, account, friend, android
        env = dict(os.environ)
        env.pop("POGO_PHONE", None)
        if android:
            env["POGO_PHONE"] = "android"
        self.proc = subprocess.Popen([sys.executable, os.path.join(HERE, "phone.py"), name], env=env, text=True,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.texts, self.path, self.screen = [], None, "?"
        self.live = False  # in a trade: from here an "expired" box means start the trade over
        self.stale = False  # a pause changed the screen under a tap: nothing more is sent until the next look
        self.fresh = False  # nothing tapped, typed or keyed since the last look
        self.landed = None  # when this phone's last result screen showed
        self.cooled = False  # a "Trade cooldown" box was kept as a capture this run
        self.reconfirmed = False  # the game took this trade's CONFIRM back, and it was tapped again (confirm_again)
        self.ran = None  # the search this run last put on. A long one left from before can look like another in the bar

    def call(self, **req):
        if req["op"] not in ("look", "count", "missed"):
            self.fresh = False
        self.proc.stdin.write(json.dumps(req) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise Stop(f"{self.name}: its phone process ended")
        out = json.loads(line)
        if "error" in out:
            raise Stop(f"{self.name}: {out['error']}")
        return out

    def send(self, **req):
        if not self.stale:
            self.stale = "stale" in self.call(**req)

    def trace(self, what):
        """trace.txt in the run folder: each look and tap to the 1/100 s, for timing a run (a look's capture is
        taken when it's sent, before its OCR)"""
        if base.RUN_DIR:
            os.makedirs(base.RUN_DIR, exist_ok=True)
            with open(os.path.join(base.RUN_DIR, "trace.txt"), "a") as f:
                f.write(f"{time.time():.2f} {self.name} {what}\n")

    def look(self):
        t0 = time.time()
        out = self.call(op="look")
        self.stale = False
        self.texts = [tuple(t) for t in out["texts"]]
        self.path = out["path"]
        self.screen = classify(self.texts, self.path)
        self.fresh = True
        self.trace(f"look {self.screen} sent {t0:.2f} cap {out.get('cap')} ocr {out.get('ocr')}")
        if self.screen == "limit":
            self.keep("limit")
            raise DailyLimit(f"{self.name}: {self.account} has reached the game's daily trading limit")
        if self.screen == "mirroring":
            self.keep("mirroring")
            raise Lost(f"{self.name}: iPhone Mirroring lost the iPhone: {self.summary()}")
        if self.live and self.screen == "expired":
            self.live = False
            self.expired()
        return self.screen

    def now(self):
        """the screen: the last look's, when nothing was sent to the phone since. Only where the look just before
        is known to be of a settled screen (a Pixel look takes ~1.8 s in a run, an iPhone one ~0.8 s)"""
        return self.screen if self.fresh else self.look()

    def tap(self, fx, fy, fuzz=0.008):
        self.trace(f"tap {fx:.3f} {fy:.3f}")
        self.send(op="tap", fx=fx + random.uniform(-fuzz, fuzz), fy=fy + random.uniform(-fuzz / 2, fuzz / 2))
        time.sleep(0.15)

    def missed(self, what):
        """this phone's last tap did nothing: its process saves the pictures around it (base.tap_missed). Called as
        soon as that's known, before anything taps again"""
        self.call(op="missed", what=what)

    def tap_text(self, t, dy=0.0):
        x, y, w, h, _ = t
        self.tap(x + w / 2, y + h / 2 + dy, fuzz=min(0.008, w / 4))

    def type(self, text):
        self.send(op="type", text=text)

    def key(self, name):
        self.send(op="key", name=name)

    def wait(self, *screens, timeout=10, each=None):
        """look until the screen is one of screens. each: called with the phone after every look that isn't"""
        end = time.time() + timeout
        grace = end + 30  # a blank loading screen (the server is slow) holds the timeout off, this long at most
        held = paused_so_far()
        while True:
            if self.look() in screens:
                return self.screen
            if each:
                each(self)
            now = paused_so_far()  # the iPhone paused for the user: either phone may be waiting on it, and neither timed out
            end, grace, held = end + max(0.0, now - held), grace + max(0.0, now - held), now
            if self.screen in ("expired", "range"):
                self.expired()
            if time.time() > end and not (self.screen == "blank" and time.time() < grace):
                raise Stop(f"{self.name}: wanted {'/'.join(screens)}, screen is {self.screen}: {self.summary()}")
            time.sleep(0.3)

    def expired(self):
        if self.screen == "range":
            raise OutOfRange(f"{self.name}: {self.friend} is out of range for trading")
        if self.find(lambda t: "UNAVAILABLE" in ui.up(t) or "ERROR FETCHING" in ui.up(t)):
            raise ServiceDown(f"{self.name}: the trading service failed: {self.summary()}")
        raise Expired(f"{self.name}: the trade expired")

    def restart(self):
        self.call(op="restart")
        self.live = False

    def start(self):
        """Pokémon GO open and loaded, from wherever the phone is (closed too)"""
        return self.call(op="start", run_dir=base.RUN_DIR)["screen"]

    def unstick(self, backs):
        """one step out of a screen nobody knows: Android Back, iPhone reopens the game (once).
        backs: how many this trip to the friend page took already"""
        self.call(op="unstick", texts=[list(t) for t in self.texts], backs=backs)

    def find(self, pred):
        return [t for t in self.texts if pred(t)]

    def summary(self):
        return ui.summary(self.texts)

    def keep(self, tag):
        if self.path and os.path.exists(self.path):
            os.makedirs(base.RUN_DIR, exist_ok=True)
            shutil.copy(self.path, os.path.join(base.RUN_DIR, f"{time.strftime('%H%M%S')}-{self.name}-{tag}.png"))

    def close(self):
        """the run's end: lock the Pixel or quit iPhone Mirroring, then end the phone's process"""
        try:
            self.call(op="close")
        except Exception as e:
            log(f"{self.name}: couldn't close the phone: {e}")
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def both(fn, *argsets):
    """fn on both phones at once (each phone has its own process, so neither waits on the other). Waits for both,
    then raises the worst error: the trading service down, then an expired trade, then any other"""
    with ThreadPoolExecutor(len(argsets)) as ex:
        futs = [ex.submit(fn, *a) for a in argsets]
    out, errs = [], []
    for f in futs:
        try:
            out.append(f.result())
        except BaseException as e:
            out.append(None)
            errs.append(e)
    for kind in (DailyLimit, ServiceDown, Expired, BaseException):
        for e in errs:
            if isinstance(e, kind):
                raise e
    return out


def sort_accounts(ios, android):
    """each phone's account read off its profile, and set as its account and the other's friend. Both on one account
    can't trade: the Pixel switches to the other one (account.py is Pixel only). So the iPhone keeps HashTagAJay, and
    both on CyrillJan trade with HashTagAJay on the Pixel"""
    who = both(lambda p: p.call(op="who")["who"], (ios,), (android,))
    if who[0] == who[1]:
        to = next(n for n in home.TRAINERS if n != who[0])
        log(f"both phones are signed in as {who[0]}: the Pixel switches to {to}")
        who[1] = android.call(op="switch", to=to)["who"]
        log(f"{android.name}: Pokémon GO up, on {android.start()}")
    ios.account, ios.friend = who
    android.account, android.friend = who[1], who[0]
    log(f"{ios.name}: {ios.account}, {android.name}: {android.account}")


# ---------- reading screens ----------

def classify(texts, path):
    raw = [ui.up(t) for t in texts]
    words = ui.Words(texts)
    joined = " ".join(raw)
    if any(w in joined for w in TROUBLE):
        return "mirroring"  # iPhone Mirroring's own screen: it can't reach the iPhone (never on the Pixel)
    if popups.trade_limit(texts):
        return "limit"  # the account's 100 trades today are made: the run is done for the day
    if popups.manage_favorite(texts):
        return "manage"  # the Manage Favorite Search box: a tap in the search panel that landed as a long press
    if popups.trade_box(texts) == "range":
        return "range"  # "... is out of range for trading": OK
    if "EXIT POK" in joined:
        return "exit"  # Android: "Do you want to exit Pokémon GO?"
    if popups.trade_box(texts):
        return "expired"  # a trade left open too long, the other side left, or the server lost it: OK, start over
    for name, test in (("leave", pages.trade_leave), ("warning", pages.trade_warning), ("confirm", pages.trade_confirm),
                       ("sortmenu", pages.trade_sortmenu), ("waiting", pages.trade_waiting), ("lobby", pages.trade_lobby),
                       ("picker", pages.trade_picker), ("select", pages.trade_select), ("detail", pages.trade_detail),
                       ("result", pages.trade_result)):
        if test(texts):
            return name  # (pages.py has each one, so every script can leave it the way this one does)
    if "SEND GIFT" in words and "LOCAL" in words:
        return "friend"
    if pages.trade_gift(texts):
        return "gift"
    if "ADD FRIEND" in words or "INVITE" in words and "FRIENDS" in words:
        return "friends"
    if "ME" in words and ("FRIENDS" in words or "FRIENDS" in ui.tab_words(texts)) or me_tab(texts):
        return "profile"  # (iPhone, right after Mirroring opens: 'GPS signal not found' can hide the tabs for a while.
        # The trainer name with LEVEL and BUDDY tells it then; FRIENDS gets its tap once the banner goes, 2026-11-12)
    if ui.full_list(texts):
        return "storage"  # the storage's list or tags tab, left open by another skill: its X closes it (the iPhone has no Back)
    if main_menu(texts):
        return "mainmenu"  # the Poké Ball's menu: POKÉDEX, POKÉMON, SHOP, ITEMS
    return map_or_blank(path, texts)


confirm_label = pages.confirm_label


def friend_name(p):
    """the name at the top left of a friend page. It starts under the phone's clock (as /gift's name_line does): read
    without its ':' the clock was the first hit, so '622' at 18:22 closed HashTagAJay's page 11 times in a row
    (Pixel 2026-12-16). The clock ends by 0.065 on both phones, the name starts at 0.09 or lower"""
    top = [t for t in p.texts if 0.07 < t[1] < 0.16 and t[0] < 0.2 and re.fullmatch(r"[A-Za-z0-9]{3,}", t[4].strip())]
    return top[0][4].strip() if top else None


def same_name(a, b):
    """two reads of a trainer name: OCR can put a space in one ('Hash TagAJay')"""
    return re.sub(r"\s+", "", a).lower() == re.sub(r"\s+", "", b).lower()


def label(p, name):
    return ui.label(p.texts, name)


# ---------- getting to the friend page ----------

def tap_friends(p):
    """the profile's FRIENDS tab: under its word, as every tab tap, else its spot. The solid 'Failed to detect location
    (12)' banner hides the word, and a tap there goes through the banner (Pixel 2026-12-31: 90 s on the ME tab with no
    tap, then a stop). /gift's way to its list does the same"""
    friends = label(p, "FRIENDS")
    p.tap_text(friends, dy=ui.TAB_DY) if friends else p.tap(0.5, 0.1 + ui.TAB_DY)
    if not friends and os.environ.get("POGO_PROVE") == "friends-tab":
        time.sleep(1.5)
        base.proof("friends-tab", p.look() == "friends", f"{p.name}: {p.screen} after a tap on the hidden tab's spot")


def own_leftover(p):
    """a half-made trade with the other account, at a regular cost: one a stopped run of this script left (2026-11-09:
    a stop with the iPhone on a detail page left the Pixel on the confirm screen, and the next run stopped on it).
    Backing out never confirms. A special trade (made by hand) or a trade with anyone else is left alone"""
    if not p.friend or not p.find(lambda t: p.friend.lower() in t[4].lower() and t[1] < 0.2):
        return False
    return p.screen == "warning" or cost_ok(p)[0]


def stale_search(p):
    """the friend list's bar holding a search other than the friend's name (the row under the tabs, with its X):
    its text line, or None. It needs its X, or an '&' with a term on both sides: the ME tab has a line there too
    ('& 96 AD', the trainer's badge row). A long search runs under the X and the two read as one word
    ('...&!EGG&cgk', iPhone 2026-12-24: 40 taps in 90 s, then a stop)"""
    def has_x(t):
        return t[4].strip().endswith(" X") or re.search(r"[^\s&]&[^\s&]", t[4]) or p.find(
            lambda u: ui.norm(u[4]) == "X" and u[0] > 0.6 and abs(u[1] - t[1]) < 0.03)

    def bar_text(t):
        q = re.sub(r"\s+X$", "", t[4].strip())
        return (0.15 < t[1] <= 0.25 and t[0] < 0.6 and len(q) > 1 and ui.norm(q) != "TRAINER NICKNAME"
                and re.sub(r"\s*&$", "", q.lower()) != (p.friend or "").lower() and has_x(t))
    hits = p.find(bar_text)
    return hits[0] if hits else None


def to_friend(p, ours=False):
    """ours: this run's own round failed, so a half-made trade is left too (nothing is ever confirmed on the way out).
    p.friend None (a one-phone run between requests): it ends on the Friends tab instead"""
    p.live = False
    unknown, backs, empty = 0, 0, 0
    for i in range(40):  # room for a few Backs out of popups
        s = p.now() if i == 0 else p.look()
        if not ours and s in ("warning", "confirm") and own_leftover(p):
            log(f"{p.name}: a trade with {p.friend} left half-made ({s}): backing out of it")
            ours = True
        unknown = unknown + 1 if s == "unknown" else 0
        if s == "friends" and not p.friend:
            return
        if s == "profile" and not p.friend:
            # a search left typed hides ADD FRIEND, so the Friends tab reads as "profile", and a FRIENDS tap does
            # nothing (Pixel 2026-11-22: 40 taps, 'HashTagAJay' in the bar). The bar's text at its left and a
            # friend row ('2+ days ago') say it's the list: the bar's X (OCR never reads it) clears it
            bar = p.find(lambda t: t[0] < 0.2 and 0.15 < t[1] <= 0.25 and t[4].strip())
            if bar and p.find(lambda t: t[0] > 0.6 and t[1] > 0.25 and re.search(r"(?i)\bago\b", t[4])):
                log(f"{p.name}: the friend list has {bar[0][4].strip()!r} searched: clearing it")
                p.tap(0.87, bar[0][1] + bar[0][3] / 2)
            else:
                tap_friends(p)
        elif s == "friend":
            name = friend_name(p)
            if p.friend and not (name and same_name(name, p.friend)):
                # junk read for the name ('TROS', 'NROT'; Pixel 2026-12-11, HashTagAJay's page closed 6 times in a
                # row) closes the right page: look again before closing it
                name = base.settle(lambda: friend_name(p) if p.look() == "friend" else None,
                                   lambda n: bool(n and same_name(n, p.friend)), timeout=3)
            if name and p.friend and same_name(name, p.friend):
                return
            if p.screen != "friend":
                continue
            log(f"{p.name}: on {name}'s page, not {p.friend or 'the friend list'}: closing it")
            p.tap(*X_BUTTON)
        elif s in ("exit", "expired", "range"):
            if s == "exit":
                button = label(p, "CANCEL")
                at = ui.center(button) if button else None
            else:
                at = popups.trade_ok(p.texts)  # (OCR can miss the green OK: its spot under the message then)
            if not at and s == "expired" and p.find(lambda t: "TRY AGAIN LATER" in ui.up(t)
                                                       or "ERROR FETCHING" in ui.up(t)):
                # 2026-11-08 iPhone: "Trading service temporarily unavailable. Try again later." can be a pink toast
                # with no OK over the trade screen. 2026-11-17 iPhone: so can "Error fetching trade status", over the
                # confirm screen. Each fades by itself: look again, then back out of what's under it
                time.sleep(1)
                continue
            if not at:
                raise Stop(f"{p.name}: {s} dialog without its button: {p.summary()}")
            down = p.find(lambda t: "UNAVAILABLE" in ui.up(t))
            p.tap(*at)
            if s != "exit" and os.environ.get("POGO_PROVE") == "trade-ok":
                time.sleep(1.5)
                base.proof("trade-ok", p.look() not in ("expired", "range"), f"{p.name}: {p.screen}")
            if not ours and down:
                raise ServiceDown(f"{p.name}: the trading service is down")
        elif s == "leave":
            if yes := pages.leave_trade_yes(p.texts):  # (the Pixel never reads YES: its spot then)
                p.tap(*yes)
        elif s == "manage":
            p.tap(*popups.MANAGE_X)
        elif s in ("gift", "result", "mainmenu", "detail", "storage"):
            p.tap(*X_BUTTON)
        elif s == "map":
            p.tap(*ui.PROFILE_PIC)
        elif s in ("profile", "friends"):
            # a typed search hides ADD FRIEND, so a searched friend list reads as "profile": tap the row if it's there
            row = p.find(lambda t: t[4].strip().lower() == p.friend.lower() and t[0] > 0.2 and t[1] > 0.25)
            bar = p.find(lambda t: re.sub(r"\s*&$", "", t[4].strip().lower()) == p.friend.lower() and t[1] <= 0.25)
            if row:
                p.tap_text(row[0], dy=0.01)
            elif bar:
                # the name is in the search bar but no row came up (the game kept a search typed before the list
                # loaded, and it stays empty): clear it with the bar's X, then the next look types it again
                empty += 1
                if empty == 1:  # typed too fast for the game? An A and a delete make it run the search again
                    log(f"{p.name}: the search for {p.friend} shows nobody: an A and a delete")
                    p.tap_text(bar[0])
                    time.sleep(1.2)
                    p.call(op="nudge", q=amp(p.friend))
                    p.key("return")
                elif empty >= 3:
                    x = p.find(lambda t: ui.norm(t[4]) == "X" and t[0] > 0.6 and abs(t[1] - bar[0][1]) < 0.03)
                    if x:
                        p.tap_text(x[0])
                    else:
                        p.tap(0.87, bar[0][1] + bar[0][3] / 2)
                    log(f"{p.name}: the search for {p.friend} came up empty: cleared it")
                    empty = 0
            elif s == "profile" and (box := p.find(lambda t: ui.is_word(t[4], "TRAINER NICKNAME"))):
                # the friend search open and empty, its list hidden: on the FRIENDS tab already, so a FRIENDS tap
                # does nothing (iPhone, after a trade left half-made: 45 taps in 90 s, 2026-11-18). Type in it
                p.tap_text(box[0])
                time.sleep(1.2)
                p.type(amp(p.friend))  # (no autocomplete chips: search.amp)
                p.key("return")
            elif s == "profile" and (stale := stale_search(p)):
                # another search left in the friend list's bar (iPhone, /gift's giftable&... after a gift run,
                # 2026-12-07: 45 FRIENDS taps in 90 s, then a stop). It hides ADD FRIEND, so a FRIENDS tap does
                # nothing. Clear it with its X; the next look types the friend's name
                log(f"{p.name}: the friend list holds another search ({stale[4].strip()}): cleared it")
                x = p.find(lambda t: ui.norm(t[4]) == "X" and t[0] > 0.6 and abs(t[1] - stale[1]) < 0.03)
                if x:
                    p.tap_text(x[0])
                else:
                    p.tap(0.87, stale[1] + stale[3] / 2)
                time.sleep(1)
                if os.environ.get("POGO_PROVE") == "stale-search":
                    p.look()
                    base.proof("stale-search", not stale_search(p), stale[4].strip())
            elif s == "profile":
                tap_friends(p)
            else:
                search = label(p, "SEARCH")
                if not search:
                    raise Stop(f"{p.name}: friend list without SEARCH: {p.summary()}")
                p.tap_text(search, dy=-0.035)
                time.sleep(1.2)
                p.type(amp(p.friend))  # (no autocomplete chips: search.amp)
                p.key("return")
        elif s == "sortmenu":
            if recent := label(p, "RECENT"):  # closes it (sort_recent fixes the order later). Not read: look again
                p.tap_text(recent)
        elif s == "picker":
            p.tap(*X_BUTTON)  # back to the trade's lobby
        elif s in ("lobby", "waiting"):
            p.tap(0.09, 0.115)  # the exit door, top left: leave the trade
        elif ours and s == "warning":
            p.tap_text(label(p, "NO") or label(p, "YES"))  # (YES only leads to the confirm screen, the next look backs out)
        elif ours and s == "confirm":
            t = confirm_label(p.texts)
            if t and ui.is_word(t[4], "CANCEL"):
                p.tap_text(t)  # takes back a CONFIRM that landed
            else:
                # the exit door, top left: leave the trade. (Change Pokémon went back to the list, and the list's X
                # back to this screen while the pick stood: the two went round for minutes)
                p.tap(0.09, 0.115)
        elif ours and s == "select":
            p.tap(*X_BUTTON)
        elif s in ("select", "warning", "confirm"):
            p.keep("midtrade")
            raise Stop(f"{p.name}: in the middle of a trade ({s}): finish or back out of it by hand")
        elif s == "unknown":
            if unknown > 2:  # three unknown looks running: a popup, or a screen trading doesn't use
                p.keep("lost")
                p.unstick(backs)  # stops the run once it's out of steps
                unknown, backs = 0, backs + 1
        time.sleep(1.5)
    p.keep("lost")
    raise Stop(f"{p.name}: couldn't get to " + (f"{p.friend}'s friend page" if p.friend else "the friend list"))


def to_map(p):
    """from the friend page out to the map: each screen's X. An egg can hatch on the way: its 'Oh?' waits for a tap
    (load_step), and its Pokémon's page for an X. That page reads as 'result', the same page a trade ends on (iPhone
    2026-12-31: a hatched Pichu's stayed up 60 s, and the run stopped)"""
    def step():
        if p.look() in ("friend", "friends", "profile", "gift", "result", "mainmenu", "storage"):
            p.tap(*X_BUTTON)
            time.sleep(1.2)
        elif p.screen == "unknown":
            load_step(p)
        return p.screen
    if base.settle(step, lambda s: s == "map", timeout=60) != "map":  # (a few eggs can hatch in a row)
        raise Stop(f"{p.name}: couldn't get to the map: {p.summary()}")


def in_trade(p, *more, timeout=20):
    """wait for the open trade's screens (or one of more). A run stopped mid-trade leaves the trade open on the server,
    and LOCAL TRADE goes back into it, on its warning or confirm screen: Rejoined when it's ours (own_leftover).
    Every wait after a LOCAL TRADE tap goes through here (2026-11-26 Pixel, 2026-12-16 iPhone: tap_local's own wait
    didn't know the confirm screen, and stopped the run before open_trade's check)"""
    wanted = (*more, *IN_TRADE)
    s = p.wait(*wanted, *HALF_MADE, timeout=timeout)
    if s not in HALF_MADE:
        return s
    if own_leftover(p) or base.settle(lambda: p.look() in HALF_MADE and own_leftover(p), bool, timeout=4):
        p.keep("rejoined")
        raise Rejoined(f"{p.name}: LOCAL TRADE went back into a trade left half-made ({p.screen})")
    if p.screen in HALF_MADE:
        p.keep("midtrade")
        raise Stop(f"{p.name}: in the middle of a trade ({p.screen}): finish or back out of it by hand: {p.summary()}")
    return p.screen if p.screen in wanted else p.wait(*wanted, timeout=timeout)


def tap_local(p):
    """LOCAL TRADE on this phone, as soon as it's on the friend page. Done once the phone has left the page. Too soon
    after the last trade, the game keeps it on the page with a message: tap again"""
    restarted, reloaded, waited, first = False, False, False, 0
    for i in range(3 * TAPS):
        attempt = i - first  # taps that did nothing, in a row
        # (always a new look first: a LOCAL tap on the very look that first showed the page, right after the result
        # screen's X, often didn't take, and then no tap took for ~30 s. Old runs: 69 taps a look later, none lost)
        s = in_trade(p, "friend", "waiting", "expired", "range", timeout=8)  # (a banner can cover it for a moment)
        if s == "range":
            p.expired()  # the round starts over: its to_friend taps the OK
        if s == "expired":  # the box from an old trade can come up late, on the friend page
            to_friend(p)
            # the tap that brought the box up took: count from 0 again. (2026-12-21: that tap and the box counted as two
            # dead taps, and the Pixel's game restarted for nothing, 43 s)
            first = i + 1
            continue
        if s != "friend":
            return
        t = label(p, "LOCAL")
        if attempt == TAPS or not t:
            raise Stop(f"{p.name}: LOCAL TRADE didn't open: {p.summary()}")
        if attempt and not reloaded:
            log(f"{p.name}: still on the friend page after LOCAL TRADE, tap {attempt + 1}: {p.summary()}")
            if attempt == 1:
                p.keep("local")
        if attempt == 2 and p.android and not restarted and not waited:
            # two taps that did nothing, no cooldown box: the game itself is stuck. A game that had run for hours
            # (2026-11-07) ignored LOCAL taps for 20-107 s after most trades; after a restart 16 in a row took
            # first time, Pixel locks in between too. A restart takes less time than waiting it out
            log(f"{p.name}: LOCAL TRADE taps do nothing: restarting the game")
            p.keep("stuck")
            restarted = reloaded = True
            reload(p)
            to_friend(p)
            continue
        reloaded = False
        since = f", {time.time() - p.landed:.1f} s after its result screen" if p.landed else ""
        # the word itself: game 0.441.2 often ignores a tap on the round picture above it (Pixel, in a Party, 2026-12-21:
        # the picture took 2 of 6, the word 10 of 10)
        p.tap_text(t)
        log(f"{p.name}: LOCAL TRADE tapped{since}")
        # a tap that takes leaves the page within ~2-3 s; one that didn't take is tapped again after 5 s, then
        # every 10 s.
        # A "Trade cooldown: 0:xx" box in the middle says how long: wait just that, then tap at once
        end = time.time() + (5 if attempt == 0 else 10)
        while time.time() < end:
            time.sleep(0.4)
            sent = time.time()  # (a look's capture is taken when it's sent)
            p.look()
            left = cooldown(p)  # (first: the box may hide what makes the page read as the friend page)
            if left is None and p.screen != "friend":
                break
            if left is not None:
                waited = True
                if not p.cooled:
                    p.cooled = True
                    p.keep("cooldown")
                log(f"{p.name}: trade cooldown, {left} s: tapping LOCAL TRADE again once it's over")
                time.sleep(max(0.0, sent + left + 0.5 - time.time()))
                break
        else:  # still on the friend page, and no box that says why
            p.missed("LOCAL TRADE")
    raise Stop(f"{p.name}: LOCAL TRADE keeps coming back to the friend page: {p.summary()}")


def cooldown(p):
    """the seconds the "Trade cooldown: 0:xx" box in the middle of the friend page says are left, or None when it
    isn't there. A box with no time read waits 3 s"""
    boxes = p.find(lambda t: "COOLDOWN" in ui.up(t) and 0.25 < t[1] < 0.75)
    if not boxes:
        return None
    y = boxes[0][1]
    for t in sorted(p.find(lambda t: abs(t[1] - y) < 0.06), key=lambda t: abs(t[1] - y)):
        m = re.search(r"(\d{1,2})\s*[:.]\s*(\d{2})\b", t[4])
        if m:
            return int(m.group(1)) * 60 + int(m.group(2))
    return 3


def open_trade(phones):
    """LOCAL TRADE on both. The first one waits ("Waiting for ... to be available") until the second one taps too"""
    both(tap_local, *[(p,) for p in phones])
    try:
        both(in_trade, *[(p,) for p in phones])
    except Stop as e:
        if isinstance(e, Expired):
            raise
        if not any([p.look() in ("waiting", "expired") for p in phones]):
            raise
        # the server never joined the two: one waits for the other, or has "Trading service unavailable" up
        raise ServiceDown("the trading service didn't join the two phones")
    both(to_picker, *[(p,) for p in phones])


def to_picker(p, picked=False):
    """the lobby -> the Pokémon list. picked: p's own pick goes back, also from the confirm screen. That one is up as
    soon as the other phone opens a tile, and stays up when that phone puts its last Leftovers one back (2026-12-31)"""
    before = None
    for _ in range(6):
        s = p.now()
        if s == before and (s in ("sortmenu", "lobby") or picked and s == "confirm"):
            p.missed("RECENT" if s == "sortmenu" else "lobby Pokemon button")
        before = s
        if s == "picker":
            return
        if s == "sortmenu":
            if recent := label(p, "RECENT"):  # closes it (sort_recent fixes the order later). Not read: look again
                p.tap_text(recent)
        elif s == "lobby" or picked and s == "confirm":
            p.tap(0.5, 0.932)  # the Pokémon button at the bottom
        else:
            break
        time.sleep(1.5)
    raise Stop(f"{p.name}: couldn't get back to the Pokémon list: {p.summary()}")


def specials_left(p):
    for t in p.texts:
        m = re.search(r"SPECIAL TRADES REMAINING\W*(\d+)", ui.up(t))
        if m:
            return int(m.group(1))
    return None


# ---------- the picker ----------

def bar(p):
    for t in p.texts:
        s = re.sub(r"\s", "", ui.search_text(t)).lower()  # (search_text drops the magnifier: 'Q giv,...' read as one
        # box came out 'qgiv,...', and the pick stopped, iPhone 2026-11-19)
        if t[1] < 0.24 and ("distance" in s or "candy" in s):  # ('conntcandy': OCR garbles the bar's letters too)
            return s
    return None


def results(p):
    """the picker's 'Q (7)' count, or None (the shared reader: Q read as 9, (0) as (O)). A count that shows but won't
    read is read again at 3x by the phone's own process, never by this one (search.result_count did it here): that
    took a picture of the iPhone for the Pixel's count too, took the iPhone's own clicks for the user's and paused,
    and left two helpers cutting off each other's iPhone captures, 30 s a look to the run's end (2026-12-16)"""
    n, garbled = count_read(p.texts)
    if n is None and garbled:
        n = p.call(op="count")["n"]
        base.proof("count-own-phone", n is not None, f"{p.name}: {n}")
    return n


def same_l(s):
    """OCR mixes up l, i, I, 1 and | in the bar ('xix' for 'xlx'), and reads LEAVE_OUT's '!'s as one of them or ':'
    (savedsearch.same_l): the searches differ elsewhere"""
    return re.sub(r"[il1|!:]", "l", s.lower())


def in_bar(p, q):
    """the bar shows exactly this search. OCR can miss a '-' (the piles still differ without: 'distance0100',
    'distance100'), and reads a '&' after a digit as an 8 or a 0 as an o. A long search doesn't fit in the bar: the
    Pixel shows its first ~30 characters, the iPhone its last. Either counts once it's past where they all differ, and
    when it isn't the whole of another of this phone's searches (LEAVE_OUT made the iPhone's plain piles long enough to
    read as their needy ones' start).
    A worse read still counts when it's clearly closest to q of this phone's searches (near_bar)"""
    got = same_l(bar(p) or "").replace("-", "")
    for q_ in dict.fromkeys((amp(q), q)):  # typed with its '&' (search.amp), or read without it
        want = same_l(q_).replace("-", "").lstrip("#")  # (a '#' can read as a 9)
        g0 = got[got.find(want[:3]):] if 0 < got.find(want[:3]) <= 2 else got  # (the magnifier can read as a letter
        for g in (g0, g0[1:]):  # or two in front)
            if amp_as_8(g, want) == want:
                return True
            if len(g) >= 22 and not whole_other(p, g, q) and any(
                    amp_as_8(g, w) == w for w in (want[:len(g)], want[-len(g):])):
                return True
    return near_bar(p, q)


def whole_other(p, g, q):
    """the bar read g is the whole of another of this phone's searches than q"""
    col = 0 if p.name == "ios" else 1
    for s in {plan[col] for plan in PLANS} - {q, without_cps(q)}:
        w = same_l(amp(s)).replace("-", "").lstrip("#")
        if amp_as_8(g, w) == w:
            return True
    return False


def pile(s):
    """which distance a search or a bar read is, by where the '-' sits after 'distance': "near" ('0-100'), "far"
    ('100-'), or None (no '-' read, or 'distance' cut off)"""
    m = re.search(r"ance(.{0,5})", s) or re.search(r"^nce(.{0,5})", s) or re.search(r"^ce(.{0,5})", s)
    if not m or "-" not in m.group(1):
        return None
    return {1: "near", 3: "far"}.get(m.group(1).index("-"))


def edits(a, b):
    """how many letters added, dropped or changed turn a into b"""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def near_bar(p, q):
    """a bar the OCR garbled ('giv,xl&distanceo-1i0&conntcandy' for the Pixel's then giv,xlx&distance0-100&countcandy0-2499)
    still shows q when the '-' puts it in q's pile and, of this phone's searches in that pile, q is the closest by 2+
    edits. Keeps a search already on (from the last run, or a Return the OCR misread) from being cleared and typed
    again"""
    got = same_l(bar(p) or "")
    if not got or pile(got) is None or pile(same_l(q)) != pile(got):
        return False
    col = 0 if p.name == "ios" else 1
    def far(s):
        w = same_l(s)
        best = edits(amp_as_8(got, w), w)  # the whole search fits
        for k in range(max(1, len(got) - 2), min(len(w), len(got) + 2) + 1):
            part = w[-k:] if col == 0 else w[:k]  # the iPhone shows a long search's end, the Pixel its start
            best = min(best, edits(amp_as_8(got, part), part))
        return best
    others = {plan[col] for plan in PLANS} - {q, without_cps(q)}
    others = [far(s) for s in others if pile(same_l(s)) == pile(got)]
    d = far(q)
    return d <= max(3, len(got) // 8) and all(o >= d + 2 for o in others)


def shown(p, q):
    """the picker shows q's results: -> how many, 0 too (None: not yet)"""
    if p.screen == "picker" and not label(p, "FAVORITE") and in_bar(p, q):
        return results(p)
    return None


def kept(p, q):
    """shown(), or the picker opened with the start of a long search in the bar: the iPhone shows its end only right after
    the typing (2026-12-24: Leftovers was typed again every trade, 15 s). Only for the search this run typed last
    (p.ran): the near and far ones of a pile start the same. -> how many, or None"""
    n = shown(p, q)
    if n is None and p.screen == "picker" and not label(p, "FAVORITE"):
        got = [same_l(re.sub(r"[\s<]", "", ui.search_text(t))).lstrip("<") for t in p.texts if t[1] < 0.24]
        want = same_l(q)
        if any(len(g) >= 22 and edits(g, want[:len(g)]) <= 2 for g in got):
            return results(p)
    return n


def type_search(p, q):
    """a search that isn't saved: empty the bar, type it, Return. -> how many it found"""
    y = bar_y(p.android)  # (0.18 on both tapped the top edge of the iPhone's bar: the panel stayed shut, 2026-12-16)
    for attempt in range(3):
        p.look()
        if not label(p, "FAVORITE"):
            p.tap(0.5, y)  # the bar: opens the panel
            time.sleep(1.2)
            p.look()
            if not label(p, "FAVORITE"):
                p.missed("search bar")
            if not p.android:
                base.proof("iphone-bar", bool(label(p, "FAVORITE")), "the bar's tap opened the panel")
        box = ui.search_box(p.texts)
        if box and ui.search_text(box):
            p.tap(0.905, y, fuzz=0.004)  # the (x) at the bar's right end: empties it
            time.sleep(1.3)
            p.look()
            if not label(p, "FAVORITE"):
                p.tap(0.5, y)  # the (x) closed the panel too: open it again
                time.sleep(1.2)
                p.look()
        if not label(p, "FAVORITE"):
            p.missed("search bar")
            log(f"{p.name}: the search panel didn't open: again")
            continue
        if not p.call(op="search", q=q)["ok"]:
            log(f"{p.name}: the typed search came out wrong: again")
            continue
        p.key("return")
        for _ in range(12):
            time.sleep(0.4)
            p.look()
            n = shown(p, q)
            if n is not None:
                return n
        log(f"{p.name}: the bar doesn't show {q} after Return: {bar(p)!r}")
    p.keep("search")
    raise Stop(f"{p.name}: couldn't type the search {q}: {bar(p)!r}, {p.summary()}")


def blank_list(p, n):
    """the search says n: is the list blank? (0, or a count and no tiles once they've had a moment to show)"""
    if n == 0:
        return True
    for _ in range(4):
        if ui.tile_cps(p.texts):
            return False
        time.sleep(0.4)
        p.look()
    return True


def rerun_empty(p, q):
    """q came back blank: an A and a delete make sure the game really ran it (a search read empty is never run again)
    -> how many it found"""
    log(f"{p.name}: {q} shows nothing: an A and a delete to make sure")
    if p.call(op="reopen", q=q)["ok"]:
        p.key("return")
        for _ in range(12):
            time.sleep(0.4)
            p.look()
            n = shown(p, q)
            if n is not None:
                return n
    return type_search(p, q)


def search_for(p, q):
    """q's results in the picker, typed. The last trade's search stays on in the list: then
    nothing to run again. One left from before this run is run again: its end can match q while its tag doesn't (a
    Thursday search's end on a Friday). -> how many it found"""
    p.now()
    n = None
    if p.ran == q:  # a picker just up can still be drawing the list under the kept search: look again for a moment
        n = kept(p, q)
        if n is None:
            n = base.settle(lambda: (p.look(), kept(p, q))[1], lambda v: v is not None, timeout=2)
    fresh = n is None
    if n is None:
        p.ran = None  # (a typing that stops halfway leaves another search on)
        n = type_search(p, q)
    if fresh and blank_list(p, n):
        n = rerun_empty(p, q)
    p.ran = q
    log(f"{p.name}: {q} ({n})")
    return n


RECENT_ICON = os.path.join(HERE, "recent_icon.png")  # the sort button's clock and down arrow, green on teal


def sorted_recent(path):
    """the sort button already shows Recent (the clock) with the arrow down: newest first, nothing to set"""
    return (ui.icon_score(path, RECENT_ICON, (325, 805)) or 0) >= 0.6 and ui.sort_arrow(path, right_most=True) == "down"


def sort_recent(p):
    """Recent, newest first. Picking RECENT when it's already the sort flips the order, so: pick it, read the
    arrow, and pick it once more if it points up"""
    for attempt in range(3):
        p.tap(*SORT_BUTTON, fuzz=0.005)
        for _ in range(10):
            time.sleep(0.3)
            p.look()
            recent = next((t for t in p.texts if ui.is_word(t[4], "RECENT") and t[1] > 0.3), None)
            if recent and p.find(lambda t: ui.norm(t[4]).startswith("COMBAT POWER")):
                break
        else:
            p.missed("sort button")
            raise Stop(f"{p.name}: the sort menu didn't open: {p.summary()}")
        p.tap_text(recent)
        for _ in range(12):
            time.sleep(0.3)
            if p.look() == "picker" and not p.find(lambda t: ui.norm(t[4]).startswith("COMBAT POWER")):
                break
        else:
            p.missed("RECENT")
        for _ in range(4):  # no arrow read: the menu can still be fading out. Look again before tapping again
            time.sleep(0.5)
            p.look()
            way = ui.sort_arrow(p.path, right_most=True)
            if way:
                break
        if way == "down":
            log(f"{p.name}: sorted Recent, newest first")
            return
        if way is None:
            p.keep("sort-unread")
        log(f"{p.name}: sort arrow reads {way}: RECENT again")
    p.keep("sort")
    raise Stop(f"{p.name}: couldn't get the list sorted Recent, newest first")


def tile(p, i=0):
    """the results' i-th tile in reading order (0: top left): its CP line"""
    # a plain 'CP 123' only: ui.tile_cps's shiny guesses read a saved search's count ('81' over 'Recommended') as a
    # tile when the panel is still open, and a wrong tap here trades the wrong Pokémon
    cps = p.find(lambda t: t[1] > 0.22 and re.fullmatch(r"CP\s*\d+", t[4].strip().upper().replace("С", "C")))
    rows = []
    for t in sorted(cps, key=lambda t: t[1]):
        if rows and t[1] < rows[-1][0][1] + 0.03:
            rows[-1].append(t)
        else:
            rows.append([t])
    order = [t for row in rows for t in sorted(row, key=lambda t: t[0])]
    if len(order) <= i:
        raise Stop(f"{p.name}: no tile {i + 1} in the results: {p.summary()}")
    return order[i]


def open_tile(p, i=0):
    """tile i -> its screen, with NEXT under it (p.pick: what it says). -> its name"""
    for attempt in range(3):  # a tap on a list that's still settling can do nothing: tap again
        try:
            t = tile(p, i)
        except Stop:  # (the look was made before the tiles showed)
            time.sleep(0.4)
            p.look()
            t = tile(p, i)
        p.tap_text(t, dy=0.06)
        try:
            p.wait("select", timeout=4 if attempt < 2 else 8)
            break
        except Expired:
            raise
        except Stop:
            if p.screen == "picker":
                p.missed("tile")
            if attempt == 2 or p.screen != "picker":
                raise
            log(f"{p.name}: the tile tap didn't open it: again")
    name = next((t[4] for t in sorted(p.texts, key=lambda t: t[1]) if t[1] > 0.09 and t[0] < 0.3), "?")
    cp = next((ui.up(t) for t in p.texts if re.search(r"CP\s*\d+\s*>", ui.up(t))), "")
    log(f"{p.name}: {name.strip()} {cp.split('>')[0].strip()}")
    m = re.search(r"\d+", cp)
    p.pick = (name.strip(), int(m.group()) if m else None, i)  # (special_sides looks it up in pokedb)
    return name.strip()


def choose(p, i=0):
    """tile i -> its screen -> NEXT -> the confirm screen. -> its name"""
    open_tile(p, i)
    return press_next(p)


def press_next(p):
    """the picked Pokémon's screen -> NEXT (-> YES on a known warning) -> the confirm screen. -> its name"""
    name = p.pick[0]
    for attempt in range(3):
        nxt = label(p, "NEXT")
        if not nxt and attempt and p.screen in ("select", "detail"):
            # (a select look can drop NEXT and read as "detail": the retry then never tapped, 2026-11-22 Swablu)
            base.settle(p.look, lambda s: label(p, "NEXT") or s not in ("select", "detail"), timeout=3)
            nxt = label(p, "NEXT")
        if nxt:
            p.tap_text(nxt)
        s = p.wait("select", "warning", "confirm", "lobby", timeout=6)
        for _ in range(8):
            if s != "select":
                break
            time.sleep(0.4)
            s = p.look()
        if nxt and s == "select":
            p.missed("NEXT")
        if s == "warning":
            warning(p)
            s = p.wait("confirm", "lobby", timeout=8)
        if s == "lobby" and not picked_card(p):  # the lobby draws our picked card a moment after it shows (11-10)
            s = base.settle(p.look, lambda s: s != "lobby" or picked_card(p), timeout=4)
        if s == "confirm" or s == "lobby" and picked_card(p):
            return name  # (lobby: picked, waiting for the other side to pick)
    raise Stop(f"{p.name}: NEXT didn't lead to the confirm screen: {p.summary()}")


def is_leftovers(p, q):
    """does q offer HashTagAJay's Leftovers? Those are judged one by one before a trade (choose_leftover)"""
    return p.account == rules.TAKER and leftover.QUERY in q


def without_passed(q, passed):
    """q with the CPs already passed over left out, where neither phone's bar shows it (LEAVE_OUT's place)"""
    return q.replace(LEAVE_OUT, "".join(f"&!cp{c}" for c in sorted(passed)) + LEAVE_OUT, 1)


def without_cps(q):
    """without_passed undone: the search as it is in PLANS"""
    return re.sub(r"&!cp\d+", "", q)


def appraised(p, q):
    """the picked Pokémon's appraisal, and what leftover.judge says of it. Ends on its screen again, NEXT showing"""
    # its screen can still be sliding in: CP and HP have to read
    base.settle(lambda: p.look() == "select" and all(leftover.page(p.texts)[1:3]), bool, timeout=3)
    texts = p.texts
    for attempt in range(2):
        p.tap(*APPRAISE_BUTTON)
        out = p.call(op="appraise", who=p.account, texts=texts, far=bool(re.search(rf"distance(100|{HOME_KM})-", q)))
        if out["bars"]:
            break
        if p.look() != "select":  # it opened, but its bars didn't read
            break
        p.missed("appraise button")
    base.proof("trade-appraise", out["bars"], out["why"])
    for _ in range(5):
        # (its screen's words can show through behind the bars: those have to be gone too)
        if base.settle(lambda: p.look() == "select" and ui.bars(p.path, p.texts)[0] is None, bool, timeout=1.5):
            return out
        p.tap(0.5, 0.6)  # anywhere closes the appraisal. On the screen under it there's only the Pokémon there
    p.keep("appraisal")
    raise Stop(f"{p.name}: the appraisal didn't close: {p.summary()}")


def choose_leftover(p, q, specials, i=0):
    """pick Leftovers from tile i on until one is judged one to trade: that one goes on to the confirm screen. One that
    gets another tag is noted for put_tags, and like a not sure one it's passed over by its CP from now on: skipped
    while it's among the tiles, and left out of the search once they run out. -> (how many the last search found, the
    name picked, or None: none left)"""
    passed = specials.setdefault("passed", {f["cp"] for f in state().get("to_tag", [])})
    fine = specials.setdefault("fine", set())  # judged already, but its trade fell through: no second appraisal
    n = None
    while True:
        try:
            t = tile(p, i)
        except Stop:  # no tile i: a new search leaves out the ones passed over
            typed = without_passed(q, passed)
            if (typed == p.ran and i) or len(typed) > 1300:
                log(f"{p.name}: no more Leftovers to judge ({len(passed)} CPs passed over this run)")
                return 0, None
            if typed == p.ran and n is not None:
                raise  # just searched, and still no tile to read
            n, i = search_for(p, typed), 0
            if not n:
                return 0, None
            continue
        cp = int(re.sub(r"\D", "", t[4]))
        if cp in passed:
            i += 1
            continue
        name = open_tile(p, i)
        cp = p.pick[1]
        if cp and cp not in passed and (name, cp) not in fine:
            out = appraised(p, q)
            log(f"{p.name}: {name} CP {cp}: {out['why']}")
            specials["judged"] = specials.get("judged", 0) + 1
            if out["trade"]:
                fine.add((name, cp))
            elif out["tag"]:
                base.write_json(STATE, {**state(), "to_tag": state().get("to_tag", []) + [
                    {"cp": cp, "hp": out["hp"], "dex": out["dex"], "tag": out["tag"]}]})
        if (name, cp) in fine:
            return n, press_next(p)
        passed.add(cp or int(re.sub(r"\D", "", t[4])))
        p.tap(0.5, 0.932)  # the Pokémon button at the bottom: back to the list, search kept
        p.wait("picker", timeout=10)
        i += 1


def picked_card(p):
    """the lobby shows the Pokémon we picked: its card's CP range (CP 417 - 470)"""
    return any(re.search(r"CP\s*\d+\s*-\s*\d+", ui.up(t)) for t in p.texts)


def warning(p):
    """'Are you sure you want to trade this Pokémon?' plus the reasons: YES only if every reason is a known one"""
    top = next(t[1] for t in p.texts if "ARE YOU SURE" in ui.up(t))
    yes = label(p, "YES")
    if not yes:
        raise Stop(f"{p.name}: trade warning without YES: {p.summary()}")
    lines = [re.sub(r"^[^A-Z]+", "", ui.up(t)) for t in p.texts if top < t[1] < yes[1] - 0.01]
    # (the other player's 'CYRILLJAN HAS CONNECTED!' banner can show over the box: no reason, 2026-11-18)
    reasons = [l for l in lines if l and "ARE YOU SURE" not in l and not l.startswith("THIS POK")
               and not re.search(r"HAS CONNECTED!?$", l)]
    # (the bullet in front can read as a stray letter or two: "X MAX MOVE ...", "X. MAX MOVE ..." 2026-11-22)
    unknown = [r for r in reasons if not any(r.startswith(k) or re.sub(r"^\S{1,2}\s+", "", r).startswith(k)
                                             for k in OK_WARNINGS)]
    if not reasons or unknown:
        p.keep("warning")
        raise Stop(f"{p.name}: a trade warning I don't know: {reasons or p.summary()}")
    log(f"{p.name}: warning ({'; '.join(reasons)}): YES")
    p.tap_text(yes)


# ---------- the confirm screen ----------

def cost_ok(p, cost=None, reads=None):
    """-> (ok, what was read). cost, reads: the run's COST and COST_READS unless given. Regular: '100' (the
    Stardust icon may read as one stray letter), white digits on a blue box. A special trade: a bigger number, purple digits on a pale pink box"""
    def find(texts):
        return next((t for t in texts if 0.3 < t[0] < 0.55 and 0.47 < t[1] < 0.56 and re.search(r"\d", t[4])), None)
    box = find(p.texts)
    if not box and p.path and os.path.exists(p.path):
        # the Pixel's 1x read loses the white '80' on its blue box, and ui.ocr only reads at 2x there when the clock
        # doesn't read (2026-12-11: 3 regular Friday trades backed out as 'no cost read'). The 2x read of the png has it
        box = find(ui.ocr_2x(p.path))
        if not box:
            # both reads can miss a plain '80' (iPhone, 2027-01-01: 5 looks in a row, and the run stopped). A close crop
            # of its box reads it. (COST_BOX goes well past the box's right end: a special trade's long number stays whole)
            x0, y0, x1, y1 = COST_BOX
            im = Image.open(p.path)
            W, H = im.size
            crop = im.crop((int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H)))
            close = f"/tmp/pogo-trade-cost-{os.getpid()}-{threading.get_ident()}.png"  # (two phones at once: one file each)
            crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS).save(close, compress_level=1)
            box = find([(x0 + x * (x1 - x0), y0 + y * (y1 - y0), w * (x1 - x0), h * (y1 - y0), t)
                        for x, y, w, h, t in ui.ocr_part(close)])
            base.proof("trade-cost-crop", bool(box), box[4] if box else "")
    if not box:
        return False, "no cost read"
    text = box[4].strip()
    cost, reads = cost or COST, reads or COST_READS
    if not re.fullmatch(r"(?:\S\s*)?%d" % cost, text) or re.fullmatch(r"\d{2,}", text) and text not in reads:
        return False, f"cost {text!r}"
    im = Image.open(p.path).convert("RGB")
    W, H = im.size
    x, y, w, h = box[:4]
    region = [im.getpixel((i, j)) for i in range(int((x + w * 0.4) * W), int((x + w) * W))
              for j in range(int(y * H), int((y + h) * H))]
    if not region:
        return False, "cost box empty"
    med = tuple(int(statistics.median(c)) for c in zip(*region))
    purple = sum(1 for r, g, b in region if r > 150 and b > 150 and g < 120)
    if not (med[2] > med[0] + 40 and med[0] < 180) or purple > 3:
        return False, f"cost {text!r} in the wrong colours (box {med}, {purple} purple pixels): special trade?"
    return True, f"cost {text!r}"


def km(p):
    """the catch spots' distance. OCR can swap ',' and '.' ('4,125.4' as '4.125.4'), so the last group says which it
    is: 1 or 2 digits are the decimals, 3 are thousands"""
    for t in p.texts:
        m = re.search(r"(\d+(?:[.,]\d+)*)\s*km", t[4], re.I)
        if m and 0.48 < t[1] < 0.6:
            *whole, last = re.split(r"[.,]", m.group(1))
            return float("".join(whole) + "." + last) if whole and len(last) < 3 else float("".join(whole) + last)
    return None


def check_confirm(p):
    """three tries at a clean read: a regular cost and the catch spots far enough apart"""
    why = ""
    if p.wait("confirm", "detail", timeout=20) == "detail":  # the first to pick waits in the lobby for the other
        # a late NEXT tap landed on our picked card in the lobby (iPhone, 2026-11-13: the first NEXT took 5 s to show)
        log(f"{p.name}: a tap opened the picked Pokémon's info: closing it")
        p.tap(*X_BUTTON)
        p.wait("confirm", timeout=20)
    for k in range(5):
        if (p.screen if k == 0 else p.look()) == "confirm":
            ok, why = cost_ok(p)
            d = km(p)
            if ok and d is not None:
                candy = next((ui.up(t) for t in p.texts if re.fullmatch(r"\+\d", ui.up(t))), "?")
                return d, candy
            if COST != REGULAR_COST and cost_ok(p, REGULAR_COST, REGULAR_READS)[0]:
                p.keep("confirm")
                raise NoFriday(f"{p.name}: a regular {REGULAR_COST} Stardust on a Friday")
            why += f", {d} km"
        time.sleep(0.3)
    p.keep("confirm")
    if RUN_MODE and mode() != RUN_MODE:
        raise DayChanged(f"{p.name}: {why}, and what can be traded changed (midnight or an event's start or end)")
    if special_cost(why):
        raise SpecialCost(f"{p.name}: special trade: {why}")
    raise Stop(f"{p.name}: won't confirm: {why}")


def special_cost(why):
    """cost_ok's why says special trade: purple digits on pink, or a number over any regular cost (800 between Best
    Friends, up to 1,000,000 between Good Friends; 2026-12-07 00:00 read '800')"""
    if "special trade?" in why:
        return True
    m = re.search(r"cost '(?:[^\d\s]\s*)?(\d[\d,.]*)'", why)  # (the Stardust icon may read as one letter)
    return bool(m) and int(re.sub(r"\D", "", m.group(1))) >= 400


def species_of(account, name, cp):
    """the species of a pick: its account's pokedb read with that CP (the name's start breaks a tie), else the name
    read as a species (a nickname reads as None). -> a pvp.SPECIES id, or None"""
    rows = pokedb.find(account, cp=cp) if cp else []
    if len(rows) > 1:
        rows = [r for r in rows if (r["nickname"] or "").upper()[:4] == name.upper()[:4]] or rows
    sids = {r["species"] for r in rows if r["species"] in pvp.SPECIES}
    if len(sids) == 1:
        return sids.pop()
    typed = re.sub(r"[^A-Za-z.' -].*", "", name).strip()
    sid = pvp.to_sid(typed)
    if sid in pvp.SPECIES:
        return sid
    # a species that only comes in forms (Gastrodon: GASTRODON_EAST_SEA, 2026-12-08's probe crashed on it): any of its
    # forms, since special_sides only needs its tags and dex number, which every form shares
    return next((s for s, v in pvp.SPECIES.items() if v["speciesName"].split(" (")[0].upper() == typed.upper()), None)


def registered(account, sid):
    """does the account have sid's species in its Pokédex? True: a pokedb read of one, or its MY RECORDS entry with a
    size. A MY RECORDS row with no size is a species never had (CyrillJan's Ludicolo, 2026-12-07's 800 Stardust: the
    user). False: neither (pokedb has most, so most likely not)"""
    dex = pvp.SPECIES[sid]["dex"]
    rec = pokedb.records(account).get(dex) or {}
    return any(rec.get(k) is not None for k in ("kg_min", "kg_max", "m_min", "m_max")) or any(pvp.SPECIES.get(r["species"], {}).get("dex") == dex
                                                 for r in pokedb.find(account))


def special_sides(phones):
    """the phones whose pick makes the confirm screen's trade special, and why. A special trade has a legendary,
    mythical or Ultra Beast, a shiny, a purified one, or a species the receiver never had in its Pokédex. pokedb has no
    shiny (purified ones are left out of every search, LEAVE_OUT), and registered() goes by dex
    number (a form or gender the receiver lacks reads as had), so when neither pick is one of the others: both phones"""
    sure, why = [], []
    for p, other in zip(phones, phones[::-1]):
        name, cp, _ = getattr(p, "pick", ("?", None, 0))
        sid = species_of(p.account, name, cp)
        if not sid:
            why.append(f"{p.account}'s {name} CP {cp}: species unknown")
            continue
        kind = set(pvp.SPECIES[sid].get("tags") or []) & {"legendary", "mythical", "ultrabeast"}
        species = pvp.SPECIES[sid]["speciesName"]
        if kind:
            sure.append(p)
            why.append(f"{p.account}'s {name} CP {cp} is {kind.pop()}")
        elif not registered(other.account, sid):
            sure.append(p)
            why.append(f"{other.account} has no {species} in pokedb (not in its Pokédex): {p.account}'s {name} CP {cp}")
        else:
            why.append(f"{other.account} has {species}")
    if not sure:
        why.append("pokedb can't tell which side (a shiny one?): both skip theirs")
    return sure or list(phones), "; ".join(why)


def look_past_lobby(p):
    """a look on the confirm screen. A capture that misses its CONFIRM/CANCEL button reads as the lobby (it has
    ME LV too): look again for up to 2 s. (11-08 one lobby read right after a lost iPhone tap passed for the trade
    animation: CONFIRM was never tapped again and the run stopped on the confirm screen)"""
    return base.settle(p.look, lambda s: s != "lobby", timeout=2)


def confirm(p):
    """CONFIRM once. Once it lands the button reads CANCEL in the same spot: only tap again while it says CONFIRM"""
    for attempt in range(6):
        if p.screen == "lobby":
            look_past_lobby(p)
        if p.screen == "detail":
            # the tap landed on the Pokémon's own card: its info opened over the confirm screen. Close it
            log(f"{p.name}: CONFIRM opened the Pokémon's info: closing it")
            p.tap(*X_BUTTON)
            p.wait("confirm", timeout=5)
        t = confirm_label(p.texts) if p.screen == "confirm" else None
        if not t and p.screen == "confirm":
            # a confirm screen with no button read (Pixel 2026-12-11: twice a look right after the tap missed it, the
            # run took that for the trade animation, and CONFIRM sat untapped until a hand tapped it): look again
            t = base.settle(lambda: confirm_label(p.texts) if look_past_lobby(p) == "confirm" else None, bool,
                            timeout=2)
        if not t:
            return  # the trade animation has started
        if ui.is_word(t[4], "CANCEL"):
            return
        if attempt:
            log(f"{p.name}: CONFIRM didn't land, again")
        p.tap_text(t)
        end = time.time() + 2.5  # a tap that took reads CANCEL within a look or two. (Six looks here kept a lost
        while time.time() < end:  # iPhone tap waiting ~9 s)
            time.sleep(0.3)
            if look_past_lobby(p) == "detail":
                break
            t = confirm_label(p.texts) if p.screen == "confirm" else None
            if (not t and p.screen != "confirm") or (t and ui.is_word(t[4], "CANCEL")):
                return
        else:
            p.missed("CONFIRM")
    raise Unanswered(f"{p.name}: the trading service never answered CONFIRM")


def confirm_again(p):
    """a wait for the result screen, after CONFIRM landed: the game can take it back by itself. (Pixel, 2026-12-26:
    both phones tapped at once, the button read CANCEL, and as the iPhone's CONFIRMED came in it turned back to
    CONFIRM, with 'CANCELED' over it. The trade hung until the run stopped.) Two looks that both say CONFIRM, still at
    a regular cost: tap it again"""
    def undone():
        t = confirm_label(p.texts) if p.screen == "confirm" else None
        return bool(t) and ui.is_word(t[4], "CONFIRM")
    if not undone():
        return
    time.sleep(0.5)  # (the button may still be turning over)
    p.look()
    if not undone() or not cost_ok(p)[0]:
        return
    log(f"{p.name}: the game took the CONFIRM back: tapping it again")
    p.keep("confirm-undone")
    confirm(p)
    p.reconfirmed = True


# ---------- the day's count ----------

def today():
    return datetime.date.today().isoformat()


def state():
    return base.read_json(STATE, {})


def made_today():
    s = state()
    return s.get("count", 0) if s.get("date") == today() else 0


def set_made(n):
    base.write_json(STATE, {**state(), "date": today(), "count": n})


# ---------- a run ----------

def pick(p, q, specials):
    """q's results on, sorted newest first, the top one picked, all without waiting for the other phone.
    -> (how many q found, the name picked, None when it found none)"""
    n = search_for(p, p.ran if is_leftovers(p, q) and p.ran and without_cps(p.ran) == q else q)
    if not n:
        return n, None
    i = 0 if is_leftovers(p, q) else specials.get("skip", {}).get(f"{p.name}|{q}", 0)  # the top ones a special trade skipped this run
    if n <= i:
        log(f"{p.name}: all {n} of this search are special trades: none left")
        return 0, None
    p.now()
    if p.name not in specials.setdefault("sorted", []):  # once a run: the sort stays put between trades
        if sorted_recent(p.path):
            log(f"{p.name}: already sorted Recent, newest first")
        else:
            sort_recent(p)
        specials["sorted"].append(p.name)
    elif ui.sort_arrow(p.path, right_most=True) != "down":
        sort_recent(p)
    p.search = q
    if is_leftovers(p, q):
        again, name = choose_leftover(p, q, specials)
        return n if again is None else again, name
    return n, choose(p, i)


def plan(phones, specials):
    """the first of PLANS (from STAGES on: of its PARTS) with Pokémon left on both phones, its top ones picked
    -> (iPhone search, Android search, why, [iPhone's, Android's]). A phone that picked while the other's search came up empty puts its pick back, and the next
    plan goes on. A count can only go down (a trade takes one off a pile, and the candy it gives can push a species off a
    needy search), so a search read empty is never run again, nor one inside it (known_empty): left remembers them,
    {phone: {search: how many}}"""
    left = specials.setdefault("left", {p.name: {} for p in phones})
    for qi, qa, why in PARTS[specials["part"]] if specials.get("part") else PLANS:
        qs = (qi, qa)
        if any(known_empty(left[p.name], q) for p, q in zip(phones, qs)):
            continue
        if any(q not in left[p.name] for p, q in zip(phones, qs)):
            ns = both(search_for, *[(p, q) for p, q in zip(phones, qs)])
            for p, q, n in zip(phones, qs, ns):
                left[p.name][q] = n
            if not all(ns):
                continue
        out = both(pick, *[(p, q, specials) for p, q in zip(phones, qs)])
        for p, q, (n, _) in zip(phones, qs, out):
            left[p.name][q] = n
        names = [name for _, name in out]
        if all(names):
            return qi, qa, why, names
        for p, name in zip(phones, names):
            if name:
                log(f"{p.name}: the other phone has none of this pair: putting {name} back")
                was = p.now()
                to_picker(p, picked=True)
                if was == "confirm":
                    base.proof("put-back", p.look() == "picker", f"{p.name}: from {was} to {p.screen}")
    return None


def trade_once(ios, android, specials, fresh=False, rehearse=False):
    """one trade. specials: what the run remembers between trades (special trades left, phones already sorted).
    fresh: the last round failed, so both phones back out to the friend page first. rehearse: everything up to the
    confirm screen's reads, then no CONFIRM (-> "rehearsed"): the next round backs out (fresh)"""
    phones = (ios, android)
    if fresh:
        both(lambda p: to_friend(p, ours=True), *[(p,) for p in phones])
        open_trade(phones)
        if specials.pop("rejoined", None):  # the half-made trade is gone: LOCAL TRADE opened a new one on both
            base.proof("rejoined", all([p.look() == "picker" for p in phones]), "/".join(p.screen for p in phones))
    else:
        screens = both(lambda p: p.look(), *[(p,) for p in phones])  # (each look takes a while: at once)
        for _ in range(6):
            # a look caught between two screens (unknown, blank) says nothing: look again. (2026-11-08: the Pixel
            # read "unknown" on its way into the picker, got backed out, and the iPhone's wait expired)
            if not any(s in ("unknown", "blank") for s in screens):
                break
            time.sleep(0.5)
            screens = both(lambda p: p.look() if p.screen in ("unknown", "blank") else p.screen,
                           *[(p,) for p in phones])
        if all(s in IN_TRADE for s in screens):
            try:
                both(to_picker, *[(p,) for p in phones])  # both still in a trade from before: carry on in it
            except Stop:
                # 2026-11-21 02:03: that trade ended under it (the Pixel was back on the friend page). Nothing picked
                # yet, nothing to undo: back both out and open a new one
                log("the trade from before ended: opening a new one")
                both(lambda p: to_friend(p, ours=True), *[(p,) for p in phones])
                open_trade(phones)
        elif all(s in IN_TRADE or s == "waiting" for s in screens):
            open_trade(phones)  # finish() tapped LOCAL TRADE on both: they're joining
        else:
            # waiting already: LOCAL TRADE on the other phone lets it in
            both(lambda p: p.screen == "waiting" or to_friend(p), *[(p,) for p in phones])
            open_trade(phones)
    for p in phones:
        p.live = True
    for p in phones:
        n = specials_left(p)  # (not shown while a search is on)
        if n is None:
            continue
        if p.name in specials and n < specials[p.name]:
            raise Stop(f"{p.name}: special trades left went from {specials[p.name]} to {n}")
        specials.setdefault(p.name, n)
    picked = plan(phones, specials)
    if not picked:
        return None  # both phones are left in the picker: nothing picked, nothing to undo
    qi, qa, why, got = picked
    log(f"pair: {why.format(ios=ios.account, android=android.account)}")
    far = FAR_I == qi.replace(NEED, "") or FAR_A == qa.replace(NEED, "")  # two near ones: any distance goes
    for skip in range(SKIPS + 1):
        try:
            reads = both(check_confirm, *[(p,) for p in phones])
            for _ in range(2):  # a read can drop the decimal point (3,853.3 as 38533.0): read both again
                if abs(reads[0][0] - reads[1][0]) <= 1:
                    break
                log(f"the phones read different distances: {reads}: reading again")
                time.sleep(0.5)
                reads = both(check_confirm, *[(p,) for p in phones])
        except SpecialCost as e:
            sides, why = special_sides(phones)
            specials.setdefault("passed", set()).update(
                p.pick[1] for p in sides if is_leftovers(p, p.search) and p.pick[1])
            raise SpecialPair(f"{e}: {got[0]} <-> {got[1]}. {why}",
                              [(p.name, p.search, p.pick[2]) for p in sides], tuple(got))
        last = specials.pop("special_pair", None)
        if last:  # the round after a special pair's skip: its fresh confirm reads came back regular, on a new pair
            base.proof("special-skip", tuple(got) != last, f"{got[0]} <-> {got[1]}")
        a, b = sorted(r[0] for r in reads)
        if b > EARTH_KM and abs(b / 10 - a) <= 1:  # no two spots on Earth are that far apart: the point was dropped
            reads = [(a, r[1]) for r in reads]
        d = reads[0][0]
        if abs(reads[0][0] - reads[1][0]) > 1:
            raise Stop(f"the phones read different distances: {reads}")
        if d >= MIN_KM or not far:
            break
        if skip == SKIPS:
            raise Stop(f"still under {MIN_KM} km after skipping {SKIPS} of the Android's: nothing confirmed")
        # too close: the Android puts its pick back and offers its next one instead
        log(f"{got[0]} and {got[1]} were caught only {d} km apart: Android tries its next one")
        android.tap(0.5, 0.932)  # change Pokémon: back to the list, search kept
        android.wait("picker", timeout=10)
        if is_leftovers(android, android.search):
            got[1] = choose_leftover(android, android.search, specials, android.pick[2] + 1)[1]
            if not got[1]:
                raise Stop(f"{android.name}: no Leftovers one caught {MIN_KM}+ km away left: nothing confirmed")
        else:
            got[1] = choose(android, android.pick[2] + 1)
    if rehearse:
        log(f"rehearsal: {got[0]} <-> {got[1]}, {d:,.1f} km, read OK: no CONFIRM")
        return "rehearsed"
    def tap_confirm(p):
        try:  # (the reader can miss a letter of CONFIRM on one capture)
            if not (p.fresh and p.screen == "confirm" and confirm_label(p.texts)):
                p.wait("confirm", timeout=4)
        except Expired:
            raise
        except Stop:
            raise Stop(f"{p.name}: left the confirm screen before CONFIRM: {p.summary()}")
        confirm(p)
    both(tap_confirm, *[(p,) for p in phones])  # at once: neither phone waits for the other's tap
    for p in phones:
        p.live = False  # confirmed: an "expired" box from here on comes after the trade, it doesn't undo it
    return got, d, reads[0][1]


def finish(phones, again):
    """each phone on its own: wait out the animation, note its result screen showed, close it, and (again: another
    trade comes next) tap LOCAL TRADE right away"""
    def close(p):
        held = paused_so_far()
        try:
            try:
                shown = p.wait("result", "expired", timeout=45, each=confirm_again)
            except Expired:
                raise
            except Stop:
                if not (paused_so_far() > held and p.screen in AFTER_PAUSE):
                    raise
                # the iPhone paused for the Mac mid-trade, and its result screen came and went under the pause: the
                # game left it on the friend page, the friends list or the next trade's lobby (2026-11-08 21:58,
                # 11-24 23:41: both confirmed, the trade counted, the run stopped). The next round starts from there
                log(f"{p.name}: paused for the Mac while its result screen showed, now on {p.screen}: "
                    "the trade went through, the next round starts from here")
                base.proof("paused-done", p.look() in AFTER_PAUSE, p.screen)
                return
            if shown == "expired":
                # seen on the Android once, while the iPhone got its Pokémon: the trade went through all the same
                log(f"{p.name}: says the trade expired after both confirmed: the next round clears it")
                return
            p.landed = time.time()
            log(f"{p.name}: result screen showed")
            if p.reconfirmed:
                p.reconfirmed = False
                base.proof("reconfirm", p.screen == "result", p.name)
            for _ in range(3):
                p.tap(*X_BUTTON)
                for _ in range(5):
                    time.sleep(0.3)
                    if p.look() != "result":
                        break
                else:
                    p.missed("result X")
                if p.screen != "result":
                    break
            if again:
                to_friend(p)
                tap_local(p)
        except (Lost, Unanswered):
            raise
        except Expired as e:  # the trade went through: the next round sorts this phone out
            log(f"{e}: the next round starts from here")
    both(close, *[(p,) for p in phones])


def restart(phones):
    """force-close and open the game on both, then wait until each is past the loading screens (trade.py restart)"""
    both(reload, *[(p,) for p in phones])
    log("both phones restarted" if len(phones) > 1 else f"{phones[0].name}: restarted")


def service_down(phones, e, restarts, specials):
    """the trading service failed (e): restart the game on every phone, for the round to start over (the user,
    2026-12-29). restarts: how many were done since the last trade. -> restarts + 1. Stops the run past RESTARTS"""
    if restarts >= RESTARTS:
        raise Stop(f"{e}, and {RESTARTS} restarts of the game didn't help")
    log(f"{e}: restarting the game ({restarts + 1} of {RESTARTS}), then trying again")
    for p in phones:
        p.keep("service")
    try:
        restart(phones)
    except Lost as lost:  # (Mirroring went while the game was loading)
        log(str(lost))
        reconnect(phones)
    specials.pop("sorted", None)  # a fresh game: each picker's sort is checked again
    return restarts + 1


def reload(p):
    """force-close and open the game on this phone, then wait until it's past the loading screens"""
    t0 = time.time()
    p.restart()
    loaded(p)
    log(f"{p.name}: the game is back after {time.time() - t0:.0f} s")


LOAD_STEPS = 30  # loaded(): steps out of boxes and hatches before it only waits


def load_step(p):
    """one step out of a box or an egg hatching as the game loads (phone.py's step). -> True if it took one"""
    hatch = any(t[4].strip() == "Oh?" for t in p.texts)
    stepped = p.call(op="step", texts=[list(t) for t in p.texts])["stepped"]
    if hatch and os.environ.get("POGO_PROVE") == "load-hatch":
        p.look()
        base.proof("load-hatch", not any(t[4].strip() == "Oh?" for t in p.texts), p.summary())
    return stepped


def loaded(p):
    """wait until the game is past its loading screens. A box as it loads (event news: DISMISS) or an egg hatching gets
    its way out: on 2026-12-20 the Pixel came back on an egg's 'Oh?', which waits for a tap, and the run stopped"""
    end = time.time() + 120
    steps = 0  # each one gives the game 30 s more, LOAD_STEPS at most (several eggs, a box that won't close)
    time.sleep(3)  # (the old game can still be on screen for a moment)
    while p.look() in ("unknown", "blank"):  # loading screens and their tips
        if steps < LOAD_STEPS and load_step(p):
            steps += 1
            end = max(end, time.time() + 30)
            continue
        if time.time() > end:
            p.keep("restart")
            raise Stop(f"{p.name}: the game didn't load after the restart: {p.summary()}")
        time.sleep(3)


def reconnect(phones):
    """iPhone Mirroring lost the iPhone: open it again, with the game up. The game itself isn't restarted"""
    for p in phones:
        if not p.android:
            p.call(op="reconnect")
            log(f"{p.name}: iPhone Mirroring back, on {p.start()}")


def cmd_look(phones):
    both(lambda p: p.call(op="ready"), *[(p,) for p in phones])  # a run's end locked the Pixel and quit Mirroring
    for p in phones:
        s = p.look()
        print(f"{p.name} ({p.account}): {s}")
        print("   ", p.summary())


# ---------- one phone: a person trades from another phone by hand ----------

TRIES = 5  # looks at the friend list for a trade request, out to the map and back in between
HUMAN = 300  # seconds a person may take to pick, or to confirm


def solo_piles(p):
    """what the script's phone offers, best first: its own piles, the species it needs candy of (under 2,500) first.
    The other side's pick can't be seen beforehand, so no far-apart planning: the distance is only logged"""
    near, far = (NEAR_A, FAR_A) if p.name == "android" else (NEAR_I, FAR_I)
    return [needy(near), needy(far), near, far]


def find_request(p):
    """the Friends tab, until a local trade request is on it -> the friend's name, or None after TRIES looks. A
    request only shows on a list opened after it came: between looks the list is left for the map and opened again"""
    for i in range(TRIES):
        p.friend = None
        to_friend(p)  # (ends on the Friends tab)
        name = base.settle(lambda: (p.look(), pages.trade_request(p.texts))[1], bool, timeout=3)
        if name:
            p.keep("request")
            log(f"{p.name}: {name} wants to trade (look {i + 1})")
            return name
        log(f"{p.name}: no local trade request on the friend list (look {i + 1} of {TRIES})")
        if i < TRIES - 1:
            to_map(p)  # the next to_friend opens the list again (an egg can hatch here too)
    return None


def solo_join(p, name):
    """the request's row -> the friend's page (a gift of theirs can open first: its X shows the page) -> LOCAL
    TRADE, which joins the trade they're waiting in. -> True once in the trade; False when they stopped waiting"""
    row = p.find(lambda t: t[4].strip() == name and 0.2 < t[0] < 0.45 and t[1] > 0.25)
    if row:
        p.tap_text(row[0])
        time.sleep(1.5)
    p.friend = name
    to_friend(p)  # (a missed row tap: it searches the list for them)
    tap_local(p)
    s = in_trade(p, "waiting")
    if s == "waiting":  # we asked them, so they gave up before we joined: wait a while for them to tap too
        log(f"{p.name}: waiting for {name} to join")
        try:
            p.wait("picker", "lobby", "sortmenu", timeout=60)
        except Stop:
            log(f"{p.name}: {name} didn't join: leaving the trade")
            to_friend(p, ours=True)
            return False
    to_picker(p)
    return True


def solo_confirm(p):
    """our pick made: wait (a person's time) for theirs, then read the cost. -> (km or None, candy) when it's a
    regular trade; None when it isn't (a special trade, or a cost over this run's): backed out, nothing traded"""
    if p.wait("confirm", "detail", timeout=HUMAN) == "detail":
        p.tap(*X_BUTTON)
        p.wait("confirm", timeout=20)
    read = lambda: cost_ok(p) if p.look() == "confirm" else (False, f"on {p.screen}")
    ok, why = base.settle(read, lambda r: r[0], timeout=2)  # (a cost can misread on one capture)
    if ok:
        candy = next((ui.up(t) for t in p.texts if re.fullmatch(r"\+\d", ui.up(t))), "?")
        return km(p), candy
    if COST != REGULAR_COST and p.screen == "confirm" and cost_ok(p, REGULAR_COST, REGULAR_READS)[0]:
        p.keep("confirm")
        raise NoFriday(f"{p.name}: a regular {REGULAR_COST} Stardust on a Friday")
    p.keep("confirm")
    log(f"{p.name}: not a regular trade ({why}): backing out, nothing traded")
    to_friend(p, ours=True)
    return None


def solo_once(p, specials, rehearse=False):
    """one trade with whoever asks. -> (friend, ours, km, candy); "none" (no request), "skip" (nothing traded, look
    for the next request), "rehearsed"; None when this phone has nothing left to offer"""
    name = find_request(p)
    if not name:
        return "none"
    if not solo_join(p, name):
        return "skip"
    p.live = True
    n = specials_left(p)
    if n is not None and "specials" in specials and n < specials["specials"]:
        raise Stop(f"{p.name}: special trades left went from {specials['specials']} to {n}")
    if n is not None:
        specials.setdefault("specials", n)
    got = None
    for q in solo_piles(p):
        n, got = pick(p, q, specials)
        if got:
            break
    if not got:
        log(f"{p.name}: nothing left to offer: leaving the trade")
        to_friend(p, ours=True)
        return None
    log(f"{p.name}: offered {got}, waiting for {name} to pick")
    read = solo_confirm(p)
    if not read:
        return "skip"
    d, candy = read
    if rehearse:
        log(f"rehearsal: {got} for {name}'s, {d} km, {candy} candy, read OK: no CONFIRM, backing out")
        to_friend(p, ours=True)
        return "rehearsed"
    confirm(p)
    log(f"{p.name}: CONFIRM tapped, waiting for {name} to confirm")
    p.wait("result", timeout=HUMAN, each=confirm_again)  # (they back out: the game's box raises Expired, nothing traded)
    p.live = False
    for _ in range(3):
        p.tap(*X_BUTTON)
        if base.settle(p.look, lambda s: s != "result", timeout=2) != "result":
            break
        p.missed("result X")
    return name, got, d, candy


def stop_line(e, down):
    """the STOPPED text: a stop within DOWN_S of the trading service failing (at down) says so, with the game's own
    'Try again later', so heal.py ends the step with a note instead of a heal (2026-11-30: the server went down, the
    back-out failed, a heal woke for it)"""
    if time.time() - down < DOWN_S:
        return f"{e} (the trading service was down at {time.strftime('%H:%M', time.localtime(down))}: Try again later)"
    return str(e)


def solo_main(a, name, android):
    """one phone (POGO_PHONE=android, or ios): it trades with whoever sends it a local trade request, until no
    request comes for TRIES looks, --limit, or the day's count"""
    global COST, COST_READS
    p = Phone(name, android, "this phone's account", None)
    down = 0  # when the trading service last failed
    try:
        base.new_run_dir(os.path.join(HERE, "runs"))
        log(f"{p.name}: Pokémon GO up, on {p.start()}")
        if a.done is not None:
            set_made(a.done)
        set_trip()
        friday = friendship_friday()
        if friday:
            set_piles("#2xl")
            COST, COST_READS = FRIDAY_COST, FRIDAY_READS
            log("Friendship Friday: only the ones tagged 2XL")
        else:
            log(f"trading {plain_piles()}")
        n, rehearsed, specials, expired, restarts = 0, 0, {}, 0, 0
        log(f"one phone ({p.name}): trades with whoever sends a local trade request; "
            f"{made_today()} trades made today so far, this run at most {a.limit}")
        while n < a.limit and (not a.rehearse or rehearsed < a.rehearse):
            if made_today() >= PER_DAY:
                log(f"{PER_DAY} trades today: done for the day")
                break
            try:
                got = solo_once(p, specials, rehearse=bool(a.rehearse))
            except NoFriday as e:
                friday = False
                base.write_json(STATE, {**state(), "no_friday": today()})
                COST, COST_READS = REGULAR_COST, REGULAR_READS
                log(f"{e}: no Friendship Friday this week. Trading {plain_piles()} like any other day")
                to_friend(p, ours=True)
                continue
            except DailyLimit as e:
                log(f"{e}: done for the day")
                set_made(max(made_today(), PER_DAY))
                break
            except Expired as e:
                if isinstance(e, ServiceDown) and not isinstance(e, Lost):
                    down = time.time()
                    restarts = service_down([p], e, restarts, specials)
                    continue
                expired += 1
                if expired > 3:
                    raise Stop(f"{e}, {expired} times in a row")
                log(f"{e}: nothing traded. Looking for the next request")
                to_friend(p, ours=True)
                continue
            expired = 0
            if got == "none":
                log(f"no trade request in {TRIES} looks: done")
                break
            if got == "skip":
                continue
            if got == "rehearsed":
                rehearsed += 1
                continue
            if not got:
                log(f"no {'2XL ' if friday else ''}Pokémon left to offer: done")
                break
            set_made(made_today() + 1)  # (the day's count is kept for both accounts together: a trade with anyone counts)
            n += 1
            restarts = down = 0  # a trade went through: the service is back
            friend, ours, d, candy = got
            log(f"trade {made_today()} today: {ours} to {friend}, {d if d is not None else '?'} km, {candy} candy")
        log(f"{n} trades this run, {made_today()} today")
    except Stop as e:
        log(f"STOPPED: {stop_line(e, down)}")
        p.keep("stop")
        sys.exit(1)
    except KeyboardInterrupt:
        log("interrupted")
        sys.exit(130)  # (as session.main: a stop on purpose, never healed, and pogo.py's chain stops)
    finally:
        p.close()


def main():
    global COST, COST_READS, RUN_MODE
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=("run", "look", "restart"))
    ap.add_argument("--limit", type=int, default=PER_RUN)
    ap.add_argument("--rehearse", type=int, default=0,
                    help="N rounds up to the confirm screen, never confirmed (for timing): trades nothing")
    ap.add_argument("--done", type=int, help="trades already made today (sets the day's count)")
    a = ap.parse_args()
    one = os.environ.get("POGO_PHONE", "").lower()
    if one in ("android", "ios", "iphone"):  # one phone: whoever sends it a request. (unset or both: the two phones)
        if a.cmd != "run":
            sys.exit(f"trade.py {a.cmd} is for the two phones: run it without POGO_PHONE={one}")
        return solo_main(a, "android" if one == "android" else "ios", one == "android")
    ios = Phone("ios", False, rules.TAKER, rules.GIVER)
    android = Phone("android", True, rules.GIVER, rules.TAKER)
    phones = (ios, android)
    down = 0  # when the trading service last failed (a stop soon after says so: no heal for it)
    try:
        if a.cmd == "look":
            return cmd_look(phones)
        base.new_run_dir(os.path.join(HERE, "runs"))
        if a.cmd == "restart":
            # awake and unlocked first: opened behind a dark screen, the game stays black (2027-01-02). And what
            # this opened, the run's end closes
            both(lambda p: p.call(op="ready"), *[(p,) for p in phones])
            return restart(phones)
        for p in phones:  # from wherever each phone is, Pokémon GO closed too
            log(f"{p.name}: Pokémon GO up, on {p.start()}")
        sort_accounts(ios, android)
        if a.done is not None:
            set_made(a.done)
        set_trip()
        friday = friendship_friday()
        if friday:
            set_piles("#2xl", ios=ios.account, android=android.account)
            COST, COST_READS = FRIDAY_COST, FRIDAY_READS
            log("Friendship Friday: only the ones tagged 2XL")
        else:
            log(f"trading {plain_piles(ios.account, android.account)}")
        now = RUN_MODE = mode()
        made, n, specials, expired, fresh = made_today(), 0, {}, 0, False
        special = restarts = 0
        rehearsed, in_picker, stages = 0, False, None
        log(f"{made} trades made today so far, {PER_DAY} a day; this run: at most {a.limit}")
        while n < a.limit and (not a.rehearse or rehearsed < a.rehearse):
            if mode() != now:
                log("midnight or an event's start or end: what can be traded changed. Start the run again")
                break
            if made_today() >= PER_DAY:
                log(f"{PER_DAY} trades today: done for the day")
                break
            try:
                got = trade_once(ios, android, specials, fresh, rehearse=bool(a.rehearse))
            except NoFriday as e:
                friday, fresh = False, True  # the next round backs both out of this confirm screen first
                base.write_json(STATE, {**state(), "no_friday": today()})
                COST, COST_READS = REGULAR_COST, REGULAR_READS
                log(f"{e}: no Friendship Friday this week. "
                    f"Trading {plain_piles(ios.account, android.account)} like any other day")
                now = RUN_MODE = mode()
                continue
            except DayChanged as e:
                log(f"{e}: nothing traded. Start the run again")
                in_picker = True  # both are on (or near) the confirm screen: backed out to the friend page below
                break
            except DailyLimit as e:
                log(f"{e}: done for the day")
                set_made(max(made_today(), PER_DAY))  # a later run today stops at once
                break
            except SpecialPair as e:
                special += 1
                if special > SPECIAL_SKIPS:
                    raise Stop(f"{e}: the {special}th special pair this run")
                skips = specials.setdefault("skip", {})
                for name, q, i in e.skip:
                    skips[f"{name}|{q}"] = max(skips.get(f"{name}|{q}", 0), i + 1)
                log(f"{e}. Backing out; {', '.join(name for name, _, _ in e.skip)} offer the next one from now on")
                specials["special_pair"] = e.pair
                fresh = True  # the next round backs both out of this confirm screen first
                continue
            except Expired as e:
                # (a round that judged new Leftovers got further: the trade can run out of time while many are passed over)
                judged = specials.pop("judged", 0)
                if isinstance(e, ServiceDown) and not isinstance(e, Lost):
                    down = time.time()
                    restarts = service_down(phones, e, restarts, specials)
                    fresh = True
                    continue
                expired = 1 if judged and not isinstance(e, ServiceDown) else expired + 1
                if expired > 3:
                    raise Stop(f"{e}, {expired} times in a row")
                log(f"{e}: backing out to the friend page, then trying again")
                if isinstance(e, Lost):
                    reconnect(phones)
                if isinstance(e, Rejoined):
                    specials["rejoined"] = True
                fresh = True
                continue
            expired, fresh = 0, False
            if restarts:  # the round after a restart got to the confirm screen, or past it
                base.proof("service-restart", bool(got), str(got))
            if got == "rehearsed":
                rehearsed, fresh = rehearsed + 1, True  # the next round backs both out of this one first
                continue
            if not got and now == "giv" and stages is None:
                stages = use_leftovers(phones, specials)
            if not got and stages:
                use_stage(phones, specials, stages.pop(0))
                continue
            if not got:
                log(f"no {'2XL ' if friday else ''}pairs left (the {'ones caught on this trip' if TRIP else '100+km ones'} are "
                    "kept for another day): done")
                in_picker = True  # trade_once leaves both in the open trade's picker
                break
            set_made(made_today() + 1)  # counted once both have confirmed: a missed result screen never undercounts
            n += 1
            specials["fine"] = set()  # the judged one is gone: another with its name and CP is judged for itself
            names, d, candy = got
            log(f"trade {made_today()} today: {names[0]} (iPhone) <-> {names[1]} (Android), {d:,.1f} km, {candy} candy")
            try:
                finish(phones, n < a.limit and made_today() < PER_DAY and mode() == now)
            except DailyLimit as e:  # the box came up on the next round's LOCAL TRADE: this trade is counted
                log(f"{e}: done for the day")
                set_made(max(made_today(), PER_DAY))  # a later run today stops at once
                break
            except Lost as e:  # both confirmed: the trade went through, only its result screens are left
                log(f"{e}: the trade went through")
                reconnect(phones)
                fresh = True
            except Unanswered as e:  # the game took a CONFIRM back, and the service never took it again. The trade
                # stays counted: the day's count may be one over, never under
                down = time.time()
                restarts = service_down(phones, e, restarts, specials)
                fresh = True
            else:
                restarts = down = 0  # a trade went through: the service is back
        if rehearsed or in_picker:
            # the last rehearsal is still on the confirm screen, or no pairs left with both in the trade's picker: leave
            # it, nothing confirmed. (2026-11-15: left open, its late 'expired' box stopped /cleantrades on the iPhone,
            # which read the picker as its own Pokémon list)
            both(lambda p: to_friend(p, ours=True), *[(p,) for p in phones])
        if state().get("to_tag") or specials.get("leftovers"):  # the Leftovers judged in the trades: their tags go on
            taker = next(p for p in phones if p.account == rules.TAKER)
            to_friend(taker, ours=True)
            put_tags(taker, shortcuts=specials.get("leftovers", False))
        log(f"{n} trades this run, {made_today()} today")
    except Stop as e:
        log(f"STOPPED: {stop_line(e, down)}")
        for p in phones:
            p.keep("stop")
        sys.exit(1)
    except KeyboardInterrupt:
        log("interrupted")
        sys.exit(130)  # (as session.main: a stop on purpose, never healed, and pogo.py's chain stops)
    finally:
        for p in phones:
            p.close()


if __name__ == "__main__":
    main()
