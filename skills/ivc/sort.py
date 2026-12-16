#!/usr/bin/env python3
"""Rules for /ivc: which IVC Pokémon to keep (favorite + untag) and which to send to the door (its final tag).

  sort.py name <nickname>            -> what the script reads from a nickname (IV sum, purified, size, ...)
  sort.py lines <species_id>         -> its family: lines, spots and the searches each pool uses
  sort.py megas                      -> every species line counted as mega-capable
  sort.py test                       -> run the rule examples

A Pokémon's IV comes from its /ivc nickname (first number = IV%, which gives the exact IV sum).
Pools are everything the user owns in the line, found with in-game searches by dex number, minus Nope-tagged.
Spots: each final evolution of the family has spots per pool. Fill them best IV first, each Pokémon in one spot
only. One that could become two finals (Eevee, Kirlia) takes whichever has room, so it never counts twice.
Gender decides what it can become (only males make Gallade, only females Froslass; a male Combee makes nothing).
Tyrogue's highest IV decides (the /ivc stat letters: a Hitmonlee, d Hitmonchan, h Hitmontop; a tie keeps each).
Keep if ANY of these passes (ties with the last place keep):
  shadow      a shadow spot: top 5 per final (shadows can't mega)
  not shadow  a non-shadow spot: top N per final (normal, lucky, purified, Dynamax all together)
  purified    a shadow with no shadow spot, whose purified IV (84/96 -> 96) gets a non-shadow spot
  Dynamax     a Dynamax/Gigantamax spot: 3 per final
A lucky one has no spot of its own: it falls out like any other (the user, 2026-11-19).
  gym         top 20 CP or top 20 IV among all of that species (GYM_DEFENDERS; Chansey and Blissey apart).
              IV ties: more of HP and Defense at 15 wins
N = 6 if any species in that final's line can mega evolve (released in GO or not), else 5.
Always keep: on its holder's own raid team (skills/shared/raidteams.py; not in the count but its CP could make one: LEAVE).
Always keep: 98% or 100% (a shadow's own IV, or its purified IV). Armored Mewtwo (no search can split it out).
Strong lines (the user, 2026-11-19): some species in the line (or its mega, or a shadow of it) is on the ideal raid
team (Team Future) against a boss like a 4-star raid's or higher, released or not: DialgaDex's #1 mega or its #1 other attacker,
legendary and shadow too (roster.ideal_firsts: today, once unreleased Pokémon come out, or once a signature move not in
GO yet does). Forms split: Galarian Zapdos is strong, Zapdos isn't. Also strong: gym defenders, COLLECT. A legendary,
mythical or Ultra Beast line is strong only that way.
Weak lines: 1 spot per weak final (ties keep), lucky or not; shadows 1 and Dynamax 1 per weak final too (the
user, 2026-11-19: the top IV, its 98% and 100% always; 2026-11-25: per final, so Galarian Slowpoke keeps one for
Slowbro and one for Slowking); an Elite TM name (*) keeps.
  meta-overrides.txt can mark a species strong or weak by hand.
COLLECT lines (Vivillon patterns): a DOOR becomes LEAVE so the user picks.
Fails: XXL in the name (or a ^ with no xxs badge read) -> leave for the user. Otherwise -> DOOR. No IV and no size
(FP*, *) -> DOOR. An xxs one is ranked like any other (its name shows its IV: '73 ad xxs'), and a keep keeps it as
it is, never evolved. Its DOOR is xxs.py's instead of the door's: evolve along its line for a Pokédex size record,
then Evo, GIV or Transfer. An xxs name with no IV in it ('xxs', named before 2026-11-27) -> LEAVE, until the names
pass names it again.

DialgaDex counters (../roster/dialgadex-counters-[future-|sig-][pp2-]<date>.json) come from ../roster/pull.mjs.
"""
import difflib, json, os, re, sys
from collections import Counter, namedtuple
from functools import lru_cache

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
sys.path.insert(0, os.path.join(HERE, "..", "dex"))
sys.path.insert(0, HERE)
import dex
import pvp
from pvp import REGIONS, is_gym, is_mega, base_name, region, kin_parent, evolutions, search
from ui import tile_name as clean_name
from ivc import GYM_DEFENDERS, make_name, iv_pct
from rules import ALWAYS_KEEP

TOP, TOP_MEGA, TOP_DMAX, TOP_GYM_CP, TOP_GYM_IV = 5, 6, 3, 20, 20
ALWAYS = ALWAYS_KEEP  # 98% and 100% always keep
COLLECT = {"SCATTERBUG_ARCHIPELAGO", "SPEWPA_ARCHIPELAGO", "VIVILLON_ARCHIPELAGO"}  # pattern collections: the user picks by hand
OWN_FORM = {"MEWTWO_A"}  # a form the searches can't split from the rest of its dex number

# Megas not in PvPoke's game data yet (Legends: Z-A + Mega Dimension, checked 2026-10-07 on game8 and
# hundo-hunter). The game data's own *_MEGA / *_PRIMAL entries are added on top.
MEGA_EXTRA = """meganium typhlosion feraligatr emboar clefable starmie skarmory chesnaught delphox greninja hawlucha
dragalge barbaracle pyroar scolipede excadrill chandelure eelektross scrafty froslass drampa zygarde floette
raichu chimecho absol staraptor garchomp lucario golurk meowstic crabominable golisopod magearna scovillain
glimmora tatsugiri baxcalibur heatran darkrai zeraora""".split()

NO_REGION = "&".join("!" + r for r in REGIONS.values())

from ui import alnum
GM = pvp.GM
BY_ID = {p["speciesId"]: p for p in GM["pokemon"]}
SPECIES = pvp.PLAIN


# ---------- nicknames ----------

Name = namedtuple("Name", "iv purified size pvp")  # IV sums (0-45) or None


def iv_sum(p):
    s = round(p * 45 / 100)
    return s if 0 <= s <= 45 and iv_pct(s) == p else None


def parse_name(name):
    """what a nickname says. IV-less names (FP*, xxs) give iv=None. Pvp names and species names count as nothing."""
    n = clean_name(name)
    pvpname = bool(re.match(r"P\S?p(?=[ LGU+]|$)", n))
    size = bool(re.search(r"xx[sl]|\^", n, re.I))
    m = re.match(r"(\d{1,3})(?:\s*/\s*(\d{1,3}))?", n)
    iv = iv_sum(int(m.group(1))) if m else None
    pur = iv_sum(int(m.group(2))) if m and m.group(2) else None
    return Name(iv, pur, size, pvpname)


def value(name, shadow):
    """the IV sum that ranks: a shadow's own IV; a purified one (name like 87/96, not shadow any more) uses the 2nd"""
    p = parse_name(name)
    if p.iv is None:
        return None
    return p.iv if shadow or p.purified is None else p.purified


# ---------- lines ----------

# a final that only one gender can become (or a form only one gender has). The game data doesn't say.
GENDER = {"GALLADE_NORMAL": "male", "FROSLASS_NORMAL": "female", "VESPIQUEN_NORMAL": "female", "SALAZZLE_NORMAL": "female",
          "WORMADAM_PLANT": "female", "WORMADAM_SANDY": "female", "WORMADAM_TRASH": "female", "MOTHIM_NORMAL": "male",
          "MEOWSTIC_NORMAL": "male", "MEOWSTIC_FEMALE": "female", "OINKOLOGNE_NORMAL": "male", "OINKOLOGNE_FEMALE": "female",
          "basculegion_male": "male", "basculegion_female": "female",
          "INDEEDEE_MALE": "male", "INDEEDEE_FEMALE": "female"}
POOLS = ("plain", "shadow", "dmax")


def kids(sid):
    return [k for k in evolutions(sid) if k in pvp.PLAIN]


def lines_of(sid):
    """every evolution path (first stage -> a final) through this species. Branches are separate lines,
    pre-evolutions count toward each; regional forms are their own species ids so they split naturally. Up goes by
    candy family (Hisuian Typhlosion: Cyndaquil, Quilava), down by what each can evolve into."""
    up = [sid]
    while kin_parent(up[0]):
        up.insert(0, kin_parent(up[0]))

    def down(s):
        ks = kids(s)
        return [[s]] if not ks else [[s] + rest for k in ks for rest in down(k)]

    return [tuple(up[:-1] + path) for path in down(sid)]


@lru_cache(None)
def family(sid):
    """every line that shares a Pokémon with this species' lines (Gallade -> the Gallade and Gardevoir lines)"""
    out, todo = [], list(lines_of(sid))
    while todo:
        line = todo.pop(0)
        if line not in out:
            out.append(line)
            todo += [l for s in line for l in lines_of(s)]
    return tuple(out)


def finals(sid):
    ks = kids(sid)
    return [sid] if not ks else list(dict.fromkeys(f for k in ks for f in finals(k)))


def gender_term(sid):
    """'male'/'female' when the search must split this species from another form with the same dex number"""
    g = GENDER.get(sid)
    if g and any(SPECIES[o]["dex"] == SPECIES[sid]["dex"] and GENDER.get(o) != g for o in SPECIES if o != sid):
        return g
    return None


def with_gender(q, g):
    """the gender goes right after the dex numbers: '280,281&!shadow' -> '280,281&male&!shadow'"""
    if not g:
        return q
    d, _, rest = q.partition("&")
    return f"{d}&{g}" + (f"&{rest}" if rest else "")


def slot(f):
    """a final's id. Forms no search can split (Wormadam cloaks, Urshifu styles) share one."""
    return with_gender(search(f, "plain"), gender_term(f))


def reach(sid, g):
    """the finals this species can still become, for gender g (None: either)"""
    if not kids(sid):
        return frozenset([slot(sid)])
    return frozenset(slot(f) for f in finals(sid) if g is None or GENDER.get(f) in (None, g))


def by_iv(sid, name, r, shadow=False):
    """r cut down to the finals this one's IVs allow, as its name's stat letters tell (Tyrogue: the highest IV
    picks; a tie keeps each tied one). No letters (all three tie), or a purified name (its letters are from
    before purifying): r as it is, the safe side."""
    if sid not in pvp.IV_BRANCH:
        return r
    m = re.match(r"\d{1,3}" + (r"(?:/\d{1,3})?" if shadow else "") + r"\s*([HAD]{1,2}|[had]{1,2})(?=[\s*^]|$)",
                 clean_name(name))
    if not m or m.group(1).upper() not in ("H", "A", "D", "HA", "HD", "AD"):  # /ivc writes them in H A D order
        return r
    high = tuple(int(x in m.group(1).lower()) for x in "adh")  # stand-in IVs: 1 on each highest stat
    return r & frozenset(slot(f) for f in pvp.tops(sid, high)) or r


def genders(sid):
    """[None], or ['male', 'female'] when the two genders can become different things (Kirlia, Snorunt, Combee)"""
    return ["male", "female"] if reach(sid, "male") != reach(sid, "female") else [None]


@lru_cache(None)
def groups(sid, pool):
    """the searches for this species' whole family in one pool -> ((search, finals it can become, species), ...).
    Pokémon in one search can all become the same finals, so a search never mixes Eevee with Vaporeon,
    or a male Kirlia with a female one."""
    out = {}
    for line in family(sid):
        for s in line:
            for g in genders(s):
                d = str(SPECIES[s]["dex"])
                q = with_gender(search(s, pool), g or gender_term(s))
                key = (q[len(d):], reach(s, g))
                if s not in out.setdefault(key, []):
                    out[key].append(s)
    return tuple((",".join(dict.fromkeys(str(SPECIES[s]["dex"]) for s in ss)) + rest, r, tuple(ss))
                 for (rest, r), ss in out.items())


MEGA = {s for s in BY_ID if is_mega(s)}
MEGA_BASES = {BY_ID[s]["speciesName"].split(" (")[0].lower() for s in MEGA} | set(MEGA_EXTRA)


def can_mega(sid):
    return base_name(sid) in MEGA_BASES and region(sid) is None  # Mega Raichu is Kanto Raichu, not Alolan


def top_n(line):
    return TOP_MEGA if any(can_mega(s) for s in line) else TOP


# ---------- strong lines (DialgaDex) ----------

def load_meta():
    """the hand overrides (meta-overrides.txt: 'strong <sid>' or 'weak <sid>')"""
    over = {}
    path = os.path.join(HERE, "meta-overrides.txt")
    if os.path.exists(path):
        for row in open(path):
            w = row.split("#")[0].split()
            if len(w) == 2 and w[0] in ("strong", "weak"):
                over[pvp.to_sid(w[1])] = w[0] == "strong"
    return over


META_OVER = load_meta()


@lru_cache(None)
def raid_firsts(megas=True):
    """{sid: [bosses]}: the species on the ideal raid team against some boss like a 4-star raid's or higher
    (roster.ideal_firsts, the user 2026-11-19). A mega or a shadow counts as its species (megas=False: a mega doesn't)"""
    sys.path.append(os.path.join(HERE, "..", "roster"))
    import roster
    return {s: bs for s, bs in roster.ideal_firsts(megas=megas).items() if s in SPECIES}


def strong(line, megas=True):
    """-> (strong?, why). Strong: some species in the line is a raid_firsts one (the user, 2026-11-19). Also strong:
    gym defenders, pattern collections, and meta-overrides.txt's strong ones. megas=False: on the ideal team only as
    its mega doesn't count (CyrillJan's Reroll: one 100 of a mega is enough, the user 2026-11-20)"""
    for s in line:
        if s in META_OVER:
            return META_OVER[s], f"{s} marked {'strong' if META_OVER[s] else 'weak'} by hand"
    for s in line:
        if s in GYM_DEFENDERS:
            return True, f"{s} is a gym defender"
        if any(s.startswith(c) for c in COLLECT):
            return True, "pattern collection"
    firsts = raid_firsts(megas)
    for s in line:
        if s in firsts:
            bs = firsts[s]
            return True, f"{s} on the ideal team vs {', '.join(bs[:3])}" + (f" +{len(bs) - 3}" if len(bs) > 3 else "")
    return False, "no one in the line is on the ideal team against a 4-star raid boss or higher"


# ---------- which species it is ----------

def identify(candy, type_words, cp, hp, iv):
    """renamed Pokémon: candidates from the candy's family, then the type line, then which ones CP and HP fit
    with that IV sum. -> list of species ids (one if sure)."""
    letters = alnum  # OCR drops ' - and é: 'FARFETCHD', 'HOOH', 'FLABB'
    candy = letters(candy or "")
    fam = lambda s: (SPECIES[s].get("family") or {}).get("id") or "solo " + base_name(s)  # legendaries: no family
    names = {letters(base_name(s)) for s in SPECIES}
    if candy not in names:  # 'flabebe' read without its é's: the nearest name
        candy = next(iter(difflib.get_close_matches(candy, names, 1, 0.8)), candy)
    fams = {fam(s) for s in SPECIES if letters(base_name(s)) == candy}
    cands = [s for s in SPECIES if fam(s) in fams]
    typed = [s for s in cands if all(t.upper() in type_words for t in SPECIES[s]["types"] if t != "none")]
    if typed:
        most = max(sum(t.upper() in type_words for t in SPECIES[s]["types"]) for s in typed)
        cands = [s for s in typed if sum(t.upper() in type_words for t in SPECIES[s]["types"]) == most]
    if iv is None:
        return cands
    fit = []
    for s in cands:
        if any(sum(v) == iv for *_, v in pvp.combos([s], cp, hp)):
            fit.append(s)
    if len(fit) > 1:  # forms with the same stats (Oricorio, costumes) share a dex number: any will do
        if len({(SPECIES[s]["dex"], region(s)) for s in fit}) == 1:
            fit = fit[:1]
    return fit


# ---------- the decision ----------

def beaten(mine, others, n):
    """keep when fewer than n others are strictly better (so a tie with last place keeps)"""
    better = sorted((o for o in others if o[0] > mine), reverse=True)
    return len(better) < n, better


def pool_values(entries, shadow):
    """(value, name, cp) for every tile in a search that has an IV name.
    One tile read two ways while scrolling ('98 HD MM*X' and '98 HDMM*X', same CP) is one Pokémon:
    keep the spelling seen most. The exact same name twice is two tiles seen side by side."""
    counts = Counter(map(tuple, entries))
    best = {}
    for (name, cp), k in counts.items():
        key = (alnum(name), cp)
        if cp and (key not in best or k > counts[best[key]]):
            best[key] = (name, cp)
    entries = [e for e in map(tuple, entries) if not e[1] or best[(alnum(e[0]), e[1])] == e]
    out = []
    for name, cp in entries:
        v = value(name, shadow)
        if v is not None and not parse_name(name).pvp:
            out.append((v, name, cp))
    return out


def without_me(vals, mine, cp):
    """the member shows up in its own pool: take one matching tile out (same value and CP)"""
    vals = list(vals)
    for i, (v, _, c) in enumerate(vals):
        if v == mine and c == cp:
            return vals[:i] + vals[i + 1:], True
    for i, (v, _, c) in enumerate(vals):  # a top-row tile whose CP was hidden reads as CP 0
        if v == mine and c == 0:
            return vals[:i] + vals[i + 1:], True
    return vals, False


def pct(v):
    return f"{iv_pct(v)}%"


def final_name(f):
    return base_name(f).title() + (f" ({region(f)})" if region(f) else "") + (f" {GENDER[f]}" if gender_term(f) else "")


@lru_cache(None)
def weak_slots(sid):
    """the finals of this species' family whose every line is weak: they get 1 spot each"""
    big = {}
    for line in family(sid):
        big[slot(line[-1])] = big.get(slot(line[-1]), False) or strong(line)[0]
    return frozenset(k for k, b in big.items() if not b)


def spots(sid, pool):
    """final -> (how many of them to keep, its name, weak-line note) for this species' family. A strong final has
    top N; a weak one keeps its top IV (the user, 2026-11-19), 1 spot per weak final (the user, 2026-11-25)"""
    out = {}
    for line in family(sid):
        f = line[-1]
        if slot(f) in weak_slots(sid):
            out.setdefault(slot(f), (1, final_name(f), f" (weak line, best: {strong(line)[1]})"))
            continue
        n = {"plain": top_n(line), "shadow": TOP, "dmax": TOP_DMAX}[pool]  # shadows can't mega: top 5
        old = out.get(slot(f))
        if not old or n > old[0]:
            out[slot(f)] = (n, final_name(f), "")
    return out


def fill(order, caps):
    """order: finals each Pokémon can become, best first. Each takes a spot if everyone placed so far can still
    be fitted (one that can become two finals moves to make room). -> (placed?, final -> indexes in its spots)"""
    held = {k: [] for k in caps}

    def place(i, seen):
        for k in order[i]:
            if k in seen or not caps.get(k):
                continue
            seen.add(k)
            if len(held[k]) < caps[k]:
                held[k].append(i)
                return True
            for j in list(held[k]):
                if place(j, seen):
                    held[k].remove(j)
                    held[k].append(i)
                    return True
        return False

    return [place(i, set()) for i in range(len(order))], held


def fits(others, caps, mine, my_reach):
    """others: (value, finals it can become, tile). Fill each final's spots best first, each Pokémon in one spot
    only; one that can become two finals goes wherever there's room (spare males fill Gardevoir spots).
    Ties with me go after me. -> (did I get a spot, final I got or None, final -> tiles in its spots)"""
    ahead = sorted((o for o in others if o[0] > mine), key=lambda o: -o[0])
    tiles = [(v, t) for v, _, t in ahead] + [(mine, None)]
    ok, held = fill([r for _, r, _ in ahead] + [my_reach], caps)
    me = len(tiles) - 1
    got = next((k for k, ii in held.items() if me in ii), None)
    return ok[me], got, {k: sorted((tiles[i] for i in ii if tiles[i][1]), key=lambda x: -x[0]) for k, ii in held.items()}


def spotless_shadows(sid, results, me):
    """the family's other shadows that get no shadow spot, at their purified IV (84/96 -> 96): they could be
    purified too, so a shadow kept for its purified IV competes with them"""
    items, _ = pool_items(sid, "shadow", results, True, me)
    items = sorted(items, key=lambda o: -o[0])
    caps = {k: c[0] for k, c in spots(sid, "shadow").items()}
    ok, _ = fill([r for _, r, _ in items], caps)
    return [(parse_name(t[0]).purified, r, t) for (v, r, t), got in zip(items, ok)
            if not got and parse_name(t[0]).purified is not None]


def pool_items(sid, pool, results, shadow, me=None):
    """every tile in the family's searches for one pool as (value, finals, (name, cp)).
    me = (value, cp): take my own tile out (from the first search of my species that has it). -> (items, found)"""
    items, found = [], me is None
    for q, r, ss in groups(sid, pool):
        vals = pool_values(results[q], shadow)
        if not found and sid in ss:
            vals, found = without_me(vals, *me)
        items += [(v, by_iv(ss[0], n, r, shadow) if len(ss) == 1 else r, (n, c)) for v, n, c in vals]
    return items, found


def my_reach(m, mine, results, pool):
    """the finals this member can become. A gender split shows in which search its tile turns up;
    not found in one of them: either (the safe side, it keeps more)."""
    sid = m["species"]
    gs = [(q, r) for q, r, ss in groups(sid, pool) if sid in ss]
    if len(gs) > 1:
        seen = [r for q, r in gs if without_me(pool_values(results[q], m["shadow"]), mine, m["cp"])[1]]
        if len(seen) == 1:
            return seen[0]
    return frozenset().union(*(r for _, r in gs))


def judge_pool(m, results, pool, what, mine, r, me_in_pool=True, extra=()):
    """-> (keep?, reason, notes)"""
    sid = m["species"]
    caps = spots(sid, pool)
    shadow = m["shadow"] and pool == "shadow"
    items, found = pool_items(sid, pool, results, shadow, (mine, m["cp"]) if me_in_pool else None)
    items = items + list(extra)
    ok, got, held = fits(items, {k: c[0] for k, c in caps.items()}, mine, r)
    total = f"{len(items) + 1} in the {' / '.join(dict.fromkeys(c[1] for c in caps.values()))} family"
    notes = [] if found else [f"not seen in its own {what} search"]
    if ok:
        n, name, weak = caps[got]
        also = [caps[k][1] for k in r if k != got and caps.get(k)]
        return True, f"{what}: {pct(mine)} gets a top {n} {name} spot{weak}, of {total}" + \
            (f" (could also be {', '.join(also)})" if also else ""), notes
    full = []
    for k in r:
        if not caps.get(k):
            continue
        n, name, weak = caps[k]
        full.append(f"{name} top {n}{weak} full: " + ", ".join(f"{t[0]!r} CP{t[1]}" for _, t in held[k][:3]) +
                    (" ..." if len(held[k]) > 3 else ""))
    return False, f"{what}: no spot, of {total}. " + ("; ".join(full) or "nothing it can become"), notes

def hd(name):
    """how many of HP and Defense an /ivc name marks 15 (its capitals, '96 HD' -> 2, '96HA' -> 1; older names spell
    them out, '98 ATK DEF' -> 1). A gym defender's IV tie goes to the one with more: HP and Defense matter more than
    Attack there"""
    got = re.match(r"\d{1,3}(?:\s*/\s*\d{1,3})?\s*((?:(?:HP|ATK|DEF)\b\s*)+|[HAD]*)", clean_name(name))
    if not got:
        return 0
    words = got.group(1).split()
    return sum(w in ("HP", "DEF") for w in words) if words and words[0] in ("HP", "ATK", "DEF") else \
        sum(ch in "HD" for ch in got.group(1))


def gym_keep(m, tiles):
    """the gym defender rule (the user, 2026-10-27): top TOP_GYM_CP by CP or top TOP_GYM_IV by IV, among every
    one of that species in tiles (Chansey and Blissey each get their own). IV ties go to more 15s in HP and Defense;
    still tied, it keeps. A tile with no IV name doesn't count on the IV side (the safe side: more keep).
    tiles: [(name, cp)], its own tile may be among them. -> (KEEP | LEAVE (hidden CPs could go either way) | None,
    [why])"""
    sid = m["species"]
    tiles = list(tiles)
    me = next((i for i, (n, c) in enumerate(tiles) if c == m["cp"]), None)
    if me is None:  # its own tile may be a top-row one with the CP hidden
        me = next((i for i, (n, c) in enumerate(tiles) if c == 0 and n == m["name"]), None)
    if me is not None:
        tiles.pop(me)
    of = f"of {len(tiles) + 1} {base_name(sid).title()}"
    why, unsure = [], False
    cps = [(c, n, c) for n, c in tiles if c]
    hidden = len(tiles) - len(cps)  # CP unreadable: could be above or below
    ok, better = beaten(m["cp"], cps, TOP_GYM_CP)
    if ok and len(better) + hidden < TOP_GYM_CP:
        return "KEEP", [f"gym: CP{m['cp']} is top {TOP_GYM_CP} {of}"]
    if ok:
        unsure = True
        why.append(f"gym: {len(better)} with more CP, {hidden} with the CP hidden")
    else:
        why.append(f"gym: {len(better)} with more CP ({TOP_GYM_CP}th: CP{better[TOP_GYM_CP - 1][0]})")
    mine = value(m["name"], m["shadow"])
    if mine is not None:
        key = (mine, hd(m["name"]))
        ahead = sorted(((v, hd(n)) for v, n, _ in pool_values(tiles, m["shadow"]) if (v, hd(n)) > key), reverse=True)
        if len(ahead) < TOP_GYM_IV:
            return "KEEP", [f"gym: {pct(mine)} ({key[1]} of HP/Defense at 15) gets a top {TOP_GYM_IV} IV spot {of}"]
        why.append(f"gym: {len(ahead)} with more IV ({TOP_GYM_IV}th: {pct(ahead[TOP_GYM_IV - 1][0])})")
    return ("LEAVE" if unsure else None), why


THREE_STAR = 37  # the lowest IV sum the game's 3* finds


def name_known(tiles, records):
    """the tiles of one species, each whose name doesn't say its IVs named by the ones the database has (pokedb.find's
    records of it). The tile proves it's still owned: a record no tile shows is never used. Same name and CP twice:
    only with a record for each. A shadow's record is left out (its name would count as purified here)"""
    key = lambda n, cp: (alnum(n or "").lower(), cp)
    there = Counter(key(n, c) for n, c in tiles if c)
    ivs = {}
    for r in records:
        if None not in (r["atk"], r["def"], r["sta"]) and not (r["flags"] or {}).get("shadow"):
            ivs.setdefault(key(r["nickname"], r["cp"]), []).append((r["atk"], r["def"], r["sta"]))
    out = []
    for n, c in tiles:
        got = ivs.get(key(n, c), ())
        if value(n, False) is None and not parse_name(n).pvp and got and len(got) == there[key(n, c)]:
            n = make_name(got.pop(), False, gym=True)
            there[key(*tiles[len(out)])] -= 1
        out.append((n, c))
    return out


def gym_top20(sid, cp, ivs, shadow, tiles, three_star=0):
    """gym_keep for one whose IVs were read but whose name may not say them (the door). tiles: every one of its species.
    gym_keep leaves a tile with no IV name out of the IV side. With few named, that keeps everything (12 named of 65
    Blissey, 2026-11-04), so here an unnamed one could be ahead of it: True only if it's top 20 even if they all are.
    three_star: how many of its species the game counts at 3* or 4* (their names may not say it). One under 3* is out by
    IV once that many fill the top 20, and only CP is left to ask.
    -> True (top 20) | False | None (can't tell: unnamed ones or hidden CPs could decide it, or no IVs read)"""
    if ivs and not shadow and sum(ivs) < THREE_STAR and three_star >= TOP_GYM_IV:
        verdict, _ = gym_keep({"species": sid, "cp": cp, "name": "", "shadow": shadow}, tiles)
        return {"KEEP": True, "LEAVE": None, None: False}[verdict]
    name = make_name(tuple(ivs), shadow, gym=True) if ivs else None
    m = {"species": sid, "cp": cp, "name": name or "", "shadow": shadow}
    verdict, _ = gym_keep(m, tiles)
    if verdict == "KEEP" and gym_keep(m, [(n if value(n, shadow) is not None else "100", c) for n, c in tiles])[0] == "KEEP":
        return True
    return None if verdict or not name else False


def decide(m, results):
    """m: dict species, cp, name, shadow, lucky, dynamax (raid_team: raidteams.on_team's answer). results: search string -> [(tile name, cp)].
    -> (KEEP | DOOR | LEAVE, [reasons])"""
    p = parse_name(m["name"])
    small = is_xxs(m)
    sized = p.size and not small or m.get("size") == "XXL"  # left for the user. The XXL badge read on the detail
    # screen counts too. A ^ (the size dropped to fit) with no badge read could be either: left too
    why, notes = [], []
    team = m.get("raid_team", ())  # raidteams.on_team, set by the caller: on its holder's own raid team
    if team:
        return "KEEP", [f"on a raid team: {', '.join(team[:3])}{f' and {len(team) - 3} more' if len(team) > 3 else ''}"]
    gym_unsure = team is None  # (a DOOR becomes LEAVE: not sure)
    if team is None:
        why.append("raid team: not in the count, and its CP could make a team")
    sid = m["species"]
    if sid in GYM_DEFENDERS:
        verdict, w = gym_keep(m, results[search(sid, "gym")])
        if verdict == "KEEP":
            return "KEEP", w
        gym_unsure = gym_unsure or verdict == "LEAVE"
        why += w
    mine = value(m["name"], m["shadow"])
    if mine is None:
        return ("LEAVE" if sized or small or gym_unsure else "DOOR"), why + [f"no IV in the name {m['name']!r}"]
    if mine >= ALWAYS:
        return "KEEP", [f"{pct(mine)} always keeps"]
    if m["shadow"] and p.purified is not None and p.purified >= ALWAYS:
        return "KEEP", [f"purifies to {pct(p.purified)}, always keeps"]
    if sid in OWN_FORM:
        return "KEEP", [f"{sid} is its own form"]
    if "*" in m["name"] and not all(strong(line)[0] for line in lines_of(sid)):
        return "KEEP", [f"weak line, but {m['name']!r} has an Elite TM move"]
    main = "shadow" if m["shadow"] else "plain"
    r = my_reach(m, mine, results, main)
    mr = by_iv(sid, m["name"], r, m["shadow"])  # the purified check below keeps r: purifying can make a tie
    if not r:
        why.append(f"a {base_name(sid).title()} that can't evolve into anything (wrong gender): no spot")
    checks = [(main, "shadow" if m["shadow"] else "not shadow")] + ([("dmax", "Dynamax")] if m["dynamax"] else [])
    for pool, what in checks if r else []:
        ok, reason, more = judge_pool(m, results, pool, what, mine, mr)
        notes += more
        if ok:
            return "KEEP", [reason] + notes
        why.append(reason)
    if r and m["shadow"] and p.purified is not None:  # a shadow out of the shadow spots may still fit once purified
        ok, reason, _ = judge_pool(m, results, "plain", f"purified ({pct(p.purified)})", p.purified, r, False,
                                   spotless_shadows(sid, results, (mine, m["cp"])))
        if ok:
            return "KEEP", [reason] + notes
        why.append(reason)
    if not (sized or gym_unsure) and any(s.startswith(c) for line in lines_of(sid) for s in line for c in COLLECT):
        return "LEAVE", ["pattern collection: yours to pick"] + why + notes
    return ("LEAVE" if sized or gym_unsure else "DOOR"), why + notes + (["xxs: xxs.py judges it"] if small else [])


def is_xxs(m):
    """an xxs one: its name says xxs, or the badge read on its detail screen does"""
    return m.get("size") == "XXS" or bool(re.search(r"xxs", m.get("name") or "", re.I)) and m.get("size") != "XXL"


def pick_species(options):
    """one species from the CP/HP guesses. Guesses that share every line (tentacool or tentacruel) sort the same,
    so any of them will do. Gym defenders count CP per species, so those must be exact."""
    if len(options) == 1:
        return options[0]
    if options and not set(options) & GYM_DEFENDERS and \
            all(sorted(lines_of(o)) == sorted(lines_of(options[0])) for o in options):
        return options[0]
    return None


def searches_for(m):
    """every search decide() needs for this member. One still named after its species (unrenamed): every search it
    could need once its IVs are known (a shadow's purified IV too)"""
    sid, out = m["species"], []
    if sid in GYM_DEFENDERS:
        out.append(search(sid, "gym"))
    p = parse_name(m.get("name") or m["tile"])
    if value(m.get("name") or m["tile"], m["shadow"]) is None and not m.get("unrenamed"):
        return out
    pools = (["shadow"] + (["plain"] if p.purified is not None or m.get("unrenamed") else [])) if m["shadow"] else \
        ["plain"] + (["dmax"] if m["dynamax"] else [])
    out += [q for pool in pools for q, _, _ in groups(sid, pool)]
    return list(dict.fromkeys(out))


# ---------- tests ----------

def test():
    bad = 0

    def check(what, got, want):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {what}: {got!r}" + ("" if ok else f"  wanted {want!r}"))

    check("name 96 A", parse_name("96 A"), Name(43, None, False, False))
    check("name 87/96 A* XXL", parse_name("87/96 A* XXL"), Name(39, 43, True, False))
    check("name xxs", parse_name("xxs"), Name(None, None, True, False))
    check("name FP*", parse_name("FP*"), Name(None, None, False, False))
    check("name Pvp G12", parse_name("Pvp G12").pvp, True)
    check("name 89/100 a S*^", parse_name("89/100 a S*^"), Name(40, 45, True, False))
    check("all IV% map back", all(iv_sum(iv_pct(s)) == s for s in range(46)), True)
    check("purified value", value("87/96 A", shadow=False), 43)
    check("shadow value", value("87/96 A", shadow=True), 39)
    check("eevee lines", len(lines_of("EEVEE_NORMAL")), 8)
    check("vaporeon line", lines_of("VAPOREON_NORMAL"), [("EEVEE_NORMAL", "VAPOREON_NORMAL")])
    check("same-line guesses", pick_species(["TENTACOOL_NORMAL", "TENTACRUEL_NORMAL"]), "TENTACOOL_NORMAL")
    check("guesses on two lines", pick_species(["KIRLIA_NORMAL", "GALLADE_NORMAL"]), None)
    check("gym guesses", pick_species(["CHANSEY_NORMAL", "BLISSEY_NORMAL"]), None)
    check("ralts lines", sorted(lines_of("KIRLIA_NORMAL")), [("RALTS_NORMAL", "KIRLIA_NORMAL", "GALLADE_NORMAL"), ("RALTS_NORMAL", "KIRLIA_NORMAL", "GARDEVOIR_NORMAL")])
    b = lambda sid: SPECIES[sid]["baseStats"]
    cz = (pvp.cp(b("CHARIZARD_NORMAL"), (15, 14, 13), 30), pvp.hp(b("CHARIZARD_NORMAL"), (15, 14, 13), 30))
    check("identify charizard", identify("CHARMANDER", {"FIRE", "FLYING"}, *cz, 42), ["CHARIZARD_NORMAL"])
    cm = (pvp.cp(b("CHARMELEON_NORMAL"), (15, 14, 13), 30), pvp.hp(b("CHARMELEON_NORMAL"), (15, 14, 13), 30))
    check("identify charmeleon", identify("CHARMANDER", {"FIRE"}, *cm, 42), ["CHARMELEON_NORMAL"])
    av = (pvp.cp(b("VULPIX_ALOLA"), (10, 14, 13), 20), pvp.hp(b("VULPIX_ALOLA"), (10, 14, 13), 20))
    check("identify articuno (no family)", identify("ARTICUNO", {"ICE", "FLYING"}, 1715, 130, 40), ["ARTICUNO_NORMAL"])
    check("identify alolan vulpix", identify("VULPIX", {"ICE"}, *av, 37), ["VULPIX_ALOLA"])
    check("charmander top", top_n(lines_of("CHARMANDER_NORMAL")[0]), 6)
    check("meganium top (Z-A)", top_n(lines_of("CHIKORITA_NORMAL")[0]), 6)
    check("pikachu->raichu top", top_n(("PICHU_NORMAL", "PIKACHU_NORMAL", "RAICHU_NORMAL")), 6)
    check("alolan raichu top", top_n(("PICHU_NORMAL", "PIKACHU_NORMAL", "RAICHU_ALOLA")), 5)
    check("rattata top", top_n(lines_of("RATTATA_NORMAL")[0]), 5)
    check("search", search("VULPIX_ALOLA", "shadow"), "37&alola&shadow")
    check("search plain", search("CHARMANDER_NORMAL", "plain"), "4&!shadow")
    check("search gym", search("BLISSEY_NORMAL", "gym"), "242")
    ty = lines_of("TYPHLOSION_HISUIAN")
    check("hisui typhlosion line", ty, [("CYNDAQUIL_NORMAL", "QUILAVA_NORMAL", "TYPHLOSION_HISUIAN")])
    check("no regional forms, no region filter", search("CYNDAQUIL_NORMAL", "plain"), "155&!shadow")
    check("regional dex filters out its forms", search("TYPHLOSION_NORMAL", "plain"), "157&!hisui&!shadow")

    S = lambda s, pool: search(s, pool)

    def by_fam(per, sid="CHARIZARD_NORMAL"):
        """tiles per species search ('4&!shadow', or with &male& for a gender split) -> the family searches
        decide() reads (gym searches stay as they are)"""
        r = {q: v for q, v in per.items() if is_gym(q)}
        for pool in POOLS:
            for q, _, ss in groups(sid, pool):
                g = next((x for x in ("male", "female") if f"&{x}&" in q), None)
                r[q] = [t for x in ss for t in per.get(with_gender(search(x, pool), g), [])]
        return r

    def resf(sid, **kw):
        """KIRLIA_NORMAL__plain__male=[tiles]: tiles per species, pool and (for a gender split) gender"""
        per = {}
        for k, v in kw.items():
            x, pool, g = (k.split("__") + [None])[:3]
            per[with_gender(search(x, pool), g)] = v
        return by_fam(per, sid)

    res = lambda **kw: resf("CHARIZARD_NORMAL", **kw)

    me = {"species": "CHARIZARD_NORMAL", "cp": 2000, "name": "93", "shadow": False, "lucky": False, "dynamax": False}
    six_better = [(f"{p}", 1500 + p) for p in (100, 98, 98, 96, 96, 96)]
    check("7th of 7 -> DOOR", decide(me, res(CHARIZARD_NORMAL__plain=six_better + [("93", 2000)]))[0], "DOOR")
    out_of_six = res(CHARIZARD_NORMAL__plain=six_better + [("93", 2000)])
    check("7th of 7 on a raid team -> KEEP", decide(dict(me, raid_team=["Boss A (party 1)"]), out_of_six)[0], "KEEP")
    check("7th of 7, raid team not sure -> LEAVE", decide(dict(me, raid_team=None), out_of_six)[0], "LEAVE")
    check("7th of 7, on no raid team -> DOOR", decide(dict(me, raid_team=[]), out_of_six)[0], "DOOR")
    check("tie with 6th keeps", decide(me, res(CHARIZARD_NORMAL__plain=six_better[:5] + [("93", 1)] + [("93", 2000)]))[0], "KEEP")
    check("pool across line", decide(me, res(CHARMANDER_NORMAL__plain=six_better, CHARIZARD_NORMAL__plain=[("93", 2000)]))[0], "DOOR")
    check("species names don't count",
          decide(me, res(CHARMANDER_NORMAL__plain=[("Charmander", 500)] * 9, CHARIZARD_NORMAL__plain=[("93", 2000)]))[0], "KEEP")
    check("XXL badge, name lost it -> LEAVE", decide(dict(me, size="XXL"), res(CHARIZARD_NORMAL__plain=six_better))[0], "LEAVE")
    check("XXL fails -> LEAVE", decide(dict(me, name="93 XXL"), res(CHARIZARD_NORMAL__plain=six_better))[0], "LEAVE")
    check("move only -> DOOR", decide(dict(me, name="FP*"), res())[0], "DOOR")
    check("xxs only -> LEAVE", decide(dict(me, name="xxs"), res())[0], "LEAVE")
    check("xxs keeps as any other", decide(dict(me, name="93 xxs"), res(CHARIZARD_NORMAL__plain=[("93", 2000)]))[0], "KEEP")
    check("xxs fails -> DOOR (xxs.py)", decide(dict(me, name="93 xxs"), res(CHARIZARD_NORMAL__plain=six_better))[0], "DOOR")
    check("xxs badge, ^ name fails -> DOOR", decide(dict(me, name="93^", size="XXS"), res(CHARIZARD_NORMAL__plain=six_better))[0], "DOOR")
    check("^ name, no badge read -> LEAVE", decide(dict(me, name="93^"), res(CHARIZARD_NORMAL__plain=six_better))[0], "LEAVE")
    sh = dict(me, shadow=True, name="80/93 a")
    check("shadow vs shadows only", decide(sh, res(CHARIZARD_NORMAL__plain=six_better, CHARIZARD_NORMAL__shadow=[("80/93 a", 2000)]))[0], "KEEP")
    check("shadow beaten", decide(sh, res(CHARIZARD_NORMAL__shadow=[("82/96", 1)] * 6, CHARIZARD_NORMAL__plain=six_better))[0], "DOOR")
    check("shadow top 5 in a mega line", decide(sh, res(CHARIZARD_NORMAL__shadow=[("82/96", 1)] * 5, CHARIZARD_NORMAL__plain=six_better))[0], "DOOR")
    check("shadow 5th keeps", decide(sh, res(CHARIZARD_NORMAL__shadow=[("82/96", 1)] * 4, CHARIZARD_NORMAL__plain=six_better))[0], "KEEP")
    check("spotless shadows purify too: only the best keeps", [decide(dict(sh, name=n, cp=c), res(
          CHARIZARD_NORMAL__shadow=[("82/96", 1)] * 5 + [("80/93 a", 2000), ("78/91 a", 2001)],
          CHARIZARD_NORMAL__plain=six_better[:5]))[0] for n, c in (("80/93 a", 2000), ("78/91 a", 2001))], ["KEEP", "DOOR"])
    check("shadow out of shadow spots, top 6 once purified", decide(sh, res(CHARIZARD_NORMAL__shadow=[("82/89", 1)] * 6,
          CHARIZARD_NORMAL__plain=six_better[:5] + [("91", 1)]))[0], "KEEP")
    check("purified ranks by 2nd number",
          decide(me, res(CHARIZARD_NORMAL__plain=[("87/100", 1)] * 6 + [("93", 2000)]))[0], "DOOR")
    lk = dict(me, lucky=True)
    check("a lucky has no spot of its own", decide(lk, res(CHARIZARD_NORMAL__plain=six_better))[0], "DOOR")
    dm = dict(me, dynamax=True)
    check("top 3 dmax keeps", decide(dm, res(CHARIZARD_NORMAL__plain=six_better, CHARIZARD_NORMAL__dmax=[("96", 1), ("96", 2)]))[0], "KEEP")
    check("4th dmax nopes", decide(dm, res(CHARIZARD_NORMAL__plain=six_better, CHARIZARD_NORMAL__dmax=[("96", 1)] * 3))[0], "DOOR")
    bl = {"species": "BLISSEY_NORMAL", "cp": 3000, "name": "40 h", "shadow": False, "lucky": False, "dynamax": False}
    gym = {S("BLISSEY_NORMAL", "gym"): [("Blissey", 3500)] * 19 + [("40 h", 3000)],
           S("CHANSEY_NORMAL", "plain"): [], S("BLISSEY_NORMAL", "plain"): [("100", 1000)] * 5,
           S("HAPPINY_NORMAL", "plain"): []}
    check("gym 20th by CP keeps", decide(bl, by_fam(gym, "BLISSEY_NORMAL"))[0], "KEEP")
    gym[S("BLISSEY_NORMAL", "gym")] = [("Blissey", 3500)] * 20
    check("gym 21st by CP, but nothing named above it: top 20 IV", decide(bl, by_fam(gym, "BLISSEY_NORMAL"))[0], "KEEP")
    gym[S("BLISSEY_NORMAL", "gym")] = [("80", 3500)] * 20
    check("gym 21st by CP and by IV nopes", decide(bl, by_fam(gym, "BLISSEY_NORMAL"))[0], "DOOR")
    check("gym IV still counts", decide(dict(bl, name="100"), by_fam(gym, "BLISSEY_NORMAL"))[0], "KEEP")
    gym[S("BLISSEY_NORMAL", "gym")] = [("91 H", 3500)] * 19 + [("40 h", 3000)]
    check("gym 20th by IV keeps", decide(dict(bl, name="89 h", cp=2000), by_fam(gym, "BLISSEY_NORMAL"))[0], "KEEP")
    gym[S("BLISSEY_NORMAL", "gym")] = [("91 H", 3500)] * 20
    check("gym 21st by IV nopes", decide(dict(bl, name="89 h", cp=2000), by_fam(gym, "BLISSEY_NORMAL"))[0], "DOOR")
    gym[S("BLISSEY_NORMAL", "gym")] = [("96 AH", 3500)] * 20
    check("gym IV tie: HD beats AH", decide(dict(bl, name="96 HD", cp=2000), by_fam(gym, "BLISSEY_NORMAL"))[0], "KEEP")
    check("gym IV tie: squeezed name", decide(dict(bl, name="96HD*", cp=2000), by_fam(gym, "BLISSEY_NORMAL"))[0], "KEEP")
    gym[S("BLISSEY_NORMAL", "gym")] = [("96 HD", 3500)] * 20
    check("gym IV tie: AH loses to HD", decide(dict(bl, name="96 AH", cp=2000), by_fam(gym, "BLISSEY_NORMAL"))[0], "DOOR")
    check("gym IV tie: same letters keeps", decide(dict(bl, name="96 HD", cp=2000), by_fam(gym, "BLISSEY_NORMAL"))[0], "KEEP")
    gym[S("BLISSEY_NORMAL", "gym")] = [("96 HD", 3500)] * 20
    gym[S("CHANSEY_NORMAL", "gym")] = [("40 h", 500)]
    check("Chansey doesn't fill Blissey's 20", decide(dict(bl, species="CHANSEY_NORMAL", name="40 h", cp=500),
          by_fam(gym, "CHANSEY_NORMAL"))[0], "KEEP")
    check("hd", [hd(n) for n in ("96 HD", "96HA", "93 hd", "87/96 D", "Blissey", "100", "98 ATK DEF",
                                         "96 HP DEF", "84 atk def", "93 all", "96 HP BG*")], [2, 1, 0, 1, 0, 0, 1, 2, 0, 0, 1])
    gym[S("BLISSEY_NORMAL", "gym")] = [("80", 3500)] * 18 + [("80", 0)] * 3
    check("gym hidden CPs could push it out: leave", decide(bl, by_fam(gym, "BLISSEY_NORMAL"))[0], "LEAVE")
    gym[S("BLISSEY_NORMAL", "gym")] = [("Blissey", 3500)] * 10 + [("Blissey", 0)] * 3 + [("40 h", 0)]
    check("gym own tile CP hidden, still top 20", decide(bl, by_fam(gym, "BLISSEY_NORMAL"))[0], "KEEP")
    full = [("Blissey", 3500)] * 20
    check("door: top 20 CP", gym_top20("BLISSEY_NORMAL", 3600, (1, 2, 3), False, full), True)
    check("door: unnamed tiles could be ahead: can't tell", gym_top20("BLISSEY_NORMAL", 2000, (1, 2, 3), False, full), None)
    check("door: 12 named of 65 keep nobody weak", gym_top20("BLISSEY_NORMAL", 1444, (5, 13, 5), False,
                                                             [("93 all", 2500)] * 12 + [("Blissey", 2500)] * 53), None)
    check("door: its IVs beat all but a few unnamed", gym_top20("BLISSEY_NORMAL", 2000, (15, 15, 15), False,
                                                                [("96 HD", 3500)] * 25 + [("Blissey", 3500)] * 5), True)
    check("door: 20 unnamed at 3*+ are ahead, and 20 have more CP: out",
          gym_top20("BLISSEY_NORMAL", 2000, (12, 12, 12), False, full, three_star=20), False)
    check("door: 19 at 3*+ leave a spot: can't tell",
          gym_top20("BLISSEY_NORMAL", 2000, (12, 12, 12), False, full, three_star=19), None)
    check("door: 3* itself, the count can't place it: can't tell",
          gym_top20("BLISSEY_NORMAL", 2000, (13, 12, 12), False, full, three_star=20), None)
    check("door: out by IV, top 20 CP keeps it",
          gym_top20("BLISSEY_NORMAL", 3600, (1, 2, 3), False, full, three_star=20), True)
    check("door: out by IV, hidden CPs: can't tell",
          gym_top20("BLISSEY_NORMAL", 2000, (1, 2, 3), False, [("Blissey", 3500)] * 19 + [("Blissey", 0)] * 3, three_star=20), None)
    rec = lambda n, cp, ivs, **flags: {"nickname": n, "cp": cp, "atk": ivs[0], "def": ivs[1], "sta": ivs[2], "flags": flags}
    check("database: names the tile it fits, leaves named, unknown, shadow and gone ones",
          [value(n, False) for n, _ in name_known(
              [("Blissey", 1500), ("93", 1400), ("Blissey", 1300), ("Blissey", 1200)],
              [rec("Blissey", 1500, (12, 14, 14)), rec("93", 1400, (1, 1, 1)), rec("Blissey", 1200, (15, 15, 14), shadow=True),
               rec("Blissey", 999, (15, 15, 15))])], [40, value("93", False), None, None])
    twins = [("Blissey", 1500)] * 2
    check("database: one record, two tiles alike: neither", name_known(twins, [rec("Blissey", 1500, (12, 14, 14))]), twins)
    check("database: two records, two tiles alike: both", sorted(value(n, False) for n, _ in name_known(
        twins, [rec("Blissey", 1500, (12, 14, 14)), rec("Blissey", 1500, (9, 9, 9))])), [27, 40])
    check("door: the database's IVs settle it", gym_top20("BLISSEY_NORMAL", 2000, (1, 2, 3), False, name_known(
        [("Blissey", 3000 + i) for i in range(20)], [rec("Blissey", 3000 + i, (12, 14, 14)) for i in range(20)])), False)
    full = [("96 HD", 3500)] * 20
    check("door: out of both", gym_top20("BLISSEY_NORMAL", 2000, (1, 2, 3), False, full), False)
    check("door: its IVs get a spot", gym_top20("BLISSEY_NORMAL", 2000, (15, 15, 15), False, full), True)
    check("door: IVs not read, out by CP: can't tell", gym_top20("BLISSEY_NORMAL", 2000, None, False, full), None)
    check("door: hidden CPs: can't tell", gym_top20("BLISSEY_NORMAL", 2000, (1, 2, 3), False,
                                                    [("96 HD", 3500)] * 19 + [("96 HD", 0)] * 3), None)
    check("own top-row tile (CP hidden) taken out of its pool",
          decide(me, res(CHARIZARD_NORMAL__plain=[("93", 0)] + [("100", 5)] * 5))[0], "KEEP")
    many = [(f"{p}", 1500 + p) for p in (100, 100, 100, 98, 98, 98, 98)]
    check("98 past top 6 keeps", decide(dict(me, name="98"), res(CHARIZARD_NORMAL__plain=many + [("98", 2000)]))[0], "KEEP")
    check("shadow purifying to 98 keeps", decide(dict(sh, name="84/98"), res(CHARIZARD_NORMAL__shadow=[("100", 1)] * 6))[0], "KEEP")
    kl = {"species": "KIRLIA_NORMAL", "cp": 800, "name": "93", "shadow": False, "lucky": False, "dynamax": False}
    rk = lambda **kw: resf("KIRLIA_NORMAL", **kw)
    check("ralts searches", sorted(q for q, _, _ in groups("GALLADE_NORMAL", "plain")),
          ["280,281&female&!shadow", "280,281&male&!shadow",
           "282&!shadow", "475&!shadow"])
    check("7th male kirlia keeps for gardevoir", decide(kl, rk(KIRLIA_NORMAL__plain__male=six_better + [("93", 800)]))[0], "KEEP")
    check("7th male kirlia, gardevoir full too", decide(kl, rk(KIRLIA_NORMAL__plain__male=six_better + [("93", 800)],
          GARDEVOIR_NORMAL__plain=six_better))[0], "DOOR")
    check("13th male kirlia nopes", decide(kl, rk(KIRLIA_NORMAL__plain__male=six_better * 2 + [("93", 800)]))[0], "DOOR")
    check("female kirlia never takes a gallade spot", decide(kl, rk(KIRLIA_NORMAL__plain__female=[("93", 800)],
          GARDEVOIR_NORMAL__plain=six_better))[0], "DOOR")
    gl = dict(kl, species="GALLADE_NORMAL", cp=2500)
    check("gallade under 6 better males keeps (they can be gardevoir)",
          decide(gl, rk(KIRLIA_NORMAL__plain__male=six_better, GALLADE_NORMAL__plain=[("93", 2500)]))[0], "KEEP")
    check("gallade under 6 better males, gardevoir full", decide(gl, rk(KIRLIA_NORMAL__plain__male=six_better,
          GALLADE_NORMAL__plain=[("93", 2500)], GARDEVOIR_NORMAL__plain=six_better))[0], "DOOR")
    ev = dict(kl, species="EEVEE_NORMAL", cp=500)
    full = {f"{x}__plain": six_better for x in ("FLAREON_NORMAL", "ESPEON_NORMAL", "UMBREON_NORMAL", "LEAFEON_NORMAL", "GLACEON_NORMAL", "SYLVEON_NORMAL")}
    check("eevee: each weak eeveelution has 1 spot", sorted(c[0] for c in spots("EEVEE_NORMAL", "plain").values()), [1] * 8)
    check("weak family: a 2nd eevee takes another eeveelution's spot",
          decide(ev, resf("EEVEE_NORMAL", EEVEE_NORMAL__plain=[("96", 1), ("93", 500)]))[0], "KEEP")
    check("weak family: a 9th eevee nopes", decide(ev, resf("EEVEE_NORMAL", EEVEE_NORMAL__plain=[("96", 1)] * 8 + [("93", 500)]))[0],
          "DOOR")
    check("eevee: every spot taken", decide(ev, resf("EEVEE_NORMAL", JOLTEON_NORMAL__plain=[("100", 1)],
          EEVEE_NORMAL__plain=[("96", 1), ("93", 500)], **full))[0], "DOOR")
    tg = dict(kl, species="TYROGUE_NORMAL", cp=400, name="93 a")
    check("tyrogue letters", [by_iv("TYROGUE_NORMAL", n, reach("TYROGUE_NORMAL", None), sh) == frozenset({slot(f) for f in fs})
                              for n, sh, fs in (("93 a", False, ["HITMONLEE_NORMAL"]), ("96 D", False, ["HITMONCHAN_NORMAL"]),
                                                ("91 ha", False, ["HITMONTOP_NORMAL", "HITMONLEE_NORMAL"]),
                                                ("93", False, ["HITMONLEE_NORMAL", "HITMONCHAN_NORMAL", "HITMONTOP_NORMAL"]),
                                                ("80/93 h", True, ["HITMONTOP_NORMAL"]),
                                                ("80/93 h", False, ["HITMONLEE_NORMAL", "HITMONCHAN_NORMAL", "HITMONTOP_NORMAL"]))],
          [True] * 6)
    check("tyrogue (Attack highest) only wants a Hitmonlee spot", decide(tg, resf("TYROGUE_NORMAL",
          TYROGUE_NORMAL__plain=[("93 a", 400)], HITMONLEE_NORMAL__plain=six_better))[0], "DOOR")
    check("weak family: a better Hitmonchan leaves Hitmonlee's spot", decide(tg, resf("TYROGUE_NORMAL",
          TYROGUE_NORMAL__plain=[("93 a", 400)], HITMONCHAN_NORMAL__plain=[("96", 1)]))[0], "KEEP")
    check("weak family: a better Hitmonlee takes its spot", decide(tg, resf("TYROGUE_NORMAL",
          TYROGUE_NORMAL__plain=[("93 a", 400)], HITMONLEE_NORMAL__plain=[("96", 1)]))[0], "DOOR")
    sp = dict(kl, species="SLOWPOKE_GALARIAN", cp=500, name="93 A")
    check("galarian slowpoke: a 93 under a 96 keeps (Slowbro and Slowking spots)", decide(sp, resf(
          "SLOWPOKE_GALARIAN", SLOWPOKE_GALARIAN__plain=[("96 HA", 694), ("93 A", 500)]))[0], "KEEP")
    check("galarian slowpoke: 93s tied for the 2nd spot all keep", decide(sp, resf("SLOWPOKE_GALARIAN",
          SLOWPOKE_GALARIAN__plain=[("96 HA", 694), ("93 H", 308), ("93 A", 500)]))[0], "KEEP")
    check("galarian slowpoke: a 93 under two 96s nopes", decide(sp, resf("SLOWPOKE_GALARIAN",
          SLOWPOKE_GALARIAN__plain=[("96 HA", 694), ("96", 1), ("93 A", 500)]))[0], "DOOR")
    check("weak family: the best tyrogue keeps", decide(tg, resf("TYROGUE_NORMAL", TYROGUE_NORMAL__plain=[("93 a", 400)],
          HITMONCHAN_NORMAL__plain=[("91", 1)]))[0], "KEEP")
    cb = dict(kl, species="COMBEE_NORMAL", cp=300)
    check("male combee: no spot", decide(cb, resf("COMBEE_NORMAL", COMBEE_NORMAL__plain__male=[("93", 300)]))[0], "DOOR")
    check("female combee keeps", decide(cb, resf("COMBEE_NORMAL", COMBEE_NORMAL__plain__female=[("93", 300)]))[0], "KEEP")
    check("meowstic searches", sorted(q for q, _, _ in groups("ESPURR_NORMAL", "plain")),
          ["677,678&female&!shadow", "677,678&male&!shadow"])
    check("snorunt finals", {k: sorted(r) for k in ("male", "female") for r in [reach("SNORUNT_NORMAL", k)]},
          {"male": ["362&!shadow"], "female": ["362&!shadow", "478&!shadow"]})
    check("armored mewtwo keeps", decide(dict(me, species="MEWTWO_A", name="80 a"), {})[0], "KEEP")
    rat = ("BIDOOF_NORMAL", "BIBAREL_NORMAL")
    check("bidoof line is weak", strong(rat)[0], False)
    check("on the ideal team as the #1 other attacker: strong", strong(("RHYHORN_NORMAL", "RHYDON_NORMAL", "RHYPERIOR_NORMAL"))[0], True)
    check("beaten by shadows and legendaries: weak", strong(("DRILBUR_NORMAL", "EXCADRILL_NORMAL"))[0], False)
    check("#1 today, beaten by a future mega: strong", strong(("DRATINI_NORMAL", "DRAGONAIR_NORMAL", "DRAGONITE_NORMAL"))[0], True)
    rt = dict(me, species="BIBAREL_NORMAL", name="91")
    rr = lambda tiles, pool="plain": by_fam({search("BIBAREL_NORMAL", pool): tiles}, "BIBAREL_NORMAL")
    check("weak line, tie for top keeps", decide(rt, rr([("91", 1), ("91", 2000)]))[0], "KEEP")
    check("weak line, 2nd nopes", decide(rt, rr([("93", 1), ("91", 2000)]))[0], "DOOR")
    check("weak line, 96 under a 98 nopes", decide(dict(rt, name="96"), rr([("98", 1), ("96", 2000)]))[0], "DOOR")
    check("weak line, a lucky 2nd nopes (no lucky spot)", decide(dict(rt, lucky=True), rr([("93", 1)]))[0], "DOOR")
    check("weak line, a lucky top IV keeps", decide(dict(rt, lucky=True, name="93"), rr([("91", 1)]))[0], "KEEP")
    check("weak line, 4th nopes", decide(rt, rr([("98", 1), ("96", 2), ("93", 3), ("91", 2000)]))[0], "DOOR")
    check("weak line, Elite TM keeps", decide(dict(rt, name="91 C*"), rr([("93", 1)]))[0], "KEEP")
    check("legendary line off the ideal team: weak", strong(("REGICE_NORMAL",))[0], False)
    check("gym defender line never weak", strong(("WYNAUT_NORMAL", "WOBBUFFET_NORMAL"))[0], True)
    vv = dict(me, species="VIVILLON_ARCHIPELAGO", name="80")
    vl = ("SCATTERBUG_ARCHIPELAGO", "SPEWPA_ARCHIPELAGO", "VIVILLON_ARCHIPELAGO")
    check("vivillon nope -> leave", decide(vv, by_fam({search("VIVILLON_ARCHIPELAGO", "plain"): [("96", 1)] * 6}, "VIVILLON_ARCHIPELAGO"))[0], "LEAVE")
    check("icon read as 9", parse_name("996 HD").iv, iv_sum(96))
    check("icon read as dot", parse_name("•62 A").iv, iv_sum(62))
    check("icon variants clean the same", {clean_name(n) for n in ("993 H", "$93 H", "93 H", "• 93 H", "•93H", "093 H")}, {"93 H"})
    check("clean keeps other names", [clean_name(n) for n in ("L35", "87/96A* XXL", "Pvp G12", "Absol")],
          ["L35", "87/96 A* XXL", "Pvp G12", "Absol"])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "test":
        test()
    elif a[0] == "name":
        print(parse_name(" ".join(a[1:])))
    elif a[0] == "lines":
        for line in family(a[1]):
            print(" -> ".join(line))
        for pool in POOLS:
            print(f"{pool}: " + ", ".join(f"{n} top {k}{w}" for k, n, w in spots(a[1], pool).values()))
            for q, r, ss in groups(a[1], pool):
                print(f"    {q:40} {'/'.join(ss)} -> {', '.join(spots(a[1], pool)[k][1] for k in r if k in spots(a[1], pool)) or 'nothing'}")
    elif a[0] == "megas":
        print(" ".join(sorted(MEGA_BASES)))
    else:
        sys.exit(__doc__)
