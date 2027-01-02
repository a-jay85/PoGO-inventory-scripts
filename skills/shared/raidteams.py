"""The raid team rule (the user, 2026-11-17): a Pokémon on its holder's own team of 6 against some 4★+ raid boss,
at its real level and IVs (Team Available), or with every copy at level 50 (Team Potential, the user 2026-11-19; the user's names 2026-11-22), is a favorite. The door (verdict.final_tag) and /ivc (sort.decide) both ask on_team()
first. The teams come from the newest whole count (`roster/raidteam.py count`, no --limit) of the signed-in account,
however old: every script that asks logs its age in days once.

A copy is found in the count by species, shadow, kg and m (a power-up changes CP and HP, never those), else by CP
and HP. One the count doesn't have, at or over its pile's bar (the lowest CP that could make some Team Available), was
caught or powered up after the count: raidmath.py does the math for that one against the count's teams, however old (the
user, 2027-01-01), and only IVs that could go either way are still not sure. Under the bar it can still make a Team
Potential if its IV sum is at or over the pile's bars50 (the lowest IV sum that could make some Team Potential): the math
too, and its IV sum unknown counts as over it.
A pre-evolution has a Team Potential bar too (grow50: a 100 Dratini is a Dragonite one evolve away, the user 2026-12-10).
Under both it can't make a team. Nor can one whose stars the count's
search left out (stars: its IV sum that low, its CP that low or lower). Nor can one a counted copy on no team outclasses
(outclassed: as high a level and every IV as high, whatever this one's IVs are).
"""
import glob, os, time

from base import log, read_json

RUNS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "roster", "runs")
_TEAMS = {}  # account -> (teams dict or None, days old)
_PATHS = {}  # account -> its teams.json


def newest(who):
    """-> (teams dict, days since its count) for this account, or (None, None): the newest whole count (no --limit),
    however old. The first ask for an account logs which count it is and how old"""
    if who in _TEAMS:
        return _TEAMS[who]
    got = None, None
    for p in sorted(glob.glob(os.path.join(RUNS, "*-raidteam", "teams.json")), reverse=True):
        t = read_json(p)
        if t is None:
            continue
        if t.get("trainer") == who and not t.get("limit"):
            when = time.mktime(time.strptime(t["counted"], "%Y-%m-%d %H:%M"))
            got = t, (time.time() - when) / 86400
            _PATHS[who] = p
            break
    _TEAMS[who] = got
    if got[0] is None:
        log(f"raid teams: no whole count for {who} yet (raidteam.py count): the raid team rule is off")
    else:
        log(f"raid teams: {who}'s count is {got[1]:.1f} days old ({got[0]['counted']}, "
            f"{sum(bool(c['on']) for c in got[0]['copies'])} on a team)")
    return got


def path_of(who):
    """the teams.json newest(who) read, or None"""
    newest(who)
    return _PATHS.get(who)


def close(a, b, by):
    return a is not None and b is not None and abs(a - b) <= by


def outclassed(sid, cp, iv_sum, copies):
    """some counted copy of the same species (shadow or not) on no team is at least as good as any copy with this CP and
    IV sum could be: as high a level or higher (this one's highest: its 0/0/0 level at this CP) and every IV at least
    min(15, iv_sum), whichever of its IV sets is the true one. A rating only grows with level and IVs, and moves don't
    count (DialgaDex's best moves for every copy), so this one is on no team either. A 29% Dragonite CP2476 under a
    96% CP3813 one that is on none (2026-11-28)"""
    import pvp
    if sid not in pvp.SPECIES:
        return False
    b, low = pvp.SPECIES[sid]["baseStats"], min(15, iv_sum)
    top = max((lv for lv in pvp.LEVELS if pvp.cp(b, (0, 0, 0), lv) <= cp), default=pvp.LEVELS[0])
    return any(c["species"] == [sid] and c["on"] == [] and c.get("levels") and c.get("ivs")
               and min(c["levels"]) >= top and all(min(v) >= low for v in c["ivs"]) for c in copies)


def potential_bars(t):
    """teams dict t's Team Potential bars (species or species|shadow -> the lowest IV sum): the attackers' (bars50; an
    older count has none) and their pre-evolutions' (grow50: a 100 Dratini is a Dragonite one evolve away)"""
    out = dict(t.get("bars50", {}))
    for k, b in t.get("grow50", {}).items():
        out[k] = b if out.get(k) is None else min(b, out[k])
    return out


def on_team(who, sids, shadow, cp, hp, kg=None, m=None, t=None, iv_sum=None, ivs=None, math=None):
    """-> the bosses whose team it's on (a list: [] = on none), or None: not sure. () when there's no count to ask.
    t: the teams dict (default the account's newest). iv_sum: its IV sum, if known: the count's search may have left
    its stars out (stars). ivs: its exact IVs, if known. math: raidmath.bosses, asked for one that could make a team
    (default: it, when the count is the account's newest. False: don't, None instead)"""
    if math is None and t is None:
        from raidmath import bosses as math
    t = t if t is not None else newest(who)[0] if who else None
    if t is None:
        return ()
    b50s = potential_bars(t)
    if not sids or len(sids) != 1:
        return None if sids and any(t["bars"].get(f"{s}{'|shadow' if shadow else ''}") is not None
                                    or b50s.get(f"{s}{'|shadow' if shadow else ''}") is not None for s in sids) else []
    sid = sids[0]
    key = f"{sid}{'|shadow' if shadow else ''}"
    bar, bar50 = t["bars"].get(key), b50s.get(key)
    if bar is None and bar50 is None:  # on no boss list, or no copy of it could make a Team Available or Team Potential
        return []
    mine = [c for c in t["copies"] if sid in c["species"] and bool(c["shadow"]) == bool(shadow)]
    same = [c for c in mine if close(c.get("kg"), kg, 0.015) and close(c.get("m"), m, 0.015)] \
        or [c for c in mine if c["cp"] == cp and hp in (c.get("hp"), None)] \
        or [c for c in mine if c["cp"] == cp and c.get("hp") is None and iv_sum is not None  # counted from its /ivc
            and iv_sum in {sum(v) for v in c.get("ivs") or ()}]  # name, never opened: no HP, so its IV sum too
    if len(same) == 1:
        return list(same[0]["on"])
    if same:  # twins: the same on every team, or not sure
        ons = {tuple(c["on"]) for c in same}
        return list(ons.pop()) if len(ons) == 1 else None
    if cp is None:
        return None
    if iv_sum is not None and any(iv_sum <= smax and (top is None or cp <= top)
                                  for smax, top in t.get("stars", {}).get(key, [])):
        return []
    if iv_sum is not None and outclassed(sid, cp, iv_sum, mine):
        return []
    if bar is not None and cp >= bar:  # could make a Team Available
        return math(t, sid, shadow, cp, hp, iv_sum, ivs) if math else None
    if bar50 is not None and (iv_sum is None or iv_sum >= bar50):  # could make a Team Potential
        return math(t, sid, shadow, cp, hp, iv_sum, ivs) if math else None
    return []
