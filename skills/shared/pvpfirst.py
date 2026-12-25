#!/usr/bin/env python3
"""PvpC first: in a search of 0-2* Pokémon, tag PvpC the ones whose exact IVs are worth a look by /pvpc

  python3 pvpfirst.py            the search terms, worked out again (nothing on a phone)

/trade runs it on HashTagAJay's Leftovers before it offers any (the user, 2026-12-24). The bar is /pvpc's own, as in
verdict.pvp_first: IVs that make a Pvp name (pvp.make_name). No search term gives exact IVs, but the stat classes
(0-1attack...) rule out about half: narrow() adds TERMS to the search, and only what's left is opened and appraised.
One whose IVs the database read this week isn't opened again.
"""
import concurrent.futures, os, re, time
from collections import Counter

import base, door, gamedata, jsonfile, pokedb, pvp, search, ui
from base import Skip, Stop, log

MAX_SUM = 36  # 2* at most
# Each: at least this attack class or lower, or this defense class or higher, or this HP class or higher (None: not in
# it). An IV set that fails one can't be top 100 in any league, but for a few species: their dex numbers go in the term
# too (misfits). Picked by trying them all: together they leave about half of a random pile (2026-12-24)
TERMS = ((1, 3, 3), (1, 2, None), (1, None, 2), (None, 2, 2))
CACHE = os.path.join(gamedata.DIR, "pvp-terms.json")
DAYS = 8  # a database read this new still counts: Leftovers holds the last 8 days of catches
MAX_UNREAD = 5  # more than this with IVs that don't read: something's off


def iv_class(v):
    """the class a stat IV is searched by: 0, 1-5, 6-10, 11-14, 15"""
    return 0 if v == 0 else 1 if v < 6 else 2 if v < 11 else 3 if v < 15 else 4


def passes(term, ivs):
    a, d, h = map(iv_class, ivs)
    ta, td, th = term
    return (ta is not None and a <= ta) or (td is not None and d >= td) or (th is not None and h >= th)


def fails(slot):
    """(form, cap) -> which TERMS some top 100 IV set of 0-2* there fails"""
    form, cap = slot
    rows = pvp.table.__wrapped__(form, cap)  # (not kept: 1,600 tables)
    last = rows[pvp.TOP - 1][0] - 1e-9  # (ties share the better rank)
    good = [r[2] for r in rows if r[0] >= last and sum(r[2]) <= MAX_SUM]
    return {i for i, t in enumerate(TERMS) if not all(passes(t, ivs) for ivs in good)}


def misfits():
    """[the dex numbers each of TERMS would wrongly leave out], from every form's rank tables (all cores, ~15 s), kept
    until the game master changes"""
    key = [os.path.basename(gamedata.built()), [list(t) for t in TERMS]]
    kept = jsonfile.read(CACHE)
    if kept and kept["key"] == key:
        return kept["misfits"]
    log("working out which species the PvP search terms don't fit (once per game master)")
    slots = [(s, cap) for s in pvp.PLAIN for tag, cap in pvp.LEAGUES
             if pvp.plays(s, cap) and (tag != "L" or pvp.lc_eligible(s))]
    with concurrent.futures.ProcessPoolExecutor() as ex:
        bad = dict(zip(slots, ex.map(fails, slots, chunksize=16)))
    out = [set() for _ in TERMS]
    for s in pvp.PLAIN:
        for form in pvp.family(s):
            for tag, cap in pvp.LEAGUES:
                if tag == "L" and form != s:  # (Little: as it is, all_ranks)
                    continue
                for i in bad.get((form, cap), ()):
                    out[i].add(pvp.SPECIES[s]["dex"])
    out = [sorted(d) for d in out]
    jsonfile.write(CACHE, {"key": key, "misfits": out})
    return out


def narrow():
    """the terms to add to a search of 0-2* ones (from '&'), so it leaves out only what can't be PvP-worthy"""
    out = ""
    for (a, d, h), dexes in zip(TERMS, misfits()):
        parts = [f"0-{a}attack"] if a is not None else []
        parts += [f"{d}-4defense"] if d is not None else []
        parts += [f"{h}-4hp"] if h is not None else []
        out += "&" + ",".join(parts + search.dex_ranges(dexes))
    return out


def worthy(sp, ivs, cp, hp):
    """the Pvp name these exact IVs make in some form of sp, at its level now, or None. One /pvpc's door already
    judged no keeper (door.was_pvp_cleared) isn't worth a second look"""
    sp = [s for s in base.narrow(sp, ivs, cp, hp) if s in pvp.SPECIES]
    if door.was_pvp_cleared(pokedb.account(), sp, ivs):
        return None
    return next((n for s in sp if (n := pvp.make_name(s, tuple(ivs), pvp.level_of(s, ivs, cp, hp))[0])), None)


def _ivs(r):
    return None if None in (r["atk"], r["def"], r["sta"]) else (r["atk"], r["def"], r["sta"])


def passed_before(name, cp):
    """every one of this name and CP the database saw this week has its IVs read, and none is worthy: no need to open"""
    alnum = lambda s: re.sub(r"\W", "", s or "").lower()
    since = time.strftime("%Y-%m-%d", time.localtime(time.time() - DAYS * 86400))
    rows = [r for r in pokedb.find(cp=cp) if r["last_seen"] >= since and alnum(r["nickname"]) == alnum(name)] if cp else []
    return bool(rows) and all(_ivs(r) and r["species"] in pvp.SPECIES and not worthy([r["species"]], _ivs(r), cp, r["hp"])
                              for r in rows)


def read_open(info, texts, cp):
    """the open page's species and exact IVs: the database's if it has them, else the appraisal's -> (species list, IVs)"""
    r = pokedb.record(base.OPENED.get("who"))
    if r and _ivs(r) and r["species"] in pvp.SPECIES:
        return [r["species"]], _ivs(r)
    _, bars, raws, _ = base.high_iv()
    sp = ui.species_for(info["name"], info["texts"]) or base.species_from_candy(texts, cp, info["hp"])
    return sp, base.exact_ivs(sp, cp, info["hp"], bars, raws)


def tag_worthy(query, tag="PvpC"):
    """from the Pokémon list: type query (narrow() is in it) and tag every PvP-worthy one it finds. One whose IVs don't
    read gets the tag too: /pvpc looks at it closer. A Stop if some couldn't be opened, so a caller never takes an
    unchecked one for a checked one. -> {"found", "opened", "tagged", "unread"} counts"""
    # here: savedsearch imports base
    import savedsearch
    n, seen, passed = Counter(), set(), set()  # seen: the opened ones (base.who), passed: the tiles passed_before
    for again in (False, True):
        found = savedsearch.long_search(query)
        n["found"] = n["found"] or found or 0
        if not found:
            break
        failed = Counter()

        def visit(i, name, c):
            failed[name, c] += 1
            info, texts, _ = base.open_checked(i, name, c)
            cp = info["cp"] or c
            n["opened"] += 1
            seen.add(base.who(info))
            try:
                sp, ivs = read_open(info, texts, cp)
                why = worthy(sp, ivs, cp, info["hp"])
                log(f"  {name} CP{cp} {'/'.join(map(str, ivs))}: {why or 'not for PvP'}")
            except Skip as e:
                n["unread"] += 1
                if n["unread"] > MAX_UNREAD:
                    raise Stop(f"{n['unread']} Pokémon whose IVs don't read: {e}")
                why = f"IVs not read ({e})"
                log(f"  {name} CP{cp}: {why}: {tag}, /pvpc decides")
            if why:
                base.set_tags(on=[tag])
                n["tagged"] += 1
            base.back_to_list()
            failed[name, c] -= 1
            return bool(why)

        def want(name, c):
            if (name, c) not in passed and passed_before(name, c):
                passed.add((name, c))
            return (name, c) not in passed

        search.walk_list(visit, want=want, expect=found)
        left = +failed
        # a misread tile opens another one and fails, but its own Pokémon got its turn: all of them seen, none missing
        # (iPhone 2026-12-24: 'Vanillite CP447' was Bergmite CP267, all 45 were opened, and a needless second walk)
        if not left or len(seen) + len(passed) >= n["found"]:
            break
        if again:
            raise Stop(f"{sum(left.values())} Pokémon couldn't be checked for PvP")
        log(f"  {sum(left.values())} couldn't be opened: once more through the search")
    log(f"PvP check: {dict(n)}")
    return dict(n)


if __name__ == "__main__":
    t0 = time.time()
    print(narrow(), f"\n{time.time() - t0:.1f}s")
