#!/usr/bin/env python3
"""Each account's saved search Transfer: the Pokémon in its pile (HashTagAJay's Leftovers, CyrillJan's Tradeable),
never tagged, that ../shared/verdict.py would give Transfer by their species alone. Transfer them straight from it,
with no tag (the user, 2026-11-21). Android only for now.

  python3 transfersearch.py plan [HashTagAJay|CyrillJan]                 the Mac: each account's search
  POGO_PHONE=android caffeinate -dimsu python3 transfersearch.py [check]  the Pixel: the signed-in account's
                                          Transfer favorite put on (or replaced), or check: only checked

Level is left out (the user, 2026-11-21): a level 26+ one that would get GIV is in it too. Everything else verdict.py
looks at that a search can't see keeps a species out: a dex number whose forms disagree, gym defenders, the medal
species, and on HashTagAJay a family that can Dynamax (its GIV turns on the Candy count). The rest is in the search's
own terms, so only plain ones come in: never traded, 0-2*, no tag or star, not shiny, lucky, shadow, costume,
background, XXL, XXS, Dynamax, Gigantamax, not caught 300+ days ago (Old and GuaranteedLucky) or 100 km+ away.
HashTagAJay's ends with countcandyxl360- (2XL under 360 Candy XL) and starts from Leftovers' own terms.
CyrillJan's takes only species that get Transfer at any Candy count (specieswise.giver_groups: the rules split the
others), and it skips tradeable.py's Candy XL power-ups.

The species rules change with the data, so run it again after tradeable.py refresh, a /dex run (lucky or ★100%),
/roster, or a rule change. ../shared/favorites.py puts it on the phone (luckydex.py does the same for Luckydex).
Log in runs/<time>-transfersearch/.
"""
import os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
sys.path.append(os.path.join(HERE, "..", "ivc"))  # verdict needs /ivc's GYM_DEFENDERS
import base
from base import Stop, log
import ui
import pvp, rules, search
import specieswise as sw

NAME = rules.TRANSFER
MAX_LEN = 1397  # the longest search that always typed right (SEARCH.md)
# Leftovers' own terms (cleanup.md), legendary, mythical and Ultra Beasts left to the list (it holds none)
TAKER_SAFE = ("&!4*&!3*&!#&!favorite&!shiny&!lucky&!shadow&!pvp&!age0-7&!xxl&!gigantamax"
              "&!traded&!costume&!background&!xxs&!dynamax&!age300-&!distance100-"
              + rules.UNDER_360_XL.replace(f"0-{rules.XL_CAP - 1}", f"{rules.XL_CAP}-"))  # a count term goes last
# Tradeable's terms (rules.SAVED), giver_groups' left-out ones and its last step's
GIVER_STEP = "&!year2016-2020&!age300-&!dynamax&!distance100-"
GIVER_SAFE = ("&!traded&!3*&!4*&!favorite&!shadow&!#&!shiny&!lucky&!costume&!background&!xxl&!xxs&!gigantamax"
              "&!age300-&!distance100-&!dynamax")


def taker_part():
    """HashTagAJay's species that get Transfer as a plain one, every form agreeing -> the dex ranges"""
    import verdict as vd
    import pokedb
    t = vd.tables(vd.TO[rules.TAKER])
    if "missing" in t:
        raise Stop(f"no species lists: {t['missing']}")
    counts = pokedb.candies(rules.TAKER)
    skip = {*rules.GYM_DEX, *vd.MEDALS}
    dmax = set(t.get("dmax", {}))
    by_dex = defaultdict(dict)
    for sid, p in pvp.PLAIN.items():
        if not p.get("released", True) or set(p.get("tags") or []) & set(rules.SPECIAL):
            continue
        v = sw.species_tag(sid, t, counts, vd)
        plain = v.kind == "tag" and len(v.tags) == 1 and not (v.name or v.purify or v.clear or v.star or v.unstar)
        by_dex[p["dex"]][sid] = v.tags[0] if plain and sid not in dmax and p["dex"] not in skip else None
    dexes = [d for d, forms in by_dex.items() if set(forms.values()) == {NAME}]
    return ",".join(search.dex_ranges(sorted(dexes)))


def giver_part():
    """CyrillJan's species that get Transfer at any Candy count in giver_groups' last step -> the dex ranges"""
    got, _ = sw.giver_groups(None, {p["dex"] for p in pvp.PLAIN.values()})
    dexes = []
    for tag, q in got:
        ranges, _, rest = q.partition("&")
        if tag == NAME and "&" + rest == GIVER_STEP:  # no form term, no Candy term, the last step
            dexes += search.dexes_of(ranges)
    return ",".join(search.dex_ranges(sorted(set(dexes))))


def query(who):
    """-> (the dex ranges, the terms after them)"""
    if who == rules.TAKER:
        return taker_part(), TAKER_SAFE
    if who == rules.GIVER:
        return giver_part(), GIVER_SAFE
    raise Stop(f"no Transfer search for {who!r}")


def cmd_plan(whos):
    for who in whos:
        part, safe = query(who)
        print(f"{who}: {len(search.dexes_of(part))} dex numbers, {len(part + safe)} characters\n{part + safe}\n")


def script(only_check=False):
    import home, favorites
    who = home.trainer()
    part, safe = query(who)
    if not part:
        raise Stop(f"no species for {who}'s {NAME} search")
    if len(part + safe) > MAX_LEN:
        raise Stop(f"{who}'s {NAME} search is {len(part + safe)} characters: over {MAX_LEN}")
    log(f"{who}'s {NAME}: {len(search.dexes_of(part))} dex numbers, {len(part + safe)} characters\n  {part + safe}")
    home.start()
    n = favorites.put(NAME, part, safe, only_check)
    log(f"done: {NAME} on {who} {'checked' if only_check else 'saved'}, finds {n}")
    print(f"\n{NAME} on {who}: finds {n}\n{part + safe}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["plan"]:
        cmd_plan(a[1:] or [rules.TAKER, rules.GIVER])
    elif a in ([], ["check"]):
        if not ui.ANDROID:
            sys.exit("Android only for now: POGO_PHONE=android")
        import session
        base.new_run_dir(os.path.join(HERE, "runs"), suffix="transfersearch")
        session.main(script, a == ["check"])
    else:
        sys.exit(__doc__)
