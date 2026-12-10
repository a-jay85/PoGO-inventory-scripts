#!/usr/bin/env python3
"""Each account's saved search Transfer: the Pokémon in its pile (HashTagAJay's Leftovers, CyrillJan's Tradeable, and
traded ones on both, the user 2026-12-01), never tagged, that ../shared/verdict.py would give Transfer by their
species alone. Transfer them straight from it,
with no tag (the user, 2026-11-21). Android only for now.

  python3 transfersearch.py plan [HashTagAJay|CyrillJan]                 the Mac: each account's search
  POGO_PHONE=android python3 transfersearch.py [check]                  the Pixel: the signed-in account's
                                          Transfer favorite put on (or replaced), or check: only checked

What it finds can all be transferred: none fits another tag or use on either account (the user, 2026-12-01). So each
species is judged at every value the search can't see (always_transfer: levels under 26, IVs inside 0-2*, catch dates,
gender, plain and Dynamax, traded and not), and is in only if every one gives Transfer. Its CP cap: under its CP at
level 26 with 0/0/0 IVs, so no level 26+ one comes in (GIV at level 26+ comes before Transfer), and under the
holder's own raid team bars (raidteams.py; a species that could make a Team Potential at 0-2* is out). One cap per
species makes the search far too long, so each is rounded down to CAP_STEPS (CP 500, or 1500 for a big species; CP
500 alone when that's too long), and a species whose cap is under 500 is out (Pidgey, Caterpie...).
PvP IVs aren't checked (the user, 2026-12-01): a line with a form in PvPoke's top 100 in Great, Ultra or Little
League is out instead (pvp_meta), and the rest are transferred at any IVs.
Everything else verdict.py looks at that a search can't see keeps a species out: a dex number whose forms disagree,
gym defenders, the medal species, rules.BY_HAND on both accounts (Spinda's patterns are new dex entries for
HashTagAJay), and on HashTagAJay a family that can Dynamax (its GIV turns on the Candy count). The rest is in the
search's own terms, so only plain ones come in: traded or not, 0-2*, no tag or star, not shiny, lucky, shadow,
costume, background, XXL, XXS, Gigantamax, and if untraded, not caught 300+ days ago or 100 km+ away.
A Dynamax one comes in too: a species is in only if a Dynamax one of it gets Transfer as well (a PokéChespin first
place gets Reroll, the user 2026-11-28). A traded one comes in at any age or distance (OLD_FAR: Old,
GuaranteedLucky and far GIV are for untraded ones). HashTagAJay's starts from Leftovers' own terms but age0-7 (older
catches too, the user 2026-12-01), and ends with countcandyxl360- (2XL under 360 Candy XL).
CyrillJan's ends with countcandy348-&countcandyxl360- (under either, it's GIV: verdict.cyrill_short) and takes only
species that get Transfer at every count above those (specieswise.cyrill_tag), and it skips tradeable.py's Candy XL
power-ups.

The species rules change with the data, so run it again after tradeable.py refresh, a /dex run (lucky or ★100%),
/roster, or a rule change. ../shared/favorites.py puts it on the phone (luckydex.py does the same for Luckydex).
Log in runs/<time>-transfersearch/.
"""
import dataclasses, datetime, itertools, os, sys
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
# untraded ones caught 300+ days ago (Old, GuaranteedLucky) or 100 km+ away (GIV) are out; a traded one has neither rule
OLD_FAR = "&!age300-,traded&!distance100-,traded"
# Leftovers' own terms (cleanup.md) but age0-7 (older catches too, the user 2026-12-01), legendary, mythical and
# Ultra Beasts left to the list (it holds none)
TAKER_SAFE = ("&!4*&!3*&!#&!favorite&!shiny&!lucky&!shadow&!pvp&!xxl&!gigantamax"
              "&!costume&!background&!xxs" + OLD_FAR
              + rules.UNDER_360_XL.replace(f"0-{rules.XL_CAP - 1}", f"{rules.XL_CAP}-"))  # a count term goes last
# Tradeable's terms (rules.SAVED), cyrill_groups' left-out ones, its last step's, and 348+ Candy and 360+ Candy XL
GIVER_SAFE = ("&!3*&!4*&!favorite&!shadow&!#&!shiny&!lucky&!costume&!background&!xxl&!xxs&!gigantamax"
              + OLD_FAR +
              f"&countcandy{rules.LUCKY_CANDY}-&countcandyxl{rules.XL_CAP}-")


# every value the search can't see, tried for each species: it's in only if all of them give Transfer (the user,
# 2026-12-01: the search means "transfer it all, it fits no other use on either account")
LEVELS = (1.0, 15.0, 20.0, 25.0, 25.5)  # under level 26: the CP caps keep 26+ out
IVS = ((0, 0, 0), (15, 0, 0), (0, 15, 7), (10, 10, 10), (15, 15, 6))  # inside 0-2* (an IV sum of 0-36)
MAX_SUM = 36  # the highest IV sum !3*&!4* lets in
DAYS = (0, 7, 30, 299)  # caught that many days ago: !age300- keeps older untraded ones out
# untraded: under 300 days and near. Traded: any age, near or far (OLD_FAR lets them in)
CAUGHT = [(False, d, False) for d in DAYS] + [(True, d, far) for d in (*DAYS, 400, 3000) for far in (False, True)]
GENDERS = ("male", "female", "")


CAP_STEPS = ((500, 1500), (500,))  # the CP caps, rounded down to these: the first that fits MAX_LEN (one cap per
#                                      species made a search 300,000 characters long)
LEAGUES = "GUL"  # Great, Ultra, Little: Master League's top 20 is verdict.py's own Reroll


def pvp_meta(sid):
    """some form of sid's line is in PvPoke's top pvp.VIABLE_TOP in a league: out of the search (the user, 2026-12-01:
    the search checks no IVs for PvP, so a meta line is kept whole)"""
    forms = {sid, *pvp.family(sid, (15, 15, 15)), *pvp.family(sid, (0, 15, 15))}
    return any(pvp.viable(f, lg) for f in forms for lg in LEAGUES)


def always_transfer(bases, t, vd, today):
    """every Facts in bases, tried at every value above, plain and Dynamax, traded and not -> a plain Transfer every
    time. PvP IVs aren't looked at (pvp_judged): pvp_meta keeps the lines that matter out"""
    for f0, lv, ivs, (traded, days, far), g, dyn in itertools.product(bases, LEVELS, IVS, CAUGHT, GENDERS,
                                                                       (False, True)):
        f = dataclasses.replace(f0, levels=[lv], ivs=ivs, iv_sum=sum(ivs), gender=g, dynamax=dyn, raid_team=[],
                                traded=traded, far=far, pvp_judged=True,
                                caught=today - datetime.timedelta(days=days))
        v = vd.final_tag(f, t, today)
        if not (v.kind == "tag" and list(v.tags) == [NAME]
                and not (v.name or v.purify or v.clear or v.star or v.unstar)):
            return False
    return True


def raid_cap(teams, sid):
    """the highest CP a 0-2* one of sid can have and make none of its holder's raid teams (raidteams.py's bars:
    the lowest CP that could make a Team Available, the lowest IV sum that could make a Team Potential); 0: none"""
    import raidteams
    bar50 = raidteams.potential_bars(teams).get(sid)
    if bar50 is not None and bar50 <= MAX_SUM:
        return 0
    bar = teams["bars"].get(sid)
    return bar - 1 if bar is not None else 10 ** 5


def species_caps(who, by_dex):
    """{dex: {sid: proven Transfer}} -> {dex: its CP cap}, for every dex whose forms are all proven: under level 26
    (specieswise.under26) and under the holder's own raid team bars. No raid team count: Stop (it can't be sure)"""
    import raidteams
    teams = raidteams.newest(who)[0]
    if teams is None:
        raise Stop(f"no raid team count for {who} (roster/raidteam.py count): can't be sure none is on a team")
    caps = {}
    for d, forms in by_dex.items():
        if not all(forms.values()):
            continue
        cap = min(sw.under26(list(forms)), *(raid_cap(teams, s) for s in forms))
        if cap > 0:
            caps[d] = cap
    return caps


def cap_terms(caps):
    """{dex: CP cap} -> the AND groups that hold each dex to its own cap (no parentheses: for each cap but the top
    one, "a dex with a higher cap, or cp-<cap>"; then cp-<the top cap>)"""
    levels = sorted(set(caps.values()))
    groups = [",".join(search.dex_ranges(sorted(d for d, c in caps.items() if c > low))) + f",cp-{low}"
              for low in levels[:-1]]
    return "".join(f"&{g}" for g in groups + [f"cp-{levels[-1]}"])


def hashtag_caps(dexes=None):
    """HashTagAJay's species that get Transfer as a plain one, every form agreeing, at every value the search can't
    see -> {dex: CP cap}"""
    import verdict as vd
    import pokedb
    t = vd.tables(vd.TO[rules.TAKER])
    if "missing" in t:
        raise Stop(f"no species lists: {t['missing']}")
    counts = pokedb.candies(rules.TAKER)
    today = datetime.date.today()
    skip = {*rules.GYM_DEX, *vd.MEDALS}
    dmax = set(t.get("dmax", {}))
    by_dex = defaultdict(dict)
    for sid, p in pvp.PLAIN.items():
        if dexes is not None and p["dex"] not in dexes:  # (tests/taggers.py: only its species)
            continue
        if not p.get("released", True) or set(p.get("tags") or []) & set(rules.SPECIAL):
            continue
        ok = sid not in dmax and p["dex"] not in skip and sid not in rules.BY_HAND and not pvp_meta(sid)
        by_dex[p["dex"]][sid] = ok and always_transfer([sw.species_facts(sid, t, counts, vd)], t, vd, today)
    return species_caps(rules.TAKER, by_dex)


def cyrill_caps(dexes=None):
    """CyrillJan's species that get Transfer at every count of 348+ Candy and 360+ Candy XL, every form agreeing, at
    every value the search can't see -> {dex: CP cap}. Under 348 Candy or 360 Candy XL is GIV (verdict.cyrill_short),
    so the search holds those two count terms, and a species is in only if all of 348+ and 360+ is Transfer (a Team
    Future/Ideal line's higher bar, a Dynamax line or a costly line splits it: out). rules.BY_HAND (Spinda's patterns:
    each a new dex entry for HashTagAJay) is out too"""
    import verdict as vd
    t = vd.tables(vd.TO[rules.GIVER])
    if "missing" in t:
        raise Stop(f"no species lists: {t['missing']}")
    today = datetime.date.today()
    skip = {*rules.GYM_DEX, *vd.MEDALS}
    by_dex = defaultdict(dict)
    for sid, p in pvp.PLAIN.items():
        if dexes is not None and p["dex"] not in dexes:  # (tests/taggers.py: only its species)
            continue
        if not p.get("released", True) or set(p.get("tags") or []) & set(rules.SPECIAL):
            continue
        cs, xs = sw.candy_grid(sid, t)
        corners = [(max(c, rules.LUCKY_CANDY), max(x, rules.XL_CAP)) for c, ch in cs for x, xh in xs
                   if ch >= rules.LUCKY_CANDY and xh >= rules.XL_CAP]
        bases = [vd.Facts(account=rules.GIVER, sids=[sid], traded=False, species_only=True, size="", kg=None,
                          candy_xl=x, candy=c, xl=x, evolves=vd.plain_evolves(sid), far=False, gym_top20=False)
                 for c, x in corners]
        by_dex[p["dex"]][sid] = (p["dex"] not in skip and sid not in rules.BY_HAND and bool(bases) and not pvp_meta(sid)
                                 and always_transfer(bases, t, vd, today))
    return species_caps(rules.GIVER, by_dex)


def query(who, dexes=None):
    """-> (the dex ranges, the CP caps and the terms after them). No species: Stop (an empty part would find the
    whole pile)"""
    if who == rules.TAKER:
        caps, safe = hashtag_caps(dexes), TAKER_SAFE
    elif who == rules.GIVER:
        caps, safe = cyrill_caps(dexes), GIVER_SAFE
    else:
        raise Stop(f"no Transfer search for {who!r}")
    for steps in CAP_STEPS:
        rounded = {d: max(s for s in steps if s <= c) for d, c in caps.items() if c >= min(steps)}
        if not rounded:
            raise Stop(f"no species for {who}'s {NAME} search")
        part, rest = ",".join(search.dex_ranges(sorted(rounded))), cap_terms(rounded) + safe
        if len(part + rest) <= MAX_LEN:
            return part, rest
    raise Stop(f"{who}'s {NAME} search is {len(part + rest)} characters: over {MAX_LEN}")


def cmd_plan(whos):
    for who in whos:
        part, safe = query(who)
        print(f"{who}: {len(search.dexes_of(part))} dex numbers, {len(part + safe)} characters\n{part + safe}\n")


def script(only_check=False):
    import home, favorites
    who = home.trainer()
    part, safe = query(who)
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
