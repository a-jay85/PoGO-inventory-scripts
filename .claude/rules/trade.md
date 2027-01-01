---
paths:
  - "skills/trade/**"
---
# /trade notes (the rules are in trade.py's top comment)

- Why: the user wants max candy (>100 km apart) with no token spend.
- The saved 0-100km/100+km favorites stay plain: a filtered favorite hides ones the user wants traded. /trade doesn't use them: it types every search with `&!favorite&!purified` (LEAVE_OUT), so a starred or purified Pokémon is never offered (starred: the user, 2026-12-01, after a starred GIV Elgyem hung the iPhone's NEXT three times; purified: it makes the trade special, the user 2026-12-08).
- A dead Pixel LOCAL TRADE spell means the game was left running for hours. Restart the game. Tap timing was ruled out.
- The trading service failing ("Trading service temporarily unavailable", or a CONFIRM that stays CONFIRM with the round buttons at the top gone grey: the tap landed, the server never answered): the way out is to restart the game on both phones and try again, twice before stopping (the user, 2026-12-29; `service_down` in trade.py). The final stop says "Try again later", so no heal wakes for it.
- A plain `adb shell input tap` on the lobby exit door does nothing. `base.click` works.
- HashTagAJay's 2XL pile is small, which limits Friday trades.
- HashTagAJay out of GIV on a day that isn't a Friendship Friday: it offers its Leftovers, and judges each one only once it's picked (the user, 2026-12-24: don't open them all first, there can be over a hundred, and trading has to start soon). The appraise button is at the bottom right of the picked Pokémon's screen, with no text on it, and only there. `leftover.judge` gives the tag. Transfer and GIV mean trade it now, untagged. Any other tag waits in `.state.json` (`to_tag`) and goes on when the run ends, and the next one is picked. One it isn't sure of is passed over with no tag. Passed ones go by CP: `&!cp...` in the search. One-phone mode doesn't do this: whoever asks could be anyone.
- The swap to Leftovers or Transfer stays in the picker (the user, 2026-12-31): `wide` searches each pile once with every distance, and an empty pile's stages are dropped. `known_empty` skips any search inside one that read 0. PvpC1 and PvpC2 get their tag at the run's end, so `leftover.judge` checks a GIV answer for PvP IVs itself.
- On such a day it also offers its untraded #Transfer ones (`TRANSFERS` in trade.py; the user, 2026-12-24), for CyrillJan's GIV. 100% ones and special trades are left out. Both piles go by distance (the user, 2026-12-24), `STAGES`: far pairs (100+ km, 4 Candy and a Candy XL), then pairs surely 10+ km apart (3 Candy), then the rest. Of 411 trades in December, 369 were under 10 km apart.
- Open: the iPhone near-needy search read (8), then (0), with no trade between. Cause unknown.
- Never seen live: the cooldown-box reader, the out-of-range retry loop, the back-out after a failure, a long Mac-pause trade expiry, and one-phone mode's 5-empty ending, friend-gave-up, wrong cost and iPhone.
- Whose account each phone is on: read on the ME tab only (`home.trainer`). The name under the top left picture on the friend list isn't always ours: on 2026-11-30 23:20 both phones read the other one's there, then each searched for itself. A search for a trainer's name that finds nobody means that phone is on that account (the user, 2026-11-30).
