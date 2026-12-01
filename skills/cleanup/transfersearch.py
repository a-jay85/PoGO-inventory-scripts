#!/usr/bin/env python3
"""Each account's saved search Transfer: the Pokémon in its pile (HashTagAJay's Leftovers, CyrillJan's Tradeable),
never tagged, that ../shared/verdict.py would give Transfer by their species alone. Transfer them straight from it,
with no tag (the user, 2026-11-21). Android only for now.

  python3 transfersearch.py plan [HashTagAJay|CyrillJan]                 the Mac: each account's search
  POGO_PHONE=android python3 transfersearch.py [check]                  the Pixel: the signed-in account's
                                          Transfer favorite put on (or replaced), or check: only checked

Level is left out (the user, 2026-11-21): a level 26+ one that would get GIV is in it too. Everything else verdict.py
looks at that a search can't see keeps a species out: a dex number whose forms disagree, gym defenders, the medal
species, any species some IVs of make a PvP name (pvp.could_rank: every Transfer is checked for PvP first, the user
2026-12-01), and on HashTagAJay a family that can Dynamax (its GIV turns on the Candy count). The rest is in the search's
own terms, so only plain ones come in: never traded, 0-2*, no tag or star, not shiny, lucky, shadow, costume,
background, XXL, XXS, Gigantamax, not caught 300+ days ago (Old and GuaranteedLucky) or 100 km+ away.
A Dynamax one comes in too: a species is in only if a Dynamax one of it gets Transfer as well (a PokéChespin first
place gets Reroll, the user 2026-11-28). HashTagAJay's starts from Leftovers' own terms, so it holds only the last 8
days of catches (age0-7: older ones were kept on purpose, the user 2026-11-26), and ends with countcandyxl360- (2XL
under 360 Candy XL).
CyrillJan's ends with countcandy348-&countcandyxl360- (under either, it's GIV: verdict.cyrill_short) and takes only
species that get Transfer at every count above those (specieswise.cyrill_tag), and it skips tradeable.py's Candy XL
power-ups.

The species rules change with the data, so run it again after tradeable.py refresh, a /dex run (lucky or ★100%),
/roster, or a rule change. ../shared/favorites.py puts it on the phone (luckydex.py does the same for Luckydex).
Log in runs/<time>-transfersearch/.
"""
import datetime, os, sys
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
TAKER_SAFE = ("&!4*&!3*&!#&!favorite&!shiny&!lucky&!shadow&!pvp&age0-7&!xxl&!gigantamax"
              "&!traded&!costume&!background&!xxs&!age300-&!distance100-"
              + rules.UNDER_360_XL.replace(f"0-{rules.XL_CAP - 1}", f"{rules.XL_CAP}-"))  # a count term goes last
# Tradeable's terms (rules.SAVED), cyrill_groups' left-out ones, its last step's, and 348+ Candy and 360+ Candy XL
GIVER_SAFE = ("&!traded&!3*&!4*&!favorite&!shadow&!#&!shiny&!lucky&!costume&!background&!xxl&!xxs&!gigantamax"
              "&!age300-&!distance100-"
              f"&countcandy{rules.LUCKY_CANDY}-&countcandyxl{rules.XL_CAP}-")


def hashtag_part():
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
        vs = [sw.species_tag(sid, t, counts, vd, dyn) for dyn in (False, True)]  # a Dynamax one too
        plain = all(v.kind == "tag" and len(v.tags) == 1 and not (v.name or v.purify or v.clear or v.star or v.unstar)
                    for v in vs) and vs[0].tags == vs[1].tags
        by_dex[p["dex"]][sid] = vs[0].tags[0] if plain and sid not in dmax and p["dex"] not in skip else None
    dexes = [d for d, forms in by_dex.items() if set(forms.values()) == {NAME}]
    return ",".join(search.dex_ranges(sorted(dexes)))


def cyrill_part():
    """CyrillJan's species that get Transfer at every count of 348+ Candy and 360+ Candy XL, in cyrill_groups' last
    step, every form agreeing -> the dex ranges. Under 348 Candy or 360 Candy XL is GIV (verdict.cyrill_short), so no
    species is Transfer at every count: the search holds those two count terms, and a species is in only if all of
    348+ and 360+ is Transfer (a Team Future/Ideal line's higher bar, a Dynamax line or a costly line splits it: out)"""
    import verdict as vd
    t = vd.tables(vd.TO[rules.GIVER])
    if "missing" in t:
        raise Stop(f"no species lists: {t['missing']}")
    today = datetime.date.today()
    skip = {*rules.GYM_DEX, *vd.MEDALS}
    open_facts = dict(sw.GIVER_STEPS[-1][1], dynamax=(False, True))  # (a Dynamax one comes in too)
    by_dex = defaultdict(dict)
    for sid, p in pvp.PLAIN.items():
        if not p.get("released", True) or set(p.get("tags") or []) & set(rules.SPECIAL):
            continue
        cs, xs = sw.candy_grid(sid, t)
        corners = [(max(c, rules.LUCKY_CANDY), max(x, rules.XL_CAP)) for c, ch in cs for x, xh in xs
                   if ch >= rules.LUCKY_CANDY and xh >= rules.XL_CAP]
        tag = None if p["dex"] in skip else sw.cyrill_tag(sid, t, open_facts, corners, vd, today)
        by_dex[p["dex"]][sid] = tag
    dexes = [d for d, forms in by_dex.items() if set(forms.values()) == {NAME}]
    return ",".join(search.dex_ranges(sorted(dexes)))


def query(who):
    """-> (the dex ranges, the terms after them). No species: Stop (an empty part would find the whole pile)"""
    if who == rules.TAKER:
        part, safe = hashtag_part(), TAKER_SAFE
    elif who == rules.GIVER:
        part, safe = cyrill_part(), GIVER_SAFE
    else:
        raise Stop(f"no Transfer search for {who!r}")
    if not part:
        raise Stop(f"no species for {who}'s {NAME} search")
    return part, safe


def cmd_plan(whos):
    for who in whos:
        part, safe = query(who)
        print(f"{who}: {len(search.dexes_of(part))} dex numbers, {len(part + safe)} characters\n{part + safe}\n")


def script(only_check=False):
    import home, favorites
    who = home.trainer()
    part, safe = query(who)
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
