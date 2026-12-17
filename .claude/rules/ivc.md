---
paths:
  - "skills/ivc/**"
---
# /ivc notes (the rules are in sort.py's top comment)

- The keep rules are the user's answers. Don't ask again. The weak-line rule is "by feel", using DialgaDex as a guide, and isn't perfected yet. It exists to stop hoarding useless high IVs while staying future-proof. XXL Pumpkaboo/Gourgeist are kept for a future showcase check that isn't built.
- Each Pokémon is opened once per run. New checks go in the LOOK/act path, never a separate step. Act finds a LOOK one on `#IVC&!XXL&<dex>`, never the family list, because a nicknamed twin got opened there.
- Less scrolling (the user, 2026-12-16; `skills/ivc/rivals.py`): before a family search is typed, the database's sure keepers (favorites and 98%+, named, not leaving) may fill its spots, and then it isn't typed. Else it is read only until its tiles fill them. So a weak line (1 spot) ends at the first better one. The raid team rule never scrolled (it reads a saved count). `cut.json` in the run folder says which lists weren't read to the end; one is read in full if a later member could still get a spot. Dynamax and gym lists are always read whole. On 1,210 saved verdicts: the same but 2, both misread lists the database corrected, with 32% fewer tiles read.
- Something unknown resets the Pixel's list sort. `to_top` never sets it, so `read_results(iv_only)` sorts by Name itself.
- Don't add `xxs` to the `#IVC&xxl,costume` first search: xxs ones go through the sort (2026-11-27).
- xxs rules (the user, 2026-11-27; `skills/ivc/xxs.py`): any /ivc keep keeps an xxs as it is, never evolved. The rest: evolve along its line for a sure Pokédex size record, then Evo, GIV (named xxs) or Transfer. A maybe record (`evosize.maybe_small`: a tie on the page can still win) is worth an evolve only with more than 7x the evolving's candy (`xxs.MAYBE_CANDY`; the user, 2026-12-11, changed it from 10x), and always worth a trade to HashTagAJay (the user, 2026-12-11: a Wigglytuff and an Eelektross both set CyrillJan records as maybes). Short of candy: Evo, IVC off. An untraded one first goes through the rules verdict.py runs before its xxs step, in its order (`xxs.first`: GuaranteedLucky, Luckydex, Old, medal, top Dynamax Reroll, the species lists' Reroll or GIV), and only then the size rules (the user, 2026-12-01: an old xxs Yamper and four ★100% holes got Transfer). Catch date not read: unsure. HashTagAJay's plain GIV is for now: the user may change it if CyrillJan already has the platinum xxs medal.
- Most xxs ones stay unsure until HashTagAJay's xxs Pokédex page is read (`pogo.py dex xxs` signed in as HashTagAJay).
- Not done: gender isn't read, so an evolution only one gender gets stops at Evo. A starred xxs keeper that later falls out isn't sent anywhere (the fallen step skips sized names).
- Speed ideas left out on purpose: skipping pool searches for 98%+ sure keeps (hides fall-outs); `&lucky` only when needed (measured, not worth it); skipping a DOOR whose saved tags look unsure (saved tags can be stale).
- Open bug: `set_tags` never re-checks name+CP before or after ticking, so a tag can land on the wrong Pokémon unseen (seen with Mewtwo).
- Still open: names that are no species, and multi-form names (Vulpix) that guess the first form.
