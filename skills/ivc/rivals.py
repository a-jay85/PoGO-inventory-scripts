"""Less scrolling for /ivc (the user, 2026-12-16): is a family's search worth typing, or reading to its end?

An IVC Pokémon only needs to know if enough better ones hold its family's spots (sort.spots: 1 per weak final, 5-6
per strong one). More tiles can only push it further down, never back up. So once the better ones known so far fill
the spots, the rest of the list can't change the answer:

- before a search is typed: the Pokémon database's better ones (from_db) may be enough, and it isn't typed at all
- while a list is read: the tiles read so far may be enough (settled, asked after every screen), and it stops there

A weak line needs 1 better one, so its list ends at the first screen most of the time. Who keeps and who goes stays
the same: run.py reads a list in full when its Pokémon could still get a spot. Nothing here taps."""
import json, re, time
from collections import Counter, defaultdict

import sort
import pokedb
from search import looks_same

STAND_IN = sort.ALWAYS - 1  # the best IV sum a new one could still push out (ALWAYS and up keeps anyway)
LEAVING = ("IVC", "GIV", "REROLL", "NOPE", "EVO", "OLD", "LUCKYDEX", "SPECIAL", "2XL", "GUARANTEEDLUCKY", "CLEANTRADES",
           "TRANSFER", "FALLEN", "RT", "REMOTETRADE")  # tags (as pokedb holds them) of one on its way out, or not judged yet

GYM_DAYS = 60  # a gym species' scan stands in for its list this long


def pool_of(q):
    """'111,112&!shadow' -> 'plain', '...&shadow' -> 'shadow', anything else (gym, Dynamax) -> None: read in full.
    (The fallen-out step tells a Dynamax tile by its family's Dynamax list, so that one is never cut short)"""
    return "plain" if q.endswith("&!shadow") else "shadow" if q.endswith("&shadow") else None


def all_from_db(records):
    """the records the database is sure still hold a spot -> {search: [(nickname, cp)]}: a favorite (it can't be
    transferred) or one of 98%+ (it never is), its name says its IVs, and no tag says it's leaving. One evolved since
    has an old record under its old species: of each exact IVs, only as many as one species has"""
    by = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    for r in records:
        sid, name, ivs = r["species"], r["nickname"] or "", (r["atk"], r["def"], r["sta"])
        if None in ivs or sid not in sort.SPECIES or not r["cp"] or not (sum(ivs) >= sort.ALWAYS or r["star"]):
            continue
        shadow, tags = json.loads(r["flags"] or "{}").get("shadow"), json.loads(r["tags"] or "[]")
        if shadow is None or {re.sub(r"\s", "", t.upper()) for t in tags} & set(LEAVING):
            continue
        if sort.parse_name(name).pvp or sort.value(name, shadow) != sum(ivs):
            continue
        qs = [x for x, _, ss in sort.groups(sid, "shadow" if shadow else "plain") if sid in ss]
        if len(qs) == 1:  # (two: it needs a gender, not known here)
            by[qs[0]][ivs][sid][(r["kg"], r["m"])] = (name, r["cp"])
    return {q: [t for species in ivs.values() for t in max(species.values(), key=len).values()] for q, ivs in by.items()}


def from_db(q, acct=None, records=None):
    """all_from_db for one search"""
    return all_from_db(pokedb.find(acct) if records is None else records).get(q, []) if pool_of(q) else []


def mark(q, acct=None, day=None):
    """the day ../cleanup/famscan.py last scanned search q on this account ('2026-12-16'), None: never. day: set it"""
    return pokedb.meta(f"famscan:{acct or pokedb.account()}:{q}", day)


def gym_known(q, acct=None, records=None, day=None):
    """[(nickname, cp)] for a gym species' search ('242'), from the database, its IVs in the names: only once famscan
    read its top 20s (records, day: for a test), at most GYM_DAYS ago. Only the ones seen since that day: an older
    record may be one that left. One with a leaving tag, or that the scan passed over, isn't there: that only lets
    more keep. None: read the list on the phone"""
    day = day or mark(q, acct)
    if not day or time.time() - time.mktime(time.strptime(day, "%Y-%m-%d")) > GYM_DAYS * 86400:
        return None
    rows = []
    for r in pokedb.find(acct) if records is None else records:
        tags = {re.sub(r"\s", "", t.upper()) for t in json.loads(r["tags"] or "[]")}
        if sort.SPECIES.get(r["species"] or "", {}).get("dex") == int(q) and r["cp"] and r["last_seen"] >= day \
                and not tags & set(LEAVING):
            rows.append(dict(r, flags=json.loads(r["flags"] or "{}")))
    return sort.name_known([(r["nickname"] or "", r["cp"]) for r in rows], rows) or None


def one_each(tiles, shadow):
    """tiles without a second read of one ('98 ADBS V' and '98 AD BS*', same IV and CP). run.twin_check leaves a
    Pokémon that only such a pair beats, so a pair counts as one here"""
    seen, out = {}, []
    for n, c in tiles:
        key = (sort.value(n, shadow), c)
        if c and key in seen and seen[key] != n and looks_same(seen[key], n):
            continue
        seen.setdefault(key, n)
        out.append((n, c))
    return out


def no_spot(m, results, ivc):
    """m is out on the tiles known so far, so more tiles can't put it back in. ivc: (name, cp) of this run's IVC ones"""
    name = m.get("name") or m["tile"]
    mine = sort.value(name, m["shadow"])
    if m["shadow"]:  # (a purified one's spots too, so the whole rule)
        return mine is not None and not m.get("unrenamed") and \
            sort.decide(dict(m, name=name, raid_team=()), results)[0] == "DOOR"
    ss = [r for _, r, ss in sort.groups(m["species"], "plain") if m["species"] in ss]
    reach = frozenset().union(*ss)  # (every final it could be, the gender not known: the safe side)
    if not reach:
        return True
    if mine is None or m.get("unrenamed") or mine >= sort.ALWAYS:
        # 98%+ keeps whatever the list says, and one not named yet could be anything. All the list can tell is who it
        # pushes out: no one, when the best that can be pushed out has no spot even without this run's new ones
        results = {q: [t for t in ts if (sort.clean_name(t[0]), t[1]) not in ivc] for q, ts in results.items()}
        m, mine = dict(m, cp=-1, name=str(round(STAND_IN * 100 / 45))), STAND_IN
    full = defaultdict(list, results)
    return not sort.judge_pool(m, full, "plain", "not shadow", mine, reach)[0]


def settled(q, tiles, members, done, ivc):
    """no more of search q can change what happens to these members. tiles: what's known of it so far. done: the
    run's other lists"""
    pool = pool_of(q)
    if not pool or not tiles:
        return False
    out = []
    for m in members:
        if q in sort.searches_for(m):
            results = defaultdict(list, {k: one_each(ts, k.endswith("&shadow")) for k, ts in {**done, q: tiles}.items()
                                         if k in sort.searches_for(m)})
            out.append(no_spot(m, results, ivc))
    return bool(out) and all(out)
