#!/usr/bin/env python3
"""Each account's Transfer saved searches: the Pokémon in its pile (HashTagAJay's Leftovers, CyrillJan's Tradeable, and
traded ones on both, the user 2026-12-01), never tagged, that ../shared/verdict.py would give Transfer by their
species alone. Transfer them straight from it,
with no tag (the user, 2026-11-21). Android only for now.

  python3 transfersearch.py plan [HashTagAJay|CyrillJan]                 the Mac: each account's searches
  POGO_PHONE=android python3 transfersearch.py [check]                  the Pixel: the signed-in account's
                                          favorites put on (or replaced, old ones it no longer uses removed), or check

What it finds can all be transferred: none fits another tag or use on either account (the user, 2026-12-01). So each
species is judged at every value the search can't see (always_transfer: levels under 26, IVs inside 0-2*, catch dates,
gender, plain and Dynamax, traded and not), and is in only if every one gives Transfer. Its CP cap: under its CP at
level 26 with 0/0/0 IVs, so no level 26+ one comes in (GIV at level 26+ comes before Transfer; no such cap when it
gets Transfer at every level up to 50 too, HIGH_LEVELS, the user 2026-12-14), and under the
holder's own raid team bars (raidteams.py; a species that could make a Team Potential at 0-2* is out). One cap per
species makes the search far too long, so each is rounded down to some of STEPS (CP 250 to 2000), and a species whose
cap is under 250 is out.
PvP IVs aren't checked (the user, 2026-12-01) but by attack: a line with a form in PvPoke's top 100 in Great, Ultra or
Little League (pvp_meta) is out of the CP band searches, and the rest are transferred at any IVs.
Everything else verdict.py looks at that a search can't see keeps a species out: a dex number whose forms disagree,
gym defenders, the medal species, rules.BY_HAND and Flabebe's line (a red or blue one gets Remote Trade)
on both accounts, and on HashTagAJay a family that can Dynamax (its GIV turns on the Candy count). The rest is in the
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

More favorites, one search can't hold it all (the user, 2026-12-14). SLOTS says how many each account has room for:
searches() splits them the way that finds the most species, so with one it's the old Transfer. The kinds (kinds()):
  Low/Mid/High CP Xfer   the CP bands: the species above, lowest caps first ("Transfer" when it's the only one).
  HighAtk Xfer           a pvp_meta line whose species rules all give Transfer, held to an attack no 0-2* one with a
                         Pvp name has (top_attack: pvp.make_name over every IV at any level, as verdict.pvp_first).
                         ATK_FLOORS: 2-4attack (6+) or 3-4attack (11+).
  Plain Xfer             a dex number only its plain form passes, its regional forms left out (&!alola&!galar...).
The names: none starts a word in another (savedsearch.find_label). A name a run no longer uses is removed.

The species rules change with the data, so run it again after tradeable.py refresh, a /dex run (lucky or ★100%),
/roster, or a rule change. ../shared/favorites.py puts it on the phone (luckydex.py does the same for Luckydex).
Log in runs/<time>-transfersearch/.
"""
import dataclasses, datetime, functools, itertools, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
sys.path.append(os.path.join(HERE, "..", "ivc"))  # verdict needs /ivc's GYM_DEFENDERS
import base
from base import Stop, log
import ui
import favorites, pvp, rules, search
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
# and 26 up to 50 (powered up past 40 too): a species that gets Transfer at these as well needs no level-26 cap, only
# its raid team cap (the user, 2026-12-14: a Starly at CP 399 was missed)
HIGH_LEVELS = (26.0, 30.0, 35.0, 40.0, 45.0, 50.0)
NO, UNDER26, ANY_LEVEL = 0, 1, 2  # judged(): never always Transfer, always under level 26, always at every level
IVS = ((0, 0, 0), (15, 0, 0), (0, 15, 7), (10, 10, 10), (15, 15, 6))  # inside 0-2* (an IV sum of 0-36)
MAX_SUM = 36  # the highest IV sum !3*&!4* lets in
DAYS = (0, 7, 30, 299)  # caught that many days ago: !age300- keeps older untraded ones out
# untraded: under 300 days and near. Traded: any age, near or far (OLD_FAR lets them in)
CAUGHT = [(False, d, False) for d in DAYS] + [(True, d, far) for d in (*DAYS, 400, 3000) for far in (False, True)]
GENDERS = ("male", "female", "")
# the searches (the user, 2026-12-14: more of the rules in searches, across more favorites). Each one's kind:
BAND, ATK, PLAIN = "band", "atk", "plain"
SLOTS = {rules.TAKER: 4, rules.GIVER: 1}  # the favorites each account has room for (the user, 2026-12-14)
STEPS = (250, 500, 750, 1000, 1500, 2000)  # the CP caps, rounded down to some of these (one cap per species made a
#                                            search 300,000 characters long): best() picks the set
TIERS = ("Low", "Mid", "Hi", "Top")  # the CP band searches' names, by their caps. No name starts a word in another
KIND_NAMES = {ATK: "HighAtk Xfer", PLAIN: "Plain Xfer"}  # (savedsearch.find_label), and none holds "Transfer"
ALL_NAMES = {NAME, *(f"{t} CP Xfer" for t in (*TIERS, "High")), *KIND_NAMES.values()}
assert all(len(n) <= favorites.MAX_NAME for n in ALL_NAMES), ALL_NAMES  # the Set Search Name box holds 12
# a PvP line's top attack (top_attack) -> the attack term above it: 1-5 -> 2-4attack (6+), 6-10 -> 3-4attack (11+)
ATK_FLOORS = ((5, "2-4attack"), (10, "3-4attack"))
REGION_TERMS = ("alola", "galar", "hisui", "paldea")
LEAGUES = "GUL"  # Great, Ultra, Little: Master League's top 20 is verdict.py's own Reroll


def pvp_meta(sid):
    """some form of sid's line is in PvPoke's top pvp.VIABLE_TOP in a league: out of the search (the user, 2026-12-01:
    the search checks no IVs for PvP, so a meta line is kept whole)"""
    forms = {sid, *pvp.family(sid, (15, 15, 15)), *pvp.family(sid, (0, 15, 15))}
    return any(pvp.viable(f, lg) for f in forms for lg in LEAGUES)


def always_transfer(bases, t, vd, today, levels=LEVELS):
    """every Facts in bases, tried at every value above, plain and Dynamax, traded and not -> a plain
    Transfer every time. PvP IVs aren't looked at (pvp_judged): pvp_meta keeps the lines that matter out"""
    for f0, lv, ivs, (traded, days, far), g, dyn in itertools.product(bases, levels, IVS, CAUGHT, GENDERS,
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


def judged(who, dexes=None):
    """-> {dex: {sid: NO, UNDER26 or ANY_LEVEL}}: its plain ones always get Transfer at every value the search can't
    see (under level 26, or at every level up to 50 too), PvP left out (the
    searches below keep pvp_meta lines out, or hold them to high attack). Out by species: a gym defender, the medal
    species, rules.BY_HAND, Flabebe's line (a search can't see its color), and on HashTagAJay a family that
    can Dynamax (its GIV turns on the Candy count)"""
    import verdict as vd
    import pokedb
    t = vd.tables(vd.TO[who])
    if "missing" in t:
        raise Stop(f"no species lists: {t['missing']}")
    counts = pokedb.candies(rules.TAKER) if who == rules.TAKER else {}
    today = datetime.date.today()
    skip = {*rules.GYM_DEX, *vd.MEDALS}
    dmax = set(t.get("dmax", {})) if who == rules.TAKER else set()
    by_dex = defaultdict(dict)
    for sid, p in pvp.PLAIN.items():
        if dexes is not None and p["dex"] not in dexes:  # (tests/taggers.py: only its species)
            continue
        if not p.get("released", True) or set(p.get("tags") or []) & set(rules.SPECIAL):
            continue
        ok = sid not in dmax and p["dex"] not in skip and sid not in rules.BY_HAND \
            and p["dex"] not in rules.AWAY_DEX
        b = bases(who, sid, t, counts, vd) if ok else []
        ok = bool(b) and always_transfer(b, t, vd, today)
        by_dex[p["dex"]][sid] = (ANY_LEVEL if always_transfer(b, t, vd, today, HIGH_LEVELS) else UNDER26) if ok else NO
    return by_dex


@functools.cache
def top_attack(sid):
    """the highest attack IV a 0-2* one of sid with a Pvp name has (pvp.make_name at any level: /pvpc's bar, and
    verdict.pvp_first's), or -1: none. Above it, no 0-2* one of sid gets PvpC"""
    for a in range(15, -1, -1):
        if any(pvp.make_name(sid, (a, d, h))[0] for d in range(16) for h in range(16) if a + d + h <= MAX_SUM):
            return a
    return -1


def top_attacks(sids):
    """{sid: top_attack(sid)}, on every core when there are many (about 0.6 s a species)"""
    sids = sorted(sids)
    if len(sids) < 8:
        return {s: top_attack(s) for s in sids}
    import concurrent.futures
    with concurrent.futures.ProcessPoolExecutor() as ex:
        return dict(zip(sids, ex.map(top_attack, sids)))


def kinds(who, dexes=None):
    """-> {kind: ({dex: CP cap}, {dex: the attack term it needs, for ATK})}, one per kind of search:
    BAND: every form of the dex always gets Transfer, and none is a pvp_meta line.
    ATK: the same but some form is a pvp_meta line, and every 0-2* one whose attack is above ATK_FLOORS' bar can't get
    a Pvp name (top_attack): the search holds it to that attack.
    PLAIN: the plain form gets Transfer, and every form that doesn't is a regional one: the search leaves out the
    regions (REGION_TERMS).
    Each CP cap: under level 26 (specieswise.under26), unless every form gets Transfer at every level (ANY_LEVEL),
    and under the holder's own raid team bars. No raid team count:
    Stop (it can't be sure)"""
    import raidteams
    teams = raidteams.newest(who)[0]
    if teams is None:
        raise Stop(f"no raid team count for {who} (roster/raidteam.py count): can't be sure none is on a team")
    cap = lambda forms, sids: min(10 ** 5 if all(forms[s] == ANY_LEVEL for s in sids) else sw.under26(list(sids)),
                                  *(raid_cap(teams, s) for s in sids))
    out, of = {BAND: {}, ATK: {}, PLAIN: {}}, {}
    for d, forms in judged(who, dexes).items():
        of[d] = list(forms)
        meta = {s for s in forms if pvp_meta(s)}
        good = [s for s, ok in forms.items() if ok and s not in meta]
        if all(forms.values()):
            out[ATK if meta else BAND][d] = cap(forms, forms)
        elif good and all(pvp.region(s) is None for s in good) \
                and all(pvp.region(s) in REGION_TERMS for s in forms if s not in good):
            out[PLAIN][d] = cap(forms, good)
    out = {k: {d: c for d, c in v.items() if c >= min(STEPS)} for k, v in out.items()}
    tops = top_attacks({s for d in out[ATK] for s in of[d]})
    need = {}
    for d in list(out[ATK]):
        top = max(tops[s] for s in of[d])
        term = next((t for bar, t in ATK_FLOORS if top <= bar), None)
        if term:
            need[d] = term
        else:
            del out[ATK][d]
    return {BAND: (out[BAND], {}), ATK: (out[ATK], need), PLAIN: (out[PLAIN], {})}


def safe_terms(who):
    if who == rules.TAKER:
        return TAKER_SAFE
    if who == rules.GIVER:
        return GIVER_SAFE
    raise Stop(f"no {NAME} search for {who!r}")


def middle(kind, caps, need):
    """the terms between the CP caps and the safe terms: ATK's attack bars, PLAIN's regions left out"""
    if kind == PLAIN:
        return "".join(f"&!{r}" for r in REGION_TERMS)
    if kind != ATK:
        return ""
    low = sorted(d for d in caps if need[d] == ATK_FLOORS[0][1])  # held to the lower bar: the higher one or its own
    if len(low) == len(caps):
        return "&" + ATK_FLOORS[0][1]
    if not low:
        return "&" + ATK_FLOORS[1][1]
    return f"&{','.join(search.dex_ranges(low))},{ATK_FLOORS[1][1]}&{ATK_FLOORS[0][1]}"


def text(kind, caps, need, safe):
    """-> (the dex ranges, the rest)"""
    return ",".join(search.dex_ranges(sorted(caps))), cap_terms(caps) + middle(kind, caps, need) + safe


def pack(kind, caps, need, safe, steps):
    """caps rounded down to steps, then cut into searches of MAX_LEN or less, lowest caps first -> [{dex: cap}]"""
    r = {d: max(s for s in steps if s <= c) for d, c in caps.items() if c >= min(steps)}
    out, cur = [], {}
    for d in sorted(r, key=lambda d: (r[d], d)):
        trial = {**cur, d: r[d]}
        if cur and len("".join(text(kind, trial, need, safe))) > MAX_LEN:
            out.append(cur)
            trial = {d: r[d]}
        cur = trial
    return out + [cur] if cur else out


def best(kind, caps, need, safe, n):
    """the n searches or fewer that find the most species (then the highest caps), over every set of STEPS ->
    [{dex: cap}]"""
    top, got = (0, 0, 0), []
    for k in range(1, len(STEPS) + 1):
        for steps in itertools.combinations(STEPS, k):
            ps = pack(kind, caps, need, safe, steps)[:n]
            score = (sum(map(len, ps)), sum(sum(p.values()) for p in ps), -len(ps))
            if ps and score > top:
                top, got = score, ps
    return got


def band_names(n):
    """the CP band searches' names, lowest caps first: one search is NAME"""
    if n == 1:
        return [NAME]
    picks = {2: ("Low", "High"), 3: ("Low", "Mid", "High")}.get(n, TIERS)  # 4: Hi and Top (the names hold 12)
    return [f"{t} CP Xfer" for t in picks]


def searches(who, dexes=None, slots=None):
    """-> [(name, dex ranges, the rest)]: the account's searches, slots of them or fewer (SLOTS), split so they find the
    most species: every way of giving the CP bands 1 to slots searches, the rest going to ATK and PLAIN, biggest
    first. No species: Stop (an empty part would find the whole pile)"""
    slots = slots or SLOTS[who]
    safe, ks = safe_terms(who), kinds(who, dexes)
    extra = [(kind, best(kind, *ks[kind], safe, 1)) for kind in (ATK, PLAIN)]
    extra = sorted(((kind, ps) for kind, ps in extra if ps), key=lambda e: -len(e[1][0]))
    top, got = None, []
    for n in range(1, slots + 1):
        band = best(BAND, *ks[BAND], safe, n)
        plan = [(BAND, p) for p in band] + [(kind, ps[0]) for kind, ps in extra[:slots - len(band)]]
        score = (sum(len(p) for _, p in plan), sum(sum(p.values()) for _, p in plan))
        if top is None or score > top:
            top, got = score, plan
    names = iter(band_names(sum(kind == BAND for kind, _ in got)))
    out = [((next(names) if kind == BAND else KIND_NAMES[kind]), *text(kind, caps, ks[kind][1], safe))
           for kind, caps in got]
    if not out:
        raise Stop(f"no species for {who}'s {NAME} searches")
    return out


def cmd_plan(whos):
    for who in whos:
        for name, part, rest in searches(who):
            print(f"{who} {name}: {len(search.dexes_of(part))} dex numbers, {len(part + rest)} characters\n"
                  f"{part + rest}\n")


def drop_stale(used):
    """remove this script's favorites a run no longer puts on (a name only when the label reads exactly it)"""
    import favorites, savedsearch
    for name in sorted(ALL_NAMES - set(used)):
        texts, _ = favorites.view("favorite")
        if savedsearch.key(name) in savedsearch.labels(texts):
            favorites.remove(name)


def script(only_check=False):
    import home, favorites
    who = home.trainer()
    built = searches(who)  # all first: a Stop before any tap
    home.start()
    if not only_check:
        log(f"{who}'s searches: {[name for name, _, _ in built]}")
        drop_stale(name for name, _, _ in built)
    for name, part, rest in built:
        log(f"{who}'s {name}: {len(search.dexes_of(part))} dex numbers, {len(part + rest)} characters\n"
            f"  {part + rest}")
        n = favorites.put(name, part, rest, only_check)
        log(f"done: {name} on {who} {'checked' if only_check else 'saved'}, finds {n}")
        print(f"\n{name} on {who}: finds {n}\n{part + rest}")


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
