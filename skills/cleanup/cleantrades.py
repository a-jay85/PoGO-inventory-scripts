#!/usr/bin/env python3
"""Clean Trades: open each already-traded Pokémon in the shortcut and judge it: keep it, or tag it for where it goes.
tradeable.py's twin, for the ones that can't trade again. HashTagAJay's mostly, CyrillJan's too.

  POGO_PHONE=android python3 cleantrades.py [--limit N]
  python3 cleantrades.py [--limit N]    the iPhone, through iPhone Mirroring
  POGO_PHONE=android python3 cleantrades.py evo       CyrillJan only: the shortcuts' tags, then the free trade
                                          evolutions -> Evo in bulk, none opened
  POGO_PHONE=android python3 cleantrades.py transfer [--limit N]   open each #Transfer one under 360 Candy XL and
                                          power it up if that reaches a Candy XL tier (it was tagged by hand or in bulk)
  POGO_PHONE=android python3 cleantrades.py --look    the same, and it only reads: CANCEL every time
  POGO_PHONE=android python3 cleantrades.py pvpfirst   once: every #Transfer one but the lucky ones (lucky() checked
                                          PvP already) -> PvpC, Transfer off, so /pvpc looks at its IVs before it goes
                                          (the user, 2026-12-01: most were tagged with no PvP check)

Starts from any screen. The steps, in this order (the user, 2026-12-15: judge first, the odd cases after):
 1. Every one in Clean Trades but the xxs is opened, appraised and given its final tag at the door (../shared/door.py,
    ../shared/verdict.py: the rules tradeable.py, /ivc and /pvpc use). Kept (a favorite): 98%+, on a raid team, XXL,
    shiny. PvpC: its IVs make a PvP name. Evo: a free trade evolution on CyrillJan. Transfer: the rest, with the
    power-ups to the next Candy XL tier first. Not sure: left as it is, on the not-sure list.
    No search comes before this. Costume or not is asked of the rules both ways, and hardly ever matters here.
 2. Only if step 1 passed over some (a gym species like Snorlax may be top 20 of its kind): the searches those need,
    then those are opened.
 3. Clean Trades &xxs -> IVC, in bulk (the user goes through those on their own, 2026-11-24).
 4. Shortcuts PvpC1 and PvpC2 -> PvpC. Shortcut IV Check -> IVC. One this account doesn't have is skipped. No other
    script tags these.
 5. dbsweep.py's sweep, only when a bulk Transfer tag left one due.
--limit N opens at most N Pokémon (steps 3 and 4 still run). Log in runs/<time>/. leftovers.py runs all this first.

transfer's power-ups: POWER UP is tapped and the dialog's "CP a -> b" and Stardust cost narrow its level. Each + (one
more power-up) shows new totals that narrow it more. At level 14, 19, 22 or 30 (or the half level after) it gets 1-2
power-ups in one go, to reach 15, 20, 23 or 31: the next XL-on-transfer tier. A lucky one (half the Stardust) also at
13, 18, 21, 25 or 29, up to 4 (powerup.LUCKY_PLAYS: at most 40,000 Stardust per Candy XL, as the normal ones)
(~/claude-plans/_reports/personal/pogo/xl-transfer-roi.md). Anything else: CANCEL. Never below 1,000,000 Stardust.
tradeable.py's bulk Transfer tags run it on their pile first (power_pile).

Bulk tagging: the shortcut's search + &!#<tag>, long press, SELECT ALL, TAG (n). n must equal the search's count, and
afterwards the same search must come back empty. On the Pixel, HashTagAJay's PvpC1 search fills the bar.
Which account: the storage max over the empty search, over 10,000 is HashTagAJay. evo ends on HashTagAJay
(exit 0, a line that says why, nothing tagged): it is for CyrillJan only.
"""
import os, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import ui
import base
from base import Stop, log, go, look, wait_for
import search, session, home, pokedb
import powerup
from taps import Pass, details
from savedsearch import tag_pile, long_search
from powerup import Unsure, power_up
from rules import CLEAN, TRANSFER, EVO, TRADE_EVOS, EVO_FOR, UNDER_360_XL, BULK_GUARD, GYM_DEX
import dbsweep


TAGGING = [("PvpC1", "PvpC"), ("PvpC2", "PvpC"), ("IV Check", "IVC")]
LOOK = False  # --look: transfer's walk, only reading (set below when run as a script)
NOT_XXS = "&!xxs"  # (these get IVC in bulk)


def power_walk(limit, query):
    """open each one in this typed search with under 360 XL and power up those right
    under a tier. -> how many got it, or None if --limit stopped it"""
    # (an XXL one stays: no power-ups for a transfer. A count term goes last)
    if not long_search(query + "&!xxl" + UNDER_360_XL):
        log(f"no {query} ones under 360 XL")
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
            info2 = base.changed_detail(powerup.last_cp)  # (the GPS banner can hide the CP; the HP counts up)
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


def script(a):
    limit = session.limit(a)
    base.start()  # from anywhere, Pokémon GO closed too
    search.to_search_list()
    who = None if LOOK else home.trainer()
    search.to_search_list()  # (trainer() can end on the map)
    if who != EVO_FOR and "evo" in a:  # an end, not a stop: there is nothing to heal
        log(f"cleantrades.py evo is not for {who}'s account: only {EVO_FOR} wants the "
            f"free evolutions' XP. On {who}, plain cleantrades.py judges them with the rest. Nothing done")
        return
    if LOOK:
        power_walk(limit, f"#{TRANSFER}")
        return
    if "evo" in a:  # a PvpC/IVC one tagged Evo first would drop out of its shortcut (!#)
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
    """judge every one in Clean Trades, then the bulk tags, on the Pokémon screen, signed in as who. leftovers.py runs
    this first every time: a traded one in Leftovers is a Clean Trades one"""
    import tradeable  # (a bulk tag of its own runs power_pile here)
    needs = set()
    got = tradeable.door_walk(NOT_XXS, limit, who, CLEAN, gone=tradeable.out_of_pile, ask=(), needs=needs)
    left = limit - got["opened"]
    if needs and left > 0:
        log(f"{CLEAN}: some wait for a search first ({', '.join(sorted(needs))}): those now")
        only = NOT_XXS + ("&" + ",".join(map(str, GYM_DEX)) if needs == {"gym"} else "")
        got += tradeable.door_walk(only, left, who, CLEAN, gone=tradeable.out_of_pile, ask=tuple(needs))
    log(f"{CLEAN}, through the door: {dict(got)}")
    tag_pile(CLEAN, "IVC", "&xxs")  # for the user to go through on their own (the user, 2026-11-24)
    for name, tag in TAGGING:
        tag_pile(name, tag)
    dbsweep.sweep(who, only_due=True)  # (due from a bulk Transfer tag a stopped run left)


if __name__ == "__main__":
    a = sys.argv[1:]
    if any(x not in ("--limit", "--look", "evo", "transfer", "pvpfirst") and not x.isdigit() for x in a):
        sys.exit(__doc__)
    LOOK = "--look" in a
    powerup.LOOK = LOOK  # power_up reads it there
    base.new_run_dir(os.path.join(HERE, "runs"))
    session.main(script, a)
