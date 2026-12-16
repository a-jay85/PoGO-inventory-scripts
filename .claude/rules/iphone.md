---
paths:
  - "skills/shared/ui.py"
  - "skills/shared/helper.swift"
  - "skills/shared/session.py"
  - "skills/shared/home.py"
  - "skills/shared/search.py"
  - "skills/shared/taps.py"
---
# iPhone (Mirroring) notes

- Tap hold: 70-100 ms through Mirroring turns into a long press ("Manage Favorite Search") 5 times in 10. 20-30 ms worked 0 of 34 with no misses, hence `ui.tap_ms()`. If long presses come back, try 15-25 ms (test: `~/claude-plans/_scripts/tap_hold_test.py <ms>` on a Favorite search shortcut).
- Mirroring drops a tap now and then, whatever the hold. Cause unknown. Retry a tap only after a fresh look shows the same screen and word. Never retry the gift card or SEND. If "tag tick" back-outs show up, read the front app and Mac idle time that `set_tags` logs first.
- Typing: TYPE_SPEED's 20 ms gap between keys is there because search chips ate keys at 1 ms (`mega1` stayed `me`). 0/0/0 loses keys. Search retries (panel not taking keys, bar misread) aren't caused by speed. If keys get lost, check the gap is still 20 ms and whether the game changed its typing UI, then panel focus or OCR. `ui.LOOK_PERIOD` keeps wait loops' look pace, because they count looks.
- Number-only searches sometimes lose their last key (150 shows as 15). Cause unknown. `search.lost_tail` mends it for about 1.5 s more. If number searches get slow, look for "typing the lost end" in the logs.
- Pause when active: the script's own clicks and keys reset HIDIdleTime, so "user active" means input newer than the script's last input. Opening or switching to iPhone Mirroring (`base.bring_forward`) first waits until the Mac has been idle `USER_IDLE` s, keys from before the script started included (the user, 2026-12-02; this undid #200's no-wait-at-start). A run typed by hand waits about 4 s after Return.
- Taps sent straight to the Mirroring window (postToPid, NSEvent, SkyLight) are ignored, even with Mirroring in front. Keys and captures do work behind another app. Don't retry this route.
- Opening the game: never go back to a fixed icon spot (icons move, event icons change). Pokémon HOME is also on the phone, so the Spotlight Top Hit must read POKÉMON GO (one misread letter in POKÉMON is fine: `home.top_hit`, PAKMON GO on 2026-12-02).
- The keyboard sometimes doesn't come up on rename, so the retry taps the field again.
- The "Cannot Trade Recently Caught Pokémon Remotely" box after tag DONE cost about 25 s each time before the fix. Not yet seen live after it: check a /pvpc log with Meltans for "keeps the Remote Trade tag" with no "tap DONE didn't land" before it.
- iPhone OCR reads "!" as ":" in the search bar.
- Open: home.start stops on an iPhone left on a friend page (where /trade leaves it). Two taps missed right after a resume; maybe add a short settle after bring_forward(). Untested: a pause during /trade, pauses over 78 s.
- A call (or the iPhone picked up) mid-run: Mirroring shows "iPhone in Use". It does NOT connect by itself once the iPhone is locked (still "in Use" 5 min after): its Connect button does, so `base.wait_for_phone` clicks it every 30 s while the Mac is left alone. `ui.ocr` hands that page to `base.wait_for_phone`, so no reader ever sees it (it read as "no berry": gymfeed called Garchomp full, 2026-11-23). Not yet seen live: whether the game is still on the same screen after a call.
- Window size: macOS 27 opens the Mirroring window a little smaller or bigger each time (seen 320 x 704 to 441 x 966). Every open sets it back to `ui.WINDOW` (406 x 890, `session.fit` from `connect` and `base.bring_forward`). The window adds 8 px left, right and below and a 38 px title bar, so 406 x 890 shows the iPhone 13 Pro's 390 x 844 points at 1:1 (the Mac's display is 1x). `ui.capture` still scales each look to `ui.SIZE` (also 406 x 890), so a window that won't take the size still reads. Open: from 2026-11-19 to 11-30 the scripts set this same size and the user saw blurred text, though the view was 390 x 844 then too. If the blur comes back, check whether it clears after a quit and reopen at 406 x 890 (Mirroring may pick its picture's size when it opens).
- The iPhone's storage tabs and search bar sit lower than the Pixel's: the bar's middle is at 0.200 of the height, the Pixel's at 0.178. Every tap on the bar goes through `search.BAR_Y`. 0.183 on both hit the EGGS tab now and then (2026-12-15).
- Colors: a window capture comes in the colors of the screen the window is on, and every color check was measured on the LG ULTRAWIDE. With the LG unplugged (2026-12-12 and 12-15) the teal (32,122,141) read (66,132,150), so no round button was found: "found 0 close buttons on 'detail'" with the X plain to see. The helper now saves every look in the LG's colors (`toSize` in helper.swift), so new color checks need no second set for the MacBook's screen. Pngs kept before that fix with the profile "Display" are still in the MacBook's colors.
