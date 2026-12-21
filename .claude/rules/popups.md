---
paths:
  - "skills/shared/popups.py"
  - "skills/shared/pages.py"
---
# Popups and pages notes

- Never seen live: the trade-list exit, the pages.py exits on iPhone, the catch screen's running man and the YES on 'leave this encounter?' (backlog #34: built from the 2026-11-28 Pixel pngs and the words Claude saw; a Party Play encounter can't be made on purpose).
- Dex, account and berry-menu screens were left out of `pages.PAGES` on purpose.
- iPhone screens nobody listed: `home.iphone_way_out` taps a `popups.SAFE_WORDS` button, else the round X `ui.round_x` sees (teal disc or white disc with a teal cross, bottom middle). Checked on 2,744 small saved pngs, mostly iPhone (2026-11-30): it found an X on 1,868 and the ones looked at all had one. The only wrong hit (teal on the map at y 0.977) is cut by the area's 0.96 floor. Of the past iPhone stops, it rescues the Nearby panel, a PokéStop's page and a loading tip (the wait); the rest were known by then. Phone-tested on the Nearby panel only. A new box with an odd safe button: add its word to `SAFE_WORDS`, never YES, OK, CONFIRM or EXIT.
- A friend's finished Remote Trade ('<friend> completed the Lucky Remote Trade!') can be up when the game comes to the front. One tap on it (pages.py) starts the trade's animation, which ends by itself on the new Pokémon's page (its X). No tap is needed during the animation (the user, 2026-12-01).
- "Choose a Party Challenge": START is grey until a challenge is tapped, and Back does nothing (Pixel, 2026-12-20). `popups.clear` taps the top challenge, then START.
