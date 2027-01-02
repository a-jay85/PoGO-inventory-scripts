---
paths:
  - "skills/roster/**"
---
# /roster notes

- The user's raid team names (2026-11-22). Use them in chat and code:
  - **Team Future**: `roster.ideal_firsts()` (pulls `IDEAL`). DialgaDex's #1 mega and #1 other attacker per 4★+ boss, unreleased Pokémon, megas and signature moves too. Same for every account. /ivc's strong lines use it.
  - **Team Ideal**: the same, but only what's in GO today: `roster.ideal_firsts(roster.COUNTERS)`. Same for every account.
  - **Team Available**: one account's own copies at today's levels and IVs: `raidteam.py`. Different per account. Once called team A.
  - **Team Potential**: the same account's own copies, every one powered up to level 50 by its IVs: `raidteam.py` (in the code `b50`, `bars50`, `tradeable.no_team_b`). Different per account. Once called team B.

- Don't trust roster.py's form split by @move. DialgaDex lists only the best moves, so the split found 18 Hero Zacian when the user owns 2. The user's tells:
  - Armored Mewtwo has no Mega Evolve button. For Mewtwo, the gap from the `150` search is the Armored count.
  - Fused Necrozma and Kyurem have a "Separate" button.
  - Zacian/Zamazenta Hero vs Crowned show in the types on the detail page.
  - Shaymin Sky vs Land shows in the fast move.
- A pre-evolution counts on Team Potential as what it can become (a 100 Dratini as a Dragonite), never on Team Available (the user, 2026-12-10). teams.json's `grow50` holds their bars; `bars50` stays attackers only, because `tradeable.py` reads it as the list of attackers.
- /raidteam count (the user, 2026-11-18): per pile (one species search, shadow or not) only its top 6 by CP and its top 6 by IV% from the /ivc names count, ties too. The user puts overall IV% a little over a 15 attack, so there's no walk down the list as a safety net. Hundos come in through their "100" names. pokedb comes first: a tile it knows (nickname, CP, species) isn't opened. On a detail page, a hidden button just under the CP arc's right end opens the next Pokémon in the list (`taps.tap_next`), so wanted tiles in a row need no close between.
- What keeps /raidteam count short (2026-12-10): `group_weak` searches the piles the last count found too weak in groups, for a CP that could matter, and the skipped ones are checked against today's bars at the end. `cmd_keep` opens only the team copies with no star or with a `RAID_OFF` tag.
- One the raidteam count doesn't have gets the team math on the spot, however old the count (the user, 2027-01-01: ideal raid teams don't change that often; `skills/shared/raidmath.py`). Its exact IVs are tried against the count's 6ths. Not sure only when the IVs aren't known and could go either way.
