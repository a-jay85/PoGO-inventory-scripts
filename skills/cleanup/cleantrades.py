#!/usr/bin/env python3
"""Cleanup after trading: tag the saved searches, power up the Clean Trades ones that cross an XL tier, tag them Transfer
(only a species no PvP league ranks) or PvpC (the rest: /pvpc checks their IVs first).

  POGO_PHONE=android python3 cleantrades.py [--limit N]
  python3 cleantrades.py [--limit N]    the iPhone, through iPhone Mirroring
  POGO_PHONE=android python3 cleantrades.py --look    only step 2, and it only reads: CANCEL every time
  POGO_PHONE=android python3 cleantrades.py evo       steps 1 and 3
  POGO_PHONE=android python3 cleantrades.py transfer [--limit N]   step 2 for all of #Transfer
                                          (catches up the ones tagged before every tagger powered them up first)
  POGO_PHONE=android python3 cleantrades.py pvpfirst   once: every #Transfer one but the lucky ones (lucky() checked
                                          PvP already) -> PvpC, Transfer off, so /pvpc looks at its IVs before it goes
                                          (the user, 2026-12-01: most were tagged with no PvP check)

Start with Pokémon GO on the Pokémon screen. Four steps, always in this order:
 1. Shortcuts PvpC1 and PvpC2 -> tag PvpC. Shortcut IV Check -> tag IVC. A shortcut this account doesn't have is
    skipped. This goes first: Clean Trades only shows untagged ones (!#), so these drop out of it.
 2. Clean Trades + &countcandyxl0-359 (under 360 Candy XL). Each one is opened and POWER UP tapped: the dialog's
    "CP a -> b" and Stardust cost narrow its level. Each + (one more power-up) shows new totals that narrow it
    more. At level 14, 19, 22 or 30 (or the half level after) it gets 1-2 power-ups in one go, to reach 15, 20, 23
    or 31: the next XL-on-transfer tier. A lucky one (half the Stardust) also at 13, 18, 21, 25 or 29, up to 4
    (powerup.LUCKY_PLAYS: at most 40,000 Stardust per Candy XL, as the normal ones)
    (~/claude-plans/_reports/personal/pogo/xl-transfer-roi.md). Anything else: CANCEL. Never below 1,000,000 Stardust.
 3. CyrillJan only (HashTagAJay doesn't need the XP): Clean Trades + a trade evolution (free once traded: Kadabra, Machoke, Graveler, Haunter, Boldore, Gurdurr,
    Karrablast, Shelmet, Phantump, Pumpkaboo) -> tag Evo. Not the base forms (Abra...).
 4. Clean Trades of a species no PvP league ranks (pvp.never_rank_dex: Ditto, Shuckle, Smeargle...) -> tag Transfer.
    The rest -> tag PvpC: every Transfer is checked for PvP first (the user, 2026-12-01). /pvpc opens each one, keeps
    a PvP keeper, and its door gives the rest their final tag (Transfer, with the same XL-tier power-up first). Then dbsweep.py's sweep deletes the Pokémon database's records of them (they were
    never opened, so no tag read deleted them). It searches #Transfer and opens a tile only when two records fit.
Before step 2, the ones that must not get Transfer leave the pile: Clean Trades &xxl, traded or not -> favorite, and no
step here touches an XXL one (&!xxl). Clean Trades &xxs -> IVC, in bulk (the user goes through those on their own). The ones with rules of their own in verdict.py (shiny, lucky, legendary, costume,
gym defender...: rules.DOOR_PICK) each get their final tag at the door or stay on its not-sure list, and steps 2-4 leave
them out (rules.BULK_GUARD). Clean Trades only holds traded ones, so the never-traded rules (xxs, trade evolutions) are
tradeable.py's and the door's.
Tagging: the shortcut's search + &!#<tag> (PvpC1, PvpC2 and Clean Trades as they are: they already exclude tagged ones), long press, SELECT ALL, TAG (n). n must equal the search's count, and
afterwards the same search must come back empty.
--limit N powers up at most N Pokémon (the tagging still runs). Log in runs/<time>/.
Every script that tags Transfer runs step 2 on that pile first (power_pile): tradeable.py too.

Which account: the storage max over the empty search, over 10,000 is HashTagAJay. evo ends on HashTagAJay
(exit 0, a line that says why, nothing tagged): it is for CyrillJan only.
--limit reached: the rest weren't checked, so Clean Trades isn't tagged Transfer that run. A "count..." term eats any
text after it, so the XL part always goes last. On the Pixel, HashTagAJay's PvpC1 search fills the bar.
iPhone: tagging ran 2026-10-19, the power-up walk and swipe haven't yet. The first time, run --look, then --limit 1.
"""
import math, os, re, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import ui
import base
from base import Stop, Skip, log, keep_capture, go, look, wait_for
import search, session, home, pokedb
import pvp
import powerup
from taps import Pass, details
from savedsearch import run_shortcut, tag_pile, long_search
from powerup import Unsure, power_up
from rules import CLEAN, TRANSFER, EVO, TRADE_EVOS, EVO_FOR, UNDER_360_XL, BULK_GUARD, DOOR_PICK
import dbsweep


TAGGING = [("PvpC1", "PvpC"), ("PvpC2", "PvpC"), ("IV Check", "IVC")]
LOOK = False  # --look: only step 2, only reading (set below when run as a script)
NEVER_RANK = "&" + ",".join(map(str, pvp.never_rank_dex()))  # the only species step 4 tags Transfer


def power_walk(limit, query=None):
    """open each Clean Trades one (query: each one in this typed search) with under 360 XL and power up those right
    under a tier. -> how many got it, or None if --limit stopped it"""
    # (an XXL one stays: no power-ups for a transfer. The door's ones go on their own: door_ones. A count term goes last)
    under = ("&!xxl" if query else BULK_GUARD + NEVER_RANK) + UNDER_360_XL  # (the PvpC ones: /pvpc's door powers up)
    if not (long_search(query + under) if query else run_shortcut(CLEAN, under)):
        log(f"no {query or CLEAN} ones under 360 XL")
        return 0
    done, passed, t_start = 0, 0, time.time()

    def read():
        for _ in range(10):  # right after a swipe the CP sparkles in and can read blank
            _, texts, _, _ = wait_for("detail")
            info = ui.detail_info(texts)
            if info["cp"] is not None:
                if None not in base.who(info):  # into the database (a read mid-slide misses some: not saved)
                    base.remember(info, texts)
                break
            time.sleep(0.2)
        return info, texts, None  # (None: next_one reads the bounds before each swipe)

    for info, texts, _, seen in details(read=read, poll=search.POLL, reswipe=True):
        t0 = time.time()
        if done >= limit:
            log(f"--limit {limit} reached")
            return None  # (the rest weren't checked)
        try:
            try:
                taps = power_up(info, texts)
            except Unsure as e:  # mostly a read while the page still slid: one more go on a fresh look
                log(f"  {e}: looking again")
                time.sleep(0.5)
                texts = wait_for("detail")[1]
                info = {**info, **{k: v for k, v in ui.detail_info(texts).items() if v is not None}}
                taps = power_up(info, texts)
        except Pass as e:
            passed += 1
            log(f"pass {info['name']} CP{info['cp']}: {e}")
        else:
            done += 1
            info2 = ui.detail_info(wait_for("detail")[1])
            info2["cp"] = info2["cp"] or powerup.last_cp  # (the GPS banner can hide the CP)
            seen.add((info2["name"], info2["cp"], info2["hp"]))
            pokedb.changed(base.who(info), base.who(info2))  # the database's record follows the new CP
            log(f"powered up {info['name']} CP{info['cp']} -> CP{info2['cp']}, {taps} power-up(s)  ({time.time() - t0:.1f}s)")
    log(f"powered up {done}, passed {passed}, {time.time() - t_start:.0f}s")
    go("close", "list")
    return done


def power_pile(query, limit):
    """power_walk for a pile about to be tagged Transfer. Running out of Stardust only ends the power-ups.
    -> False if --limit stopped it (the rest weren't checked: don't tag them yet)"""
    try:
        if power_walk(limit, query) is None:
            log(f"--limit {limit}: the rest of {query} weren't checked, so they aren't tagged Transfer")
            return False
    except Stop as e:
        if "Stardust" not in str(e):
            raise
        log(f"stopped powering up: {e}")
        if look()[0] != "list":
            go("close", "list")
    return True


def keep_xxl():
    """the user's rules: an XXL one in Clean Trades, traded or not, is a favorite (2026-11-04); it drops out of Clean
    Trades (!favorite). Clean Trades only holds traded ones (rules.SAVED), so the never-traded rules (a trade
    evolution: GIV) never come up here: tradeable.py and the door have them. Searching Clean Trades &!traded found 0 in
    every run, at about 10 s a search (2026-11-20)"""
    import sizes  # (sizes imports this file)
    sizes.walk(lambda: run_shortcut(CLEAN, "&xxl&!favorite"), "xxl", 10 ** 9)


def keep_xxs():
    """an xxs one in Clean Trades, traded as it is, is kept too: tagged IVC in bulk, for the user to go through on
    their own (the user, 2026-11-24). It drops out of Clean Trades (!#) before the door, the power-ups and Transfer"""
    tag_pile(CLEAN, "IVC", "&xxs")


def door_ones(limit, who):
    """the ones verdict.py has its own rules for (rules.DOOR_PICK: shiny, lucky, legendary, costume, gym defender...)
    never get a bulk tag: each gets its final tag at the door, or stays as it is, on the not-sure list"""
    import tradeable  # (tradeable imports sizes, which imports this file)
    got = tradeable.door_walk(DOOR_PICK, limit, who, CLEAN, gone=lambda said, _: said in ("tag", "keep"))
    log(f"{CLEAN}, the door's ones: {dict(got)}")


def script(a):
    limit = session.limit(a)
    base.start()  # from anywhere, Pokémon GO closed too
    search.to_search_list()
    who = None if LOOK else home.trainer()
    search.to_search_list()  # (trainer() can end on the map)
    if who != EVO_FOR and "evo" in a:  # an end, not a stop: there is nothing to heal
        log(f"cleantrades.py evo is not for {who}'s account: only {EVO_FOR} wants the "
            f"free evolutions' XP. On {who}, plain cleantrades.py tags them Transfer with the rest. Nothing done")
        return
    if LOOK:
        power_walk(limit)
        return
    if "evo" in a:  # steps 1 and 3: a PvpC/IVC one tagged Evo first would drop out of its shortcut (!#)
        for name, tag in TAGGING:
            tag_pile(name, tag)
        tag_pile(CLEAN, EVO, f"{BULK_GUARD}&{TRADE_EVOS}")
        return
    if "pvpfirst" in a:
        tag_pile(f"#{TRANSFER}", "PvpC", off=(TRANSFER,), query=f"#{TRANSFER}&!lucky")
        return
    if "transfer" in a:  # every Transfer one: the cheap jump to an XL tier before it's transferred
        power_pile(f"#{TRANSFER}", limit)
        return
    clean(limit, who)


def clean(limit, who):
    """the four steps, on the Pokémon screen, signed in as who. leftovers.py runs this first every time: a traded one
    in Leftovers is a Clean Trades one, tagged here in bulk instead of opened at its door"""
    for name, tag in TAGGING:  # first: Clean Trades (!#) must only see what's left untagged after these
        tag_pile(name, tag)
    keep_xxl()  # before the power-ups: these won't be transferred
    keep_xxs()
    door_ones(limit, who)  # (any left by --limit stay out of the steps below too)
    try:
        if power_walk(limit) is None:
            log(f"--limit {limit}: the rest weren't checked, so Clean Trades isn't tagged Transfer")
            return
    except Stop as e:
        if "Stardust" not in str(e):
            raise
        log(f"stopped powering up: {e}")
        if look()[0] != "list":
            go("close", "list")
    if who == EVO_FOR:
        tag_pile(CLEAN, EVO, f"{BULK_GUARD}&{TRADE_EVOS}")  # first: these drop out of Clean Trades (!#)
    tag_pile(CLEAN, TRANSFER, BULK_GUARD + NEVER_RANK)
    tag_pile(CLEAN, "PvpC", BULK_GUARD)  # every other Transfer is checked for PvP first: /pvpc gives its final tag
    dbsweep.sweep(who, only_due=True)  # (due from this tag, or one a stopped run left)


if __name__ == "__main__":
    a = sys.argv[1:]
    if any(x not in ("--limit", "--look", "evo", "transfer", "pvpfirst") and not x.isdigit() for x in a):
        sys.exit(__doc__)
    LOOK = "--look" in a
    powerup.LOOK = LOOK  # power_up reads it there
    base.new_run_dir(os.path.join(HERE, "runs"))
    session.main(script, a)
