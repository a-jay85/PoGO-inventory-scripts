#!/usr/bin/env python3
"""Scans the families nobody scanned yet: their best ones get opened, and the Pokémon database (../shared/pokedb.py)
learns their IVs. Nothing is tagged or changed in the game. (The user, 2026-12-16: by hand, and only the families
`raidteam count` didn't scan.)

  POGO_PHONE=android python3 famscan.py [gym] [--limit N]    the Pixel
  python3 famscan.py [gym] [--limit N]                       the iPhone, through iPhone Mirroring
  POGO_PHONE=android python3 famscan.py again gym [--limit N]   the gym defenders once more, scanned before or not
  python3 famscan.py list                                    what each account still has to scan, with no phone
  pogo.py famscan [gym|again gym|list] [--limit N]           the same, through the front door

gym: only the gym defenders (rules.GYM_DEX: Chansey, Snorlax, Blissey, Wobbuffet, Slaking, Dondozo).
again gym: after a big cleanup by hand. The database can't know which ones left, so their old scan still counts them.
This forgets that scan and reads the lists again, the oldest scan first: only the ones seen this time count. Stopped
partway: `famscan gym` does what's left (`again gym` would start over).
--limit N: at most N families. Every finished family is saved at once, so the next run goes on with the rest.

The gym defenders come first, then the strong lines, then the weak ones. A family is done when a raidteam count
walked it, when a run of this script did, or when the database already has enough sure keepers to fill its spots.

- A gym defender: the top 20 by CP, and every 3* and better one (2* too, with fewer than 20 of those). Then /ivc and
  the door take its list from the database from then on, with no scroll (rivals.gym_known).
- Any other family: the list sorted by Name, where the IV names come first. Only as many as the family has spots are
  opened (a weak line 1 per final, a strong one 5 or 6), and only the ones the database doesn't know.
Log in runs/<time>-famscan/.
"""
import glob, json, os, re, sys, time
from collections import Counter

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
sys.path.insert(0, os.path.join(HERE, "..", "ivc"))
import base
from base import Skip, log
import dbfill, home, pokedb, rivals, rules, search, session, sort, tagsheet, ui

COUNTS = os.path.join(HERE, "..", "roster", "runs", "*-raidteam", "copies.json")
REGIONAL = {"alola", "galar", "hisui", "paldea"}
GROUP = 120  # families in one empty-or-not search
PLAIN = 3  # this many plain names in a row: past the IV names (one misread IV name isn't the end)


class Enough(Exception):
    """no tile further down is wanted"""


def parts(q):
    """a family search -> (its dex numbers, (shadow?, the regions it asks for)). Gender and '!alola' don't matter:
    raidteam types those its own way"""
    dexes, *terms = q.split("&")
    return search.dex_numbers(dexes), ("shadow" in terms, frozenset(REGIONAL & set(terms)))


def counted(who):
    """what who's raidteam counts walked to the end -> {(dex number, shadow?, regions)}"""
    out = set()
    for p in glob.glob(COUNTS):
        try:
            with open(p) as f:
                j = json.load(f)
        except (OSError, ValueError):
            continue
        for q, w in j.get("walk", {}).items() if j.get("trainer") == who else ():
            if w.get("end"):
                dexes, kind = parts(q)
                out |= {(d, *kind) for d in dexes}
    return out


def families():
    """every family search /ivc could need, gym lists left out -> {search: (its spots, strong?)}"""
    out = {}
    for sid in sort.SPECIES:
        for pool in ("plain", "shadow"):
            for q, finals, ss in sort.groups(sid, pool):
                if q not in out:
                    n = {f: k for s in ss for f, (k, _, _) in sort.spots(s, pool).items() if f in finals}
                    out[q] = (sum(n.values()), any(k > 1 for k in n.values()))
    return out


def unscanned(who):
    """-> [(search, its spots; None: a gym species)], the gym defenders first, then the strong lines, then the weak"""
    by_count, records = counted(who), pokedb.find(who)
    gym = [(str(d), None) for d in rules.GYM_DEX if not rivals.gym_known(str(d), who)]
    rest = []
    for q, (spots, strong) in families().items():
        dexes, kind = parts(q)
        if spots and not any((d, *kind) in by_count for d in dexes) and not rivals.mark(q, who):
            rest.append((q, spots, strong))
    known = rivals.all_from_db(records)
    rest = [x for x in rest if len(known.get(x[0], ())) < x[1]]
    return gym + [(q, n) for q, n, strong in sorted(rest, key=lambda x: not x[2])]


def gym_again(who):
    """again gym: every gym defender, scanned or not, the oldest scan first (never: before those)"""
    return [(q, None) for q in sorted(map(str, rules.GYM_DEX), key=lambda q: rivals.mark(q, who) or "")]


def scan_gym(dex):
    """the top 20 by CP of one gym species, then its best by IV"""
    _, texts, _, bounds = open_search(dex)
    if not ui.tiles(texts):
        log(f"  {dex}: none")
        return
    search.sort_down("COMBAT POWER", bounds)
    tell(f"{dex}, top {sort.TOP_GYM_CP} by CP", dbfill.fill_list(10 ** 9, first=sort.TOP_GYM_CP))
    for stars in ("3*,4*", "2*,3*,4*"):
        _, texts, _, _ = open_search(f"{dex}&{stars}")
        n = search.result_count(texts)
        if n is None or n >= sort.TOP_GYM_IV:
            break
    if ui.tiles(texts):
        tell(f"{dex}&{stars}", dbfill.fill_list(10 ** 9))


def open_search(q):
    """type q -> base.look()'s answer for its results"""
    search.start_search(q)
    return base.wait_for("list")


def tell(what, n):
    log(f"  {what}: {n['seen']} looked at, {n['known']} known already, {n['filled']} appraised, {n['passed']} passed")


def top_unknown(tiles, q, spots, records):
    """the family's best by IV name, as many as it has spots, the ones the database has IVs for left out (a record of
    the family with the same IV and CP: the tile's marks read differently each time, '98 ATK DEF V')"""
    dexes, (shadow, _) = parts(q)
    ranked = sorted(sort.pool_values(tiles, shadow), reverse=True)[:spots]
    have = Counter((r["atk"] + r["def"] + r["sta"], r["cp"]) for r in records if r["atk"] is not None
                   and sort.SPECIES.get(r["species"] or "", {}).get("dex") in dexes)
    out = []
    for v, n, c in ranked:
        if have[(v, c)]:
            have[(v, c)] -= 1
        else:
            out.append((n, c))
    return out


def scan_family(q, spots):
    """the family's top IVs: read off the names, and the ones the database doesn't know opened"""
    tiles, _ = search.run_search(q, iv_only=True, edit=True)
    todo = top_unknown(tiles, q, spots, pokedb.find())
    log(f"  {q}: {len(tiles)} read, {len(todo)} of its top {spots} to open")
    if not todo:
        return
    search.to_top(ui.capture()[1])
    left, plain = Counter(todo), [0]

    def want(name, cp):
        plain[0] = plain[0] + 1 if sort.parse_name(name).iv is None else 0
        if not +left or plain[0] >= PLAIN:
            raise Enough()
        return left[(name, cp)] > 0

    def visit(i, name, cp):
        left[(name, cp)] -= 1
        try:
            info, texts, _ = base.open_checked(i, name, cp, name_ok=True)
            if not dbfill.known(info):
                dbfill.learn(info, texts)
        except Skip as e:
            log(f"  {name} CP{cp}: passed ({e})")
        base.back_to_list()
        return False
    try:
        search.walk_list(visit, want=want)
    except Enough:
        pass
    if +left:
        log(f"  {q}: not found again: {', '.join(f'{n} CP{c}' for n, c in +left)}")


def maybe_empty(todo, who):
    """the searches of todo whose family the database never saw on this account: likely none there"""
    seen = {sort.SPECIES[r["species"]]["dex"] for r in pokedb.find(who) if r["species"] in sort.SPECIES}
    return [q for q, _ in todo if not parts(q)[0] & seen or parts(q)[1][0]]


def drop_empty(todo, who):
    """todo without the families this account has none of, found many at a time (tagsheet.group_hits). Those are done"""
    ask, gone = maybe_empty(todo, who), set()
    for shadow in (False, True):
        qs = [q for q in ask if parts(q)[1][0] == shadow]
        for i in range(0, len(qs), GROUP):
            part, seen = qs[i:i + GROUP], [0, 0]
            hits = tagsheet.group_hits([(q, parts(q)[0]) for q in part], "", "shadow" if shadow else "!shadow",
                                       tagsheet.counter({}, edit=True), seen)
            gone |= set(part) - set(hits)
    for q in gone:
        rivals.mark(q, who, time.strftime("%Y-%m-%d"))
    log(f"{len(gone)} families with none here")
    return [x for x in todo if x[0] not in gone]


def script(only, limit):
    home.start()
    who = home.trainer()
    search.to_search_list()
    if only == "again":
        todo = gym_again(who)[:limit]
        for q, _ in todo:  # (until its new scan is done, /ivc and the door read its list on the phone)
            rivals.mark(q, who, "")
        log(f"{who}: {len(todo)} gym defenders to scan again")
    else:
        todo = [x for x in unscanned(who) if only != "gym" or x[1] is None]
        log(f"{who}: {len(todo)} families not scanned yet")
    todo, by_name, done = todo[:limit], False, 0
    if any(n is not None for _, n in todo):
        todo = drop_empty(todo, who)
    try:
        for q, spots in todo:
            # before the scan, to the second: gym_known trusts what was seen from then on, and one seen earlier today
            # may have left since
            day = time.strftime("%Y-%m-%d %H:%M:%S")
            log(f"{q} ({done + 1} of {len(todo)})")
            if spots is None:
                scan_gym(q)
            else:
                if not by_name:
                    _, _, _, bounds = open_search(q)
                    search.sort_by_name(bounds)
                    by_name = True
                scan_family(q, spots)
            rivals.mark(q, who, day)
            done += 1
    finally:
        log(f"{who}: {done} families scanned, {len(todo) - done} of this run's left")
    if todo:
        search.sort_recent(ui.capture()[1])


def show():
    """list: what's left on each account, off the Mac alone"""
    for who in (rules.TAKER, rules.GIVER):
        todo = unscanned(who)
        gym = [sort.base_name(next(s for s in sort.SPECIES if sort.SPECIES[s]["dex"] == int(q))).title()
               for q, n in todo if n is None]
        rest = {True: [], False: []}
        for q, n in todo:
            if n is not None:
                rest[parts(q)[1][0]].append(q)
        print(f"{who}: {len(todo)} families not scanned yet\n  gym defenders: {', '.join(gym) or 'none'}\n"
              f"  {len(rest[False])} others, {len(rest[True])} shadow ones (the ones this account has none of "
              "go away in a few searches)")


if __name__ == "__main__":
    a = sys.argv[1:]
    word = a.pop(0) if a and a[0] in ("gym", "again", "list") else None
    if word == "again" and (not a or a.pop(0) != "gym"):  # (only a gym scan goes stale: the rest count sure keepers)
        sys.exit(__doc__)
    if a and not (len(a) == 2 and a[0] == "--limit" and a[1].isdigit()):
        sys.exit(__doc__)
    if word == "list":
        show()
    else:
        base.new_run_dir(os.path.join(HERE, "runs"), suffix="famscan")
        session.main(script, word, session.limit(a))
