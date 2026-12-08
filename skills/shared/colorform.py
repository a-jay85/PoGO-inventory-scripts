"""Shellos' sea and Flabebe's flower, read off the detail page's colors. The game data folds each into one species
id (same stats: SHELLOS_EAST_SEA, FLABEBE_BLUE), and the page's words don't say which it is. Only a clear read
counts: a shiny, a special background, or colors that don't settle give None (the caller keeps it by hand).
Calibrated on 83 Pixel captures, 2026-12-07 (HashTagAJay: Flabebe, Floette and Florges in all five colors, XXS
and XXL ones, 17 Shellos of both seas; nicknames that name the color all agreed). Gastrodon isn't read yet: by hand"""
import colorsys
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import rules

# hue (degrees), saturation, value windows. The lucky background (purple, hue ~250) and its bokeh (~220-230) sit in
# none of them. Water types get a blue/teal background, so blue and teal only count for Flabebe's line
CLASSES = {
    "pink": lambda h, s, v: 320 <= h < 345 and s > .35 and v > .5,  # West Sea
    "red": lambda h, s, v: (h >= 345 or h < 10) and s > .4 and v > .5,
    "orange": lambda h, s, v: 12 <= h < 33 and s > .45 and v > .6,
    "yellow": lambda h, s, v: 38 <= h < 58 and s > .3 and v > .85,
    "lime": lambda h, s, v: 58 <= h < 95 and s > .3 and v > .5,  # East Sea, and Flabebe's stem
    "blue": lambda h, s, v: 194 <= h < 205 and s > .45 and v > .45,  # a lucky one's bokeh circles: 205-210
    "teal": lambda h, s, v: 165 <= h < 192 and s > .35 and v > .4,
    "white": lambda h, s, v: s < .12 and v > .9,
}
SPRITE = (0.25, 0.12, 0.75, 0.37)  # x0, y0, x1, y1 of the screen: the Pokemon
SIDE = (0.02, 0.12, 0.17, 0.37)  # the background beside it
BODY_YELLOW = 250  # Flabebe and Floette's own cream face: ~170-240 px of yellow whatever the flower
SURE = 250  # the winning color has at least this many px...
AHEAD = 3  # ...and this many times the next one


def counts(px, w, h, box):
    c = dict.fromkeys(CLASSES, 0)
    for y in range(int(h * box[1]), int(h * box[3])):
        for x in range(int(w * box[0]), int(w * box[2])):
            r, g, b = px[x, y][:3]
            hh, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            for k, fn in CLASSES.items():
                if fn(hh * 360, s, v):
                    c[k] += 1
    return c


def dex_of(sids):
    """the COLOR_FORMS dex of these species ids, or None (none of them, or Florges and another). Flabebe or Floette
    (a page that could be either): Floette's, read the same way"""
    got = {next((d for d, (name, _) in rules.COLOR_FORMS.items() if s.startswith(name + "_")), None) for s in sids or ()}
    if got == {669, 670}:
        return 670
    return got.pop() if len(got) == 1 else None


def read(path, dex):
    """a detail page's capture -> the form ('WEST_SEA', 'YELLOW'), or None when it isn't clear"""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    w, h = im.size
    px = im.load()
    if dex == 423:  # Gastrodon: one sample (West Sea, 2026-12-07), its pink sits in red and its olive in lime: by hand
        return None
    side = counts(px, w, h, SIDE)
    water = dex in (422, 423)
    # a special background (gold, stripes) paints colors beside the Pokemon: no read
    if any(side[k] > 50 for k in ("pink", "red", "orange", "yellow", "lime", "teal")) or (not water and side["blue"] > 50):
        return None
    c = counts(px, w, h, SPRITE)
    if water:
        if c["pink"] >= 400 and c["lime"] < 100:
            return "WEST_SEA"
        if c["lime"] >= 400 and c["pink"] < 100:
            return "EAST_SEA"
        return None
    score = {"RED": c["red"], "ORANGE": c["orange"], "BLUE": c["blue"],
             "YELLOW": c["yellow"] - (BODY_YELLOW if dex != 671 else 0)}
    best, second = sorted(score.items(), key=lambda kv: -kv[1])[:2]
    if best[1] >= SURE and best[1] >= AHEAD * max(second[1], 1):
        return best[0]
    # white: only Florges' big flower stands out from the page's own white (Flabebe's and Floette's is too small)
    if dex == 671 and best[1] < 150 and c["white"] - side["white"] >= 4500:
        return "WHITE"
    return None


def form_of(sids, shiny=False, background=False, tries=4):
    """the open detail page's color form ('YELLOW', 'WEST_SEA': rules.COLOR_FORMS), from two captures
    that agree. None: not one of these species, a shiny or a special background (other colors) or either not read,
    or no clear read"""
    import base, ui
    d = dex_of(sids)
    if d is None or shiny is not False or background is not False:  # (None: not read, a shiny's colors differ)
        return None
    look = lambda: (None, None, ui.capture()[0], None)
    return base.steady(lambda seen: read(seen[2], d), tries=tries, look=look, whole=True)[0]


if __name__ == "__main__":
    # python3 colorform.py <dex> <png>...: what each capture reads as
    for p in sys.argv[2:]:
        print(p, read(p, int(sys.argv[1])))
