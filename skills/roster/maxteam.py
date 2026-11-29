#!/usr/bin/env python3
"""/maxteam: the signed-in account's Dynamax Team Available and Team Potential (the user, 2026-11-28): per type
and per PokéChespin list (attack_vs, attack_of, defend_vs: ../shared/maxrank.py), its own best 3 Dynamax and
Gigantamax copies, ties with the 3rd too. Team Available at the level and IVs each copy has today, Team Potential with
every copy at level 50 (by its IVs). Max Move level 3 and the best moves are assumed (PokéChespin's own settings): no
page is opened for moves. Both phones.

  POGO_PHONE=android python3 maxteam.py count [copies.json] [--limit N]
                                       count whoever is signed in; with a copies.json, carry on from it.
                                       --limit N: only the first N piles (a test)
  python3 maxteam.py report [copies.json] [--limit N]    the teams again (Mac only). Default the newest count with
                                       that --limit
  POGO_PHONE=android python3 maxteam.py keep [teams.json] [--limit N]
                                       every copy on a team: a favorite, its trade and Transfer tags off (raidteam's
                                       keep, the same rules). Default the signed-in account's newest whole count.
                                       --limit N: at most N copies. A whole count (no --limit) runs this at its end
  pogo.py maxteam count                      the same, through the front door

What it's for: a copy on some Dynamax team, Available or Potential, is a favorite, so the bulk taggers (they leave
favorites out) never trade or transfer it. And maxrank.gone() reads the newest whole count's bars50: a species no
copy could help any more (not even a 100 at level 50) is gone for that account, so a trade to it isn't worth it.

The piles: every species form on some PokéChespin Team Future list, one storage search each: its dex number, its
form terms, and `dynamax&!gigantamax` or `gigantamax`. Each pile is read with raidteam's reader (raidteam.cmd_count:
its top 6 by CP, then its top 6 by /ivc IV name, ties too; pokedb's known ones and the IV names that fit their CP
count without an open, the rest are opened). No pruning: every one of those 12 that pokedb and its name can't place
is opened (an account has about 300 Dynamax ones), and more than one IV fit is appraised. A copy past both tops
(no IV name, and not top 6 by CP) isn't counted.

The scores: one rank.ts run (maxrank.run) scores every copy at its level and at level 50, with each fit it could be
(its best fit counts). A Gigantamax copy is scored as its Gigantamax form.

Output in runs/<time>-maxteam/: copies.json (saved after each pile: a stopped count carries on from it), teams.json
and report.md. teams.json: "teams" {available|potential: {TYPE: {list: [{copy, score}]}}}; "copies" (raidteam's
shape, so its keep reads it: species, cp, hp, kg, m, name, levels, ivs, on); "bars50" {sid: [where a 100 at level 50
would make Team Potential, e.g. "FIRE attack_vs"], or None: nowhere}, only for species the account has a counted copy
of (maxrank.gone: no key, never gone). One key for a species' Dynamax and Gigantamax copies: a 100 of either form
counts.
"""
import argparse, glob, json, os, sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
sys.path.insert(0, os.path.join(HERE, "..", "dex"))
sys.path.insert(0, os.path.join(HERE, "..", "ivc"))
import dex, maxrank, pvp
import raidteam
from base import Stop, log, write_json

TEAM = 3  # the best 3 per type per list (the user, 2026-11-28)
TOP = raidteam.TOP  # Team Potential: every copy at level 50
TIE = raidteam.TIE
HUNDO = raidteam.HUNDO
RUNS = os.path.join(HERE, "runs")  # (maxrank.DMAXTEAM_RUNS reads it)
LISTS = maxrank.LISTS


def types(sid):
    return tuple(t for t in pvp.SPECIES[sid]["types"] if t != "none")


def piles(ranked):
    """the storage searches -> {query: {"dex", "shadow", "gmax", "sids", "pb": {sid: PokeBattler id}}}, by dex.
    A pile's sids are its ranked forms' look-alikes: same dex, form terms and types (costumes), so a battle form
    (Zen Darmanitan) or another form (Hero Zacian, while Crowned is ranked: `dynamax` misses Crowned ones anyway) never
    fits. Two ranked forms with other types and one search (Urshifu) get a type term each (`892&dark`, `892&water`)"""
    by = {}
    for (s, g), pb in ranked.items():
        by.setdefault((pvp.SPECIES[s]["dex"], dex.form_terms(s, pvp.SPECIES), g), {}).setdefault(types(s), {})[s] = pb
    out = {}
    for (d, terms, g), forms in sorted(by.items()):
        for ty, pbs in forms.items():
            others = {t for o in forms if o != ty for t in o}
            only = [t for t in ty if t not in others]
            if others and not only:
                raise ValueError(f"dex {d}: no type term tells {sorted(pbs)} from the other forms")
            q = f"{d}{terms}{f'&{only[0]}' if others else ''}&{'gigantamax' if g else 'dynamax&!gigantamax'}"
            out[q] = {"dex": d, "shadow": False, "gmax": g, "pb": pbs, "sids": sorted(
                x for x, p in pvp.SPECIES.items() if p["dex"] == d and not pvp.is_shadow(x) and not pvp.is_mega(x)
                and dex.form_terms(x, pvp.SPECIES) == terms and types(x) == ty)}
    return out


class Count:
    """what raidteam.cmd_count needs (piles, walk, copies, sorted, limit, beats, could_help, state, load), with no
    pruning: every tile its tops find counts"""

    def __init__(self, ranked, limit=None):
        import time
        self.limit = limit
        self.piles = piles(ranked)
        if limit:
            self.piles = dict(list(self.piles.items())[:limit])
        self.walk = {q: {"next_cp": None, "end": False} for q in self.piles}
        self.counted = time.strftime("%Y-%m-%d %H:%M")
        self.copies = []
        self.sorted = False

    def beats(self, q, cp, smax=raidteam.FULL):
        return True

    def could_help(self, q, fits_):
        return True

    def state(self, who):
        return {"trainer": who, "counted": self.counted, "copies": self.copies, "walk": self.walk, "limit": self.limit}

    def load(self, j):
        raidteam.Count.load(self, j)


def pb_of(p, sid):
    """the PokeBattler id a fit of pile p is scored as (a form PokéChespin doesn't rank, like a costume: the pile's)"""
    return p["pb"].get(sid) or next(iter(p["pb"].values()))


def score(c):
    """one rank.ts run -> ({(copy k, at level 50 or not): {TYPE: {list: score}}}, its best fit; {sid: the same for a
    100 at level 50}, for each species form with a counted copy)"""
    asks, own = [], set()
    for k, x in enumerate(c.copies):
        p = c.piles.get(x["q"])
        if not p or not x.get("fits"):
            continue
        for j, (s, lv, v) in enumerate(x["fits"]):
            asks += [{"id": f"a:{k}:{j}", "pb": pb_of(p, s), "level": lv, "ivs": list(v)},
                     {"id": f"p:{k}:{j}", "pb": pb_of(p, s), "level": TOP, "ivs": list(v)}]
        own.add(x["q"])
    for q in own:
        for s, pb in c.piles[q]["pb"].items():
            asks.append({"id": f"h:{s}:{q}", "pb": pb, "level": TOP, "ivs": list(HUNDO)})
    got = maxrank.run(asks)["scores"] if asks else {}
    best = lambda a, b: a if b is None else b if a is None else max(a, b)
    copies, hundo = {}, {}
    for i, s in got.items():
        kind, a, b = i.split(":", 2)
        key = (int(a), kind == "p") if kind != "h" else a
        into = (copies if kind != "h" else hundo).setdefault(key, {})
        for t, ls in s.items():
            for k in LISTS:
                into.setdefault(t, {})[k] = best(into.get(t, {}).get(k), ls[k])
    return copies, hundo


def team_of(copies, b50):
    """{TYPE: {list: [(score, copy k)]}}: the best TEAM, ties with the last too"""
    out = {}
    for t in maxrank.TYPES:
        for k in LISTS:
            rows = sorted(((s[t][k], i) for (i, p), s in copies.items() if p == b50 and s.get(t, {}).get(k) is not None),
                          reverse=True)
            cut = rows[min(TEAM, len(rows)) - 1][0] if rows else None
            out.setdefault(t, {})[k] = [(s, i) for s, i in rows if s >= cut - TIE]
    return out


def bars50(potential, hundo):
    """{sid: [where its 100 at level 50 makes Team Potential], or None}"""
    out = {}
    for s, sc in hundo.items():
        where = [f"{t} {k}" for t in maxrank.TYPES for k in LISTS if sc.get(t, {}).get(k) is not None and
                 (len(potential[t][k]) < TEAM or sc[t][k] >= potential[t][k][-1][0] - TIE)]
        out[s] = where or None
    return out


def teams(c, who):
    """teams.json"""
    copies, hundo = score(c)
    out = {"trainer": who, "counted": c.counted, "limit": c.limit, "teams": {}, "copies": [], "bars50": {}}
    on = {}
    for name, b50 in (("available", False), ("potential", True)):
        tm = team_of(copies, b50)
        out["teams"][name] = {t: {k: [{"copy": i, "score": round(s, 2)} for s, i in rows] for k, rows in ls.items()}
                              for t, ls in tm.items()}
        for t, ls in tm.items():
            for k, rows in ls.items():
                for _, i in rows:
                    on.setdefault(i, []).append(f"{name} {t} {k}")
        if b50:
            out["bars50"] = bars50(tm, hundo)
    for k, x in enumerate(c.copies):
        vs = sorted({tuple(v) for *_, v in x["fits"]})
        out["copies"].append({"species": sorted({s for s, *_ in x["fits"]}), "shadow": False,
                              "gmax": "&gigantamax" in x["q"],
                              "cp": x.get("cp", x["tile_cp"]), "hp": x.get("hp"), "kg": x.get("kg"), "m": x.get("m"),
                              "name": x["name"], "levels": sorted({lv for _, lv, _ in x["fits"]}),
                              "ivs": vs if len(vs) <= 4 else None, "on": on.get(k, []), "skip": x.get("skip")})
    return out


def report(c, who, out_dir):
    t = teams(c, who)
    write_json(os.path.join(out_dir, "teams.json"), t, indent=1)
    keep = [x for x in t["copies"] if x["on"]]
    gone = sorted(s for s, v in t["bars50"].items() if v is None)
    lines = [f"# /maxteam: {who}'s best {TEAM} Dynamax per type per list: Team Available today, Team Potential at level 50",
             "", f"Counted {t['counted']}. {len(t['copies'])} copies counted, {len(keep)} on some team. "
             f"{len(gone)} species a 100 at level 50 couldn't help: {', '.join(gone) or 'none'}.", "", "## On a team", ""]
    for x in sorted(keep, key=lambda x: -len(x["on"])):
        lines.append(f"- {x['name']} CP{x['cp']} ({'/'.join(x['species'])}{', Gigantamax' if x['gmax'] else ''}, level "
                     f"{'/'.join(map(str, x['levels']))}): {len(x['on'])} places, e.g. {', '.join(x['on'][:4])}")
    for name, tm in t["teams"].items():
        lines += ["", f"## Team {name.title()}", ""]
        for ty, ls in tm.items():
            lines.append(f"- {ty}: " + "; ".join(
                f"{k} " + ", ".join(f"{t['copies'][e['copy']]['name']} ({e['score']:g})" for e in rows) for k, rows in ls.items()))
    p = os.path.join(out_dir, "report.md")
    open(p, "w").write("\n".join(lines) + "\n")
    return p, lines


def newest(who, limit=None):
    """-> (the newest teams.json path with this --limit for who, or for anyone with who None), or None"""
    for p in sorted(glob.glob(os.path.join(RUNS, "*-maxteam", "teams.json")), reverse=True):
        try:
            j = json.load(open(p))
        except (OSError, ValueError):
            continue
        if (who is None or j.get("trainer") == who) and j.get("limit") == limit:
            return p
    return None


def same_limit(limit):
    """report's default: the newest copies.json counted with this --limit"""
    for p in sorted(glob.glob(os.path.join(RUNS, "*-maxteam", "copies.json")), reverse=True):
        try:
            if json.load(open(p)).get("limit") == limit:
                return p
        except (OSError, ValueError):
            continue
    return None


def keep_script(a):
    import base, home
    base.new_run_dir(RUNS, suffix="maxkeep")
    home.start()
    who = home.trainer()
    path = a.copies or newest(who)
    if not path:
        raise Stop(f"no whole Dynamax count for {who} yet: maxteam.py count (no --limit) first")
    t = json.load(open(path))
    if t["trainer"] != who:
        raise Stop(f"{path} is {t['trainer']}'s count, but {who} is signed in")
    raidteam.cmd_keep(t, path, a.limit)


def script(a):
    import base
    ranked = maxrank.ranked()
    if not ranked:
        raise Stop("no PokéChespin ranking yet: python3 skills/shared/maxrank.py rank")
    c = Count(ranked, a.limit)
    if a.cmd == "count":
        base.new_run_dir(RUNS, suffix="maxteam")
        log(f"{len(c.piles)} piles: the species forms on some PokéChespin list, Dynamax and Gigantamax")
        who = raidteam.cmd_count(c, a.copies, base.RUN_DIR, piles=list(c.piles), cmd="maxteam.py count")
        out = base.RUN_DIR
    else:
        path = a.copies or same_limit(a.limit)
        if not path:
            sys.exit(f"no count with --limit {a.limit} yet: maxteam.py count" + (f" --limit {a.limit}" if a.limit else ""))
        j = json.load(open(path))
        if j.get("limit") != a.limit:
            sys.exit(f"{path} counted with --limit {j.get('limit')}: report it with the same")
        c.load(j)
        who, out = j["trainer"], os.path.dirname(path)
    p, lines = report(c, who, out)
    print("\n".join(lines[:4]))
    print(f"report: {p}")
    if a.cmd == "count" and not a.limit:  # a whole count: its team members become favorites, for the bulk taggers
        tp = os.path.join(out, "teams.json")
        raidteam.cmd_keep(json.load(open(tp)), tp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("count", "report", "keep"))
    ap.add_argument("copies", nargs="?", help="count: carry on from this copies.json. report: which (default newest). "
                                              "keep: this teams.json (default the newest whole count)")
    ap.add_argument("--limit", type=int, help="count, report: only the first N piles (a test). keep: at most N copies")
    a = ap.parse_args()
    if a.cmd in ("count", "keep"):
        import session
        session.main(keep_script if a.cmd == "keep" else script, a)
    else:
        script(a)


if __name__ == "__main__":
    main()
