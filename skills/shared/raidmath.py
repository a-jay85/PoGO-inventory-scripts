"""The raid team math for one Pokémon the count (roster/raidteam.py) doesn't have: would it be on its holder's Team
Available today, or Team Potential at level 50? raidteams.on_team asks here instead of saying not sure, however old
the count is (the user, 2027-01-01: ideal raid teams don't change that often).

DialgaDex's own rating (raidteam.Rater) of each level and IVs it can be, against each boss whose list has its species
(or what it evolves into, at level 50), next to the 6th of the count's team there (teams.json "bosses"): over it or tied
is on. A mega also has to beat the team's own mega (one a team). A boss the count doesn't have is passed over.

  bosses(teams, sid, shadow, cp, hp, iv_sum, ivs)   -> the bosses ([]: none), or None: its IVs could go either way
"""
import os, sys

import pvp
from base import Stop, log

HERE = os.path.dirname(os.path.realpath(__file__))
STATE = {}  # "count": the Count (its piles and bosses, no copies), once a run
CACHE = {}  # what was asked -> the answer
NEAR = 0.005 + 1e-6  # teams.json rounds its ratings to 2 places


def count():
    if "count" not in STATE:
        sys.path.append(os.path.join(HERE, "..", "roster"))
        import raidteam, roster
        STATE["count"] = raidteam.Count(list(roster.load_models()), raidteam.Rater())
    return STATE["count"]


def could_be(sid, cp, hp=None, iv_sum=None, ivs=None):
    """[(species, level, ivs)] that give this CP (and HP, IV sum, IVs, when known)"""
    b = pvp.SPECIES[sid]["baseStats"]
    sets = [tuple(ivs)] if ivs else [(a, d, h) for a in range(16) for d in range(16) for h in range(16)
                                     if iv_sum is None or a + d + h == iv_sum]
    return [(sid, lv, v) for v in sets for lv in pvp.LEVELS if pvp.cp(b, v, lv) == cp
            and (hp is None or pvp.hp(b, v, lv) == hp)]


def need(team, mega):
    """the rating that makes this team (teams.json's 6), 0 when it has fewer than 6"""
    six = team[5]["rating"] if len(team) > 5 else 0
    own = max((x["rating"] for x in team if x["attacker"].startswith(("Mega ", "Primal "))), default=0) if mega else 0
    return max(six, own)


def work(teams, sid, shadow, cp, hp, iv_sum, ivs):
    c = count()
    import roster
    fits = could_be(sid, cp, hp, iv_sum, ivs)
    if not fits:
        return None  # (a misread)
    asks = []  # (the boss's name in the count, party, boss, the rating it needs, which fits, the asks)
    for q in sorted(c.goes.get((sid, bool(shadow)), ())):
        for m, b in c.listing(q):
            for b50 in (False, True):
                key = c.boss_key(m, b, b50)
                if key not in teams["bosses"]:
                    continue
                for i in c.entries(m, b, q):
                    if c.counts_as(sid, m.sid[i], b50):
                        asks.append((key, m.data["party"], b, need(teams["bosses"][key], roster.is_mega(m.A[i])),
                                     [(m.A[i], max(lv, pvp.LEVELS[-1]) if b50 else lv, v) for _, lv, v in fits]))
    c.rater.warm([(party, b, xs) for _, party, b, _, xs in asks])
    on = [set() for _ in fits]
    for key, party, b, low, xs in asks:
        for k, r in enumerate(c.rater.rate(party, b, xs)):
            if r and r >= low - NEAR:
                on[k].add(key)
    if all(on):
        return sorted(set.intersection(*on)) or sorted(set.union(*on))
    return None if any(on) else []


def bosses(teams, sid, shadow, cp, hp=None, iv_sum=None, ivs=None):
    k = (teams["trainer"], sid, bool(shadow), cp, hp, iv_sum, tuple(ivs) if ivs else None)
    if k not in CACHE:
        try:
            CACHE[k] = work(teams, sid, shadow, cp, hp, iv_sum, ivs)
        except (Stop, OSError, SystemExit) as e:  # (no node, no counter files)
            log(f"raid team math: {e}")
            CACHE[k] = None
        got = CACHE[k]
        log(f"raid team math: {sid}{' shadow' if shadow else ''} CP{cp}: "
            + ("its IVs could go either way" if got is None else f"on {len(got)} teams" if got else "on no team"))
    return CACHE[k]
