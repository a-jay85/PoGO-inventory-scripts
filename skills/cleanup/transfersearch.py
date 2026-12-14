#!/usr/bin/env python3
"""Each account's saved search Transfer: the Pokémon in its pile (HashTagAJay's Leftovers, CyrillJan's Tradeable, and
traded ones on both, the user 2026-12-01), never tagged, that ../shared/verdict.py would give Transfer by their
species alone. Transfer them straight from it,
with no tag (the user, 2026-11-21). Android only for now.

  python3 transfersearch.py plan [HashTagAJay|CyrillJan]                 the Mac: each account's search
  POGO_PHONE=android python3 transfersearch.py [check]                  the Pixel: the signed-in account's
                                          Transfer and Xfer Traded favorites put on (or replaced), or check: only checked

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
HashTagAJay's species are judged at today's Candy and every Candy XL count of 360 up, so one short of 360 today is
in (the search only finds it once it has 360).
CyrillJan's ends with countcandy348-&countcandyxl360- (under either, it's GIV: verdict.cyrill_short) and takes only
species that get Transfer at every count above those (specieswise.cyrill_tag), and it skips tradeable.py's Candy XL
power-ups.

A second favorite, Xfer Traded (the user, 2026-12-14: more of the rules in a search): traded ones only (&traded), of
every species whose traded ones get Transfer at any level (judged at TRADED_LEVELS: an untraded one's GIV at level 26+,
2XL, Reroll and Luckydex are all for a trade, and a traded one can't be traded again). It has no CP caps, so a species
with any raid team bar is left to Transfer's. The same species rules and safe terms, less OLD_FAR.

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
# the second favorite: traded ones only, of every species whose traded ones get Transfer at any level (most of an
# untraded one's other tags are for a trade, and a traded one can't be traded again). No CP cap, so only a species
# with no raid team bar at all is in it. Its name holds no "Transfer": a label read can't mix the two up
TRADED_NAME = "Xfer Traded"
TRADED_LEVELS = (*LEVELS, 26.0, 30.0, 35.0, 40.0, 45.0, 50.0)
TRADED_CAUGHT = [c for c in CAUGHT if c[0]]


CAP_STEPS = ((500, 1500), (500,))  # the CP caps, rounded down to these: the first that fits MAX_LEN (one cap per
#                                      species made a search 300,000 characters long)
LEAGUES = "GUL"  # Great, Ultra, Little: Master League's top 20 is verdict.py's own Reroll


def pvp_meta(sid):
    """some form of sid's line is in PvPoke's top pvp.VIABLE_TOP in a league: out of the search (the user, 2026-12-01:
    the search checks no IVs for PvP, so a meta line is kept whole)"""
    forms = {sid, *pvp.family(sid, (15, 15, 15)), *pvp.family(sid, (0, 15, 15))}
    return any(pvp.viable(f, lg) for f in forms for lg in LEAGUES)


def always_transfer(bases, t, vd, today, levels=LEVELS, caught=CAUGHT):
    """every Facts in bases, tried at every value above, plain and Dynamax, traded and not (or only caught's) -> a plain
    Transfer every time. PvP IVs aren't looked at (pvp_judged): pvp_meta keeps the lines that matter out"""
    for f0, lv, ivs, (traded, days, far), g, dyn in itertools.product(bases, levels, IVS, caught, GENDERS,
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


def bases(who, sid, t, counts, vd):
    """-> the Facts to judge a plain one of sid at: one per Candy and Candy XL count the search lets in ([]: none).
    HashTagAJay: its Candy today, and every Candy XL from 360 up (the search's countcandyxl360-: a species short today
    shows up once it has 360). CyrillJan: every count of 348+ Candy and 360+ Candy XL (under either, it's GIV:
    verdict.cyrill_short), so a Team Future/Ideal line's higher bar, a Dynamax line or a costly line splits it: out"""
    cs, xs = sw.candy_grid(sid, t)
    if who == rules.TAKER:
        b = sw.species_facts(sid, t, counts, vd)
        return [dataclasses.replace(b, candy_xl=x, xl=None if b.xl is None else x)
                for x in sorted({max(lo, rules.XL_CAP) for lo, hi in xs if hi >= rules.XL_CAP})]
    corners = [(max(c, rules.LUCKY_CANDY), max(x, rules.XL_CAP)) for c, ch in cs for x, xh in xs
               if ch >= rules.LUCKY_CANDY and xh >= rules.XL_CAP]
    return [vd.Facts(account=who, sids=[sid], traded=False, species_only=True, size="", kg=None, candy_xl=x,
                     candy=c, xl=x, evolves=vd.plain_evolves(sid), far=False, gym_top20=False) for c, x in corners]


def judged(who, dexes=None, traded=False):
    """-> {dex: {sid: its plain ones always get Transfer}} at every value the search can't see (traded: its traded
    ones, at any level). Out by species: a gym defender, the medal species, rules.BY_HAND (Spinda's patterns: each a
    new dex entry for HashTagAJay), a PvPoke meta line (pvp_meta), and on HashTagAJay a family that can Dynamax (its
    GIV turns on the Candy count)"""
    import verdict as vd
    import pokedb
    t = vd.tables(vd.TO[who])
    if "missing" in t:
        raise Stop(f"no species lists: {t['missing']}")
    counts = pokedb.candies(rules.TAKER) if who == rules.TAKER else {}
    today = datetime.date.today()
    skip = {*rules.GYM_DEX, *vd.MEDALS}
    dmax = set(t.get("dmax", {})) if who == rules.TAKER else set()
    how = dict(levels=TRADED_LEVELS, caught=TRADED_CAUGHT) if traded else {}
    by_dex = defaultdict(dict)
    for sid, p in pvp.PLAIN.items():
        if dexes is not None and p["dex"] not in dexes:  # (tests/taggers.py: only its species)
            continue
        if not p.get("released", True) or set(p.get("tags") or []) & set(rules.SPECIAL):
            continue
        ok = sid not in dmax and p["dex"] not in skip and sid not in rules.BY_HAND and not pvp_meta(sid)
        b = bases(who, sid, t, counts, vd) if ok else []
        by_dex[p["dex"]][sid] = bool(b) and always_transfer(b, t, vd, today, **how)
    return by_dex


def traded_dexes(who, dexes=None):
    """-> the dex numbers whose every form's traded ones get Transfer at any level, and none could make a raid team
    of its holder's (no bar at all: the search has no CP cap). No raid team count: Stop"""
    import raidteams
    teams = raidteams.newest(who)[0]
    if teams is None:
        raise Stop(f"no raid team count for {who} (roster/raidteam.py count): can't be sure none is on a team")
    return sorted(d for d, forms in judged(who, dexes, traded=True).items()
                  if all(forms.values()) and all(raid_cap(teams, s) >= 10 ** 5 for s in forms))


def safe_terms(who):
    if who == rules.TAKER:
        return TAKER_SAFE
    if who == rules.GIVER:
        return GIVER_SAFE
    raise Stop(f"no {NAME} search for {who!r}")


def query(who, dexes=None):
    """-> (the dex ranges, the CP caps and the terms after them). No species: Stop (an empty part would find the
    whole pile)"""
    caps, safe = species_caps(who, judged(who, dexes)), safe_terms(who)
    for steps in CAP_STEPS:
        rounded = {d: max(s for s in steps if s <= c) for d, c in caps.items() if c >= min(steps)}
        if not rounded:
            raise Stop(f"no species for {who}'s {NAME} search")
        part, rest = ",".join(search.dex_ranges(sorted(rounded))), cap_terms(rounded) + safe
        if len(part + rest) <= MAX_LEN:
            return part, rest
    raise Stop(f"{who}'s {NAME} search is {len(part + rest)} characters: over {MAX_LEN}")


def traded_query(who, dexes=None):
    """-> (the dex ranges, &traded and the terms after them) for TRADED_NAME: the same safe terms, less OLD_FAR (it
    only holds untraded ones back). No species: Stop"""
    ds = traded_dexes(who, dexes)
    if not ds:
        raise Stop(f"no species for {who}'s {TRADED_NAME} search")
    part, rest = ",".join(search.dex_ranges(ds)), "&traded" + safe_terms(who).replace(OLD_FAR, "")
    if len(part + rest) > MAX_LEN:
        raise Stop(f"{who}'s {TRADED_NAME} search is {len(part + rest)} characters: over {MAX_LEN}")
    return part, rest


SEARCHES = ((NAME, query), (TRADED_NAME, traded_query))


def cmd_plan(whos):
    for who in whos:
        for name, build in SEARCHES:
            part, safe = build(who)
            print(f"{who} {name}: {len(search.dexes_of(part))} dex numbers, {len(part + safe)} characters\n"
                  f"{part + safe}\n")


def script(only_check=False):
    import home, favorites
    who = home.trainer()
    built = [(name, *build(who)) for name, build in SEARCHES]  # both first: a Stop before any tap
    home.start()
    for name, part, safe in built:
        log(f"{who}'s {name}: {len(search.dexes_of(part))} dex numbers, {len(part + safe)} characters\n"
            f"  {part + safe}")
        n = favorites.put(name, part, safe, only_check)
        log(f"done: {name} on {who} {'checked' if only_check else 'saved'}, finds {n}")
        print(f"\n{name} on {who}: finds {n}\n{part + safe}")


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
