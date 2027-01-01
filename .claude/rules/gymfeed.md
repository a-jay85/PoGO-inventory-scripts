---
paths:
  - "skills/gymfeed/**"
---
# /gymfeed notes (the rules are in gymfeed.py's top comment)

- Full hearts get fed anyway (badge points). Gold badges are skipped on purpose. /gymfeed never feeds Silver Pinap or Poffins.
- A heart less than 1/3 full (by the height of its pink, `GOLDEN_UNDER`) gets one Golden Razz first, then the other berries (the user, 2026-12-22). It reads the big heart on the Pokémon's own page (`page_heart`), so back-row ones count too. No other heart gets one.
- `gymdefend.py` feeds Golden Razz too, to defend a gym under attack, only when a heart is more black than pink (the user, 2026-11-28). It keeps each Pokémon's count of 10 per 30 min in `runs/gymdefend-feeds-<phone>.json`. A wasted feed early leaves none for later in the window: on 2026-11-28 two wasted feeds on Chansey (a late Pixel heart, and a restart that forgot a feed) came before the gym fell.
- The berry fed last stays picked on the next Pokémon (a flick or a fresh open). The berry menu opens only when the kind floating (`berry_kind`, by colour) isn't the one to feed next, or a bag count isn't known (the user, 2026-12-31). The first Pokémon of a run always needs it, for the counts.
- The number beside the floating berry is berries fed since the Pokémon went into the gym, not the bag count. Bag counts come from the BERRIES menu only.
- A gold badge needs no meter AND a gold frame: a blend pixel once read silver as gold. The list-ends-at-first-badge-without-bubble rule was measured only on the iPhone.
- A "full" call with a berry still showing means the reader failed. Check the full-*.png shots first when a run feeds too little. A count can't rise after a tap.
- Each defender takes 10 berries per 30 min from its first feed. If a berry is gone, wait 30 min from the first feed before calling it a bug.
- Trust the user's phone sightings over a log. Check the saved full-*.png: the page name must match.
- Between gym Pokémon pages, only a quick flick from the shield at the top middle moves (backlog #14, iPhone 2026-11-28: 20 of 20; slow drags 0 of 14). Swipes on the body never moved and once left the page. If flicks fail, a hidden one is found by taps around the hearts (body_scan). A back-row one often shows only its face, right under its heart. Never short swipes at y .72 on a page (they feed by accident).
- A heart with no motivation left is dark grey, and hearts() misses it, and a heart can be read twice. The flick round counts the gym exactly; without it, a gym counts as 6 until the body scan gives up.
- Floating "+10 STARDUST", "PIPLUP CANDY" or the gym badge (with BADGE PROGRESS) can hide the page name (hence steady_look, badge_over).
- The old gymfeed launchd job and shell scripts in ~/claude-plans/_scripts are retired. Don't move or revive them.
- Not yet seen: all 6 × 10 in 30 min, the Pixel badge reads.
