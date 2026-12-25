---
paths:
  - "skills/trade/**"
---
# /trade notes (the rules are in trade.py's top comment)

- Why: the user wants max candy (>100 km apart) with no token spend.
- The saved 0-100km/100+km favorites stay plain: a filtered favorite hides ones the user wants traded. /trade doesn't use them: it types every search with `&!favorite&!purified` (LEAVE_OUT), so a starred or purified Pokémon is never offered (starred: the user, 2026-12-01, after a starred GIV Elgyem hung the iPhone's NEXT three times; purified: it makes the trade special, the user 2026-12-08).
- A dead Pixel LOCAL TRADE spell means the game was left running for hours. Restart the game. Tap timing was ruled out.
- A plain `adb shell input tap` on the lobby exit door does nothing. `base.click` works.
- HashTagAJay's 2XL pile is small, which limits Friday trades.
- HashTagAJay out of GIV on a day that isn't a Friendship Friday: it offers its Leftovers (the user, 2026-12-22). PvpC1 and PvpC2 get tagged PvpC first and Need XLs 2XL (`rules.BEFORE_LEFTOVERS`), or those could be traded. The search is typed from `rules.LEFTOVERS`, a copy of the saved one: if the user edits the shortcut, change the copy. Then every Leftovers one whose exact IVs make a Pvp name (/pvpc's bar) gets PvpC, so /trade picks another (the user, 2026-12-24: `pvpfirst.tag_worthy`). `pvpfirst.narrow` leaves out by search about half, the ones no league could want. One caught after that check (a GO Plus+ catch mid-run) isn't checked. One-phone mode doesn't do this: whoever asks could be anyone.
- Leftovers out too, on such a day: it offers its untraded #Transfer ones (`TRANSFERS` in trade.py; the user, 2026-12-24), for CyrillJan's GIV. 100% ones and special trades are left out. Both piles go by distance (the user, 2026-12-24), `STAGES`: far pairs (100+ km, 4 Candy and a Candy XL) of Leftovers then Transfer, then pairs surely 10+ km apart (3 Candy), then the rest. Of 411 trades in December, 369 were under 10 km apart.
- Open: the iPhone near-needy search read (8), then (0), with no trade between. Cause unknown.
- Never seen live: the cooldown-box reader, the out-of-range retry loop, the back-out after a failure, a long Mac-pause trade expiry, and one-phone mode's 5-empty ending, friend-gave-up, wrong cost and iPhone.
- Whose account each phone is on: read on the ME tab only (`home.trainer`). The name under the top left picture on the friend list isn't always ours: on 2026-11-30 23:20 both phones read the other one's there, then each searched for itself. A search for a trainer's name that finds nobody means that phone is on that account (the user, 2026-11-30).
