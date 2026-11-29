#!/usr/bin/env python3
"""PokéChespin's Max Battle type rankings (pokechespin.net/dynamax/rankings/types), the source and arbiter of which
Dynamax Pokémon are worth anything (the user, 2026-11-28). Its code is a dependency, never copied: a clone in
~/.config/pogo/pokechespin that `gamedata.py update` pulls, run by Deno through maxrank/rank.ts (locked to its two data
hosts and the two folders it reads, no npm, no writes; page-only imports swapped for the stubs beside it).

  python3 maxrank.py rank     pull the clone, rank again, check it, and write ~/.config/pogo/gamedata/maxrank.json
                              (a bad pull or run keeps the last good file and says so loudly)
  python3 maxrank.py firsts   the first places per type, Ideal and Future

The top (the user, 2026-11-28): first place per type (18) on each of three lists: attackers vs that type, attackers of
that type, defenders vs that type. Ties count for each. Team Ideal is what's out today, Team Future adds upcoming
Gigantamax; first place on either counts. A Gigantamax first place counts for its family's candy only (dmax_short),
never for its plain Dynamax species (the Dynamax form is strictly worse).
Ids: PokéChespin uses PokeBattler's (MACHAMP, URSHIFU_SINGLE_STRIKE_FORM, CENTISKORCH_GIGANTAMAX); sids() maps each to
the game master's. An id that maps to nothing fails the check, so a new one stops the update instead of being lost.

The receiver's team check (gone): a species is gone for an account when its newest whole Dynamax team count
(../roster/maxteam.py) says not even a 100 at level 50 could make that account's Dynamax Team Potential (bars50 None). No count yet: never gone (the
user, 2026-11-28, like the raid teams).
"""
import glob, json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import jsonfile
import pvp

CLONE = os.environ.get("POGO_POKECHESPIN") or os.path.expanduser("~/.config/pogo/pokechespin")
REPO = "https://github.com/CreatorBeastGD/pokechespin.git"
DIR = os.environ.get("POGO_GAMEDATA") or os.path.expanduser("~/.config/pogo/gamedata")
OUT = os.path.join(DIR, "maxrank.json")
WRAP = os.path.join(HERE, "maxrank")
HOSTS = "fight.pokebattler.com,pokemon-go-api.github.io"  # PokeBattler's species and moves, pokemon-go-api's types
TYPES = ("NORMAL", "FIRE", "WATER", "GRASS", "ELECTRIC", "ICE", "FIGHTING", "POISON", "GROUND", "FLYING", "PSYCHIC",
         "BUG", "ROCK", "GHOST", "DRAGON", "DARK", "STEEL", "FAIRY")
LISTS = ("attack_vs", "attack_of", "defend_vs")
TEAMS = ("ideal", "future")
GMAX = "_GIGANTAMAX"
# PokeBattler ids with no game master id of the same name: the forms they stand for
ODD_IDS = {"DARMANITAN": ("DARMANITAN_STANDARD",), "TOXTRICITY": ("TOXTRICITY_AMPED", "TOXTRICITY_LOW_KEY")}
DMAXTEAM_RUNS = os.path.join(HERE, "..", "roster", "runs")  # the Dynamax team count's runs (*-maxteam/teams.json)


def sids(pb):
    """a PokeBattler id -> ([game master ids], Gigantamax or not). [] when nothing matches"""
    gmax = pb.endswith(GMAX)
    base = pb.removesuffix(GMAX)
    if base in ODD_IDS:
        return list(ODD_IDS[base]), gmax
    for x in (base, base.removesuffix("_FORM")):
        s = pvp.to_sid(x)
        if s in pvp.SPECIES:
            return [s], gmax
    return [], gmax


def ranked(d=None):
    """-> {(game master sid, Gigantamax or not): PokeBattler id} for every id on some Team Future list (sids() turned
    round, so rank.ts can score a copy). {} with no ranking yet"""
    d = d or load() or {}
    out = {}
    for t in (d.get("future") or {}).values():
        for k in LISTS:
            for i, _ in t.get(k) or ():
                xs, g = sids(i)
                for x in xs:
                    out.setdefault((x, g), i)
    return out


def deno():
    """the deno to run (Homebrew's, or ~/.deno's)"""
    for p in ("/opt/homebrew/bin/deno", os.path.expanduser("~/.deno/bin/deno"), "/usr/local/bin/deno"):
        if os.path.exists(p):
            return p
    sys.exit("no deno: brew install deno")


def run(copies=None):
    """-> rank.ts's JSON (with "scores" for copies: [{id, pb, level, ivs}]). Raises RuntimeError when it fails"""
    imap = {"imports": {
        "pokechespin/": f"file://{CLONE}/",
        "@/": f"file://{CLONE}/src/",
        "html2canvas/dist/types/css/property-descriptors/float": f"file://{WRAP}/empty_stub.ts",
        f"file://{CLONE}/next.config": f"file://{WRAP}/next_config_stub.ts",
    }}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(imap, f)
    try:
        p = subprocess.run([deno(), "run", "--no-config", "--no-npm", "--no-remote", "--no-prompt", "--sloppy-imports",
                            "--quiet", f"--import-map={f.name}", f"--allow-net={HOSTS}", f"--allow-read={CLONE},{WRAP}",
                            os.path.join(WRAP, "rank.ts")] + (["--score"] if copies is not None else []),
                           input=json.dumps(copies or []), capture_output=True, text=True, timeout=600)
    finally:
        os.remove(f.name)
    if p.returncode:
        raise RuntimeError(f"rank.ts exit {p.returncode}: {p.stderr.strip()[-800:]}")
    return json.loads(p.stdout)


def problems(d):
    """what's wrong with a ranking: [] when it's whole (both teams, 18 types, 3 lists, none empty, every id mapped)"""
    bad = []
    for team in TEAMS:
        for t in TYPES:
            for k in LISTS:
                rows = ((d.get(team) or {}).get(t) or {}).get(k)
                if not rows:
                    bad.append(f"{team} {t} {k}: empty")
    ids = {i for team in TEAMS for t in (d.get(team) or {}).values() for k in LISTS for i, _ in t.get(k, ())}
    bad += [f"{i}: no game master id" for i in sorted(ids) if not sids(i)[0]]
    return bad


def pull():
    """clone or fast-forward PokéChespin -> its commit"""
    if not os.path.isdir(os.path.join(CLONE, ".git")):
        subprocess.run(["git", "clone", "-q", REPO, CLONE], check=True)
    else:
        subprocess.run(["git", "-C", CLONE, "pull", "-q", "--ff-only"], check=True)
    return subprocess.run(["git", "-C", CLONE, "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()


def update():
    """pull and rank again; the new file only when it's whole. -> True when it was written"""
    try:
        sha = pull()
        d = run()
        bad = problems(d)
    except (RuntimeError, subprocess.SubprocessError, ValueError, OSError) as e:
        sha, bad = "?", [str(e)]
    if bad:
        old = jsonfile.read(OUT)
        kept = f"kept the last good one ({old['commit']}, {old['ranked']})" if old else "there's no good one yet"
        print(f"!!! MAXRANK FAILED: PokéChespin {sha} didn't rank right, {kept}:\n  " + "\n  ".join(bad[:20]))
        return False
    d.pop("scores", None)
    d.update(commit=sha, ranked=time.strftime("%Y-%m-%d %H:%M"))
    jsonfile.write(OUT, d)
    print(f"maxrank: PokéChespin {sha}, {len(TYPES)} types -> {OUT}")
    return True


_D = {}


def load():
    """-> maxrank.json, or None when there's none yet"""
    if "d" not in _D:
        _D["d"] = jsonfile.read(OUT)
    return _D["d"]


def firsts(d=None):
    """-> {(sid, gigantamax): ["<team> <TYPE> <list>", ...]}: every first place (ties too), Ideal and Future. {} with
    no ranking yet"""
    d = d or load() or {}
    out = {}
    for team in TEAMS:
        for t, ls in (d.get(team) or {}).items():
            for k in LISTS:
                rows = ls.get(k) or []
                for i, s in rows:
                    if s != rows[0][1]:
                        break
                    xs, g = sids(i)
                    for x in xs:
                        out.setdefault((x, g), []).append(f"{team} {t} {k}")
    return out


_GONE = {}


def gone(who):
    """-> gone(sid): who's newest whole Dynamax team count says no copy of sid, not even a 100 at level 50, could make
    any of who's Dynamax Team Potentials. No count (none written yet), or a species it doesn't have: never gone"""
    if who not in _GONE:
        b50 = {}
        for p in sorted(glob.glob(os.path.join(DMAXTEAM_RUNS, "*-maxteam", "teams.json")), reverse=True):
            t = jsonfile.read(p)
            if t and t.get("trainer") == who and not t.get("limit"):
                b50 = t.get("bars50", {})
                break
        _GONE[who] = lambda sid: sid in b50 and b50[sid] is None
    return _GONE[who]


def tops(who):
    """-> ({plain sid: why} for a real Dynamax one's Reroll, {sid: why} for the can-Dynamax candy rule), both only
    while who (the account a trade sends it to) could still use a copy (gone). The candy one counts a Gigantamax first
    place for its species; the Reroll one never does. Both {} with no ranking yet"""
    g = gone(who)
    reroll, candy = {}, {}
    for (sid, gmax), where in firsts().items():
        if g(sid):
            continue
        why = f"PokéChespin first place: {', '.join(where[:2])}" + (f" (+{len(where) - 2})" if len(where) > 2 else "")
        candy.setdefault(sid, why)
        if not gmax:
            reroll[sid] = why
    return reroll, candy


if __name__ == "__main__":
    if sys.argv[1:] == ["rank"]:
        sys.exit(0 if update() else 1)
    elif sys.argv[1:] == ["firsts"]:
        for (sid, g), where in sorted(firsts().items()):
            print(f"{sid}{' (Gigantamax)' if g else ''}: {', '.join(where)}")
    else:
        sys.exit(__doc__)
