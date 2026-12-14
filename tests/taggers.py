#!/usr/bin/env python3
"""Checks the bulk taggers against verdict.py, the one rule book: whatever a tag search would tag must get that same tag
from final_tag. No phone: a small copy of the game's search runs over made-up Pokémon. The species lists are made up too.

  python3 tests/taggers.py

It runs tradeable.py tag's and cleantrades.py's searches in their order, over the saved searches as the phone has them
(CLEAN_TRADES, TRADEABLE below, read 2026-11-04; check them with skills/cleanup/savedsearches.py). A term this file
doesn't know stops it.
"""
import datetime, itertools, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.pop("POGO_PHONE", None)
sys.path.append(os.path.join(ROOT, "skills", "shared"))
sys.path.append(os.path.join(ROOT, "skills", "cleanup"))
os.environ["POGO_DB"] = "off"  # no Candy counts: transfersearch's species judged as if plenty

import verdict as v  # noqa: E402
from verdict import Facts, GIVER, TAKER  # noqa: E402
import pvp  # noqa: E402
import rules  # noqa: E402
import tradeable as tr  # noqa: E402
import transfersearch as ts  # noqa: E402
import cleantrades as ct  # noqa: E402
from ivc import GYM_DEFENDERS  # noqa: E402

TODAY = datetime.date(2026, 11, 4)
CLEAN_TRADES = {GIVER: "!4*&!3*&traded&!favorite&!#", TAKER: "traded&!3*&!4*&!lucky&!favorite&!xxl&!#"}
TRADEABLE = "!traded&!4*&!3*&!favorite&!xxl&!shiny&!shadow&!legendary&!ultra beasts&!#"
LEFTOVERS = "!4*&!3*&!#&!favorite&!shiny&!lucky&!shadow&!legendary&!mythical&!ultrabeasts&!pvp&age0-7&!xxl&!gigantamax"

TABLES = {  # made up
    TAKER: {"to": TAKER, "why": {"MACHOP_NORMAL": ("Luckydex", "hole"), "NIDORAN_FEMALE_NORMAL": ("Luckydex", "hole"),
                                 "RHYHORN_NORMAL": ("Reroll", "#1"), "GEODUDE_NORMAL": ("Reroll", "strong line"), "MAGIKARP_NORMAL": ("Reroll", "hole"),
                                 "TANDEMAUS_NORMAL": ("Reroll", "family of 3")},
            "lucky": {"NIDORAN_FEMALE_NORMAL": "female"}, "evolved": {"GOLEM_NORMAL": "stage 2"}, "no_dmax": set(), "xl_full": set(),
            "raid": {"RHYHORN_NORMAL", "RHYDON_NORMAL"}, "raid_self": {"RHYDON_NORMAL"}, "hard": {}, "by_hand": set(), "dmax": {"WOOLOO_NORMAL": 480}, "dmax_top": {"WOOLOO_NORMAL": "PokéChespin first place: test"},
            "team_xl": {"PIDGEY_NORMAL": [1440, "PIDGEOT_NORMAL", 4]},
            "team_line": {"PIDGEY_NORMAL", "PIDGEOTTO_NORMAL", "PIDGEOT_NORMAL", "RHYHORN_NORMAL", "RHYDON_NORMAL", "RHYPERIOR_NORMAL"}},  # (a Team Future/Ideal line: 4 100s)
    GIVER: {"to": GIVER, "why": {"RHYHORN_NORMAL": ("GIV", "PvP"), "EXEGGUTOR_ALOLA": ("Reroll", "hole")}, "lucky": {}, "evolved": {"GOLEM_NORMAL": "stage 2"},
            "no_dmax": {"WOOLOO_NORMAL"}, "xl_full": set(), "raid": {"RHYHORN_NORMAL", "RHYDON_NORMAL"},
            "raid_self": {"RHYDON_NORMAL"}, "hard": {}, "by_hand": set(), "dmax": {"WOOLOO_NORMAL": 480}, "dmax_top": {"WOOLOO_NORMAL": "PokéChespin first place: test"}},
}
TEAMS = {"bars": {}, "bars50": {}, "copies": []}  # a made-up raid team count: no species could make a team
PLAN = {"tags": {"Luckydex": ["&66", "&29&female"], "Reroll": ["&111", "&74,129,924"], "GIV": []}, "2xl": ["&111-112"],
        "dmax_reroll": ["&831"], "giv_evolved": ["&76"]}  # tradeable.build_plan's answer for TABLES[TAKER]
SIDS = ["PIDGEY_NORMAL", "MACHOP_NORMAL", "NIDORAN_FEMALE_NORMAL", "RHYHORN_NORMAL", "RHYDON_NORMAL", "GEODUDE_NORMAL", "MAGIKARP_NORMAL", "GOLEM_NORMAL", "TANDEMAUS_NORMAL", "BLISSEY_NORMAL",
        "HAUNTER_NORMAL", "MEWTWO_NORMAL", "MELTAN_NORMAL", "MEW_NORMAL", "NIHILEGO_NORMAL", "WOOLOO_NORMAL",
        "SHUCKLE_NORMAL", "PONYTA_NORMAL", "AZUMARILL_NORMAL", "SANDSHREW_NORMAL", "EXEGGUTOR_NORMAL", "EXEGGUTOR_ALOLA"]
# Shuckle: no PvP league ranks it, so Clean Trades gives it Transfer (the rest: PvpC). Ponyta: in a CP band search.
# Azumarill (top attack 5 or less) and Sandshrew (10 or less): in High Atk Xfer. Exeggutor: in Plain Form Xfer (its
# Alola form gets Reroll on HashTagAJay's storage, made up: CyrillJan's PLAN has no such Reroll)
FLAGS = ["lucky", "shiny", "shadow", "costume", "background", "gigantamax", "dynamax"]
IV_TRIES = ((6, 15, 15), (11, 12, 13))  # High Atk Xfer's: just over each attack bar (the grid's 10 attack is under
#                                          the higher one). 0-2*: the grid's iv_sum 30; its 40 ones keep theirs, 3*
DATES = [datetime.date(2019, 6, 1), datetime.date(2025, 6, 1), datetime.date(2026, 10, 1), datetime.date(2026, 11, 1)]  # (the last: this week, in Leftovers)


def term(t, f, tags=()):
    """does this Pokémon fit one search term?"""
    if t.startswith("!"):
        return not term(t[1:], f, tags)
    kinds = set(pvp.SPECIES[f.sids[0]].get("tags") or [])
    days = (TODAY - f.caught).days

    def within(x, val):
        a, _, b = x.partition("-")
        return (not a or int(a) <= val) and (not b or val <= int(b)) if "-" in x else val == int(x)

    if t == "#":
        return bool(tags)
    if t.startswith("#"):
        return t[1:] in tags
    if m := re.fullmatch(r"(\d)(-(\d)?)?attack", t):
        a = f.ivs[0]
        b = 0 if a == 0 else 1 if a <= 5 else 2 if a <= 10 else 3 if a <= 14 else 4
        return int(m[1]) <= b <= (int(m[3]) if m[3] else 4 if m[2] else int(m[1]))
    if t in ts.REGION_TERMS:
        return pvp.region(f.sids[0]) == t
    if t in ("3*", "4*"):
        return f.iv_sum == 45 if t == "4*" else 37 <= f.iv_sum < 45
    if t == "traded":
        return f.traded
    if t == "favorite":
        return False  # (a search for these only sees ones without a star: the test starts them all so)
    if t in FLAGS:
        return getattr(f, t)
    if t in ("xxl", "xxs", "xs", "xl"):
        return f.size == t
    if t in ("male", "female"):
        return f.gender == t
    if t in ("legendary", "mythical", "ultrabeast"):
        return t in kinds
    if t == "pvp":
        return False  # (a Pvp nickname: the made-up ones have none)
    if t in ("ultra beasts", "ultrabeasts"):
        return "ultrabeast" in kinds
    if m := re.fullmatch(r"(year|age|distance|countcandyxl|countcandy)([\d-]+)", t):
        val = {"year": f.caught.year, "age": days, "distance": 500 if f.far else 5, "countcandyxl": f.candy_xl,
               "countcandy": f.candy}[m[1]]
        return within(m[2], val)
    if re.fullmatch(r"\d+(-\d+)?", t):
        return within(t, pvp.SPECIES[f.sids[0]]["dex"])
    if m := re.fullmatch(r"cp([\d-]+)", t):
        return within(m[1], pvp.cp(pvp.SPECIES[f.sids[0]]["baseStats"], f.ivs, min(f.levels)))
    raise SystemExit(f"tests/taggers.py doesn't know the search term {t!r}")


def fits(search, f, tags=()):
    """the game's rule: , binds tighter than &"""
    return all(any(term(t, f, tags) for t in part.split(",")) for part in search.split("&") if part)


def tradeable_bulk(f):
    """cmd_tag's tags, in its order -> the tag this Pokémon gets, or None: it's left for the door"""
    pile = lambda q, tags=(): fits(TRADEABLE + q, f, tags)
    for tag, q, tail in tr.bulk_searches(PLAN):
        if pile(q + tail):
            return tag
    for size in tr.sizes.NAMES:
        if pile(tr.size_search(size)):
            return tr.sizes.IVC
    if pile(tr.BULK_REST) and min(f.levels) >= rules.XLX_FOR[TAKER]:
        return rules.XLX
    if any(pile(tr.BULK_REST + q) for q in PLAN["giv_evolved"]) or pile(tr.BULK_REST + "&!traded&distance100-"):
        return "GIV"
    for t, q in cyrill_short():
        if pile(tr.BULK_REST + q):
            return t
    return None


def clean_bulk(f):
    """cleantrades' steps after the door's ones -> the tag this one gets, or None. An xxs one left before them
    (keep_xxs: IVC, for the user to go through, the user 2026-11-24): not the rule book's, so not checked here"""
    pile = fits(CLEAN_TRADES[f.account] + rules.BULK_GUARD + "&!xxs", f)
    if pile and f.account == rules.EVO_FOR and fits(rules.TRADE_EVOS, f):
        return rules.EVO
    if not pile:
        return None
    return rules.TRANSFER if fits(ct.NEVER_RANK, f) else "PvpC"


MODEL = tr.Model()
_GIVER_SHORT = []


def cyrill_short():
    """tradeable.cyrill_short_searches for TABLES, built once (its queries() per Pokémon tripled the test's time)"""
    if not _GIVER_SHORT:
        _GIVER_SHORT.extend(tr.cyrill_short_searches(TABLES[TAKER]["team_xl"], MODEL, TABLES[TAKER]["team_line"], TODAY))
    return _GIVER_SHORT


def transfer_searches(who):
    """transfersearch.py's favorites, from TABLES, every kind (room for all) -> {name: the whole search}, as
    favorites.put types it (traded ones too, so it's no longer a part of Tradeable: the user, 2026-12-01)"""
    import raidteams
    real, real_teams = v.tables, raidteams.newest
    v.tables = lambda to: TABLES[to]
    raidteams.newest = lambda who: (TEAMS, 0)
    try:
        built = ts.searches(who, {pvp.SPECIES[s]["dex"] for s in SIDS}, slots=9)  # (every species: past the gate's 480 s)
    finally:
        v.tables, raidteams.newest = real, real_teams
    return {name: part + rest for name, part, rest in built}


def grid():
    """made-up Pokémon: every species, with none, one or two of the odd facts, across the facts the searches look at"""
    for sid, n, size, caught, gender, (xl, candy), level, far, iv in itertools.product(
            SIDS, range(1 + len(FLAGS) + len(FLAGS) * (len(FLAGS) - 1) // 2), ("", "xs", "xxs", "xxl"), DATES,
            ("male", "female"), ((100, 2000), (400, 100), (400, 2000), (1000, 2000)), (20, 30), (False, True), (30, 40)):
        on = ([()] + [(x,) for x in FLAGS] + list(itertools.combinations(FLAGS, 2)))[n]
        for traded in (False, True):
            yield Facts(sids=[sid], iv_sum=iv, ivs=(10, 10, 10), traded=traded, caught=caught, gender=gender, size=size,
                        kg=1.0, candy_xl=xl, candy=candy, xl=xl, levels=[level], far=far, gym_top20=None, evolves=True,
                        **{k: True for k in on})


def main():
    missing = [s for s in SIDS if s not in pvp.SPECIES]
    if missing:
        sys.exit(f"not in pvp.SPECIES: {missing}")
    gym = {pvp.SPECIES[s]["dex"] for s in GYM_DEFENDERS}
    bad = []
    if gym != set(rules.GYM_DEX):
        bad.append(f"rules.GYM_DEX {sorted(rules.GYM_DEX)} isn't ivc.GYM_DEFENDERS {sorted(gym)}")
    safe = rules.NEVER_TRADE.lower()
    bad += [f"rules.NEVER_TRADE lets {t} through" for t in ("xxl", "shiny", "traded", "shadow", "favorite", "4*", "3*", "#")
            if f"!{t}" not in safe]
    count = tagged = 0
    transfer = {(who, name): q for who in (TAKER, GIVER) for name, q in transfer_searches(who).items()}
    print("transfersearch:", sorted(transfer))
    found = dict.fromkeys(transfer, 0)
    listed = {k: ts.search.dexes_of(q) for k, q in transfer.items()}  # (a species not listed: no need to try it)
    for base in grid():
        count += 1
        f = v.replace(base, account=GIVER)
        for name, who, got in (("tradeable", GIVER, tradeable_bulk(f)),
                               ("cleantrades", GIVER, clean_bulk(f)),
                               ("cleantrades", TAKER, clean_bulk(v.replace(base, account=TAKER)))):
            g = v.replace(base, account=who)
            if not got:
                if name == "cleantrades" and fits(CLEAN_TRADES[who], g) and not fits(rules.DOOR_PICK, g) \
                        and g.size not in ("xxl", "xxs"):
                    bad.append(f"{name} {who}: in the pile, but no step takes it: {g}")
                continue
            tagged += 1
            want = v.final_tag(g, TABLES[v.TO[who]], today=TODAY)
            if got == "PvpC":  # /pvpc opens it and gives its final tag: the rule book's Transfer, or PvpC for its IVs
                want = v.final_tag(v.replace(g, ivs=None), TABLES[v.TO[who]], today=TODAY)
                if not (want.kind == "unsure" and "IVs not read" in want.why):
                    bad.append(f"{name} {who}: tags PvpC, the rule book says {want.kind} {want.tags} ({want.why}): {g}")
                continue
            if want.kind != "tag" or want.tags != (got,) or want.star:
                bad.append(f"{name} {who}: tags {got}, the rule book says {want.kind} {want.tags} ({want.why}): {g}")
        # level 26+ too: its CP caps keep them out (the user, 2026-12-01). Level 10 too: the caps are low
        # IVs too: High Atk Xfer holds a PvP line to high attack
        for ((who, name), q), lv, ivs in itertools.product(transfer.items(), {*base.levels, 10}, (base.ivs, *IV_TRIES)):
            if (ivs != base.ivs and name != ts.KIND_NAMES[ts.ATK]) \
                    or pvp.SPECIES[base.sids[0]]["dex"] not in listed[who, name]:
                continue
            g = v.replace(base, account=who, levels=[lv], ivs=ivs,
                          iv_sum=sum(ivs) if base.iv_sum <= ts.MAX_SUM else base.iv_sum)
            if not fits(q, g):
                continue
            tagged += 1
            found[who, name] += 1
            # its IVs aren't checked for PvP (pvp_judged): it keeps PvPoke's meta lines out instead (the user, 2026-12-01)
            want = v.final_tag(v.replace(g, pvp_judged=True), TABLES[v.TO[who]], today=TODAY)
            if want.kind != "tag" or want.tags != (rules.TRANSFER,) or want.star or want.purify or want.name:
                bad.append(f"transfersearch {who} {name}: finds it, the rule book says {want.kind} {want.tags} ({want.why}): {g}")
    bad += [f"transfersearch {who} {name}: finds none of the made-up Pokémon, so nothing was checked"
            for (who, name), n in found.items() if not n]
    if bad:
        print("\n".join(bad[:25]))
        sys.exit(f"{len(bad)} differences ({count} Pokémon, {tagged} tagged)")
    print(f"all {count} Pokémon: the bulk taggers and the rule book say the same ({tagged} tags)")


if __name__ == "__main__":
    main()
