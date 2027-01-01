#!/usr/bin/env python3
"""Connect the GO Plus+: tap its Poké Ball at the top right of the map. Pixel only.

  POGO_PHONE=android python3 goplus.py [--look]

Which phone and account (the user, 2026-11-10):
- Pixel + CyrillJan: the GO Plus+ is paired with it and always on (while its battery lasts), so a tap connects, every
  time. No time limit.
- Pixel + HashTagAJay: it never connects (the user won't pair it again for that account). The script says so and
  doesn't tap. Switch first: pogo.py account CyrillJan.
- iPhone: a tap through iPhone Mirroring never connects, so the script stops right away.

The ball, read off the screenshot (it sits under the weather and any raid timer, so it's looked for, not tapped blind):
- off: a dull ball, pinkish-grey top, blue bottom, dark navy middle.
- connecting: the same dull ball with a white ring spinning round it (about 4 s on the Pixel).
- on: a bright ball, red top, white bottom, green middle.
Already on: nothing is tapped. A tap on an "on" ball disconnects it at once (no box), so the script taps one only when
a storage is full (below).

It starts from any screen and goes to the map. Then: off -> one tap, and it waits for "on" (CONNECT_TIMEOUT). Not on:
one more tap and wait (a lost tap, or a try that gave up). Still not on: it stops. A tap that opened another screen
(a friend's banner, the gym under the ball) doesn't count: up to TAPS in all. Right before each tap it looks again:
a friend's banner over the ball's top -> it taps the bit of ball showing under it (under_banner). The ring is too
faint over the light map to read, so it isn't used.
--look reads the ball and says what it is. No taps beyond getting to the map.

Full (the user, 2026-12-31): a GO Plus+ with nowhere to put its catches or items only runs its battery down. So
before it connects, each run reads the Pokémon storage's count and the Item Bag's (full_storages). Either one at its
limit: the ball is tapped off if it's on (disconnect), the goplus timer goes off, and a macOS notice says which one is
full. Make room, then run goplus once by hand: it connects and sets the timer again. A count it can't read isn't full.

The timer (skills/shared/timer.py): once the ball is on (connected, or already on), the next goplus run is set for
AGAIN min later, so it connects again by itself. The wrong account signed in turns the timer off, so it doesn't try
every hour for nothing; the next CyrillJan run that connects (by hand, or after a switch) turns it on again (the user,
2026-11-14). --look doesn't set it. Any other stop turns a timed run's timer off (timer.py, 2026-11-15).
No more timed runs: python3 skills/shared/timer.py off goplus.
Log in runs/<time>-android/log.txt.
"""
import argparse, os, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import ui
import base
from base import Stop, log, keep_capture
import home, session, timer, search

FOR = timer.GOPLUS_FOR  # the one account the GO Plus+ is paired with
AREA = (0.84, 0.05, 1.0, 0.40)  # where the ball can be: the map's right-hand icon column (middle x 0.914), under the
# weather and a raid timer. Wider took in a pink gym ring over the night map's blues (2026-11-12)
AGAIN = 60  # minutes from a connect to the next timed run (the user, 2026-11-14)
CONNECT_TIMEOUT = 15 # seconds from a tap to "on": about 6 s seen (Pixel, 2026-11-10)
TAPS = 4  # taps in all, counting ones that opened another screen (connect)
MENU_BALL = (0.5, 0.928)  # the map's Poké Ball: opens the main menu
ITEMS_DY = 0.045  # from the middle of the menu's ITEMS word down to its button (Pixel, 2026-12-31)
STRIP = 0.004  # the least of the ball (a share of the screen's height) that must show under a banner for a tap there
kept = False  # a banner over the ball was kept as a png this run


def green(p):
    return p[1] > 200 and p[0] < 170 and p[2] < 150 and p[1] - p[0] > 70


def red(p):
    return p[0] > 200 and p[1] < 100 and p[2] < 100


def white(p):
    return min(p) > 235


def navy(p):
    return p[0] < 85 and p[1] < 105 and 80 < p[2] < 145 and p[2] - p[0] > 25


def mauve(p):  # the off ball's top half
    return 110 < p[0] < 175 and 70 < p[1] < 125 and 95 < p[2] < 155 and p[0] - p[1] > 15


def blue(p):  # the off ball's bottom half
    return p[2] > 170 and p[2] - p[0] > 50 and 110 < p[1] < 190


def ball(path):
    """the GO Plus+ ball in AREA -> (state, fx, fy): state "on" or "off", (fx, fy) its middle as fractions.
    None: no ball seen (a popup over it, or not the map).
    A middle pixel counts when the ball's own top colour is just above it and its bottom colour just below: the map has
    greens and navies of its own (the battery icon's green, a Pokémon's eye), never with both of those round them"""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    W, H = im.size
    px = im.load()
    reach = range(2, max(4, int(0.05 * W)))  # the middle to the halves' colours: up to the ball's radius
    found = {"on": [], "off": []}
    for x in range(int(AREA[0] * W), int(AREA[2] * W) - 1):
        for y in range(int(AREA[1] * H), int(AREA[3] * H)):
            p = px[x, y]
            for state, mid, top, bottom in (("on", green, red, white), ("off", navy, mauve, blue)):
                if mid(p) and any(top(px[x, y - k]) for k in reach if y - k >= 0) \
                        and any(bottom(px[x, y + k]) for k in reach if y + k < H):
                    found[state].append((x, y))
    best = None
    for state, mid, top, bottom in (("on", green, red, white), ("off", navy, mauve, blue)):
        for pts in clumps(found[state], max(3, int(0.02 * W))):
            if len(pts) < 6 or (best and len(pts) <= len(best[1])):  # a few stray pixels aren't a ball
                continue
            xs, ys = sorted(p[0] for p in pts), sorted(p[1] for p in pts)
            cx, cy = xs[len(xs) // 2], ys[len(ys) // 2]
            if whole(px, W, H, cx, cy, top, bottom):
                best = (state, pts, cx, cy)
    if not best:
        return None
    return best[0], best[2] / W, best[3] / H


def whole(px, W, H, cx, cy, top, bottom):
    """a whole ball round (cx, cy): its top colour fills the band just above the middle, its bottom colour the band
    just below. A real ball fills 0.66+ of both (on or off, Pixel); the night map's look-alikes (the moon weather icon,
    a gym behind the icon column) fill 0.2 or less (2026-11-12)"""
    r = max(4, int(0.025 * W))
    def share(ok, y0, y1):
        got = [ok(px[x, y]) for x in range(max(0, cx - r), min(W, cx + r + 1)) for y in range(max(0, y0), min(H, y1))]
        return sum(got) / len(got) if got else 0
    return share(top, cy - int(1.4 * r), cy - r // 2) >= 0.5 and share(bottom, cy + r // 2, cy + int(1.4 * r)) >= 0.5


def clumps(pts, cell):
    """pts in clumps, biggest first: points in touching cells of size cell are one clump"""
    cells = {}
    for p in pts:
        cells.setdefault((p[0] // cell, p[1] // cell), []).append(p)
    out, seen = [], set()
    for c in cells:
        if c in seen:
            continue
        seen.add(c)
        todo, clump = [c], []
        while todo:
            cx, cy = todo.pop()
            clump += cells[(cx, cy)]
            for n in ((cx + dx, cy + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if n in cells and n not in seen:
                    seen.add(n)
                    todo.append(n)
        out.append(clump)
    return sorted(out, key=len, reverse=True)


def read():
    """-> (ball(), path, bounds). A map the game dims all over (a countdown at the top left, Pixel 2026-12-01) is
    brought back to full brightness first: the ball's colours are measured at full brightness"""
    path, bounds = ui.capture()
    return ball(search.undim(path)), path, bounds


def map_trainer(texts):
    """the trainer name under the profile picture, bottom left of the map. None: not read"""
    return home.name_in(texts, lambda t: t[1] > 0.85 and t[0] < 0.5)  # (it reads loosely: 'CyrilJan', Pixel 2026-11-10)


def find():
    """the ball on the map, or None. Waits out the map's top right still loading, and a banner over it (a gift opened)"""
    return base.settle(lambda: read()[0], lambda b: b is not None, timeout=10)


def under_banner(path, fx, fy):
    """a friend's banner over the off ball's top -> the middle y (fraction) of the ball's blue bottom still showing
    under the banner's box, or None: the ball isn't there, or too little of it shows. The Pixel's banner box ends at
    y 0.162, the ball spans 0.139-0.171 (2026-12-08), so about 20 pixels of blue are left"""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    W, H = im.size
    px = im.load()
    x = int(fx * W)
    rows = range(max(0, int((fy - 0.04) * H)), min(H, int((fy + 0.04) * H)))
    edge = max((y for y in rows if white(px[x, y]) and y < fy * H + 0.01 * H), default=None)  # the box's last row
    if edge is None:
        return None
    blues, y = [], edge + 1
    while y < rows.stop and (blue(px[x, y]) or (not blues and y - edge <= 4)):  # (a grey border row under the box)
        if blue(px[x, y]):
            blues.append(y)
        y += 1
    if len(blues) < STRIP * H or not all(blue(px[x + d, (blues[0] + blues[-1]) // 2]) for d in (-3, 3)):
        return None
    return (blues[0] + blues[-1]) / 2 / H


def aim(got):
    """-> (fx, fy, bounds, under): where to tap the off ball, from a look taken right before the tap. Opening the
    game drops in the friends' banners that piled up, one after another, over the ball: 5 of 8 failed runs
    (2026-11-29 to 12-08) tapped one and opened NOTIFICATIONS or a gift. A banner over the ball's top: tap the bit
    of the ball showing under it (under=True), the user's idea (2026-12-08). A banner over all of it: wait it out"""
    global kept
    for _ in range(3):
        _, texts, path, bounds = base.look()
        if not ui.gift_banner(texts):
            return got[1], got[2], bounds, False
        if not kept:
            keep_capture("banner")  # (what a banner over the ball looks like: none was kept before)
            kept = True
        y = under_banner(search.undim(path), got[1], got[2])
        if y is not None:
            log(f"  a friend's banner is over the ball: tapping the bit under it, at y {y:.3f}")
            return got[1], y, bounds, True
        base.banner_gone()
    return got[1], got[2], bounds, False


def connect():
    """on the map: the ball off -> tapped, and on. -> seconds it took.
    A try is a tap the ball took and stayed off. A tap that opened another screen (a banner that dropped in, the gym
    under the ball) doesn't count as one: up to TAPS taps in all"""
    got = find()
    if not got:
        keep_capture("noball")
        raise Stop("no GO Plus+ ball at the top right of the map")
    if got[0] == "on":
        log("the GO Plus+ is already connected: no tap")
        return 0
    t0, tries, taps = time.time(), 0, 0
    while tries < 2 and taps < TAPS:  # a second try: the first was lost, or it tried and gave up (the ball goes off)
        fx, fy, bounds, under = aim(got)
        taps += 1
        log(f"  the ball is off at ({got[1]:.3f}, {got[2]:.3f}): tap {taps}")
        base.click(fx, fy, bounds, fuzz=0 if under else 0.004, under_banner=under)
        now = base.settle(lambda: read()[0], lambda b: b is not None and b[0] == "on", timeout=CONNECT_TIMEOUT)
        if under:
            base.proof("under-banner", bool(now and now[0] == "on"), f"tap at y {fy:.3f}")
        if now and now[0] == "on":
            took = time.time() - t0
            log(f"connected in {took:.1f}s")
            return took
        if now:
            tries += 1
            base.tap_missed("ball")
        else:  # the tap opened something (a banner's page, the gym under the ball): back to the map, and look again
            home.to_map()
            now = find()
            if not now:
                break
            if now[0] == "on":
                log("connected (seen back on the map)")
                return time.time() - t0
            log("  that tap opened another screen: it doesn't count as a try")
        got = now
    keep_capture("noconnect")
    raise Stop(f"the GO Plus+ didn't connect ({taps} taps, {CONNECT_TIMEOUT}s each). Its battery may be flat, or it's "
               f"paired with another phone")


def open_items():
    """from the map to the Items page: the Poké Ball, then ITEMS. -> True once the menu is gone"""
    base.click(*MENU_BALL, base.look()[3])
    texts = base.settle(lambda: base.look()[1], lambda t: ui.main_menu(t) and ui.label(t, "ITEMS"), timeout=5)
    label = ui.label(texts, "ITEMS")
    if not (label and ui.main_menu(texts)):
        return False
    time.sleep(0.5)  # (the buttons slide in)
    _, texts, _, bounds = base.look()
    base.tap_box(ui.label(texts, "ITEMS") or label, bounds, dy=ITEMS_DY)
    return not ui.main_menu(base.settle(lambda: base.look()[1], lambda t: not ui.main_menu(t), timeout=5))


def full_storages():
    """from the map: read the Pokémon storage's count and the Item Bag's, and back to the map. -> the names of the
    full ones. A count that doesn't read is logged and isn't full: a misread must not cut the GO Plus+ off"""
    home.start()
    counts = {"Pokémon storage": home.storage_count()}
    if not counts["Pokémon storage"]:  # the header shows only '(33)' while the bar holds a search
        search.clear_search()
        counts["Pokémon storage"] = home.storage_count()
    home.to_map()
    opened = open_items()
    counts["Item Bag"] = home.storage_count() if opened else None
    if not counts["Item Bag"]:
        keep_capture("nocount")
    if opened:  # its own X: to_map's look takes the Items page for a gym list (Pixel, 2026-12-31)
        base.tap_x(base.look()[3])
        base.settle(lambda: home.look()[0], lambda s: s == "map", timeout=4)
    home.to_map()
    for name, c in counts.items():
        log(f"  {name}: {c[0]} of {c[1]}" if c else f"  {name}: couldn't read its count, so it isn't taken as full")
    return [name for name, c in counts.items() if c and c[0] >= c[1]]


def disconnect():
    """on the map: the ball on -> tapped, and off. Already off: nothing tapped. A second tap only when the ball still
    reads on after CONNECT_TIMEOUT: a tap on an off ball would connect it again"""
    got = find()
    for _ in range(2):
        if not got:
            break
        if got[0] == "off":
            log("the GO Plus+ is off already: no tap")
            return
        fx, fy, bounds, _ = aim(got)
        log(f"  the ball is on at ({got[1]:.3f}, {got[2]:.3f}): tapping it off")
        base.click(fx, fy, bounds, fuzz=0.004)
        got = base.settle(lambda: read()[0], lambda b: b is not None and b[0] == "off", timeout=CONNECT_TIMEOUT)
        if base.proof("goplus-off", bool(got and got[0] == "off")):
            log("disconnected the GO Plus+")
            return
        if got:
            base.tap_missed("ball-off")
        else:  # the tap opened something else
            home.to_map()
            got = find()
    keep_capture("nodisconnect")
    raise Stop("the GO Plus+ didn't disconnect: tap its ball on the map by hand, or its battery runs down")


def script(only_look):
    if not ui.ANDROID:
        raise Stop("goplus.py is Pixel only: a tap through iPhone Mirroring never connects (POGO_PHONE=android)")
    texts = home.to_map()
    who = map_trainer(texts)
    if not who:
        who = home.trainer(fast=False)  # off the profile, back on the map
        texts = home.to_map()
    log(f"signed in: {who}")
    if only_look:
        b = find()
        log(f"the ball: {b[0] if b else 'not seen'}" + (f" at ({b[1]:.3f}, {b[2]:.3f})" if b else ""))
        return
    if who != FOR:
        if who:  # another trainer read for sure; an unread name is a stop like any other
            timer.off("goplus")
            log(f"goplus timer off till a {FOR} run connects")
        raise Stop(f"the GO Plus+ only connects on {FOR} ({who} is signed in): pogo.py account {FOR}, then this")
    if full := full_storages():
        timer.off("goplus")  # (first: a stop below must not leave it on)
        text = f"GO Plus+ off: the {' and the '.join(full)} {'is' if len(full) == 1 else 'are'} full"
        log(f"{text}. Goplus timer off. Make room, then run goplus once to turn both on again")
        timer.notify(f"{text}. Make room, then run goplus once")
        return disconnect()
    connect()
    log(f"next goplus run in {AGAIN} min, at {timer.later('goplus', AGAIN)}")


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--look", action="store_true", help="say what the ball shows, no tap")
    a = ap.parse_args()
    base.new_run_dir(os.path.join(HERE, "runs"), suffix="android" if ui.ANDROID else "ios")
    session.main(script, a.look)


if __name__ == "__main__":
    main()
