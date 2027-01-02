#!/usr/bin/env python3
"""Judge one of HashTagAJay's Leftovers inside an open trade (the user, 2026-12-24): is it one to trade, or does it get
a tag instead? The picked Pokémon's screen has its name, CP, HP and catch date, the appraise button under it its IVs,
the picker's search the rest (QUERY), and the Pokémon database the Candy counts. ../shared/verdict.py gives the tag, as
leftovers.py's door does. No taps here: trade.py picks and appraises, phone.py reads the bars and calls judge().
"""
import dataclasses, datetime, os, re, sys

HERE = os.path.dirname(os.path.realpath(__file__))
for d in ("shared", "cleanup", "ivc"):
    if (p := os.path.join(HERE, "..", d)) not in sys.path:
        sys.path.append(p)
import ui, base, pokedb, pvp, raidteams, rules

# what /trade types for Leftovers: judge() counts on every term here (no shiny, costume, traded or Dynamax one...). An
# XXS or Dynamax one needs a read this screen doesn't have, so leftovers.py gets those
QUERY = rules.LEFTOVERS + "&!traded&!costume&!background&!xxs&!dynamax"
TRADED = {rules.TRANSFER, "GIV"}  # the tags that mean "trade it": one of these is traded right away, with no tag


def page(texts):
    """the picked Pokémon's screen -> (name, CP, HP, catch date), None for what didn't read"""
    rows = sorted(texts, key=lambda t: t[1])
    find = lambda pat, x=1: next((m for t in rows if t[0] < x and (m := re.search(pat, ui.up(t)))), None)
    name = next((t[4].strip() for t in rows if t[1] > 0.09 and t[0] < 0.3), None)
    cp, hp = find(r"CP\s*(\d+)\s*>"), find(r"^HP\s*(\d+)", 0.3)
    day = find(r"(\d{1,2})/(\d{1,2})/(20\d\d)")
    try:
        caught = datetime.date(int(day[3]), int(day[1]), int(day[2])) if day else None
    except ValueError:  # a misread digit
        caught = None
    return name, cp and int(cp[1]), hp and int(hp[1]), caught


def warm(who):
    """load the rule book's species lists now, not at the first pick (a few seconds). -> what's missing, or None"""
    run_dir, prefetch = base.RUN_DIR, ui.ANDROID and ui.android.PREFETCH_AGE
    import verdict  # (here: only a run that offers Leftovers needs it, and tradeable.py sets these two for itself)
    base.RUN_DIR = run_dir
    if ui.ANDROID:
        ui.android.PREFETCH_AGE = prefetch
    return verdict.tables(verdict.TO[who]).get("missing")


def gym_top20(who, sid, cp, ivs):
    """is it top 20 of its gym species? From the database's list. None: no gym species, or can't tell"""
    import verdict, rivals, sort
    if sid not in verdict.GYM_DEFENDERS:
        return None
    known = rivals.gym_known(str(pvp.SPECIES[sid]["dex"]), who)
    return sort.gym_top20(sid, cp, ivs, False, known) if known else None


def judge(who, texts, ivs, raws, far):
    """texts: its screen in the trade. ivs, raws: the appraisal's bars (ui.bars). far: found by the distance100- search.
    -> {"trade": True for one to trade now, "tag": the one tag it gets instead or None, "why", "dex", "hp"}. Neither: not
    sure, or it needs more than a tag. It's left alone, for leftovers.py"""
    warm(who)
    import verdict, door
    name, cp, hp, caught = page(texts)
    no = lambda why, dex=None: {"trade": False, "tag": None, "why": why, "dex": dex, "hp": hp}
    if not cp or not hp:
        return no("CP or HP not read")
    # (the gender icon after the name can read as a letter or digit: 'Bounsweet 9', iPhone 2026-12-24)
    named = ui.species_for(name or "", []) or ui.species_for(re.sub(r"\s+\S$", "", name or ""), [])
    sids = base.narrow(named, ivs, cp, hp)  # (no type line on this screen: move names aren't types)
    if len(sids) != 1:
        return no(f"species not sure: {name!r} could be {sids}")
    sid = sids[0]
    dex = pvp.SPECIES[sid]["dex"]
    try:
        ivs = base.exact_ivs(sids, cp, hp, ivs, raws)
    except base.Skip as e:
        return no(str(e), dex)
    n = pokedb.candies(who).get(pvp.candy_family(sid)) or {}
    xl = n.get("xl")
    facts = verdict.Facts(
        account=who, sids=sids, iv_sum=sum(ivs), ivs=tuple(ivs), traded=False, caught=caught, age="new", size="",
        candy=n.get("candy"), xl=xl, candy_xl=None if xl is None else 0 if xl < rules.XL_CAP else rules.XL_CAP,
        levels=pvp.levels_for(sid, ivs, cp, hp) or None, far=far, gym_top20=gym_top20(who, sid, cp, ivs),
        pvp_judged=door.was_pvp_cleared(who, sids, ivs),
        raid_team=raidteams.on_team(who, sids, False, cp, hp, iv_sum=sum(ivs), ivs=ivs))
    v = verdict.final_tag(facts, verdict.tables(verdict.TO[who]))
    if v.kind == "tag" and v.tags == ("GIV",):  # the rule book checks only a Transfer for PvP IVs, and a trade loses a
        pvp_v = verdict.pvp_first(facts, dataclasses.replace(v, tags=("Transfer",)))  # GIV's too (PvpC1 and PvpC2 are
        if pvp_v.tags != ("Transfer",):  # tagged at the run's end, after the trades)
            v = pvp_v
    why = f"{'/'.join(map(str, ivs))}, {v.kind} {'+'.join(v.tags)}: {v.why}"
    if v.kind == "tag" and len(v.tags) == 1 and not v.name:
        if v.tags[0] in TRADED:
            return {**no(why, dex), "trade": True}
        return {**no(why, dex), "tag": v.tags[0]}
    return no(why, dex)


def tag_query(found):
    """the search that finds these again in the storage. found: [{"cp", "hp", "dex"}]. No age: it can be days later"""
    any_of = lambda k, pre="": ",".join(f"{pre}{x}" for x in sorted({f[k] for f in found}))
    return f"{any_of('cp', 'cp')}&{any_of('hp', 'hp')}&{any_of('dex')}&{QUERY.replace('&age0-7', '')}"


def tag_found(found):
    """put the tags on (from the storage's list). found: [{"cp", "hp", "dex", "tag"}]. A tag's Pokémon all at once when
    the search finds exactly as many; else one by one, and a search that finds 2 or more tags none (a twin with other
    IVs could be the one) -> {tag: how many}"""
    import savedsearch
    out = {}
    for tag in dict.fromkeys(f["tag"] for f in found):
        its = [f for f in found if f["tag"] == tag]
        groups = [its]
        while groups:
            g = groups.pop(0)
            n = savedsearch.long_search(tag_query(g))
            if n == len(g):
                out[tag] = out.get(tag, 0) + savedsearch.tag_pile(tag, tag, query=tag_query(g))
            elif len(g) > 1:
                groups = [[f] for f in g]
            else:
                base.log(f"  {tag} for dex {g[0]['dex']} CP{g[0]['cp']}: {n} found, not tagged")
    return out
