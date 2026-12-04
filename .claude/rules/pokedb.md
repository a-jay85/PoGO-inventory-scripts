---
paths:
  - "skills/shared/pokedb.py"
  - "skills/cleanup/dbsweep.py"
---
# Pokémon database notes

- The user's decisions: match on weight+height+CP+HP first; delete the record on Transfer; no seed scan; no drag-down by default; no all-storage scan for the database. Opening one tight search to fill an important part of it is fine (the user, 2026-11-19): `dbfill.py --search Q`. No catch-up fills on CyrillJan until the user asks.
- Claude's own choices: evo deletes the old record; twins with the same kg+m+CP+HP are never written.
- Still to do: the trade hook. Trade runs both phones in one process, so it must pass the account per phone and delete on the giver side by nickname+CP.
- Not yet run live: the purify, power-up, evo and tradeable hooks, and the tag_pile mark with cleantrades' sweep call. Nothing uses `pokedb.candies`/`energies` yet.
- Every script that opens a Pokémon's page saves it (the user, 2026-12-04). A single read (not steady) is saved only when CP, HP, weight and height all read. /evo doesn't look at the evolved page, for speed (the user's pick): the next script to open it saves it. /mega skips a page whose badge says 08:00 left or less (a Mega's CP).
- Every save goes through `base.save_page` (the user, 2026-12-04: scanning and saving is shared code). A page whose CP didn't read, with its HP, weight and height read, gets its CP from the power-up dialog (`base.page_cp`: opened and cancelled, nothing spent), once per Pokémon a run. Only a deep caller pays for that (`deep=True` on `steady_detail`, `open_checked` or `save_page`: one that appraises, scrolls down or powers up anyway: pvpc, ivc, door, fallen, raidteam, dbfill, cleantrades). A light walk (mega, tradeable, hatch, sizes, evolve, dbsweep) saves a page only when its CP read (the user, 2026-12-04).
- /hatch never learns who is signed in: the hatched page's Stardust tells it (`pokedb.by_dust`, the user 2026-12-04), against each account's last Stardust read. It needs both accounts read once, and their Stardust far apart (`DUST_CLEAR`).
- Backups go to ~/claude-plans/_backups/pokemon-db/.
