#!/usr/bin/env python3
"""/raidteam: the signed-in account's best 6 raid attackers against every raid boss like a 4-star raid's or higher,
released or not, two teams each (the user, 2026-11-19): Team Available at the level and IVs its copies have today, Team Potential with
every copy powered up to level 50 (by its IVs). Ties with a 6th stay on. Both phones (the iPhone since 2026-11-19).

  POGO_PHONE=android python3 raidteam.py count [copies.json] [--limit N]
                                       count whoever is signed in; with a copies.json, carry on from it.
                                       --limit N: only the first N bosses (a test)
  python3 raidteam.py report [copies.json] [--limit N]   the teams again (Mac only). Default the newest count with that --limit
  POGO_PHONE=android python3 raidteam.py keep [teams.json] [--limit N]
                                       every copy on a team: a favorite, its trade and Transfer tags off. Default the
                                       signed-in account's newest whole count. --limit N: at most N copies. A whole
                                       count (no --limit) runs this at its end
  pogo.py raidteam count                     the same, through the front door

What it's for: a Pokémon on some team, Available or Potential, is a favorite, whatever its IVs (a Mighty one, a traded one powered
up long ago). One that falls off every team (Available and Potential, every boss) is judged again and can be traded or transferred.
On Team Available a better copy that isn't powered up yet doesn't push anything out; on Team Potential it does.
The user's names (2026-11-22): Team Available (today's levels) and Team Potential (every copy at level 50). Team
Future and Team Ideal are roster.ideal_firsts: the #1 picks at perfect IVs, the same for every account (roster.py,
by IDEAL). The code still calls Team Potential b50 and bars50.

Bosses: roster.real_boss(), released or not (DialgaDex's counter pulls list unreleased bosses too; the attackers are
the account's own copies, so released ones), in both DialgaDex pulls (Party Power off, a party of 2: a team in either
counts). Every attacker on a boss's list counts, legendary, shadow and mega too: these are the account's own teams. A
mega is a copy of its species, at that copy's level and IVs, one mega per team. Ratings are DialgaDex's own (rate.mjs):
best moves with Elite TMs, so a copy's real moves don't count. Only the attackers on DialgaDex's lists (80 deep) count.

How it counts (the user, 2026-11-18). A pile is one storage search: the species' dex number, its form terms, and
shadow or !shadow. Per pile only its top 6 by CP and its top 6 by IV% (the /ivc names, '96 D GGBI', '100 RT*') count,
ties too: overall IV% counts a little over a 15 attack, so there's no walk down the list. Team Potential needs only IVs:
a tile's IV name (its IV sum at most) decides if it could make one, whatever its CP. Piles go best first (their
best place on any boss's list), so the 6ths fill early. Each pile is searched sorted by CP first, all of them, then
again sorted by Name, where the IV names come first. A pile whose best copy at its top CP can't beat any boss's 6th
needs neither. A tile pokedb knows (its nickname, CP and the pile's species, shadow or not) counts without an open.
So does a tile whose /ivc name gives IVs that hit its CP exactly at some level (name_copy; a misread name misses it
and is opened). One IV set, or none of its IV sets could make a team: no open.
The name pass also looks for the pile's pre-evolutions (147-149 for Dragonite): a 100 Dratini is a Team Potential
Dragonite, one evolve away (the user, 2026-12-10). It's never on Team Available: that one is what's ready today.
The piles the account's last count found too weak for any team get one search a group too (group_weak: a CP that could
matter), and the ones skipped are checked against today's teams once every other pile is in.
The piles the account's last count found empty go first, a whole group in one search (group_empty). Only the ones
that find something now are searched one by one. The name pass still looks for an empty pile's pre-evolutions.
A pre-evolution's IV name is enough (name_copy): an open is for what could be on Team Available.
The rest open in the list's order: the first from the list, then on from page to page by the hidden next button
under the CP arc (taps.tap_next), no close between, and only while a copy at its CP could beat some boss's 6th.
An opened copy: CP, HP and the power-up cost on the page's top (no drag) give the level and the IVs that fit
(powerup.cost_levels). The database (pokedb) may know its IVs. Still more than one fit, and the best of them could beat
some boss's 6th: the appraisal gives them. Sure IVs go into pokedb.

Output in runs/<time>-raidteam/: copies.json (every copy opened, saved after each pile: a stopped count carries on
from it), teams.json (../shared/raidteams.py reads it, for the door and /ivc) and report.md. teams.json: per boss its 6; every copy opened, with the
bosses it's on; per pile, the lowest CP a copy could make some Team Available at (bar) and the lowest IV sum a copy could make
some Team Potential at (bars50). stars: empty since 2026-11-18 (no star term searches). A copy under both bars can't be on
any team. One over it that isn't among the opened ones came or grew after the count.

Keep: the bulk taggers (cleantrades, tradeable tag, specieswise) tag whole searches without opening a page, so they can't
ask raidteams.py. Every one of their searches leaves out favorites: a team member made a favorite is safe from all of
them. Only the ones with no star, or with a tag to take off, are opened: about 15 piles share one search. Each one is
found by its dex number, shadow or not and its exact CP, and told apart by HP, weight and height.
A copy counted by its name has no HP, weight or height: its name tells it apart. Favorite on, rules.RAID_OFF off. One with the user's own tag (verdict.OWN_TAGS: Old, Evo, GuaranteedLucky, Remote
Trade, RT) is passed over, traded or not: the door judges those. One powered up since the count isn't found: passed
over too (the door and /ivc still keep it). Done ones go in kept.json beside teams.json, so a rerun skips them.
"""
import argparse, json, math, os, re, subprocess, sys, time
from collections import Counter

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
sys.path.insert(0, os.path.join(HERE, "..", "dex"))
sys.path.insert(0, os.path.join(HERE, "..", "ivc"))
import dex, ivc, pvp
import roster
from roster import is_mega, real_boss, boss_name, attacker_name
from base import Stop, Skip, log, write_json
import ui

TEAM = roster.TEAM
TOP = pvp.LEVELS[-1]  # Team Potential: every copy powered up to here (the user, 2026-11-19)
TIE = 1e-6  # a rating this close to the 6th's is a tie: it stays on the team (twins rate the same)
HUNDO = (15, 15, 15)
FULL = 45  # the highest IV sum
STEPS = ((0, 3), (4, 7), (8, 11), (12, 15))  # ceiling(): defense and HP IVs, 4 at a time
RUNS = os.path.join(HERE, "runs")
RATE = os.path.join(HERE, "rate.mjs")


# ---------- the rater (DialgaDex's own math, rate.mjs) ----------

class Rater:
    """one rate.mjs for the whole run: a line of JSON in, a line out. Every answer is kept"""

    def __init__(self):
        self.p = None
        self.cache = {}
        self.party = None  # rate.mjs's party size now

    def start(self):
        self.p = subprocess.Popen(["node", RATE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        line = self.p.stdout.readline()
        if '"ready"' not in line:
            raise Stop(f"rate.mjs didn't start: {line.strip() or 'no answer'} (Playwright: see pull.mjs)")

    def key(self, party, boss, ask):
        a, lv, ivs = ask
        return (party, boss["id"], boss["form"], a["id"], a["form"], bool(a["shadow"]), lv, tuple(ivs))

    def rate(self, party, boss, asks):
        """asks: [(attacker dict, level, ivs)] against this boss -> [rating or None], from the cache when it can"""
        self.warm([(party, boss, asks)])
        return [self.cache[self.key(party, boss, x)] for x in asks]

    def warm(self, groups):
        """[(party, boss, asks)]: rate every one not known yet, in one line to rate.mjs"""
        todo = {}
        for party, boss, asks in groups:
            for x in asks:
                k = self.key(party, boss, x)
                if k not in self.cache:
                    todo.setdefault((party, boss["id"], boss["form"]), {})[k] = x
        if not todo:
            return
        if self.p is None:
            self.start()
        todo = dict(sorted(todo.items(), key=lambda t: t[0][0] != self.party))  # a party switch costs ~30 ms
        self.party = next(reversed(todo))[0]
        q = {"groups": [{"party": pa, "boss": {"id": i, "form": f},
                         "copies": [{"id": a["id"], "form": a["form"], "shadow": bool(a["shadow"]), "level": lv,
                                     "ivs": list(v)} for a, lv, v in xs.values()]}
                        for (pa, i, f), xs in todo.items()]}
        self.p.stdin.write(json.dumps(q) + "\n")
        self.p.stdin.flush()
        got = json.loads(self.p.stdout.readline() or "{}")
        if "groups" not in got:
            raise Stop(f"rate.mjs: {got.get('error') or 'no answer'}")
        for xs, rats in zip(todo.values(), got["groups"]):
            self.cache.update(zip(xs, rats))

    def close(self):
        if self.p:
            self.p.stdin.close()
            self.p.wait(timeout=30)


# ---------- piles, copies and teams (no phone) ----------

def stats(sid):
    return pvp.SPECIES[sid]["baseStats"]


def top_level(sid, cp):
    """the highest level any IVs give this species a CP of cp or less at (0/0/0 there). No CP read: 50"""
    if not cp:
        return pvp.LEVELS[-1]
    b = stats(sid)
    return max((lv for lv in pvp.LEVELS if pvp.cp(b, (0, 0, 0), lv) <= cp), default=pvp.LEVELS[0])


def top_at(b, ivs, cp):
    """the highest level these IVs give a CP of cp or less at, or None"""
    lo, hi = 0, len(pvp.LEVELS) - 1
    if pvp.cp(b, ivs, pvp.LEVELS[0]) > cp:
        return None
    while lo < hi:
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if pvp.cp(b, ivs, pvp.LEVELS[mid]) <= cp else (lo, mid - 1)
    return pvp.LEVELS[lo]


_CEIL = {}


def ceiling(sid, cp, smax=FULL):
    """[(level, ivs)]: the best of their ratings is at least what any copy of sid with a CP of cp or less and an IV
    sum of smax or less rates. Per attack IV and 4-wide steps of defense and HP: the highest level the step's lowest
    IVs reach under cp, with its highest IVs (that fit smax). A copy's level can't be higher, nor its IVs, and a
    rating only grows with both. Tighter than a 15/15/15 at the 0/0/0's level: a strong copy at that CP sits lower.
    No CP: level 50"""
    k = (sid, cp, smax)
    if k not in _CEIL:
        b, out = stats(sid), set()
        for a in range(16):
            for d0, d1 in STEPS:
                for h0, h1 in STEPS:
                    if a + d0 + h0 > smax:
                        continue
                    lv = pvp.LEVELS[-1] if not cp else top_at(b, (a, d0, h0), cp)
                    if lv is not None:
                        out.add((lv, (a, min(d1, smax - a - h0), min(h1, smax - a - d0))))
        _CEIL[k] = [x for x in sorted(out) if not any(y != x and below(x, y) for y in out)]
    return _CEIL[k]


def tops(x, r):
    """a rating x makes a team whose 6th rates r: over it, or tied with it (ties stay). r 0: the team isn't full"""
    return x > r or (r > 0 and x >= r - TIE)


def iv_smax(name):
    """the highest IV sum an /ivc name's IV% allows (its % rounded: one more for safety), FULL with no IV name"""
    pct = iv_pct(name)
    return FULL if pct is None else min(FULL, math.ceil((pct + 1) * FULL / 100))


def below(x, y):
    """(level, ivs) x rates no higher than y: no higher a level, no higher an IV"""
    return x[0] <= y[0] and all(i <= j for i, j in zip(x[1], y[1]))


def fits(sids, cp, hp, levels=None):
    """[(sid, level, ivs)] that give exactly this CP and HP, at these levels (None: any)"""
    return list(pvp.combos([s for s in sids if s in pvp.SPECIES], cp, hp, levels))


def family_query(q, d, kin):
    """pile q (dex number d) and its pre-evolutions, kin [(dex, form terms)], in one search: 149&!shadow ->
    147-149&!shadow. A form term only some of them have: one that leaves a form out (!galar) goes on all of them, one
    that picks a form (galar) skips the rest (`263,264,862&galar,862`)"""
    import search
    terms, shadow = q[len(str(d)):].rsplit("&", 1)
    all_ = {d: terms, **dict(kin)}
    for t in sorted({t for ts in all_.values() for t in ts.split("&") if t}):
        free = [] if t.startswith("!") else [str(x) for x, ts in all_.items() if t not in ts.split("&")]
        shadow = f"{','.join([t] + free)}&{shadow}"
    return f"{','.join(search.dex_ranges(sorted(all_)))}&{shadow}"


class Count:
    """the counting state for one account: the two pulls' bosses, the piles, the copies opened so far"""

    def __init__(self, models, rater, limit=None):
        self.rater = rater
        self.limit = limit
        self.pairs = []  # (model, boss): a boss in one pull
        for m in models:
            bs = [b for b in m.bosses if real_boss(b)]  # released or not (the user, 2026-11-19)
            self.pairs += [(m, b) for b in bs[:limit]]
        self.piles = {}  # query -> {"sids", "shadow", "dex"}: one storage search
        self.of = {}  # (id(model), attacker index) -> query
        for m, b in self.pairs:
            for i, *_ in b["list"]:
                if (id(m), i) not in self.of:
                    self.of[(id(m), i)] = self.pile(m, i)
        self.grows, self.goes = {}, {}  # sid -> the attackers it can evolve into; (sid, shadow) -> the piles it counts in
        self.kin()
        self.ent = {}  # (id(model), id(boss)) -> {query: [attacker index]}: each pile's attackers on that list
        for m, b in self.pairs:
            e = self.ent[(id(m), id(b))] = {}
            for i, *_ in b["list"]:
                if self.of[(id(m), i)]:
                    e.setdefault(self.of[(id(m), i)], []).append(i)
        self.walk = {q: {"next_cp": None, "end": False} for q in self.piles}
        self._sixth = {}  # (id(model), id(boss), b50) -> (copies counted, 6th, mega): teams only change with a new copy
        self.counted = time.strftime("%Y-%m-%d %H:%M")
        self.copies = []  # dicts: q, name, tile_cp, cp, hp, kg, m, fits [(sid, level, ivs)], ivs_sure. Or skip: why not
        self.sorted = False  # the list sorted by CP this run

    def pile(self, m, i):
        a, s = m.A[i], m.sid[i]
        if not s or s not in pvp.SPECIES:
            return None
        shadow = bool(a["shadow"]) and not is_mega(a)
        terms = dex.form_terms(s, m.by)
        q = f"{m.by[s]['dex']}{terms}&{'shadow' if shadow else '!shadow'}"
        if q not in self.piles:
            d = m.by[s]["dex"]
            self.piles[q] = {"dex": d, "shadow": shadow,
                             "sids": sorted(x for x, p in m.by.items() if p["dex"] == d and dex.form_terms(x, m.by) == terms)}
        return q

    def kin(self):
        """each pile's pre-evolutions: a 100 Dratini is a Team Potential Dragonite, one evolve away (the user,
        2026-12-10). Sets grows and goes, and per pile "kin" (their sids) and "family" (family_query's): the
        search its IV name pass types in place of its own"""
        for m in {id(m): m for m, _ in self.pairs}.values():
            for (mid, i), q in self.of.items():
                if mid != id(m) or not q:
                    continue
                p = self.piles[q]
                for x in m.ancestors(m.sid[i]):
                    if x in pvp.SPECIES and m.by[x]["dex"] != p["dex"]:
                        p.setdefault("kin", {})[x] = (m.by[x]["dex"], dex.form_terms(x, m.by))
                        self.grows.setdefault(x, set()).add(m.sid[i])
                        self.goes.setdefault((x, p["shadow"]), set()).add(q)
        for q, p in self.piles.items():
            for x in p["sids"]:
                self.goes.setdefault((x, p["shadow"]), set()).add(q)
            if "kin" in p:
                p["family"] = family_query(q, p["dex"], p["kin"].values())
                p["kin"] = sorted(p["kin"])

    def counts_as(self, s, target, b50):
        """a copy of species s counts as attacker species target: itself, and on Team Potential what it can become"""
        return s == target or b50 and target in self.grows.get(s, ())

    def entries(self, m, b, q):
        """the attackers of this pile on this boss's list"""
        return self.ent[(id(m), id(b))].get(q, [])

    def loose_asks(self, m, b, q, cp, ents=None):
        """ents: these attackers of the pile only (None: all of them)"""
        return [(m.A[i], top_level(m.sid[i], cp), HUNDO) for i in (self.entries(m, b, q) if ents is None else ents)]

    def cap_asks(self, m, b, q, cp, smax=FULL, ents=None):
        return [(m.A[i], lv, ivs) for i in (self.entries(m, b, q) if ents is None else ents)
                for lv, ivs in ceiling(m.sid[i], cp, smax)]

    def best(self, m, b, asks):
        return max((r or 0 for r in self.rater.rate(m.data["party"], b, asks)), default=0)

    def loose_ok(self, m, b, q, cp, i, b50=False):
        """attacker i of pile q as a 15/15/15 at the 0/0/0's level for this CP makes the team (need)"""
        return tops(self.best(m, b, self.loose_asks(m, b, q, cp, [i])), self.need(m, b, i, b50))

    def over(self, m, b, q, cp, b50=False, smax=FULL):
        """could a copy of pile q with this CP or less (IV sum smax or less) make this boss's team (b50: Team
        Potential)? Per attacker against what it needs: a 15/15/15 at the 0/0/0's level first (one ask), then
        ceiling()'s (a few hundred)"""
        return any(self.loose_ok(m, b, q, cp, i, b50)
                   and tops(self.best(m, b, self.cap_asks(m, b, q, cp, smax, [i])), self.need(m, b, i, b50))
                   for i in self.entries(m, b, q))

    def warm_over(self, wants):
        """[(m, b, q, cp, b50, smax)]: everything over() will ask for these, in two lines to rate.mjs"""
        self.rater.warm([(m.data["party"], b, self.loose_asks(m, b, q, cp)) for m, b, q, cp, b50, smax in wants])
        self.rater.warm([(m.data["party"], b, self.cap_asks(m, b, q, cp, smax, [i])) for m, b, q, cp, b50, smax in wants
                         for i in self.entries(m, b, q) if self.loose_ok(m, b, q, cp, i, b50)])

    def shadow_of(self, q):  # a carried-on copy's pile can be gone from this run's piles (iPhone 2026-11-19: KeyError
        return self.piles[q]["shadow"] if q in self.piles else "&shadow" in q  # '36&!shadow' at the report)

    def option_asks(self, m, b, b50=False):
        """b50: Team Potential, every copy at level TOP (its IVs, not its level)"""
        asks, who = [], []
        for k, c in enumerate(self.copies):
            shadow = self.shadow_of(c["q"])
            for q in {c["q"]}.union(*(self.goes.get((s, shadow), ()) for s in {f[0] for f in c["fits"]})):
                for i in self.entries(m, b, q):
                    for fs, lv, ivs in c["fits"]:
                        if self.counts_as(fs, m.sid[i], b50):
                            asks.append((m.A[i], max(lv, TOP) if b50 else lv, ivs))
                            who.append((k, i))
        return asks, who

    def options(self, m, b, b50=False):
        """[(rating, copy index, attacker index)] for every opened copy that fits an attacker on this list"""
        asks, who = self.option_asks(m, b, b50)
        best = {}
        for (k, i), r in zip(who, self.rater.rate(m.data["party"], b, asks)):
            if r is not None and r > best.get((k, i), -1):  # IVs not sure: its best fit (the side that keeps)
                best[(k, i)] = r
        return sorted(((r, k, i) for (k, i), r in best.items()), reverse=True)

    def team(self, m, b, b50=False):
        """-> [(rating, copy index, attacker index)]: the 6, best first, and every copy tied with the 6th (ties stay,
        the user 2026-11-19). A copy takes one spot, one mega a team. b50: Team Potential (every copy at level TOP)"""
        out, used, mega = [], set(), False
        for r, k, i in self.options(m, b, b50):
            if len(out) >= TEAM and not tops(r, out[TEAM - 1][0]):
                break
            if k in used or (is_mega(m.A[i]) and mega):
                continue
            used.add(k)
            mega = mega or is_mega(m.A[i])
            out.append((r, k, i))
        return out

    def _cut(self, m, b, b50=False):
        """-> (copies counted, the 6th's rating (0 while fewer than 6), the team's mega's rating (0: none))"""
        k = (id(m), id(b), b50)
        if self._sixth.get(k, (None,))[0] != len(self.copies):
            t = self.team(m, b, b50)
            self._sixth[k] = (len(self.copies), t[TEAM - 1][0] if len(t) >= TEAM else 0,
                              max((r for r, _, i in t if is_mega(m.A[i])), default=0))
        return self._sixth[k]

    def sixth(self, m, b, b50=False):
        """the team's 6th's rating, 0 while it has fewer than 6. b50: Team Potential's"""
        return self._cut(m, b, b50)[1]

    def need(self, m, b, i, b50=False):
        """the rating attacker i must beat or tie to make the team: the 6th's, and for a mega also the team's mega's
        (one mega a team: a weak Dragonite out-rates a 6th as Mega Dragonite, but not the team's own Mega Dragonite)"""
        _, six, mega = self._cut(m, b, b50)
        return max(six, mega) if is_mega(m.A[i]) else six

    def warm_sixths(self, pairs=None):
        """every pair's 6th, Available and Potential, in one line to rate.mjs"""
        todo = [(m, b, b50) for m, b in pairs or self.pairs for b50 in (False, True)
                if self._sixth.get((id(m), id(b), b50), (None,))[0] != len(self.copies)]
        self.rater.warm([(m.data["party"], b, self.option_asks(m, b, b50)[0]) for m, b, b50 in todo])

    def listing(self, q):
        return [(m, b) for m, b in self.pairs if self.entries(m, b, q)]

    def beats(self, q, cp, pairs=None, smax=FULL):
        """the pairs (of these, else all listing q) whose 6th a copy of pile q with this CP (and an IV sum of smax or
        less) could still beat or tie: Team Available at that CP, or Team Potential at level TOP (any CP)"""
        pairs = self.listing(q) if pairs is None else pairs
        self.warm_sixths(pairs)
        self.warm_over([(m, b, q, cp, False, smax) for m, b in pairs] + [(m, b, q, None, True, smax) for m, b in pairs])
        return [(m, b) for m, b in pairs if self.over(m, b, q, cp, False, smax) or self.over(m, b, q, None, True, smax)]

    def beats50(self, q):
        """a copy of pile q at level TOP could make some Team Potential, whatever its CP"""
        pairs = self.listing(q)
        self.warm_sixths(pairs)
        self.warm_over([(m, b, q, None, True, FULL) for m, b in pairs])
        return any(self.over(m, b, q, None, True) for m, b in pairs)

    def could_help(self, q, fits_):
        """the best of these fits could beat or tie some listing boss's 6th: Team Available as they are, Team Potential at TOP"""
        pairs = self.listing(q)
        self.warm_sixths(pairs)
        groups = [(m, b, b50, i, [(m.A[i], max(lv, TOP) if b50 else lv, ivs) for s, lv, ivs in fits_
                                       if self.counts_as(s, m.sid[i], b50)])
                  for m, b in pairs for b50 in (False, True) for i in self.entries(m, b, q)]
        self.rater.warm([(m.data["party"], b, asks) for m, b, _, _, asks in groups])
        return any(asks and tops(max(r or 0 for r in self.rater.rate(m.data["party"], b, asks)), self.need(m, b, i, b50))
                   for m, b, b50, i, asks in groups)

    def bars(self):
        """pile -> the lowest CP a copy of it could make some team at today (None: none could). Two answers, the higher
        counts. A 15/15/15 at the 0/0/0's level: its cap only changes where some form's 0/0/0 CP is, and grows with
        the CP: the first of those whose cap beats some 6th (every pile a step at a time together, one line to rate.mjs
        a step). And a walk that stopped: at the count's end no boss asks for its next copy (needs()), so nothing at
        that CP or under can make a team. ceiling()'s own halving search would cost minutes"""
        self.warm_sixths()
        cps = {q: sorted({pvp.cp(stats(x), (0, 0, 0), lv) for x in p["sids"] if x in pvp.SPECIES for lv in pvp.LEVELS})
               for q, p in self.piles.items()}
        lst = {q: self.listing(q) for q in self.piles}
        loose = lambda qcs: self.rater.warm([(m.data["party"], b, self.loose_asks(m, b, q, cp)) for q, cp in qcs for m, b in lst[q]])
        hit = lambda q, cp: any(self.loose_ok(m, b, q, cp, i) for m, b in lst[q] for i in self.entries(m, b, q))
        loose([(q, cps[q][-1]) for q in self.piles if cps[q]])
        span = {q: [0, len(cps[q]) - 1] for q in self.piles if cps[q] and hit(q, cps[q][-1])}
        while any(lo < hi for lo, hi in span.values()):
            loose([(q, cps[q][(lo + hi) // 2]) for q, (lo, hi) in span.items() if lo < hi])
            for q, sp in span.items():
                lo, hi = sp
                if lo < hi:
                    mid = (lo + hi) // 2
                    sp[:] = [lo, mid] if hit(q, cps[q][mid]) else [mid + 1, hi]
        out = {q: cps[q][span[q][0]] if q in span else None for q in self.piles}
        for q, w in self.walk.items():
            if out[q] is not None and not w["end"] and w["next_cp"]:
                out[q] = max(out[q], w["next_cp"] + 1)
        return out

    def bars50(self):
        """pile -> the lowest IV sum a copy of it could make some Team Potential at (level TOP, so any CP), None: not even a
        15/15/15 could. A copy with a lower IV sum can't be on any Team Potential. Every pile's halving search a step at a
        time together, one line to rate.mjs a step"""
        self.warm_sixths()
        lst = {q: self.listing(q) for q in self.piles}
        wants = lambda qss: [(m, b, q, None, True, smax) for q, smax in qss for m, b in lst[q]]
        hit = lambda q, smax: any(self.over(m, b, q, None, True, smax) for m, b in lst[q])
        self.warm_over(wants([(q, FULL) for q in self.piles]))
        span = {q: [0, FULL] for q in self.piles if hit(q, FULL)}
        while any(lo < hi for lo, hi in span.values()):
            self.warm_over(wants([(q, (lo + hi) // 2) for q, (lo, hi) in span.items() if lo < hi]))
            for q, sp in span.items():
                lo, hi = sp
                if lo < hi:
                    mid = (lo + hi) // 2
                    sp[:] = [lo, mid] if hit(q, mid) else [mid + 1, hi]
        return {q: span[q][0] if q in span else None for q in self.piles}

    # ---------- saving ----------

    def state(self, who):
        return {"trainer": who, "counted": self.counted, "copies": self.copies, "walk": self.walk,
                "limit": self.limit, "pulls": [m.data.get("pulled") for m in {id(m): m for m, _ in self.pairs}.values()]}

    def load(self, j):
        self.copies = [dict(c, fits=[(s, lv, tuple(v)) for s, lv, v in c["fits"]]) for c in j["copies"]]
        self.counted = j.get("counted", self.counted)  # a carry-on keeps its count's start
        for q, w in j["walk"].items():
            if q in self.walk:
                self.walk[q] = w

    def boss_key(self, m, b, b50=False):
        """this boss's name in teams.json "bosses" (../shared/raidmath.py looks it up too)"""
        return (f"{boss_name(b)}{'' if b['released'] else ' (unreleased)'} (party {m.data['party']}"
                f"{', level 50' if b50 else ''})")

    def teams(self, who):
        """teams.json: what ../shared/raidteams.py reads"""
        out = {"trainer": who, "counted": self.counted, "limit": self.limit, "bosses": {}, "copies": [], "bars": {},
               "bars50": {}}
        on = {}
        self.warm_sixths()
        for m, b in self.pairs:
            for b50 in (False, True):  # Team Available today, Team Potential at level TOP
                key = self.boss_key(m, b, b50)
                t = self.team(m, b, b50)
                out["bosses"][key] = [{"attacker": attacker_name(m.A[i]), "rating": round(r, 2), "copy": k,
                                       "as": m.sid[i]} for r, k, i in t]  # (as: a pre-evolution's copy isn't it yet)
                for r, k, i in t:
                    on.setdefault(k, []).append(key)
        for k, c in enumerate(self.copies):
            out["copies"].append({"species": sorted({s for s, *_ in c["fits"]}), "shadow": self.shadow_of(c["q"]),
                                  "cp": c.get("cp", c["tile_cp"]), "hp": c.get("hp"), "kg": c.get("kg"), "m": c.get("m"),
                                  "name": c["name"],
                                  "levels": sorted({lv for _, lv, _ in c["fits"]}),
                                  "ivs": sorted({v for *_, v in c["fits"]}) if len({v for *_, v in c["fits"]}) <= 4 else None,
                                  "on": on.get(k, []), "skip": c.get("skip")})
        bars, bars50 = self.bars(), self.bars50()
        out["stars"] = {}  # [[smax, cp]]: a pile walked with a star term from that CP down: no copy at that CP or
        # under with an IV sum of smax or less can make a team (it was left out of the search)
        out["grow50"] = {}  # bars50 for the pre-evolutions: the lowest bar of the piles they evolve into. Apart from
        # bars50: a species list (tradeable.py) asks that one which species are attackers
        for q, p in self.piles.items():
            for x in p.get("kin", ()) if bars50[q] is not None else ():
                key = f"{x}{'|shadow' if p['shadow'] else ''}"
                out["grow50"][key] = min(out["grow50"].get(key, FULL), bars50[q])
            for x in p["sids"]:
                key = f"{x}{'|shadow' if p['shadow'] else ''}"
                out["bars"][key] = bars[q]
                out["bars50"][key] = bars50[q]
                if self.walk[q].get("stars"):
                    out["stars"][key] = self.walk[q]["stars"]
        return out


# ---------- the phone ----------

class Enough(Exception):
    """this tile's cap can't beat the 6th of any boss that asked: neither can the rest of the list"""


def by_cp(ts):
    """the tiles' CPs go down, top to bottom (a CP not read is passed over, and so is one misread: shiny sparkles by
    a CP2850 read as 987, Pixel 2026-11-18)"""
    cps = [cp for _, cp in ts if cp]
    down = lambda xs: all(x >= y for x, y in zip(xs, xs[1:]))
    return down(cps) or len(cps) > 3 and any(down(cps[:i] + cps[i + 1:]) for i in range(len(cps)))


def sorted_tiles(c, typed):
    """type the search, sort its list by CP once (a search keeps the list's sort) -> its first tiles [(name, cp)]"""
    import base, search, taps, ui
    from tagsheet import search_exact
    ts = taps.settled_tiles(search_exact(typed, edit=True))  # the bar holds the last pile's search: edit it
    # (search.edit_tail). The results' own look counts as the first of two
    if ts and (not c.sorted or not by_cp(ts)):
        _, _, _, bounds = base.look()
        search.sort_down("COMBAT POWER", bounds)
        c.sorted = True
        ts = taps.settled_tiles()  # (the sort's own read can be mid-redraw: names and CPs wrong, 3 of 6 not found)
        if not by_cp(ts):
            raise Stop(f"{typed}: sorted by Combat Power, but the CPs don't go down")
    return ts


IV_NAME = re.compile(r"(\d{2,3})(?!\d)")  # an /ivc name starts with its IV% ('96 D GGBI', '100 RT*')


def iv_pct(name):
    """an /ivc name's IV% (0-100), else None"""
    m = IV_NAME.match(name or "")
    return int(m.group(1)) if m and int(m.group(1)) <= 100 else None


def bare(name):
    """a name's letters and digits only: OCR adds or drops marks ('98 ADC*X ^' / '98 AD C* X'). '93 H' and '93 HP'
    stay two"""
    return ui.alnum(name)


def squash(name):
    """a name to match on: OCR drops or adds spaces ('96 D C*X' / '96 D C* X')"""
    return re.sub(r"\s+", "", name or "").lower()


def top(ts, key, n=TEAM):
    """the tiles [(name, cp)] whose key is among the n highest, and every one tied with the nth"""
    vals = sorted((key(t) for t in ts if key(t) is not None), reverse=True)
    if not vals:
        return []
    cut = vals[min(n, len(vals)) - 1]
    return [t for t in ts if key(t) is not None and key(t) >= cut]


def piles_in_order(c):
    """the piles, best first: by their best place on any boss's list (so the 6ths fill early, and later piles
    need fewer opens)"""
    rank = {}
    for m, b in c.pairs:
        for k, q in enumerate(c.ent[(id(m), id(b))]):  # (in list order)
            rank[q] = min(rank.get(q, k), k)
    return sorted(rank, key=rank.get)


def family(p):
    """pile p with its pre-evolutions among its species (the IV name pass: kin)"""
    return dict(p, sids=[*p["sids"], *p.get("kin", ())])


def known_copy(q, p, name, cp):
    """pokedb's record of this tile: its nickname, CP and the pile's species, shadow or not, with its IVs -> a copy
    dict like read_copy's, or None (not known, more than one record, or it doesn't add up at this CP)"""
    import pokedb
    base_of = lambda s: (s or "").removesuffix("_SHADOW")
    sids = {base_of(s) for s in p["sids"]}

    def shadow(r):
        try:
            return bool(json.loads(r.get("flags") or "{}").get("shadow"))
        except ValueError:
            return None
    rows = [r for r in pokedb.find(cp=cp) if r.get("atk") is not None and base_of(r["species"]) in sids
            and shadow(r) == p["shadow"]]
    same = [r for r in rows if squash(r["nickname"]) == squash(name)]
    rows = same or [r for r in rows if bare(r["nickname"]) == bare(name)]  # a name read with a mark more or less
    if len(rows) != 1:
        return None
    r = rows[0]
    got = [f for f in fits([s for s in p["sids"] if base_of(s) == base_of(r["species"])], cp, r["hp"]) if f[2] == (r["atk"], r["def"], r["sta"])]
    if not got:
        return None
    return {"q": q, "name": name, "tile_cp": cp, "cp": cp, "hp": r["hp"], "kg": r["kg"], "m": r["m"], "fits": got,
            "ivs_sure": True, "from": "pokedb"}


def name_copy(c, q, p, name, cp):
    """the tile's /ivc name and CP in place of an open: the IVs the name allows (ivc.read_name), at every species and
    level of the pile that gives exactly this CP -> a copy dict like read_copy's, with no HP, weight or height. None:
    no IV name, or the name misses the CP (a misread: open it), or more than one IV set fits and the best could make
    a team (open it: the appraisal tells). A pre-evolution only makes Team Potential, where one IV sum's sets score
    nearly alike: its best fit counts with no open (2026-12-10: opening CyrillJan's 80 shadow ones took 20 minutes)"""
    ivs = ivc.read_name(name, p["shadow"])
    if not ivs or not cp:
        return None
    got = [(s, lv, v) for s in p["sids"] if s in pvp.SPECIES for b in (stats(s),)
           for lv in pvp.LEVELS for v in ivs if pvp.cp(b, v, lv) == cp]
    sure = len({f[2] for f in got}) == 1
    kin = set(c.piles[q].get("kin") or ())
    if not got or not sure and not all(f[0] in kin for f in got) and c.could_help(q, got):
        return None
    return {"q": q, "name": name, "tile_cp": cp, "cp": cp, "hp": None, "kg": None, "m": None, "fits": got,
            "ivs_sure": sure, "from": "name"}


PAGE_MISSES = 4  # paging on past this many tiles not wanted in a row: back to the list instead (its walk skips them)


def open_tiles(c, q, p, todo, past):
    """open these tiles [(name, cp)] of pile q (p: its piles entry, or family of it), in its list's order: the first from the list, then on from page to
    page by the hidden next button (taps.tap_next), no close and no tile tap between. past(name, cp): the walk is
    past where they'd be (stop there, not at the list's end)"""
    import base, search, taps, ui
    left = Counter(todo)

    def find(name, cp):
        """the wanted tile this one is, or None: the same CP and the name OCR'd alike (search.looks_same: the name
        pass's reads add marks, '91hpatbs*^' for '91 hp at BS*'). A CP that didn't read: the name, if only one has it"""
        if not name:  # a page read with no name (iPhone 2026-11-19: crashed in looks_same): not one of them
            return None
        ks = [k for k in +left if k[1] == cp and (squash(k[0]) == squash(name) or search.looks_same(k[0], name))]
        if not ks and cp is None:
            ks = [k for k in +left if search.looks_same(k[0], name)]
            ks = ks if len(ks) == 1 else []
        return ks[0] if ks else None

    def record(name, cp, info, texts):
        try:
            one = read_copy(c, q, p, info, texts, name, cp)
            c.copies.append(one)
            lvs = "/".join(map(str, sorted({lv for _, lv, _ in one["fits"]})))
            log(f"  {name} CP{one['cp']}: level {lvs}, IVs {'sure' if one['ivs_sure'] else str(len(one['fits'])) + ' fits'}")
        except Skip as e:
            log(f"  {name} CP{cp}: passed ({e})")
            c.copies.append({"q": q, "name": name, "tile_cp": cp, "skip": str(e), "fits": []})  # not opened again on a carry-on

    def page_on():
        misses = 0
        while +left and misses < PAGE_MISSES:
            if base.wait_for("appraisal", "detail")[0] == "appraisal":  # read_copy appraised it: back to its page
                base.go("dialog", "detail")
            now = base.who(base.detail_now())
            if not taps.next_pokemon(now, poll=base.short_wait(0.12)):
                return  # the list's end
            base.OPENED.clear()  # (a new Pokémon on the page: steady_detail's first read is it)
            info, texts, _ = base.steady_detail()
            if past(info["name"], info["cp"]):
                return
            k = find(info["name"], info["cp"])
            if not k:
                misses += 1
                continue
            misses = 0
            left[k] -= 1
            record(info["name"], k[1], info, texts)

    def want(name, cp):
        if not +left or past(name, cp):
            raise Enough()
        return find(name, cp) is not None

    def visit(i, name, cp):
        left[find(name, cp)] -= 1
        try:
            info, texts, _ = base.open_checked(i, name, cp, name_ok=True)
            record(name, cp, info, texts)
            page_on()
        except Skip as e:
            log(f"  {name} CP{cp}: passed ({e})")
            c.copies.append({"q": q, "name": name, "tile_cp": cp, "skip": str(e), "fits": []})
        base.back_to_list()
        return False

    taps.settled_tiles()  # (a list just back at its top can still be drawing: "no tile 6 (3 tiles)")
    try:
        search.walk_list(visit, want=want)
    except Enough:
        pass
    if +left:
        log(f"  {q}: not found on its list: {', '.join(f'{n} CP{cp}' for n, cp in +left)}")


def take(c, q, p, tiles, past, to_top=None):
    """these tiles of pile q (p: its piles entry, or family of it) count: the ones counted before are passed, pokedb's known ones and the ones whose /ivc
    name fits their CP (name_copy) are added without an open, and the rest are opened if a copy at their CP could
    still beat some boss's 6th"""
    have = [(x["name"], x["tile_cp"]) for x in c.copies if x["q"] == q  # (an Eevee counted in an
            # earlier pile's family is that same Eevee here)
            or p.get("kin") and c.shadow_of(x["q"]) == p["shadow"] and any(f[0] in p["sids"] for f in x["fits"])]
    todo, known, named = [], 0, 0
    for name, cp in tiles:
        # counted before: the same CP and name ('98 AD C* X' by CP, '98 ADC*X ^' by name: one Mewtwo, 2026-11-18)
        k = next((h for h in have if h[1] == cp and squash(h[0]) == squash(name)), None) or \
            next((h for h in have if h[1] == cp and bare(h[0]) == bare(name)), None)
        if k:
            have.remove(k)
            continue
        one = known_copy(q, p, name, cp) if cp else None
        if one:
            c.copies.append(one)
            known += 1
            continue
        one = name_copy(c, q, p, name, cp)
        if one:
            c.copies.append(one)
            named += 1
            continue
        todo.append((name, cp))
    todo = [t for t in todo if c.beats(q, t[1], smax=iv_smax(t[0]))]  # (Team Potential: its IV name caps its IV sum)
    log(f"  {len(tiles)} tiles: {known} known in pokedb, {named} by their IV name and CP, {len(todo)} to open")
    if todo:
        if to_top:
            to_top()
        open_tiles(c, q, p, todo, past)


def none(c, q):
    """pile q's search found nothing: done, unless it has pre-evolutions to look for by IV name"""
    c.walk[q].update(none=True, cp_done=True, end=not c.piles[q].get("kin"))


def empty_before(c, who, cmd):
    """the piles still to do that were empty the last time this account's count looked (the newest runs' copies.json:
    walk's "none")"""
    import glob
    kind = "maxteam" if "maxteam" in cmd else "raidteam"
    last = {}
    for p in sorted(glob.glob(os.path.join(RUNS, f"*-{kind}", "copies.json")), reverse=True)[:8]:
        try:
            j = json.load(open(p))
        except (OSError, ValueError):
            continue
        if j.get("trainer") == who:
            for q, w in j.get("walk", {}).items():
                if w.get("none") or w.get("cp_done") or w.get("top_cp"):
                    last.setdefault(q, bool(w.get("none")))
    return [q for q in c.walk if last.get(q) and not c.walk[q]["end"] and not c.walk[q].get("cp_done")]


def search_dexes(q):
    """the dex numbers a search starts with: 4-6,9&shadow -> [4, 5, 6, 9]"""
    return [d for x in q.split("&")[0].split(",") for a, _, b in [x.partition("-")] for d in range(int(a), int(b or a) + 1)]


def group_empty(qs, what):
    """-> which of these searches find something, many at a time: the ones that differ only in their dex numbers go
    in one search (`3,6,9&shadow`), halved while it finds some (tagsheet.group_hits). 0 found costs one search for
    all of them (2026-12-10: 194 empty piles took 26 minutes one at a time, and none of them was ever found later)"""
    import tagsheet
    groups = {}
    for q in qs:
        groups.setdefault(q.split("&", 1)[1], []).append(q)
    log(f"{len(qs)} {what}: {len(groups)} grouped searches")
    n, hits = tagsheet.counter({}, edit=True), []
    for terms, g in groups.items():
        for i in range(0, len(g), 120):  # (120 searches: about 600 characters of the 1,000 a search holds)
            part = [(q, search_dexes(q)) for q in g[i:i + 120]]
            hits += tagsheet.group_hits(part, "", terms, n, [0, len(part)])
    return hits


def weak_before(c, who):
    """[(pile, its top CP, its bar)]: the piles this account's last whole count found too weak: its best copy under
    the CP that could make some Team Available, and no Team Potential even for a 15/15/15. Not a pile that evolves
    into another one's (shadow Scyther is Scizor's Team Potential): its own CP pass finds those with no IV name"""
    import glob
    if c.limit or not hasattr(c, "goes"):  # (maxteam.py's count has no bars)
        return []
    for path in sorted(glob.glob(os.path.join(RUNS, "*-raidteam", "teams.json")), reverse=True):
        try:
            t, j = json.load(open(path)), json.load(open(os.path.join(os.path.dirname(path), "copies.json")))
        except (OSError, ValueError):
            continue
        if t.get("trainer") == who and not t.get("limit"):
            break
    else:
        return []
    out = []
    for q, w in c.walk.items():
        top_cp, p = j["walk"].get(q, {}).get("top_cp"), c.piles[q]
        if w["end"] or w.get("cp_done") or not top_cp or any(c.goes[(x, p["shadow"])] - {q} for x in p["sids"]):
            continue
        keys = [f"{x}{'|shadow' if p['shadow'] else ''}" for x in p["sids"]]
        bars = [t["bars"].get(k) for k in keys]
        if None not in bars and top_cp < min(bars) and all(t["bars50"].get(k, 0) is None for k in keys):
            out.append((q, top_cp, min(bars)))
    return out


def group_weak(c, weak):
    """search weak_before's piles many at a time for a copy with a CP that could matter now (`3,6,9&shadow&cp1700-`).
    One CP serves a group: over each pile's top CP of last time, and no higher than any one's bar. A pile with none
    skips its CP pass, its top CP known to be under that one: cmd_count asks the final teams again (weak)"""
    import tagsheet
    groups = {}
    for q, top_cp, bar in sorted(weak, key=lambda x: x[2]):
        gs = groups.setdefault(q.split("&", 1)[1], [])
        g = next((g for g in gs if top_cp < g[0] and len(g[1]) < 120), None)  # (g[0]: its lowest bar, this one's or lower)
        if g:
            g[1].append(q)
        else:
            gs.append((bar, [q]))
    log(f"{len(weak)} piles were too weak last time: {sum(map(len, groups.values()))} grouped searches")
    n, skipped, hits = tagsheet.counter({}, edit=True), 0, []
    for terms, gs in groups.items():
        for cp, g in gs:
            got = tagsheet.group_hits([(q, search_dexes(q)) for q in g], "", f"{terms}&cp{cp}-", n, [0, len(g)])
            hits += got
            for q in set(g) - set(got):
                c.walk[q].update(top_cp=cp - 1, cp_done=True, weak=True)
                skipped += 1
    log(f"  {skipped} still too weak. Stronger now: {', '.join(hits) or 'none'}")


def cp_pass(c, q):
    """pile q's top 6 by CP (and ties): the list sorted by CP, highest first. Its first screen holds them"""
    w = c.walk[q]
    if not c.beats(q, None):
        log(f"{q}: no copy of it could beat any boss's 6th")
        w["end"] = True
        return
    ts = sorted_tiles(c, q)
    if not ts:
        log(f"{q}: none")
        none(c, q)
        return
    w["top_cp"] = max((cp for _, cp in ts[:3] if cp), default=None)  # the top row's best: one misread low can't hide it
    hi = top(ts, lambda t: t[1])
    log(f"{q}: top {len(hi)} by CP, CP{hi[0][1]} to CP{hi[-1][1]}")
    low = min(cp for _, cp in hi)
    take(c, q, c.piles[q], hi, past=lambda n, cp: cp is not None and cp < low)
    w["cp_done"] = True


def name_pass(c, q, named):
    """pile q's top 6 by IV% (and ties), from its /ivc names: the list sorted by Name, where they come first.
    named: the list is sorted by Name already. -> named"""
    import base, search
    from tagsheet import search_exact
    w, p = c.walk[q], family(c.piles[q])
    q_ = p.get("family", q)  # what's typed
    if not w.get("none") and not c.beats(q, w.get("top_cp")):
        log(f"{q}: no copy at its top CP{w.get('top_cp')} could beat any boss's 6th: no IV names needed")
        w["end"] = True
        return named
    if named:
        ts, _ = search.run_search(q_, iv_only=True, edit=True)
    else:
        search_exact(q_, edit=True)
        path, texts, bounds = search.sort_by_name(base.look()[3])
        ts, _ = search.read_results(q_, path, texts, bounds, iv_only=True)
        named = True
    hi = top(ts, lambda t: iv_pct(t[0]))
    if not hi:
        log(f"{q_}: no IV names")
        w["end"] = True
        return named
    log(f"{q_}: top {len(hi)} by IV name, {max(iv_pct(n) for n, _ in hi)}% down to {min(iv_pct(n) for n, _ in hi)}%")
    plain = [0]

    def past(n, cp):  # past the IV names: 3 plain names in a row (one misread IV name isn't the end)
        plain[0] = plain[0] + 1 if iv_pct(n) is None else 0
        return plain[0] >= 3
    take(c, q, p, hi, past, to_top=lambda: search_exact(q_))  # back to the list's top (a search keeps its sort)
    w["end"] = True
    return named


def read_copy(c, q, p, info, texts, name, tile_cp):
    """the opened page -> a copy dict, or None (not this pile's, or nothing fits its CP and HP)"""
    import base, powerup, pokedb
    if base.is_shadow(texts) != p["shadow"]:
        raise Skip(f"{'not ' if p['shadow'] else ''}a shadow, but in the {q} search")
    cp, hp = info["cp"] or tile_cp, info["hp"]
    _, lvs = powerup.cost_levels(texts, cp)
    got = fits(p["sids"], cp, hp, lvs or None)
    if not got and lvs:
        got = fits(p["sids"], cp, hp)  # a cost misread: CP and HP alone
    if not got:
        raise Skip(f"no level and IVs give CP{cp} {hp} HP")
    kg, m = (base.OPENED.get("who") or (None,) * 4)[2:]
    known = [r for r in pokedb.find(cp=cp, hp=hp)
             if r.get("atk") is not None and base.same_pokemon((cp, hp, kg, m), (r["cp"], r["hp"], r["kg"], r["m"]))]
    if len(known) == 1:
        sure = [f for f in got if f[2] == (known[0]["atk"], known[0]["def"], known[0]["sta"])]
        got = sure or got
    if len({f[2] for f in got}) > 1 and c.could_help(q, got):
        try:
            base.open_appraisal()
            ivs, raws = base.appraise()
            ivs = base.exact_ivs(sorted({s for s, *_ in got}), cp, hp, ivs, raws)
            got = [f for f in got if f[2] == tuple(ivs)] or got
        except Skip as e:
            log(f"  appraisal: {e}: its best fit counts")
    if len({f[2] for f in got}) == 1 and got[0][2] in (ivc.read_name(name, p["shadow"]) or ()):
        base.learn_ivs(sorted({s for s, *_ in got}), cp, hp, got[0][2])  # sure IVs its name agrees with: pokedb
        # learns them, so the next count needn't open it (a misread cost can pin a wrong level: the name checks it.
        # An appraisal teaches pokedb itself)
    return {"q": q, "name": name, "tile_cp": tile_cp, "cp": cp, "hp": hp, "kg": kg, "m": m, "fits": got,
            "ivs_sure": len({f[2] for f in got}) == 1}


def cmd_count(c, resume, out_dir, piles=None, cmd="raidteam.py count"):
    """count c's piles (default piles_in_order: best first) on the signed-in account -> who. maxteam.py counts its own
    piles with it: c needs piles, walk, copies, sorted, limit, beats, could_help, state and load"""
    import home, search
    home.start()  # opens the phone and takes its lock, as every script does
    who = home.trainer()
    if resume:
        j = json.load(open(resume))
        if j["trainer"] != who:
            raise Stop(f"{resume} is {j['trainer']}'s count, but {who} is signed in")
        c.load(j)
        log(f"carrying on: {len(c.copies)} copies opened before")
    search.to_search_list()  # (trainer() can end on the map)
    path = os.path.join(out_dir, "copies.json")
    log(f"stopped? carry on with: {cmd} {path}" + (f" --limit {c.limit}" if c.limit else ""))
    piles = piles_in_order(c) if piles is None else piles
    log(f"{len(piles)} piles: each one's top {TEAM} by CP, then its top {TEAM} by IV name")
    was = empty_before(c, who, cmd)
    if was:
        hits = set(group_empty(was, "piles were empty last time"))
        for q in was:
            if q not in hits:
                none(c, q)
        log(f"  {len(hits)} of them found something: {', '.join(sorted(hits)) or 'none'}")
        write_json(path, c.state(who), indent=0)
    weak = weak_before(c, who)
    if weak:
        group_weak(c, weak)
        write_json(path, c.state(who), indent=0)

    def cp_passes():
        for q in piles:
            if not c.walk[q]["end"] and not c.walk[q].get("cp_done"):
                cp_pass(c, q)
                write_json(path, c.state(who), indent=0)
    cp_passes()  # sorted by CP once, for all of them
    again = [q for q in piles if c.walk[q].get("weak") and c.beats(q, c.walk[q]["top_cp"])]
    if again:  # the last count's bars said too weak, today's teams don't (a team got weaker): looked at after all
        log(f"{len(again)} skipped piles could make a team now: {', '.join(again)}")
        for q in again:
            c.walk[q].update(weak=False, cp_done=False)
        cp_passes()
    lone = [q for q in piles if c.walk[q].get("none") and not c.walk[q]["end"]]  # none, but it has pre-evolutions
    if lone:
        c.walk.update({q: {**c.walk[q], "end": True} for q in lone if not c.beats50(q)})
        write_json(path, c.state(who), indent=0)
    named = False
    for q in piles:  # then by Name once
        if not c.walk[q]["end"]:
            named = name_pass(c, q, named)
            write_json(path, c.state(who), indent=0)
    if c.sorted:  # other scripts walk the list as it's sorted: back to Recent, newest first, the game's own
        import base
        search.sort_recent(base.look()[3])
    return who


def report(c, who, out_dir):
    t = c.teams(who)
    write_json(os.path.join(out_dir, "teams.json"), t, indent=1)  # (raidteams.py reads it for the door)
    keep = [x for x in t["copies"] if x["on"]]
    lines = [f"# /raidteam: {who}'s 6 per raid boss: Team Available at today's levels, Team Potential at level 50", "",
             f"Counted {t['counted']}. {len(t['copies'])} copies counted ({sum(not x.get('from') for x in c.copies)} opened), "
             f"{len(keep)} on some team.", "",
             "## On a team", ""]
    for x in sorted(keep, key=lambda x: -len(x["on"])):
        lines.append(f"- {x['name']} CP{x['cp']} ({'/'.join(x['species'])}, level {'/'.join(map(str, x['levels']))}): "
                     f"{len(x['on'])} teams, e.g. {', '.join(x['on'][:4])}")
    lines += ["", "## Every boss", ""]
    for k, team in t["bosses"].items():
        lines.append(f"- {k}: " + ", ".join(f"{e['attacker']} CP{t['copies'][e['copy']]['cp']} ({e['rating']:.1f})"
                                            for e in team) + (f"  [only {len(team)}]" if len(team) < TEAM else ""))
    p = os.path.join(out_dir, "report.md")
    open(p, "w").write("\n".join(lines) + "\n")
    return p, lines


def member_key(x):
    return f"{'/'.join(x['species'])}|{x['shadow']}|{x['cp']}|{x['hp']}|{x['kg']}|{x['m']}"


KEEP_PILES, KEEP_CHARS = 15, 500  # cmd_keep: a search's most piles, and its most characters of dex numbers and CPs
KEEP_WALK = 8  # more results than this: the group is halved first (its CPs also find other piles' Pokémon)


def keep_groups(todo):
    """the team copies, in groups of piles one search can hold -> [(shadow, [pile: its copies])]"""
    piles = {}
    for x in todo:
        # (a tile counted by its name can fit two stages of a family: both numbers)
        dexes = tuple(sorted({pvp.SPECIES[s]["dex"] for s in x["species"]}))
        piles.setdefault((x["shadow"], dexes), []).append(x)
    out = []
    for (shadow, _), xs in sorted(piles.items(), key=lambda t: t[0]):  # (near dex numbers together)
        for k in range(0, len(xs), 60):
            part = xs[k:k + 60]
            g = out[-1][1] if out and out[-1][0] == shadow else None
            if g is not None and len(g) < KEEP_PILES and len(keep_query([*g, part])) <= KEEP_CHARS:
                g.append(part)
            else:
                out.append((shadow, [part]))
    return out


def keep_query(g):
    """a group's dex numbers and CPs: 6,9&cp2186,cp2675"""
    import search
    xs = [x for p in g for x in p]
    dexes = search.dex_ranges(sorted({pvp.SPECIES[s]["dex"] for x in xs for s in x["species"]}))
    cps = ",".join(f"cp{cp}" for cp in sorted({x["cp"] for x in xs}))
    return f"{','.join(dexes)}&{cps}"


def cmd_keep(t, path, limit=None):
    """every copy on a team in teams dict t (from path): a favorite, rules.RAID_OFF off. -> how many made favorites.
    Only the ones that need it are opened: about 15 piles share one search for their CPs with no star, or with a tag
    to take off (`6,9&cp2186,cp2675&#GIV,#IVC,!favorite&!shadow`). On 2026-12-10 opening all 315 took 38 minutes, for
    2 star taps and 1 tag"""
    import base, search, verdict
    from rules import RAID_OFF, OLD_XLX
    from taps import details
    from tagsheet import count_exact, tag_chips, favorite
    done_path = os.path.join(os.path.dirname(path), "kept.json")
    done = set(json.load(open(done_path))) if os.path.exists(done_path) else set()
    todo = [x for x in t["copies"] if x["on"] and x.get("cp") and member_key(x) not in done]
    groups = keep_groups(todo)
    log(f"keep: {len(todo)} copies on a team to be favorites ({len(done)} done before), {len(groups)} groups")
    own = {ui_key(x) for x in verdict.OWN_TAGS}
    # the '!' terms go last: the bar shows a long search's end while it's typed, and its middle never (search_exact)
    needs = ",".join([f"#{x}" for x in RAID_OFF if x != OLD_XLX] + ["!favorite"])
    halves = lambda shadow, g: [(shadow, g[:len(g) // 2]), (shadow, g[len(g) // 2:])]

    def is_it(info, x):
        if not base.same_pokemon(base.who(info), (x["cp"], x["hp"], x["kg"], x["m"])):
            return False
        if x["hp"] is not None:
            return True
        # counted by its /ivc name (no HP, weight or height): the name tells twins apart, and its HP must fit the
        # species (a group's search finds other species at the same CP)
        return (bare(info["name"]) == bare(x["name"]) or search.looks_same(x["name"], info["name"])) and (
            info["hp"] is None or bool(fits(x["species"], x["cp"], info["hp"])))

    search.to_search_list()
    made = unstarred = fine = others = 0
    while groups:
        if limit is not None and made >= limit:
            log(f"--limit {limit} reached")
            break
        shadow, g = groups.pop(0)
        left = [x for p in g for x in p]
        q, shape = keep_query(g), "shadow" if shadow else "!shadow"
        # all of them first: a search typed wrong would find none to fix, and look like all is well
        there = count_exact(f"{q}&{shape}", edit=True)
        if there < len(left) / 2:
            there = count_exact(f"{q}&{shape}")
        if there < len(left) / 2 and len(g) > 1:
            groups[:0] = halves(shadow, g)
            continue
        if there < len(left):
            log(f"  {q}&{shape}: {there} of {len(left)} there: the rest powered up since the count, or gone")
        n = count_exact(f"{q}&{needs}&{shape}", edit=True) if there else 0
        log(f"  {len(g)} piles, {len(left)} copies: {n} Pokémon at their CPs have no star, or a tag to take off")
        if n > KEEP_WALK and len(g) > 1:
            groups[:0] = halves(shadow, g)
            continue
        strangers = 0
        if n:
            # weight and height in the key: twins share name, CP and HP (2 Feraligatr '91 HP HC*' CP2777), and a CP
            # read can fail on all of a pile (Enamorus 'CP1(50'), leaving the name alone. reswipe: a read mid-swipe
            # looks like the last one (dbfill's walk, the same key). CyrillJan, 2026-11-22: 5 team copies missed
            for info, texts, bounds, seen in details(key=lambda i: (*base.who(i), i["name"]), reswipe=True):
                base.OPENED["who"] = base.who(info)  # (the swipe moved here on purpose: the star and tags check this one)
                x = next((x for x in left if is_it(info, x)), None)
                if x is None:
                    strangers += 1
                else:
                    left.remove(x)
                    mine = [c for c in tag_chips(texts) if ui_key(c) in own]
                    if mine:
                        log(f"  {x['name']} CP{x['cp']}: has your tag {', '.join(mine)}: passed over (the door judges it)")
                        done.add(member_key(x))
                    else:
                        try:
                            favorite(info, texts, RAID_OFF)
                            made += 1
                            done.add(member_key(x))
                        except Skip as e:  # (the 'Failed to detect location' banner hid the star, and ended the whole
                            # keep at copy 13 of 356: HashTagAJay, 2026-12-10. Not in kept.json, so a later keep does it)
                            log(f"  {x['name']} CP{x['cp']}: passed over ({e})")
                            unstarred += 1
                    write_json(done_path, sorted(done), indent=0)
                if n == 1 or not left or (limit is not None and made >= limit):
                    break
            base.go("close", "list")
            search.to_search_list()
        if limit is not None and made >= limit:  # (cut short: the rest not looked at yet)
            continue
        others += strangers
        fine += len(left)
        if not strangers and there >= len(left):  # (a stranger could be one of them misread: a rerun looks again)
            done.update(member_key(x) for x in left)
            write_json(done_path, sorted(done), indent=0)
    log(f"keep: {made} made favorites, {fine} needed nothing"
        + (f", {others} others at their CPs left alone" if others else "")
        + (f", {unstarred} passed over: raidteam keep does those" if unstarred else ""))
    return made


def ui_key(s):
    return re.sub(r"[^A-Z]", "", s.upper())


def keep_script(a):
    import base, home, raidteams
    base.new_run_dir(RUNS, suffix="raidkeep")
    home.start()
    who = home.trainer()
    path = a.copies
    if path:
        t = json.load(open(path))
        if t["trainer"] != who:
            raise Stop(f"{path} is {t['trainer']}'s count, but {who} is signed in")
    else:
        t = raidteams.newest(who)[0]
        if t is None:
            raise Stop(f"no whole count for {who} yet: raidteam.py count (no --limit) first")
        path = raidteams.path_of(who)
    cmd_keep(t, path, a.limit)


def same_limit(limit):
    """report's default: the newest copies.json counted with this --limit (a test count doesn't hide the whole one)"""
    import glob
    for p in sorted(glob.glob(os.path.join(HERE, "runs", "*-raidteam", "copies.json")), reverse=True):
        try:
            if json.load(open(p)).get("limit") == limit:
                return p
        except (OSError, ValueError):
            continue
    return None


def script(a):
    import base, ui
    ms = list(roster.load_models())
    c = Count(ms, Rater(), a.limit)
    try:
        if a.cmd == "count":
            base.new_run_dir(RUNS, suffix="raidteam")
            who = cmd_count(c, a.copies, base.RUN_DIR)
            out = base.RUN_DIR
        else:
            path = a.copies or same_limit(a.limit)
            if not path:
                sys.exit(f"no count with --limit {a.limit} yet: raidteam.py count" + (f" --limit {a.limit}" if a.limit else ""))
            j = json.load(open(path))
            if j.get("limit") != a.limit:
                sys.exit(f"{path} counted with --limit {j.get('limit')}: report it with the same")
            c.load(j)
            who, out = j["trainer"], os.path.dirname(path)
        p, lines = report(c, who, out)
        print("\n".join(lines[:8]))
        print(f"report: {p}")
        if a.cmd == "count" and not a.limit:  # a whole count: its team members become favorites, for the bulk taggers
            cmd_keep(c.teams(who), os.path.join(out, "teams.json"))
    finally:
        c.rater.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("count", "report", "keep"))
    ap.add_argument("copies", nargs="?", help="count: carry on from this copies.json. report: which (default newest). "
                                              "keep: this teams.json (default the newest whole count)")
    ap.add_argument("--limit", type=int, help="count, report: only the first N bosses of each pull (a test). "
                                              "keep: at most N copies")
    a = ap.parse_args()
    if a.cmd == "keep":
        import session
        session.main(keep_script, a)
    elif a.cmd == "count":
        import session
        session.main(script, a)
    else:
        script(a)


if __name__ == "__main__":
    main()
