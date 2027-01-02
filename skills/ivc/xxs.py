#!/usr/bin/env python3
"""/ivc's rules for an xxs one in #IVC that isn't a top IV copy (the user, 2026-11-27). A top IV copy (any /ivc keep:
a spot, a gym spot, 98%+, a raid team) is kept first, by sort.py: its /ivc name with xxs on the end, never evolved
(it may need a move it learns by evolving). Both accounts. For the rest, plan() says how far to evolve and the final
tag:

  traded (either account): evolve to the stop. A fork or a special need -> Evo (IVC off). The end -> Transfer.
  Any Transfer here, for a Dynamax or Gigantamax one of a line kept for Max Battle candy (Duraludon) or of a
    legendary (verdict.max_kept) -> a favorite named xxs, IVC off, instead.
  untraded, HashTagAJay: it holds (or ties) a small-side record, or some stage of its line would set a sure one or
    fill an empty xxs Pokédex entry -> evolve to the stop. A fork or a special need -> Evo. The end -> GIV, named xxs.
    Else a maybe record on its line, with more than MAYBE_CANDY x the evolving's candy -> the same evolving.
    Else -> GIV, named xxs (for now: the user may change it if CyrillJan has the platinum xxs medal).
  untraded, CyrillJan: some stage of its line (itself too) would set a sure or maybe record or fill an empty xxs
    entry in HashTagAJay's Pokédex -> GIV, named xxs (a trade costs no candy: a maybe is worth it, the user
    2026-12-11). Else some later stage would set a sure record in CyrillJan's own -> evolve to the stop. A fork or a
    special need -> Evo. The end -> GIV, named xxs. Else a maybe record in CyrillJan's own, with more than
    MAYBE_CANDY x the evolving's candy -> evolve to the stop (a fork or a special need -> Evo), the end -> Transfer
    (a record stays after its holder is transferred). Else -> Transfer.
  untraded, either account, first (first(): the rules verdict.py runs before its xxs step, in its order): a
    regional for by hand, caught in rules.LUCKY_YEARS -> GuaranteedLucky, Luckydex, caught rules.OLD_AGE days ago or
    more -> Old, a medal weight, a top Dynamax one -> Reroll, the species lists' Reroll or GIV. No evolving. Catch
    date not read -> unsure. Only when none of them fits do the HashTagAJay and CyrillJan rules below run.

The stop: the first stage with two or more evolutions (a fork: the user picks), or whose evolution needs more than
candy (an item, a quest, a buddy walk, a gender, a trade: gamedata.evolve_cost), or the end of the line. "Its line" is
every species it can still evolve into, past a fork too (the whole line counts, the user 2026-11-27), each one's size
worked out by evosize.py. A sure record is worth any candy. A maybe one (evosize.maybe_small: a tie on the page can
still be a record, 2026-12-11: a Wigglytuff and an Eelektross both set CyrillJan records as maybes) is worth an
evolve only when the family has more than MAYBE_CANDY x the evolving's candy (the user, 2026-12-11), and a trade
to HashTagAJay always.

Before those (the user, 2027-01-01): an untraded shadow of a strong line gets Special (evolve it first, trade it, or both:
the user picks), and an Unown's GIV, or the Transfer of a red or blue Flabebe, Floette or Florges, is Remote Trade + RT.

Unsure (tag None: it's left as it is, IVC on, for the not-sure list): a "nothing found" answer (CyrillJan's Transfer,
HashTagAJay's plain GIV) that rests on data not read yet (HashTagAJay's xxs page never read, a species of its line with
no dex_records row), and a GIV for one that can't be traded (a shadow,
a mythical, Gimmighoul, Gholdengo: can_trade() says).

act() does it on the phone, on the open page of one /ivc's sort sent to the door: the weight, height, traded or
not and the candy read off the page, then the evolving (../shared/evolve.py), the tag and the name. Short of candy
for the whole way -> Evo, IVC off.

  python3 xxs.py plan <account> <species> <kg> <m> [traded]   -> the plan for one
  python3 xxs.py test                                          -> run the examples
"""
import datetime, os, sys
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import pvp, evosize, rules

TAKER, GIVER = rules.TAKER, rules.GIVER
NAME = "xxs"
MAYBE_CANDY = 7  # a maybe record is worth evolving for with more than this many times the evolving's candy
AWAY = "Remote Trade + RT"  # a Plan tag: both tags, star off, its name cleared
KEEP = "keep"  # a Plan tag: no tag, IVC off, star on, named xxs (verdict.max_kept)


def can_trade(sid, shadow):
    """can it go to the other account at all"""
    tags = pvp.SPECIES[sid.removesuffix("_SHADOW")].get("tags") or []
    return not shadow and not pvp.is_shadow(sid) and dex(sid) not in rules.NEVER_TRADED and "mythical" not in tags


@dataclass
class Plan:
    path: list  # the species to evolve into, in order (empty: no evolving)
    tag: str  # its final tag: rules.EVO, 'Transfer', 'GIV', AWAY (two tags) or KEEP (a favorite, no tag), or None: unsure, left as it is
    name: str = None  # the nickname to give it, or None to leave it
    candy: int = 0  # what the evolving costs
    why: list = field(default_factory=list)
    short: tuple = None  # a maybe record's evolving: (tag, name) instead, no evolving, when the family has no more
    # than MAYBE_CANDY x candy


def pvp_first(p, account, sid, shadow, ivs, judged):
    """a Transfer plan is checked for PvP first, as verdict.pvp_first (the user, 2026-12-01): IVs that make a Pvp name
    -> PvpC, not evolved (its PvP pick may be this stage). judged: /pvpc's door already gave it a tag. IVs not read:
    unsure"""
    if judged:
        return p
    if ivs is None:
        return Plan([], None, None, 0, p.why + ["unsure: IVs not read (a Transfer is checked for PvP first)"])
    import verdict
    f = verdict.Facts(account=account, sids=[sid], ivs=tuple(ivs), iv_sum=sum(ivs), shadow=bool(shadow))
    v = verdict.pvp_first(f, verdict.tag("Transfer", why="; ".join(p.why)))
    return Plan([], "PvpC", None, 0, p.why + [v.why]) if v.tags == ("PvpC",) else p


def chain(sid, gender=None):
    """-> (the stages it evolves through to its stop, why it stops: 'end', 'fork' or what the next one needs). gender
    ('male', 'female' or None: not read): an evolution only the other gender gets is the end (a male Combee)"""
    path, cur, seen = [], sid, {sid}
    while True:
        kids = pvp.evolutions(cur)
        if not kids:
            return path, "end"
        if len(kids) > 1:
            return path, "fork"
        cost = pvp.evolve_cost(cur, kids[0])
        if cost is None:
            return path, "no cost in the game data"
        if gender and any(n.startswith("gender ") and n.split()[1].lower() != gender for n in cost["needs"]):
            return path, "end"
        if cost["needs"]:
            return path, ", ".join(cost["needs"])
        if kids[0] in seen:
            return path, "end"
        seen.add(kids[0])
        path.append(kids[0])
        cur = kids[0]


def path_candy(sid, path):
    total, cur = 0, sid
    for s in path:
        total += pvp.evolve_cost(cur, s)["candy"]
        cur = s
    return total


def line(sid):
    """every species it can still become, past forks too (not itself)"""
    return [s for s in pvp.family(sid) if s != sid]


def dex(sid):
    return pvp.SPECIES[sid]["dex"]


def gains(sid, kg, m, stages, records, missing, maybe=False):
    """what each stage would give one account: a sure small-side record (records: {dex: dex_records row}) or an empty
    xxs entry (missing: its xxs page's missing dex numbers, None: not read). -> ['Ivysaur: shortest', ...]. maybe:
    only the records it could set but not surely (evosize.maybe_small) -> ['Ivysaur: maybe shortest', ...]"""
    out = []
    for s in stages:
        name = pvp.SPECIES[s]["speciesName"]
        if missing is not None and dex(s) in missing and not maybe:
            out.append(f"{name}: empty xxs entry")
        rec = records.get(dex(s))
        if rec is None:
            continue
        size = (m - evosize.ROUND, m + evosize.ROUND, kg - evosize.ROUND, kg + evosize.ROUND) if s == sid \
            else evosize.after(sid, s, kg, m)
        if size:
            out += [f"{name}: maybe {w}" for w in evosize.maybe_small(size, rec)] if maybe else \
                [f"{name}: {w}" for w in evosize.sure_small(size, rec)]
    return out


def evolve(sid, why, end_tag, end_name, gender=None):
    """evolve to the stop: a fork or a special need -> Evo, the end -> end_tag"""
    path, stop = chain(sid, gender)
    if stop == "end":
        return Plan(path, end_tag, end_name, path_candy(sid, path), why + ["end of its line"])
    return Plan(path, rules.EVO, None, path_candy(sid, path), why + [f"stops before a {stop}" if stop == "fork"
                                                                       else f"next needs {stop}"])


def evolve_maybe(sid, why, end_tag, end_name, gender, short):
    """evolve() for a maybe record: only with more than MAYBE_CANDY x its candy (act checks), else short (tag, name)"""
    p = evolve(sid, why, end_tag, end_name, gender)
    p.short = short
    return p


def afford(p, have):
    """a maybe record's evolving, with have candy (None: not read): over MAYBE_CANDY x its candy, or its short plan"""
    if p.short and p.path and (have is None or have <= MAYBE_CANDY * p.candy):
        return Plan([], *p.short, 0, p.why + [f"a maybe record, {have} candy: not over {MAYBE_CANDY} x {p.candy}"])
    return p


def unread(sid, records, missing, stages):
    """what's not read yet that a Transfer would rest on -> a reason, or None"""
    if missing[TAKER] is None:
        return "HashTagAJay's xxs page not read (pogo.py dex xxs)"
    no_row = [pvp.SPECIES[s]["speciesName"] for s, acct in stages if dex(s) not in records[acct]]
    return f"no record box read for {', '.join(no_row[:3])}" if no_row else None


def first(account, sid, kg, caught, dmax, gender, t, today=None):
    """the rules verdict.py's usual() runs before its xxs step, for an untraded one, in its order (the user,
    2026-12-01: an old xxs Yamper and four ★100% holes got Transfer here). t: verdict.tables(verdict.TO[account]).
    -> Plan with no evolving, or None: on to the xxs rules"""
    import verdict
    to = verdict.TO[account]
    if to == GIVER and sid in t.get("by_hand", ()):
        return Plan([], None, why=["unsure: regional, likely a special trade, by hand"])
    if caught is None:
        return Plan([], None, why=["unsure: untraded, catch date not read"])
    age = verdict.age_of(caught, today)
    if age == "lucky":
        return Plan([], "GuaranteedLucky", why=[f"untraded, caught {caught.year}: lucky once traded"])
    if "missing" in t:
        return Plan([], None, why=[f"unsure: no species lists for {to}: {t['missing']}"])
    why = t["why"].get(sid)
    if to == TAKER and why and why[0] == "Luckydex":
        g = t["lucky"].get(sid, "")
        if g and gender is None:
            return Plan([], None, why=["unsure: gender not read (Luckydex wants one gender)"])
        if not g or g == gender:
            return Plan([], "Luckydex", why=[why[1]])
    if age == "old":
        return Plan([], rules.OLD, why=[f"untraded, caught {caught}: {verdict.OLD_DAYS}+ days ago"])
    if to == GIVER and dex(sid) in verdict.MEDALS:
        fits, (lo, hi) = verdict.MEDALS[dex(sid)]
        if kg is None or not lo <= kg <= hi:
            return Plan([], None, why=[f"unsure: medal one, weight read {kg}"])
        if fits(kg):
            return Plan([], "GIV", why=[f"medal: {kg} kg"])
    if dmax and sid in t.get("dmax_top", {}):
        return Plan([], "Reroll", why=[f"Dynamax, {t['dmax_top'][sid]}"])
    if why and why[0] in ("Reroll", "GIV"):
        return Plan([], why[0], why=[why[1]])
    return None


def plan(account, sid, kg, m, traded, records, missing, shadow=False, gender=None, dmax=False, caught=None,
         t=None, today=None, form=None):
    """records, missing: {account: dex_records rows by dex number}, {account: the xxs page's missing numbers or None}.
    gender: 'male', 'female' or None (not read). dmax: a Dynamax or Gigantamax one. caught: the catch date read off
    the page (None: not read). t: verdict.tables(verdict.TO[account]) (None: loaded here).
    form: its flower's color (colorform.py; None: not read)"""
    p = None
    if not traded:
        if t is None:
            import verdict
            t = verdict.tables(verdict.TO[account])
        if (shadow or pvp.is_shadow(sid)) and sid.removesuffix("_SHADOW") in t.get("strong", ()):
            return Plan([], "Special", NAME, why=["a shadow in a strong line: evolve it first or trade it, the user picks"])
        p = first(account, sid, kg, caught, dmax, gender, t, today)
    p = p or judge(account, sid, kg, m, traded, records, missing, gender)
    if not traded and not shadow and dex(sid) == rules.UNOWN and p.tag == "GIV":
        return Plan([], AWAY, None, 0, p.why + ["Unown: never GIV"])
    if not traded and not shadow and dex(sid) in rules.AWAY_DEX and p.tag == "Transfer":
        if form is None:
            return Plan(p.path, None, None, p.candy, p.why + ["unsure: its flower's color not read"])
        if form in rules.AWAY_FORMS:
            return Plan([], AWAY, None, 0, p.why + [f"a {form.lower()} one: not native here"])
    if p.tag == "Transfer":
        import verdict  # (a Max Battle candy line or a legendary that can Dynamax: a favorite, the user 2026-11-29)
        if got := verdict.max_kept(p.path[-1] if p.path else sid, "Transfer", dmax):
            kind, why = got
            return Plan(p.path, KEEP if kind == "keep" else None, NAME if kind == "keep" else None, p.candy,
                        p.why + [why])
    if p.tag in ("GIV", "Reroll", "Luckydex") and not can_trade(sid, shadow):
        return Plan(p.path, None, None, p.candy, p.why + ["but it can't be traded: unsure, by hand"])
    return p


def judge(account, sid, kg, m, traded, records, missing, gender):
    if traded:
        return evolve(sid, ["traded"], "Transfer", None, gender)
    if account == TAKER:
        here = evosize.holds_small(kg, m, records[TAKER].get(dex(sid)) or {})
        got = [f"holds {w}" for w in here] + gains(sid, kg, m, line(sid), records[TAKER], missing[TAKER])
        if got:
            return evolve(sid, got, "GIV", NAME, gender)
        if maybe := gains(sid, kg, m, line(sid), records[TAKER], None, maybe=True):
            return evolve_maybe(sid, maybe, "GIV", NAME, gender, ("GIV", NAME))
        if why := unread(sid, records, missing, [(s, TAKER) for s in line(sid)]):
            return Plan([], None, None, 0, [f"unsure: {why}"])
        return Plan([], "GIV", NAME, 0, ["no record or xxs entry on HashTagAJay: GIV for CyrillJan"])
    there = gains(sid, kg, m, [sid] + line(sid), records[TAKER], missing[TAKER])
    if there:
        return Plan([], "GIV", NAME, 0, [f"for HashTagAJay: {', '.join(there[:3])}"])
    if there := gains(sid, kg, m, [sid] + line(sid), records[TAKER], None, maybe=True):
        return Plan([], "GIV", NAME, 0, [f"for HashTagAJay: {', '.join(there[:3])}"])
    mine = gains(sid, kg, m, line(sid), records[GIVER], None)
    if mine:
        return evolve(sid, mine, "GIV", NAME, gender)
    if maybe := gains(sid, kg, m, line(sid), records[GIVER], None, maybe=True):
        return evolve_maybe(sid, maybe, "Transfer", None, gender, ("Transfer", None))
    if why := unread(sid, records, missing, [(s, TAKER) for s in [sid] + line(sid)] + [(s, GIVER) for s in line(sid)]):
        return Plan([], None, None, 0, [f"unsure: {why}"])
    return Plan([], "Transfer", None, 0, ["no record on either account"])


def load():
    """(records, missing) for both accounts, from the Pokémon database and the newest xxs page read"""
    import pokedb
    sys.path.insert(0, os.path.join(HERE, "..", "dex"))
    import dex as dexpage
    records = {a: pokedb.records(a) for a in (TAKER, GIVER)}
    missing = {}
    for a in (TAKER, GIVER):
        got, _ = dexpage.latest("xxs", a)
        missing[a] = set(got) if got is not None else None
    return records, missing


# ---------- on the phone ----------

TAG = "IVC"
STATE = {}  # load()'s records and missing, read once a run and kept up to date as /ivc evolves


def learned(records, missing, account, sid, kg, m):
    """account owns sid at kg and m now (it just evolved into it): its record box and xxs page as the game has them
    now, so the next xxs one of the line is judged against them"""
    rec = records[account].setdefault(dex(sid), {"kg_min": None, "kg_max": None, "m_min": None, "m_max": None})
    for k, v in (("kg_min", kg), ("m_min", m)):
        if v is not None and (rec.get(k) is None or v < rec[k]):
            rec[k] = v
    for k, v in (("kg_max", kg), ("m_max", m)):
        if v is not None and (rec.get(k) is None or v > rec[k]):
            rec[k] = v
    if missing.get(account) is not None:
        missing[account].discard(dex(sid))


def act(account, sid, shadow, tile, ivs=None):
    """on the open detail page of an xxs one sort.decide sent to the door: plan it, evolve it along its line, then
    tag and name it. tile: (name, CP) as the walk read it. -> its final tag, or door.UNSURE (left as it is, IVC on,
    on the not-sure list)"""
    import base, colorform, door, evolve, names, powerup, tagsheet, ui
    from base import log
    if not STATE:
        STATE["records"], STATE["missing"] = load()
    records, missing = STATE["records"], STATE["missing"]
    info, texts, _ = base.steady_detail()
    _, hp, kg, m = base.who(info)
    door.powerup, door.tagsheet = door.powerup or powerup, door.tagsheet or tagsheet  # (Door() sets these; its
    # page_bottom needs no Door)
    page = door.Door.page_bottom(None, info) if kg is not None and m is not None else {}
    lucky = any(ui.norm(t[4]).startswith("LUCKY POK") for t in texts)  # only a trade makes one lucky
    traded = True if lucky else page.get("traded")
    if kg is None or m is None or traded is None:
        p = Plan([], None, why=[f"unsure: read {kg} kg, {m} m, traded {traded}"])
    else:
        icons = door.tile_icons(info)
        p = plan(account, sid, kg, m, traded, records, missing, shadow, dmax=base.dynamax(texts),
                 caught=page.get("caught"), form=colorform.form_of([sid], icons.get("shiny"), icons.get("background")))
    have = page.get("candy")
    p = afford(p, have)
    if p.tag == "Transfer":
        p = pvp_first(p, account, sid, shadow, ivs, door.was_pvp_cleared(account, [sid], ivs))
    log(f"  xxs: {sid} {kg} kg {m} m, {'traded' if traded else 'untraded'}, {have} candy -> "
        f"{' -> '.join(p.path) or 'no evolving'}{f' ({p.candy} candy)' if p.path else ''}, then {p.tag}: {'; '.join(p.why)}")
    if p.tag is None:  # not on the door's not-sure list: that list is skipped until verdict, door or rules change,
        # and most of these are sure once `pogo.py dex xxs` has read the xxs page. So each run opens it again
        return door.UNSURE
    tag, name = p.tag, p.name
    if p.path and (have is None or have < p.candy):
        log(f"  xxs: {have} candy, its line needs {p.candy}: {rules.EVO}, IVC off")
        tag, name = rules.EVO, None
    elif p.path:
        at = sid
        for s in p.path:
            if evolve.evolve_one(False, True) is None:
                base.keep_capture("xxs-noevolve")
                log(f"  xxs: no EVOLVE row on {at}: {rules.EVO}, IVC off")
                tag, name = rules.EVO, None
                break
            info, texts = evolve.evolved()
            _, _, kg, m = base.who(info)
            learned(records, missing, account, s, kg, m)
            log(f"  xxs: evolved into {s}: {kg} kg {m} m")
            at = s
    if name:
        base.do_rename(name, names.same_name)
    else:  # an IV name on a Transfer or Evo one would rank as a rival in the pools
        base.clear_name()
    if tag == KEEP:
        base.set_star(True)
    if tag == AWAY:
        base.set_star(False)
    base.set_tags(on={KEEP: [], AWAY: ["Remote Trade", "RT"]}.get(tag, [tag]), off=[TAG])
    return tag


def test():
    bad = 0

    def check(what, got, want):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {what}: {got}" + ("" if ok else f" (want {want})"))

    box = lambda kg, m: {"kg_min": kg, "kg_max": 99, "m_min": m, "m_max": 9}
    none = {TAKER: {}, GIVER: {}}
    unread = {TAKER: None, GIVER: None}
    day = datetime.date(2026, 12, 1)
    no_lists = {"why": {}, "lucky": {}, "by_hand": set(), "dmax_top": {}}

    def p(*a, caught=datetime.date(2026, 11, 1), t=no_lists):
        r = plan(*a, caught=caught, t=t, today=day)
        return r.path, r.tag, r.name
    check("traded dynamax duraludon: kept for Max Battle candy",
          p(TAKER, "DURALUDON_NORMAL", 30.0, 0.8, True, none, unread, False, None, True), ([], KEEP, NAME))
    check("traded plain duraludon: Transfer", p(TAKER, "DURALUDON_NORMAL", 30.0, 0.8, True, none, unread),
          ([], "Transfer", None))  # (Archaludon needs an item: no evolving)
    check("traded dynamax entei: kept for Max Battle candy",
          p(TAKER, "ENTEI_NORMAL", 150.0, 1.8, True, none, unread, False, None, True), ([], KEEP, NAME))
    check("traded plain entei: Transfer", p(TAKER, "ENTEI_NORMAL", 150.0, 1.8, True, none, unread),
          ([], "Transfer", None))
    check("chain bulbasaur", chain("BULBASAUR_NORMAL"), (["IVYSAUR_NORMAL", "VENUSAUR_NORMAL"], "end"))
    check("chain eevee", chain("EEVEE_NORMAL"), ([], "fork"))
    check("chain feebas", chain("FEEBAS_NORMAL"), ([], "quest, buddy km"))
    check("chain poliwag", chain("POLIWAG_NORMAL"), (["POLIWHIRL_NORMAL"], "fork"))
    check("chain combee, male", chain("COMBEE_NORMAL", "male"), ([], "end"))
    check("chain combee, female", chain("COMBEE_NORMAL", "female"), ([], "gender FEMALE"))
    check("traded male combee", p(TAKER, "COMBEE_NORMAL", 3.0, 0.3, True, none, unread, False, "male"), ([], "Transfer", None))
    strong = {**no_lists, "strong": {"RALTS_NORMAL"}}
    check("untraded shadow of a strong line: Special", p(GIVER, "RALTS_NORMAL", 3.0, 0.3, False, none, unread, True, t=strong),
          ([], "Special", NAME))
    flower = lambda form, traded=False: (lambda r: (r.path, r.tag, r.name))(plan(
        GIVER, "FLORGES_BLUE", 5.0, 0.8, traded, {TAKER: {671: box(1, .1)}, GIVER: {}}, {TAKER: set(), GIVER: set()},
        caught=datetime.date(2026, 11, 1), t=no_lists, today=day, form=form))
    check("red Florges, nothing found: Remote Trade + RT", flower("RED"), ([], AWAY, None))
    check("yellow Florges, nothing found: Transfer", flower("YELLOW"), ([], "Transfer", None))
    check("Florges, color not read: unsure", flower(None), ([], None, None))
    check("red Florges, traded: Transfer", flower("RED", True), ([], "Transfer", None))
    check("Unown, a record: never GIV", p(GIVER, "UNOWN_A", 1.0, 0.1, False, {TAKER: {201: box(9, .9)}, GIVER: {}}, unread),
          ([], AWAY, None))
    check("candy", path_candy("BULBASAUR_NORMAL", ["IVYSAUR_NORMAL", "VENUSAUR_NORMAL"]), 125)
    check("traded, to the end", p(GIVER, "BULBASAUR_NORMAL", 3.0, 0.3, True, none, unread),
          (["IVYSAUR_NORMAL", "VENUSAUR_NORMAL"], "Transfer", None))
    check("traded, fork", p(TAKER, "POLIWAG_NORMAL", 5.0, 0.3, True, none, unread), (["POLIWHIRL_NORMAL"], rules.EVO, None))
    check("HTAJ, nothing", p(TAKER, "BULBASAUR_NORMAL", 3.0, 0.3, False, {TAKER: {2: box(1, .1), 3: box(1, .1)}, GIVER: {}},
                             {TAKER: set(), GIVER: None}), ([], "GIV", "xxs"))
    check("HTAJ, nothing but page unread", p(TAKER, "BULBASAUR_NORMAL", 3.0, 0.3, False, none, unread), ([], None, None))
    recs = {TAKER: {1: box(2.0, 0.2), 2: box(8.0, 0.9), 3: box(0.5, 0.1)}, GIVER: {}}
    check("HTAJ, Ivysaur record", p(TAKER, "BULBASAUR_NORMAL", 3.0, 0.3, False, recs, unread),
          (["IVYSAUR_NORMAL", "VENUSAUR_NORMAL"], "GIV", "xxs"))
    check("HTAJ, empty xxs entry", p(TAKER, "BULBASAUR_NORMAL", 3.0, 0.3, False, none, {TAKER: {3}, GIVER: None}),
          (["IVYSAUR_NORMAL", "VENUSAUR_NORMAL"], "GIV", "xxs"))
    check("HTAJ, holds its own", p(TAKER, "BULBASAUR_NORMAL", 3.0, 0.3, False, {TAKER: {1: box(3.0, 0.5)}, GIVER: {}},
                                    unread), (["IVYSAUR_NORMAL", "VENUSAUR_NORMAL"], "GIV", "xxs"))
    check("CJ, HTAJ record -> GIV", p(GIVER, "BULBASAUR_NORMAL", 3.0, 0.3, False, recs, unread), ([], "GIV", "xxs"))
    check("CJ, HTAJ xxs entry -> GIV", p(GIVER, "BULBASAUR_NORMAL", 3.0, 0.3, False, none, {TAKER: {1}, GIVER: None}),
          ([], "GIV", "xxs"))
    mine = {TAKER: {1: box(1.0, 0.1), 2: box(1.0, 0.1), 3: box(1.0, 0.1)}, GIVER: {3: box(90, 1.9)}}
    check("CJ, own Venusaur record", p(GIVER, "BULBASAUR_NORMAL", 3.0, 0.3, False, mine, unread),
          (["IVYSAUR_NORMAL", "VENUSAUR_NORMAL"], "GIV", "xxs"))
    check("CJ, own record past a fork", p(GIVER, "POLIWAG_NORMAL", 5.0, 0.3, False,
                                         {TAKER: {}, GIVER: {186: box(99, 9)}}, unread), (["POLIWHIRL_NORMAL"], rules.EVO, None))
    read = {TAKER: set(), GIVER: None}
    nothing = {TAKER: mine[TAKER], GIVER: {2: box(1.0, 0.1), 3: box(1.0, 0.1)}}
    on = lambda caught, t=no_lists: p(GIVER, "BULBASAUR_NORMAL", 3.0, 0.3, False, nothing, read, caught=caught, t=t)
    check("CJ, nothing anywhere, caught last month", on(datetime.date(2026, 11, 1)), ([], "Transfer", None))
    tr = Plan([], "Transfer", None, 0, ["traded"])
    pf = lambda *a: (lambda r: (r.path, r.tag, r.name))(pvp_first(tr, GIVER, *a))
    check("Transfer, 0/15/14 Meowth: PvpC first", pf("MEOWTH_NORMAL", False, (0, 15, 14), False), ([], "PvpC", None))
    check("Transfer, 15/15/0 Meowth: no PvP", pf("MEOWTH_NORMAL", False, (15, 15, 0), False), ([], "Transfer", None))
    check("Transfer, 0/15/14 Meowth /pvpc judged", pf("MEOWTH_NORMAL", False, (0, 15, 14), True), ([], "Transfer", None))
    check("Transfer, IVs not read: unsure", pf("MEOWTH_NORMAL", False, None, False), ([], None, None))
    check("CJ, nothing anywhere, caught 299 days ago", on(day - datetime.timedelta(299)), ([], "Transfer", None))
    check("CJ, nothing anywhere, caught 300 days ago: Old", on(day - datetime.timedelta(300)), ([], rules.OLD, None))
    check("CJ, nothing anywhere, caught 2018: GuaranteedLucky", on(datetime.date(2018, 5, 1)),
          ([], "GuaranteedLucky", None))
    check("CJ, nothing anywhere, date not read: unsure", on(None), ([], None, None))
    check("traded, caught 2018: Transfer still", p(GIVER, "DURALUDON_NORMAL", 30.0, 0.8, True, none, unread,
                                                   caught=datetime.date(2018, 5, 1)), ([], "Transfer", None))
    holes = dict(no_lists, why={"BULBASAUR_NORMAL": ("Reroll", "★100% hole")})
    check("CJ, a ★100% hole: Reroll", on(datetime.date(2026, 11, 1), holes), ([], "Reroll", None))
    check("CJ, a ★100% hole, old: Old first", on(day - datetime.timedelta(400), holes), ([], rules.OLD, None))
    check("CJ, a ★100% hole beats a size record GIV", p(GIVER, "BULBASAUR_NORMAL", 3.0, 0.3, False,
                                                        {TAKER: {1: box(2.0, 0.2)}, GIVER: {}}, unread, t=holes),
          ([], "Reroll", None))
    dexed = dict(no_lists, why={"BULBASAUR_NORMAL": ("Luckydex", "lucky dex hole")})
    check("CJ, Luckydex beats Old", on(day - datetime.timedelta(400), dexed), ([], "Luckydex", None))
    check("CJ, Luckydex of one gender, gender not read: unsure",
          on(datetime.date(2026, 11, 1), dict(dexed, lucky={"BULBASAUR_NORMAL": "female"})), ([], None, None))
    check("HTAJ, a GIV species: GIV, no evolving", p(TAKER, "BULBASAUR_NORMAL", 3.0, 0.3, False, none, unread,
                                                     t=dict(no_lists, why={"BULBASAUR_NORMAL": ("GIV", "x")})),
          ([], "GIV", None))
    check("HTAJ, a regional for by hand: unsure", p(TAKER, "BULBASAUR_NORMAL", 3.0, 0.3, False, none, unread,
                                                    t=dict(no_lists, by_hand={"BULBASAUR_NORMAL"})), ([], None, None))
    check("HTAJ shadow, Reroll: unsure", p(TAKER, "BULBASAUR_NORMAL", 3.0, 0.3, False, none, unread, True,
                                           t=dict(no_lists, why={"BULBASAUR_NORMAL": ("Reroll", "x")})),
          ([], None, None))
    check("CJ, HTAJ xxs page unread: unsure", p(GIVER, "BULBASAUR_NORMAL", 3.0, 0.3, False,
                                                {TAKER: mine[TAKER], GIVER: {2: box(1.0, 0.1), 3: box(1.0, 0.1)}},
                                                unread), ([], None, None))
    check("CJ, a stage with no box read: unsure", p(GIVER, "BULBASAUR_NORMAL", 3.0, 0.3, False,
                                                    {TAKER: mine[TAKER], GIVER: {2: box(1.0, 0.1)}}, read),
          ([], None, None))
    check("HTAJ shadow, GIV: unsure", p(TAKER, "BULBASAUR_NORMAL", 3.0, 0.3, False, {TAKER: {2: box(1, .1), 3: box(1, .1)},
                                         GIVER: {}}, {TAKER: set(), GIVER: None}, True), ([], None, None))
    check("traded shadow: Transfer still", p(TAKER, "BULBASAUR_NORMAL", 3.0, 0.3, True, none, unread, True),
          (["IVYSAUR_NORMAL", "VENUSAUR_NORMAL"], "Transfer", None))
    # 2026-12-11, CyrillJan's Transfer pile against the 2026-11-12 record boxes
    hta = {TAKER: {40: box(1.28, 0.49), 110: box(0.71, 0.59), 39: box(0.87, 0.24), 602: box(0.02, 0.09),
                   603: box(2.85, 0.59), 604: box(10.44, 1.03)},
           GIVER: {39: box(0.96, 0.24), 40: box(2.97, 0.49), 110: box(3.27, 0.59), 602: box(0.04, 0.09),
                   603: box(5.33, 0.59), 604: box(30.21, 1.03)}}
    check("CJ Weezing ties HTAJ's box: GIV", p(GIVER, "WEEZING_NORMAL", 0.71, 0.59, False, hta, read), ([], "GIV", "xxs"))
    far = {TAKER: {40: box(1.28, 0.3), 39: box(0.87, 0.2), 602: box(0.02, 0.05), 603: box(1, 0.3), 604: box(1, 0.5)},
           GIVER: hta[GIVER]}
    jig = plan(GIVER, "JIGGLYPUFF_NORMAL", 1.37, 0.25, False, far, read, caught=datetime.date(2026, 11, 1), t=no_lists,
               today=day)
    check("CJ Jigglypuff, maybe Wigglytuff record: evolve, Transfer", (jig.path, jig.tag, jig.candy, jig.short),
          (["WIGGLYTUFF_NORMAL"], "Transfer", 50, ("Transfer", None)))
    check("350 candy is not over 7 x 50", (lambda r: (r.path, r.tag))(afford(jig, 350)), ([], "Transfer"))
    check("351 candy is over 7 x 50: evolve", afford(jig, 351).path, jig.path)
    check("candy not read: no evolving", (lambda r: (r.path, r.tag))(afford(jig, None)), ([], "Transfer"))
    check("2645 candy: evolve", (lambda r: (r.path, r.tag))(afford(jig, 2645)), (["WIGGLYTUFF_NORMAL"], "Transfer"))
    check("CJ Tynamo, maybe Eelektross: Eelektrik, then Evo (a stone)",
          p(GIVER, "TYNAMO_NORMAL", 0.11, 0.1, False, far, read), (["EELEKTRIK_NORMAL"], rules.EVO, None))
    woo = {TAKER: {831: box(0.87, 0.29), 832: box(10.22, 0.64)}, GIVER: {832: box(10.43, 0.64)}}
    check("CJ Wooloo 0.30 m: Dubwool 0.639-0.661 m, maybe under HTAJ's 0.64: GIV",
          p(GIVER, "WOOLOO_NORMAL", 1.96, 0.3, False, woo, read), ([], "GIV", "xxs"))
    low = {TAKER: {831: box(0.87, 0.29), 832: box(10.22, 0.62)}, GIVER: {832: box(10.43, 0.62)}}
    check("CJ Wooloo, no maybe: Transfer", p(GIVER, "WOOLOO_NORMAL", 1.96, 0.3, False, low, read),
          ([], "Transfer", None))
    check("a sure plan has no short", afford(Plan(["X"], "GIV", NAME, 50, []), 0).path, ["X"])
    check("can't trade Gimmighoul", can_trade("GIMMIGHOUL_NORMAL", False), False)
    check("can trade Bulbasaur", can_trade("BULBASAUR_NORMAL", False), True)
    recs, miss = {TAKER: {2: box(8.0, 0.9)}}, {TAKER: {3}}
    learned(recs, miss, TAKER, "IVYSAUR_NORMAL", 6.5, 0.5)
    learned(recs, miss, TAKER, "VENUSAUR_NORMAL", 50.0, 1.0)
    check("learned: a lower record", recs[TAKER][2], {"kg_min": 6.5, "kg_max": 99, "m_min": 0.5, "m_max": 9})
    check("learned: a first box, the entry filled", (recs[TAKER][3]["kg_min"], miss[TAKER]), (50.0, set()))
    print("all xxs cases right" if not bad else f"{bad} wrong")
    return bad


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["test"]:
        sys.exit(test())
    if len(a) in (5, 6) and a[0] == "plan":
        r = plan(a[1], a[2], float(a[3]), float(a[4]), a[5:] == ["traded"], *load())
        print(f"evolve into: {' -> '.join(r.path) or 'nothing'} ({r.candy} candy), then {r.tag}"
              f"{f', named {r.name}' if r.name else ''}: {'; '.join(r.why)}")
    else:
        sys.exit(__doc__)
