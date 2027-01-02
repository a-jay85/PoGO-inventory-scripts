#!/usr/bin/env python3
"""The game master (PokeMiners', built by gamedata.py, ids are its form names like RAICHU_ALOLA): base stats, CP and HP, the level from IVs, CP and HP (level_of),
evolutions, and PvP ranks and nicknames.

  pvp.py check <species> <cp> <hp> <stars> [--near a/d/h] [--own]
        -> every IV/level combo matching CP+HP+stars (-1 = unknown), best ranks, the name, and a VERDICT line.
           --near keeps only combos within 1 of the bar reading on each stat.
           --own ranks it as its own species only (OWN_ONLY: a costume one that can't evolve).
  pvp.py rank <species> <atk> <def> <hp>     -> ranks in LC/GL/UL for the species and each evolution
  pvp.py name <species> <atk> <def> <hp>     -> the nickname (or NOPE)
  pvp.py slots <species> "<Pvp name>"         -> the (league, form) ranks a name shows, for the fallen-out check
  pvp.py test                                -> names read back into the slots they came from
  pvp.py update                              -> re-download the game master and PvPoke's league rankings (gamedata.py)
"""
import json, math, os, re, sys, unicodedata
from functools import lru_cache
import gamedata, rules

HERE = os.path.dirname(os.path.realpath(__file__))
MAX_LEVEL = 50
LEAGUES = [("L", 500), ("G", 1500), ("U", 2500)]
STAR_RANGES = {0: (0, 22), 1: (23, 29), 2: (30, 36), 3: (37, 44), 4: (45, 45)}
TOP = 100
NAME_LEN = 12
OWN_ONLY = set()  # species ranked as themselves only, no evolutions: a costume one that can't evolve (the user,
# 2026-11-02; verdict.dead_end). Set around one Pokémon's ranking, then emptied
CP_ROOM = 100  # a form plays a league only if 15/15/15 at level 50 tops the cap minus this (user's rule, 2026-10-31)


VIABLE_TOP = 100  # a form is viable in a league if it's in PvPoke's top this many there
GIVER_TOP = 20  # the giver (CyrillJan) doesn't play PvP: only its really good ones are keepers (keeper_slots)


if len(sys.argv) > 1 and sys.argv[1] == "update":
    gamedata.update()
    sys.exit()

GM = gamedata.load()
SPECIES = {p["speciesId"]: p for p in GM["pokemon"]}
CPMS = GM["cpms"]
COSTUME_DEX = frozenset(GM["costumes"])  # dex numbers with a costume (gamedata.costume_dexes): any other can't be one
LEVELS = [1 + i * 0.5 for i in range(int((MAX_LEVEL - 1) * 2) + 1)]


def can_dynamax():
    """dex numbers that can Dynamax (tradeable.py refresh's ../cleanup/dynamax-<date>.json, from the game master), or
    None when there's no such file yet"""
    folder = os.path.join(HERE, "..", "cleanup")
    got = sorted(f for f in os.listdir(folder) if re.fullmatch(r"dynamax-[0-9].*[0-9]\.json", f))
    return set(json.load(open(os.path.join(folder, got[-1])))) if got else None


def cpm(level):
    return CPMS[int((level - 1) * 2)]


def cp(base, ivs, level):
    a, d, h = (base["atk"] + ivs[0], base["def"] + ivs[1], base["hp"] + ivs[2])
    m = cpm(level)
    return max(10, math.floor(a * math.sqrt(d) * math.sqrt(h) * m * m / 10))


def hp(base, ivs, level):
    return max(10, math.floor((base["hp"] + ivs[2]) * cpm(level)))


IVS = range(16)


def combos(sids, cpv, hpv, levels=None, ranges=(IVS, IVS, IVS)):
    """every (species, level, (atk, def, sta)) that gives exactly this CP and HP, species then level then sta, atk,
    def order. levels: None (or empty) = all. ranges: the atk, def and sta IVs to try. A
    generator: any() / next() stop at the first. Every sid must be in SPECIES. A None CP or HP matches nothing"""
    ra, rd, rh = ranges
    for s in sids:
        b = SPECIES[s]["baseStats"]
        for lv in levels or LEVELS:
            m = cpm(lv)  # hp() inline (the same sum, once per level): it runs 16 times a level
            for h in [h for h in rh if max(10, math.floor((b["hp"] + h) * m)) == hpv]:
                for a in ra:
                    for d in rd:
                        if cp(b, (a, d, h), lv) == cpv:
                            yield s, lv, (a, d, h)


def stat_product(base, ivs, cap):
    best = None
    for lv in LEVELS:
        if cp(base, ivs, lv) <= cap:
            best = lv
        else:
            break
    if best is None:
        return 0, None
    m = cpm(best)
    return (base["atk"] + ivs[0]) * m * (base["def"] + ivs[1]) * m * hp(base, ivs, best), best


@lru_cache(None)
def table(species, cap):
    base = SPECIES[species]["baseStats"]
    rows = [(*stat_product(base, (a, d, h), cap), (a, d, h)) for a in range(16) for d in range(16) for h in range(16)]
    rows.sort(key=lambda r: -r[0])
    return rows


def rank(species, ivs, cap):
    rows = table(species, cap)
    sp = next(r[0] for r in rows if r[2] == ivs)
    return 1 + sum(1 for r in rows if r[0] > sp + 1e-9)  # ties share the better rank


@lru_cache(None)
def meta(league):
    """PvPoke's overall ranking for a league (L G U), best first, as of the last update"""
    return gamedata.rankings()[league]


def viable(species, league, shadow=False, top=VIABLE_TOP):
    """species (its shadow, if shadow and PvPoke ranks one) is in PvPoke's top in that league"""
    ids = meta(league)[:top]
    return (f"{species}_SHADOW" if shadow and f"{species}_SHADOW" in meta(league) else species) in ids


def keeper_slots(slots, account, shadow=False):
    """the {(league, form): rank} slots worth a Pvp name on this account. The giver keeps only a rank in GIVER_TOP, in a
    league where that form is viable (the user, 2026-10-27). Any other account keeps every one"""
    if account != rules.GIVER:
        return slots
    return {(t, f): r for (t, f), r in slots.items() if r <= GIVER_TOP and viable(f, t, shadow)}


# Tyrogue evolves by its highest IV: Attack -> Hitmonlee, Defense -> Hitmonchan, HP -> Hitmontop.
# A tie can go to any of the tied ones (the game picks at random). {child: index into (atk, def, hp)}
IV_BRANCH = {"TYROGUE_NORMAL": {"HITMONLEE_NORMAL": 0, "HITMONCHAN_NORMAL": 1, "HITMONTOP_NORMAL": 2}}


# ---------- the one evolution map: every skill's parent, children, root and tree come from here ----------
# The game data has two family fields: each entry's 'evolutions' list and its 'parent'. The lists are what GO lets you
# evolve (Pikachu -> Raichu, never Alolan Raichu), so the map is built from them. 'parent' also links forms no
# evolution reaches (Alolan Raichu, Hisuian Typhlosion, Archaludon) for the candy family (kin_parent). Both come
# from PokeMiners' game master (gamedata.py), which has none of the errors PvPoke's had (Carkol under Boltund).

def is_shadow(sid):
    """a shadow's id: its form's, plus _SHADOW (BULBASAUR_NORMAL_SHADOW)"""
    return sid.endswith("_SHADOW")


def is_mega(sid):
    """a Mega's or a Primal's id: its form's, plus the game's word (CHARIZARD_NORMAL_MEGA_X, KYOGRE_NORMAL_PRIMAL)"""
    return bool(re.search(r"_(MEGA(_[XY])?|PRIMAL)$", sid))


def plain(sid):
    """one entry per real Pokémon: no shadow / mega / primal duplicates"""
    return not (is_shadow(sid) or is_mega(sid))


PLAIN = {s: p for s, p in SPECIES.items() if plain(s)}


def can_wear_costume(dexes):
    """could any of these dex numbers be a costume one? (A `costume` search over none of them can only come back 0)"""
    return bool(set(dexes) & COSTUME_DEX)


def listed(sid):
    """what the game data says sid evolves into"""
    return (SPECIES[sid].get("family") or {}).get("evolutions") or []


def parents():
    """child -> the one it evolves from. Where two evolve into one (Burmy's cloaks -> Mothim): the first listed"""
    out = {}
    for s in PLAIN:
        for c in listed(s):
            if c in PLAIN:
                out.setdefault(c, s)
    return out


PARENT = parents()


def parent(sid):
    """what sid evolves from in GO, or None. parent(c) == p exactly when c is in children(p)"""
    return PARENT.get(sid)


def children(sid):
    """the forms whose parent() is sid. evolutions() can hold more: Burmy's Sandy cloak evolves into Mothim too"""
    return [c for c in dict.fromkeys(listed(sid)) if PARENT.get(c) == sid] if sid in SPECIES else []


def kin_parent(sid):
    """the candy family's parent: parent(), or for a form no evolution reaches, the game data's 'parent' field
    (fixed): Alolan Raichu -> Pikachu, Hisuian Typhlosion -> Quilava. For candy, stages, and ivc's lines up"""
    if sid in PARENT:
        return PARENT[sid]
    p = (SPECIES.get(sid, {}).get("family") or {}).get("parent")
    return p if p in PLAIN else None


def kin_root(sid):
    """the candy family's first stage (Alolan Raichu: Pichu)"""
    seen = {sid}
    while (p := kin_parent(sid)) and p not in seen:
        seen.add(p)
        sid = p
    return sid


def candy_family(sid):
    """the family's Candy name, as the detail page and the Pokémon database say it (base.candy): 'ARON', 'MARILL'
    for Azurill, 'MR MIME', 'FLABEBE'. From the game master's family, so a baby's is its evolution's"""
    name = unicodedata.normalize("NFKD", SPECIES[sid]["candy"]).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z ]", "", name.upper()).strip()


def evolutions(species, ivs=None):
    """what species can evolve into in GO. ivs: only the evolutions these IVs can lead to (Tyrogue). None: all"""
    out = list(dict.fromkeys(e for e in listed(species) if e in SPECIES)) if species in SPECIES else []
    pick = IV_BRANCH.get(species)
    if pick and ivs is not None:
        out = [e for e in out if e not in pick or ivs[pick[e]] == max(ivs)]
    return out


def evolve_cost(species, into):
    """what evolving species into `into` costs: {"candy": n, "needs": [...]} (gamedata.evolve_cost), or None if the game
    data doesn't say. A shadow one costs what its plain form does"""
    plain_sid = species.removesuffix("_SHADOW")
    costs = (SPECIES.get(plain_sid, {}).get("family") or {}).get("costs") or {}
    return costs.get(into.removesuffix("_SHADOW"))


def family(species, ivs=None):
    """species plus every evolution reachable from it (with these IVs, if given)."""
    out, stack = [], [species]
    while stack:
        s = stack.pop()
        out.append(s)
        stack.extend(evolutions(s, ivs))
    return out


def tops(species, ivs=None):
    """final evolutions reachable from species (itself if final)."""
    return [s for s in family(species, ivs) if not evolutions(s)]


def lc_eligible(species):
    first = kin_parent(species) is None if species in PLAIN else "parent" not in (SPECIES[species].get("family") or {})
    return first and bool(evolutions(species))  # (a shadow's 'parent' is a shadow too: kin_parent drops it)


def levels_for(species, ivs, cpv, hpv):
    """the levels at which these exact IVs give this CP and HP (lowest first)"""
    base, ivs = SPECIES[species]["baseStats"], tuple(ivs)
    return [lv for lv in LEVELS if cp(base, ivs, lv) == cpv and hp(base, ivs, lv) == hpv]


def level_of(species, ivs, cpv, hpv):
    """the level these IVs give this CP and HP at (the lowest, if two levels share them), or None"""
    return min(levels_for(species, ivs, cpv, hpv), default=None)


@lru_cache(None)
def plays(form, cap):
    """this form can get near the league's cap: its 15/15/15 CP at level 50 is over cap - CP_ROOM (Great: over 1400,
    Ultra: over 2400, Little: over 400). A form that can't is never ranked there (Amaura in Ultra: 1541)"""
    return cp(SPECIES[form]["baseStats"], (15, 15, 15), MAX_LEVEL) > cap - CP_ROOM


CAPS = dict(LEAGUES)


def live(slot):
    """a (league, form) slot a name can still show: the form plays that league. A tuple of forms: live if any does"""
    tag, form = slot
    return any(f in SPECIES and plays(f, CAPS[tag]) for f in (form if isinstance(form, tuple) else (form,)))


def all_ranks(species, ivs, level=None):
    """[(league, rank, form)] for every eligible form/league.
    level: how far it's powered up now. Evolving keeps the level and nothing powers down, so a form whose CP
    at that level is already over the cap can never play there: that league/form is left out. So is a league the
    form can't get near the cap of (plays)."""
    out = []
    for s in [species] if species in OWN_ONLY else family(species, ivs):
        for tag, cap in LEAGUES:
            if tag == "L" and not (s == species and lc_eligible(s)):
                continue
            if not plays(s, cap):
                continue
            if level is not None and cp(SPECIES[s]["baseStats"], ivs, level) > cap:
                continue
            out.append((tag, rank(s, ivs, cap), s))
    return out


def could_rank(species):
    """some IVs of it make a Pvp name: a form of its line plays some league (all_ranks with no level: each league a
    form plays ranks every IV, so some are top 100). False only for a line that can't get near any cap (Shuckle,
    Delibird, Smeargle...). One not in the game master: True (not sure, so it's checked)"""
    if species not in SPECIES:
        return True
    forms = {species} if species in OWN_ONLY else {*family(species, (15, 15, 15)), *family(species, (0, 15, 15))}
    return any(plays(s, cap) and (tag != "L" or (s == species and lc_eligible(s)))
               for s in forms for tag, cap in LEAGUES)  # all_ranks' leagues, with no rank worked out: 0.1 s, not 85


def display(s):
    return SPECIES[s]["speciesName"].split(" (")[0]


def form_letter(form, top):
    a, b = display(form).lower(), display(top).lower()
    for i, ch in enumerate(a):
        if i >= len(b) or ch != b[i]:
            return ch
    return ""


# Eevee branches eight ways, so every form gets its own letter and the name lists every top-100 entry
EEVEE_LETTERS = {"EEVEE_NORMAL": "N", "VAPOREON_NORMAL": "v", "JOLTEON_NORMAL": "j", "FLAREON_NORMAL": "f", "ESPEON_NORMAL": "e",
                 "UMBREON_NORMAL": "u", "LEAFEON_NORMAL": "l", "GLACEON_NORMAL": "g", "SYLVEON_NORMAL": "s"}


def fits(ps, plus):
    """ps = list of league texts; the name with the fewest spaces dropped that fits, or None"""
    suffix = "+" if plus else ""
    for sep, head in ((" ", "Pvp "), ("", "Pvp "), ("", "Pvp")):
        n = head + sep.join(ps) + suffix
        if len(n) <= NAME_LEN:
            return n
    return None


def eevee_name(ranks):
    """every top-100 (league, form), best rank first whatever the league; ties go L, G, U.
    As many as fit, written in league order; if some don't fit, the last one that fit makes way for a +"""
    order = [t for t, _ in LEAGUES]
    hits = sorted(((tag, r, s) for tag, r, s in ranks if r <= TOP), key=lambda x: (x[1], order.index(x[0])))
    text = lambda tag, r, s: f"{tag}{'' if tag == 'L' else EEVEE_LETTERS[s]}{r}"
    if not hits:
        return None, []
    for k in range(len(hits), 0, -1):
        shown = sorted(hits[:k], key=lambda x: (order.index(x[0]), x[1]))
        n = fits([text(*h) for h in shown], k < len(hits))
        if n:
            return n, [f"left out {', '.join(text(*h) for h in hits[k:])}"] if k < len(hits) else []


def make_name(species, ivs, level=None, slots=None):
    """Returns (name or None, notes). level: see all_ranks. slots: name only these {(league, form): rank}
    (keeper_slots)"""
    ranks = all_ranks(species, ivs, level) if slots is None else [(t, r, s) for (t, s), r in slots.items()]
    if species == "EEVEE_NORMAL":
        return eevee_name(ranks)
    notes = []
    if species in IV_BRANCH and species not in OWN_ONLY and len(tops(species, ivs)) > 1:  # a tie: the game picks one of them at random.
        # The name goes by the best of them (the user, 2027-01-01)
        notes.append(f"{display(species)}'s IVs tie: it could become {', '.join(map(display, tops(species, ivs)))}; "
                     "named for its best one")
    best = {}
    for tag, r, s in ranks:
        if tag not in best or r < best[tag][0]:
            best[tag] = (r, s)
    parts = []  # (rank, text)
    for tag, _ in LEAGUES:
        if tag in best and best[tag][0] <= TOP:
            r, s = best[tag]
            letter = ""
            if tag != "L" and evolutions(s):
                t = tops(s, ivs)
                if len(t) > 1:
                    notes.append(f"{tag}: {display(s)} branches into {', '.join(map(display, t))}; letter picked vs {display(t[0])}, confirm with user")
                letter = form_letter(s, t[0])
            parts.append((r, f"{tag}{letter}{r}"))
    if not parts:
        return None, notes
    shown = {(tag, best[tag][1]) for tag in best if best[tag][0] <= TOP}
    plus = any(r <= TOP and evolutions(s) and (tag, s) not in shown and tag != "L" for tag, r, s in ranks)
    if plus:
        notes.append("+ because another lower evolution also makes top 100")

    while True:
        n = fits([t for _, t in parts], plus)
        if n:
            return n, notes
        worst = max(parts, key=lambda p: p[0])
        parts.remove(worst)
        notes.append(f"dropped {worst[1]} to fit")
        plus = True


# ---------- owned Pokémon: forms, lines and in-game searches (shared with /ivc) ----------

REGIONS = {"alolan": "alola", "galarian": "galar", "hisuian": "hisui", "paldean": "paldea"}
POOL_TERMS = {"shadow": "&shadow", "plain": "&!shadow", "lucky": "&lucky&", "dmax": "&dynamax,gigantamax", "gym": ""}
def base_name(sid):
    return PLAIN[sid]["speciesName"].split(" (")[0].lower()


def region(sid):
    """the region term of a regional form, or None. By its tags, else its id (Hisuian Decidueye has no tag)"""
    return next((REGIONS[t] for t in SPECIES[sid].get("tags") or [] if t in REGIONS), None) or \
        next((REGIONS[t] for w, t in gamedata.REGION_TAG.items() if w in sid.split("_")[1:]), None)


def search(sid, pool):
    """the in-game search for one species form in one pool. pool: shadow, plain, lucky, dmax, gym"""
    p = PLAIN[sid]
    s = str(p["dex"])
    others = sorted({region(o) for o in PLAIN if PLAIN[o]["dex"] == p["dex"] and region(o)})  # regional forms of this dex
    if pool != "gym" and (region(sid) or others):  # gym defenders: all of that dex number, any form
        s += "&" + (region(sid) or "&".join("!" + r for r in others))
    return s + POOL_TERMS[pool]


def is_gym(q):
    """a gym search ends in no pool term: it needs every CP"""
    return not q.endswith(tuple(t for t in POOL_TERMS.values() if t))


def line_searches(line, pool):
    """the searches for a whole evolution line in one pool: dex numbers OR'd with commas ('258,259,260&shadow').
    Species that need a different region filter get their own search."""
    groups = {}
    for s in line:
        d = str(PLAIN[s]["dex"])
        groups.setdefault(search(s, pool)[len(d):], []).append(d)
    return [",".join(dict.fromkeys(ds)) + rest for rest, ds in groups.items()]


# ---------- fallen out: best owned per league and form ----------
# A slot is (league, form): Great League as Charmeleon, Ultra League as Charizard, Little Cup as Charmander.
# Per slot only the best one owned keeps its place (ties keep). One that's beaten in every top-100 slot it has
# has fallen out. A name shows only the best form per league, so the other Pokémon's names can only make them look
# weaker than they are (safe: fewer fall). The one that falls is appraised again first, for all its slots.

def root(sid):
    """the first stage of sid's evolution tree. Another look of a form in its candy family's tree (same name and
    region, but no evolution reaches it: Pikachu costumes, Palafin Hero, Aegislash Blade) goes with that form, so a
    name read that gives every look stays one line. tree() leaves the look out: it is no extra final"""
    sid = LOOK_OF.get(sid, sid)
    while parent(sid):
        sid = parent(sid)
    return sid


def tree(sid):
    """every plain species from the line's first stage down, branches included"""
    return [s for s in family(root(sid)) if s in PLAIN]


def look_of(sid):
    """the form in sid's candy family's tree that sid is another look of (see root), or None"""
    if sid in PARENT or not kin_parent(sid):
        return None
    name = lambda s: base_name(s).split("_")[0]  # (PvPoke names some looks 'Palafin_hero')
    return next((t for t in family(kin_root(sid)) if t != sid and t in PLAIN and name(t) == name(sid)
                 and region(t) == region(sid)), None)


LOOK_OF = {s: look_of(s) for s in PLAIN if look_of(s)}


def letters(first):
    """{form: the letter a Pvp name gives it in G and U} for the tree from first. None for a tree that branches
    (Eevee aside): there the letter was picked by hand against one of the finals, so it can't be read back."""
    t = tree(first)
    if first == "EEVEE_NORMAL":
        return {s: EEVEE_LETTERS[s] for s in t if s in EEVEE_LETTERS}
    if len([s for s in t if not evolutions(s)]) != 1:
        return None
    return {s: form_letter(s, tops(s)[0]) if evolutions(s) else "" for s in t}


PVP_NAME = re.compile(r"P\S?p ?((?:[LGU][a-zN]?\d{1,3} ?)+)\+?")


def name_slots(name, first):
    """{(league, form): rank} a Pvp name shows, for the tree from first. None if it isn't a clean Pvp name
    (OCR garble, a rank over 100, a letter no form in the tree has). Two forms can share a letter (Charmander and
    Charmeleon are both m): then the form is a tuple of both, and it never matches a real slot."""
    m = PVP_NAME.fullmatch((name or "").strip())
    lets = letters(first)
    if not m or lets is None:
        return None
    out = {}
    for tag, letter, r in re.findall(r"([LGU])([a-zN]?)(\d{1,3})", m.group(1)):
        r = int(r)
        if tag == "L":
            form = first if not letter else None
        else:
            forms = tuple(sorted(f for f, l in lets.items() if l == letter))
            form = forms[0] if len(forms) == 1 else forms or None
        if form is None or not 1 <= r <= TOP or (tag, form) in out:
            return None
        out[(tag, form)] = r
    return out or None


def iv_slots(species, ivs, level=None):
    """{(league, form): rank} for every top-100 slot of an appraised Pokémon. level: see all_ranks"""
    out = {}
    for tag, r, s in all_ranks(species, tuple(ivs), level):
        if r <= TOP and s in PLAIN:
            out[(tag, s)] = min(r, out.get((tag, s), r))
    return out


def slots_name(first, slots):
    """the Pvp name for {(league, form): rank}, same rules as make_name. Used for a name that only shows the slots
    a Pokémon is still best in. None if slots is empty or the tree branches (Eevee aside)."""
    order = {s: i for i, s in enumerate(family(first))}
    ranks = [(tag, r, s) for (tag, s), r in sorted(slots.items(), key=lambda kv: order.get(kv[0][1], 99))]
    if not ranks or letters(first) is None:
        return None
    if first == "EEVEE_NORMAL":
        return eevee_name(ranks)[0]
    best = {}
    for tag, r, s in ranks:
        if tag not in best or r < best[tag][0]:
            best[tag] = (r, s)
    parts = [(best[tag][0], f"{tag}{'' if tag == 'L' else letters(first)[best[tag][1]]}{best[tag][0]}")
             for tag, _ in LEAGUES if tag in best]
    plus = any(evolutions(s) and (tag, s) != (tag, best[tag][1]) and tag != "L" for tag, r, s in ranks)
    while True:
        n = fits([t for _, t in parts], plus)
        if n:
            return n
        parts.remove(max(parts, key=lambda p: p[0]))
        plus = True


def kept(mine, others):
    """the slots of mine nobody in others beats (ties keep). A slot whose form can't be told (a tuple) always keeps.
    A slot the form can't play (an old name's, from before plays) never keeps"""
    return {slot: r for slot, r in mine.items() if live(slot) and
            (isinstance(slot[1], tuple) or not any(slot in o and o[slot] < r for _, o in others))}


def lost_why(slot, r, others, first):
    """why a slot didn't keep: who beats it, or that the form can't play that league"""
    if not live(slot):
        return f"{slot_text(slot, r, first)} too weak for that league (can't top {CAPS[slot[0]] - CP_ROOM} CP at 50)"
    return f"{slot_text(slot, r, first)} beaten by {min((o[slot], n) for n, o in others if slot in o)[1]!r}"


def plan_pool(members, first, same=lambda a, b: a == b, twins=lambda i, j: False):
    """members: [(name, slots, known)], slots {(league, form): rank}: the real ones if known (appraised), else what
    the name shows. -> one action per member:
      ("keep",)           nothing it shows is beaten
      ("check", why, all) unknown, and something it shows is beaten (all: everything it shows): appraise it
      ("rename", new)     known, still best somewhere, but the name should show different slots
      ("fallen", why)     known, beaten everywhere
    Others' slots all count, also the ones their own names drop: whoever beat those beats the same ones.
    twins(i, j): j may be i read another way (OCR), so it doesn't count against i."""
    out = []
    for i, (name, slots, known) in enumerate(members):
        others = [(n, s) for j, (n, s, _) in enumerate(members) if j != i and not twins(i, j)]
        k = kept(slots, others)
        beaten = [lost_why(sl, r, others, first) for sl, r in slots.items() if sl not in k]
        if not known:
            out.append(("check", beaten, len(k) == 0) if beaten else ("keep",))
        elif not k:
            out.append(("fallen", beaten))
        else:
            new = slots_name(first, k)
            out.append(("keep",) if new is None or same(name, new) else ("rename", new))
    return out


def slot_text(slot, r, first):
    tag, form = slot
    forms = form if isinstance(form, tuple) else (form,)
    return f"{tag}{'' if tag == 'L' else (letters(first) or {}).get(forms[0], '?')}{r} ({' or '.join(map(display, forms))})"


def fallen(mine, others, first):
    """mine: {slot: rank}. others: [(name, {slot: rank})] of everything else owned in the pool.
    -> (fallen?, why). Fallen when every slot of mine has someone strictly better."""
    if not mine:
        return False, ["no top-100 slot"]
    why = []
    for slot, r in sorted(mine.items(), key=lambda kv: kv[1]):
        if not live(slot):
            why.append(lost_why(slot, r, others, first))
            continue
        if isinstance(slot[1], tuple):
            return False, [f"{slot_text(slot, r, first)}: can't tell which form"]
        better = sorted((o[slot], n) for n, o in others if slot in o and o[slot] < r)
        if not better:
            return False, [f"best owned for {slot_text(slot, r, first)}"]
        why.append(f"{slot_text(slot, r, first)} beaten by {better[0][1]!r}")
    return True, why


def fmt_ranks(species, ivs, level=None):
    return " ".join(f"{t}{r}({display(s)})" for t, r, s in all_ranks(species, ivs, level) if r <= 500)


def cmd_check(species, cpv, hpv, stars, near=None):
    """stars -1 = any. near = (a, d, h) from the bars: keep combos within 1 of it on every stat."""
    base = SPECIES[species]["baseStats"]
    lo, hi = STAR_RANGES.get(stars, (0, 45))
    rows = []
    for lv in LEVELS:
        for a in range(16):
            for d in range(16):
                for h in range(16):
                    if near and max(abs(x - y) for x, y in zip((a, d, h), near)) > 1:
                        continue
                    if lo <= a + d + h <= hi and cp(base, (a, d, h), lv) == cpv and hp(base, (a, d, h), lv) == hpv:
                        n, notes = make_name(species, (a, d, h), lv)
                        exact = near == (a, d, h)
                        rows.append((n or "NOPE", exact))
                        print(f"L{lv:<5} {a:>2}/{d:>2}/{h:>2}{' *' if exact else '  '} {n or 'NOPE':<13} {fmt_ranks(species, (a, d, h), lv)}  {'; '.join(notes)}")
    outcomes = sorted({r[0] for r in rows})
    exact = [r[0] for r in rows if r[1]]
    if not rows:
        print("VERDICT: NO MATCH (misread CP, HP, stars, bars or species)")
    elif len(outcomes) == 1:
        print(f"VERDICT: {outcomes[0]} (every candidate agrees)")
    elif len(exact) == 1:
        print(f"VERDICT: {exact[0]} (bar reading * picks it; neighbours differ: {outcomes})")
    else:
        print(f"VERDICT: NEED BARS (outcomes differ: {outcomes})")


def cascade(first, owned):
    """plays plan_pool to the end like act-fallen does: owned = {name: its real slots}. Checks get appraised,
    renames get done, again until nothing changes. -> {first name: final name or 'fallen'}"""
    names, known, gone = {n: n for n in owned}, set(), set()
    for _ in range(10):
        live = [n for n in owned if n not in gone]
        acts = plan_pool([(names[n], owned[n] if n in known else name_slots(names[n], first), n in known)
                          for n in live], first)
        if all(a[0] == "keep" for a in acts):
            break
        for n, a in zip(live, acts):
            if a[0] == "check":
                known.add(n)
            elif a[0] == "rename":
                names[n] = a[1]
            elif a[0] == "fallen":
                names[n] = "fallen"
    return names


# magnemite line: magneton is t, magnemite m
MT = lambda **kw: {({"L": ("L", "MAGNEMITE_NORMAL"), "Gt": ("G", "MAGNETON_NORMAL"), "Gm": ("G", "MAGNEMITE_NORMAL"),
                     "U": ("U", "MAGNEZONE_NORMAL")}[k]): r for k, r in kw.items()}
CASCADES = [
    # the new Gt3 beats A's Gt17. A's name had no room for U99; now it does, and U99 beats B's U100.
    # B's Gt50 was beaten by the new one already, so B has nothing left.
    ("MAGNEMITE_NORMAL", {"PvpL15Gt17+": MT(L=15, Gt=17, U=99), "Pvp Gt50 U100": MT(Gt=50, U=100), "Pvp Gt3": MT(Gt=3)},
     {"PvpL15Gt17+": "Pvp L15 U99", "Pvp Gt50 U100": "fallen", "Pvp Gt3": "Pvp Gt3"}),
    # nobody beats anybody: nothing changes
    ("MAGNEMITE_NORMAL", {"Pvp L4": MT(L=4), "Pvp Gt9": MT(Gt=9), "Pvp U2": MT(U=2)},
     {"Pvp L4": "Pvp L4", "Pvp Gt9": "Pvp Gt9", "Pvp U2": "Pvp U2"}),
    # the new one is beaten in G by an older one: the new one gets trimmed too. Ties keep.
    ("MAGNEMITE_NORMAL", {"Pvp Gt5 U40": MT(Gt=5, U=40), "Pvp Gt3": MT(Gt=3), "Pvp U40": MT(U=40)},
     {"Pvp Gt5 U40": "Pvp U40", "Pvp Gt3": "Pvp Gt3", "Pvp U40": "Pvp U40"}),
]


def to_sid(name):
    """a species id from what a person types: the id itself, an old PvPoke id (meditite, stunfisk_galarian), or a name
    in any case (meditite -> MEDITITE_NORMAL). Unknown names come back as typed."""
    for x in (name, GM.get("renamed", {}).get(name), name.upper(), name.upper() + "_NORMAL"):
        if x in SPECIES:
            return x
    return name


def test():
    """every name make_name gives must read back (name_slots) as the ranks it was made from"""
    import random
    rnd, bad, n = random.Random(1), 0, 0
    for sp in ("CHARMANDER_NORMAL", "CHARMELEON_NORMAL", "MAGNEMITE_NORMAL", "EEVEE_NORMAL", "VULPIX_ALOLA", "RATTATA_NORMAL", "RATTATA_ALOLA",
               "BULBASAUR_NORMAL", "AZURILL_NORMAL", "MARILL_NORMAL", "DRATINI_NORMAL", "ODDISH_NORMAL", "MEDICHAM_NORMAL", "REGISTEEL_NORMAL"):
        for _ in range(150):
            ivs = tuple(rnd.randint(0, 15) for _ in range(3))
            name, _ = make_name(sp, ivs)
            if not name:
                continue
            got, full = name_slots(name, root(sp)), iv_slots(sp, ivs)
            if letters(root(sp)) is None:
                ok = got is None
            else:  # a shared letter (Charmander/Charmeleon m) must hold the rank of one of its forms
                ok = got is not None and all(any(full.get((k[0], f)) == r for f in k[1]) if isinstance(k[1], tuple)
                                             else full.get(k) == r for k, r in got.items())
            n += 1
            if not ok:
                bad += 1
                print(f"BAD {sp} {ivs} {name!r}: read {got}, ranks {full}")
            if letters(root(sp)) is not None and slots_name(root(sp), iv_slots(sp, ivs)) != name:
                bad += 1
                print(f"BAD {sp} {ivs}: make_name {name!r}, slots_name {slots_name(root(sp), iv_slots(sp, ivs))!r}")
    checks = [(name_slots("Pvp G9", "RATTATA_NORMAL"), {("G", "RATICATE_NORMAL"): 9}),
              (name_slots("Pvp L5Gm15U35", "CHARMANDER_NORMAL"), {("L", "CHARMANDER_NORMAL"): 5, ("G", ("CHARMANDER_NORMAL", "CHARMELEON_NORMAL")): 15,
                                                           ("U", "CHARIZARD_NORMAL"): 35}),
              (name_slots("Pvp Gt15", "MAGNEMITE_NORMAL"), {("G", "MAGNETON_NORMAL"): 15}),
              (fallen({("G", ("CHARMANDER_NORMAL", "CHARMELEON_NORMAL")): 5}, [("Pvp G1", {("G", ("CHARMANDER_NORMAL", "CHARMELEON_NORMAL")): 1})],
                      "CHARMANDER_NORMAL")[0], False),
              (name_slots("Pvp G150", "CHARMANDER_NORMAL"), None), (name_slots("Pvp Gq5", "CHARMANDER_NORMAL"), None),
              (name_slots("Pvp G5", "ODDISH_NORMAL"), None), (name_slots("PvpGN45Uu28+", "EEVEE_NORMAL"),
                                                       {("G", "EEVEE_NORMAL"): 45, ("U", "UMBREON_NORMAL"): 28}),
              (fallen({("G", "CHARIZARD_NORMAL"): 5}, [("Pvp G5", {("G", "CHARIZARD_NORMAL"): 5})], "CHARMANDER_NORMAL")[0], False),
              (fallen({("G", "CHARIZARD_NORMAL"): 5}, [("Pvp G4", {("G", "CHARIZARD_NORMAL"): 4})], "CHARMANDER_NORMAL")[0], True),
              (fallen({("G", "CHARIZARD_NORMAL"): 5, ("U", "CHARIZARD_NORMAL"): 2}, [("Pvp G4", {("G", "CHARIZARD_NORMAL"): 4})],
                      "CHARMANDER_NORMAL")[0], False)]
    checks += [(cascade(*c[:2]), c[2]) for c in CASCADES]
    # a form ranks a league only if 15/15/15 at 50 tops the cap minus 100: Amaura (1541) plays Great, not Ultra
    checks += [(plays("AMAURA_NORMAL", 1500), True), (plays("AMAURA_NORMAL", 2500), False), (plays("RAICHU_NORMAL", 2500), True),
               (make_name("AMAURA_NORMAL", (14, 14, 15))[0], "Pvp Gm38"),
               (plan_pool([("Pvp Gm38 Um9", name_slots("Pvp Gm38 Um9", "AMAURA_NORMAL"), False)], "AMAURA_NORMAL")[0][0], "check"),
               (plan_pool([("Pvp Gm38 Um9", iv_slots("AMAURA_NORMAL", (14, 14, 15)), True)], "AMAURA_NORMAL")[0], ("rename", "Pvp Gm38")),
               (fallen({("U", "AMAURA_NORMAL"): 9}, [], "AMAURA_NORMAL")[0], True)]
    # Tyrogue goes by its highest IV; a tie keeps every tied one
    checks += [({f for _, _, f in all_ranks("TYROGUE_NORMAL", (15, 10, 12))}, {"TYROGUE_NORMAL", "HITMONLEE_NORMAL"}),
               (tops("TYROGUE_NORMAL", (3, 14, 9)), ["HITMONCHAN_NORMAL"]), (tops("TYROGUE_NORMAL", (0, 1, 2)), ["HITMONTOP_NORMAL"]),
               (sorted(tops("TYROGUE_NORMAL", (12, 4, 12))), ["HITMONLEE_NORMAL", "HITMONTOP_NORMAL"]), (len(tops("TYROGUE_NORMAL", (7, 7, 7))), 3),
               (len(tops("TYROGUE_NORMAL")), 3), (make_name("TYROGUE_NORMAL", (0, 5, 15)), ("Pvp G40", [])),
               # a tie is named for its best one, and nobody is asked (the user, 2027-01-01)
               (any("confirm" in x for t in ((11, 14, 14), (0, 13, 13), (13, 14, 14)) for x in make_name("TYROGUE_NORMAL", t)[1]), False),
               (bool(make_name("TYROGUE_NORMAL", (13, 14, 14))[0]), True)]
    # the giver's bar: top 20 in a league the form is viable in. Two made-up ones, with the rankings' own best and worst
    best, weak = meta("G")[0].removesuffix("_SHADOW"), next(s for s in PLAIN if not viable(s, "G") and not viable(s, "G", True))
    sl = {("G", best): GIVER_TOP, ("U", best): GIVER_TOP + 1, ("G", weak): 1}
    is_shadow_best = is_shadow(meta("G")[0])
    checks += [(keeper_slots(sl, rules.GIVER, is_shadow_best), {("G", best): GIVER_TOP}), (keeper_slots(sl, rules.TAKER), sl),
               (keeper_slots({}, rules.GIVER), {}), (make_name(best, (0, 15, 15), slots={}), (None, [])),
               (make_name("AMAURA_NORMAL", (14, 14, 15), slots=iv_slots("AMAURA_NORMAL", (14, 14, 15)))[0], "Pvp Gm38")]
    for i, (got, want) in enumerate(checks):
        if got != want:
            bad += 1
            print(f"BAD check {i}: {got!r}, wanted {want!r}")
    print(f"{n} names read back, {len(checks)} checks, {bad} bad")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
    cmd, sp = sys.argv[1], to_sid(sys.argv[2])
    if sp not in SPECIES:
        sys.exit(f"unknown species {sp!r}; close matches: {[s for s in SPECIES if sp.split('_')[0] in s][:10]}")
    near = None
    if "--near" in sys.argv:
        i = sys.argv.index("--near")
        near = tuple(int(x) for x in sys.argv[i + 1].split("/"))
        del sys.argv[i:i + 2]
    if "--own" in sys.argv:
        sys.argv.remove("--own")
        OWN_ONLY.add(sp)
    if cmd == "slots":
        print(name_slots(sys.argv[3], root(sp)))
        sys.exit()
    nums = [int(x) for x in sys.argv[3:]]
    if cmd == "check":
        cmd_check(sp, *nums, near=near)
    elif cmd == "rank":
        for s in family(sp, tuple(nums)):
            print(display(s), [(t, r) for t, r, f in all_ranks(sp, tuple(nums)) if f == s])
    elif cmd == "name":
        n, notes = make_name(sp, tuple(nums))
        print(n or "NOPE", *notes, sep="\n  ")
