#!/usr/bin/env python3
"""Checks skills/shared/tagsheet.py group_hits and hits_again: which families a count search finds, on 300 made-up
storages. The answers must be exact, families that share a dex number too, and a good first guess must save searches.
No phone, no data files.

  python3 tests/counts.py   must say "all counts right"
"""
import os, random, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.pop("POGO_PHONE", None)
sys.path.insert(0, os.path.join(ROOT, "skills", "shared"))

import tagsheet  # noqa: E402

tagsheet.log = lambda *a: None


def storage(rnd, share):
    """-> (fams, {dex: how many the count term finds}): share: some families hold a neighbour's dex number too"""
    fams, d = [], 1
    for _ in range(rnd.randint(1, 90)):
        size = rnd.randint(1, 3)
        fams.append((d, list(range(d, d + size)) + ([d - 1] if share and d > 1 and rnd.random() < 0.3 else [])))
        d += size
    often = rnd.choice((0.02, 0.2, 0.7))
    return fams, {x: rnd.choice((1, 2, 30)) for x in range(1, d) if rnd.random() < often}


def counted(found, whole, asked):
    """the fake phone: a search's count. '&flip' finds the dex numbers '&hit' doesn't"""
    def n(q):
        asked.append(q)
        dexes, term = q.split("&")
        ds = set()
        for part in dexes.split(","):
            a, _, b = part.partition("-")
            ds |= set(range(int(a), int(b or a) + 1))
        return sum(found.get(d, 0) if term == "hit" else d not in whole for d in ds)
    return n


bad = 0
for i in range(300):
    rnd = random.Random(i)
    fams, found = storage(rnd, share=i % 3 == 0)
    want = [k for k, ds in fams if any(found.get(d) for d in ds)]
    n = counted(found, set(), [])
    bad += tagsheet.group_hits(fams, "", "hit", n, [0, 0]) != want
    keep = set(rnd.sample(want, len(want) // 2))  # no flip: the last hits stay, the rest are searched
    bad += tagsheet.hits_again(fams, "", "hit", n, keep) != want
    if i % 3:  # flip: a count the whole family shares, the last pass wrong both ways
        whole = {d for k, ds in fams if k in want for d in ds}
        last = {k for k, _ in fams if (k in want) != (rnd.random() < 0.1)}
        bad += tagsheet.hits_again(fams, "", "hit", counted(dict.fromkeys(whole, 1), whole, []), last, "flip") != want
        cold, warm = [], []
        tagsheet.hits_again(fams, "", "hit", counted(dict.fromkeys(whole, 1), whole, cold), set(), "flip")
        tagsheet.hits_again(fams, "", "hit", counted(dict.fromkeys(whole, 1), whole, warm), set(want), "flip")
        bad += len(warm) > len(cold) + 1
print("all counts right" if not bad else f"{bad} counts wrong")
sys.exit(bool(bad))
