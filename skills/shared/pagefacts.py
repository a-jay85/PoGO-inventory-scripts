"""What the door needs to know, read off the list tile and the Pokémon's own page instead of searches.

  tile_icons(path, tile)   shiny (the dark sparkle under the CP), background (the pale blue snowflake or globe
                           beside the sprite) and lucky (the gold bubbles behind the sprite), from the list capture
                           the tile was tapped on
  candy_xl(texts)          the Candy XL count on the page's top half (the number over "CANDY XL")
  mega_energy(texts)       {species: Mega Energy} off the same row ("DRAGONITE MEGA" / "ENERGY" with the number over it)
  bottom(reads)            the page's bottom: traded ("OBTAINED IN A TRADE"), the catch or hatch place, in
                           California or not (not: 100 km+ away, like the distance100- search)
  caught_read(texts)       the caught or hatched box shows whole, date and all: no more drags needed

Each says None when it can't tell. Pixel sizes are the Android capture's (406 px wide): other sizes are scaled.
Taught 2026-10-31 on Pixel captures: shiny tiles score 56-62 sparkle pixels (others 0). Background: retaught
2026-11-01 on 82 background tiles (0.65-1.0 icon match) and the teal-glow tiles that had fooled it (now 0).
"""
import re

import ui, settings

# the home state's names, settings.py's home_state ("California", "CA"): a catch place there is near (the key stays
# "california" in the database)
HOME_STATE = r"\b(" + "|".join(re.escape(ui.norm(n)) for n in settings.S["home_state"]) + r")\b"

CAP_W = 406  # the Android capture's width, that the boxes below are measured in
DATE_LOWEST = 0.9  # a caught date further down than this: the screen's edge is too close to trust the box's read
COLUMNS = (0.185, 0.5, 0.815)  # the list's three tile columns' middles (fractions of the width)

# shiny: dark teal sparkle pixels left of the sprite, under the CP. Machamp's blue doesn't pass (g - r too small)
SPARKLE_BOX = (-36, -8, -44, -18)  # x0, x1, y0, y1 from the middle of the tile image
SPARKLE_MIN = 25
sparkle = lambda p: p[1] - p[0] > 25 and 5 < p[2] - p[1] < 45 and p[0] + p[1] + p[2] < 330

# lucky: pale gold bubble pixels left of the sprite. Taught 2026-11-04 on saved Pixel captures: lucky tiles score 39-180,
# others 0-18 (the top ones are Moltres: its flames are gold too, but deeper, so b >= 130 cuts them from 44 to 18)
LUCKY_BOX = (-58, -28, -38, 28)
LUCKY_MIN = 28
bubble = lambda p: p[0] > 225 and 185 < p[1] < 250 and 130 <= p[2] < 200 and p[0] - p[2] > 45 and p[0] >= p[1]

# background: an icon's shape in pale blue pixels, anywhere around the sprite (it sits wherever the sprite leaves
# room: right of it, or over its left side on a wide one like Venusaur). Two icons: the snowflake (a special
# background) and the globe (a location background, like Golden Gate's or Pikachu's)
ICON_BOX = (-60, 60, -30, 40)
ICON_MIN = 0.6  # best overlap (shared / either) of a shape with the tile's pale blue pixels
RING, RING_MAX = 3, 0.15  # the band around a match (px) and how much of it may be pale blue too
# pale blue, and bluer than green: the soft teal glow some tiles have behind the sprite (Baltoy, Bronzor) is as
# green as it is blue (b - g -20..0), and it read as a background (2026-11-01). The icons' b - g is mostly 0..60
pale_blue = lambda p: p[2] > 200 and p[2] - p[0] > 25 and p[1] > 170 and p[2] - p[1] >= 0
SNOWFLAKE = """
..................#...
.......#.......#.##...
......###......######.
..#...###..##...#####.
..###.###.###.########
..###########.########
...#########...######.
....##...##....####.##
#####.###.#####..##...
#####.###.#####.......
.####.##..####...#....
...###.#.###...#####..
..###########..#####..
.####.###.###..#####..
..##..###..##..#####..
......###........#....
......##..............
"""
GLOBE = """
.......########.......
.....############.....
....#####.##.#####....
...##.##..##..##.##...
..###.##..##..##..##..
.####################.
.##.##############.##.
##...##...##...##...##
##..##....##....##..##
##..##....##....##..##
######################
######################
##..##....##....##..##
##..##....##....##..##
##...##...##....#...##
.##.##############.##.
.####################.
..######..##...#####..
...##.##..##..##.###..
....#####.##.#####....
.....############.....
.......########.......
"""
shape = lambda art: {(x, y) for y, row in enumerate(art.split()) for x, ch in enumerate(row) if ch == "#"}
SHAPES = {"snowflake": shape(SNOWFLAKE), "globe": shape(GLOBE)}


def _pixels(im, box, test):
    W, H = im.size
    px = im.load()
    x0, y0, x1, y1 = box
    return {(x, y) for y in range(max(y0, 0), min(y1, H)) for x in range(max(x0, 0), min(x1, W)) if test(px[x, y])}


def _ring(on, x, y, w, h):
    """the share of the RING px band around the w x h window at x, y that is on"""
    band = [(i, j) for j in range(y - RING, y + h + RING) for i in range(x - RING, x + w + RING)
            if not (x <= i < x + w and y <= j < y + h)]
    return sum(p in on for p in band) / len(band)


def _match(on, box, shape):
    """best overlap of shape with the on-pixels, anywhere in box, counting only a spot with little pale blue around
    it (RING_MAX): an icon sits on its own, a pale blue sprite's body (Wobbuffet) runs on past it"""
    x0, y0, x1, y1 = box
    if len(on) * 2 < len(shape):  # too few pale blue pixels for any spot to pass the half-the-shape test below
        return 0
    w, h = max(x for x, _ in shape) + 1, max(y for _, y in shape) + 1
    best = 0
    for y in range(y0, y1 - h + 1):
        for x in range(x0, x1 - w + 1):
            both = sum((x + a, y + b) in on for a, b in shape)
            if both * 2 < len(shape):
                continue
            here = sum((x + a, y + b) in on for a in range(w) for b in range(h))
            score = both / (len(shape) + here - both)
            if score > best and _ring(on, x, y, w, h) <= RING_MAX:
                best = score
    return best


def icon_score(im, box):
    """the best match of any background icon in box (0..1)"""
    x0, y0, x1, y1 = box
    on = _pixels(im, (x0 - RING, y0 - RING, x1 + RING, y1 + RING), pale_blue)
    return max(_match(on, box, s) for s in SHAPES.values())


def tile_icons(path, tile, only=None):
    """tile: (name, cp, x, y) from ui.tiles on this capture -> {"shiny": bool, "background": bool, "lucky": bool},
    or {} if the picture can't be read. lucky is None on a capture of another size: only taught on the Pixel's.
    only: just these ones (the background's shape match took ~0.1 s a tile, and a list read wants only lucky)"""
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
    except Exception:
        return {}
    pixel = im.size[0] == CAP_W
    if not pixel:  # the boxes are in Android capture pixels
        im = im.resize((CAP_W, round(im.size[1] * CAP_W / im.size[0])))
    W, H = im.size
    # x: the tile's column middle. ui.tiles' x is the name's middle, and on the bottom row a round button hides part
    # of the name ('93 AT', 'Dunsp'), which moved the boxes off the sparkle (2026-11-01: 3 shinies missed)
    cx, cy = min(COLUMNS, key=lambda c: abs(c - tile[2])) * W, tile[3] * H
    at = lambda b: (int(cx + b[0]), int(cy + b[2]), int(cx + b[1]), int(cy + b[3]))
    reads = {"shiny": lambda: len(_pixels(im, at(SPARKLE_BOX), sparkle)) >= SPARKLE_MIN,
             "background": lambda: icon_score(im, at(ICON_BOX)) >= ICON_MIN,
             "lucky": lambda: len(_pixels(im, at(LUCKY_BOX), bubble)) >= LUCKY_MIN if pixel else None}
    return {k: f() for k, f in reads.items() if only is None or k in only}


def candy_xl(texts):
    """the Candy XL count: the number over the "CANDY XL" label (OCR may split it: "... CANDY" then "XL" under it).
    -> int, or None if it doesn't read (a one-digit count often doesn't at the capture's size)"""
    labels = [t for t in texts if re.search(r"\bCANDY XL$", ui.norm(t[4]))]
    if not labels:
        xl = [t for t in texts if ui.norm(t[4]) == "XL"]
        labels = [c for c in texts if xl and re.search(r"\bCANDY$", ui.norm(c[4]))
                  and any(0 < x[1] - c[1] < 0.04 and abs(x[0] - c[0]) < 0.15 for x in xl)]
    if len(labels) != 1:
        return None
    lab = labels[0]
    got = [ui.count_text(t[4]) for t in texts if 0.01 < lab[1] - t[1] < 0.06
           and abs((t[0] + t[2] / 2) - (lab[0] + lab[2] / 2)) < 0.12 and ui.count_text(t[4]) is not None]
    return got[0] if len(got) == 1 else None


def mega_energy(texts):
    """each Mega Energy count on the page: the number over a "<SPECIES> MEGA ENERGY" label. OCR wraps the label
    ("DRAGONITE MEGA", then "ENERGY" under it, or "CHARIZARD", then "MEGA ENERGY X"), and an X/Y species ends it in
    the form ("ENERGY X").
    -> {"DRAGONITE": 359, "CHARIZARD X": 120}. A label whose number doesn't read is left out"""
    out = {}
    under_of = lambda lab, pat: [u for u in texts if 0 < u[1] - lab[1] < 0.03 and u[0] < lab[0] + lab[2]
                                 and lab[0] < u[0] + u[2] and re.fullmatch(pat, ui.norm(u[4]))]
    for lab in texts:
        m = re.fullmatch(r"(.+?)\s+(?:MEGA|PRIMAL)(?:\s+ENERGY)?(?:\s+([XY]))?", ui.norm(lab[4]))
        if m and not re.search(r"\d", m.group(1)):
            name, form = m.group(1).strip(), m.group(2)
            if "ENERGY" not in ui.norm(lab[4]):  # the wrapped half under it: "ENERGY" or "ENERGY X"
                under = under_of(lab, r"ENERGY(\s+[XY])?")
                if len(under) != 1:
                    continue
                form = form or (ui.norm(under[0][4]).split() + [None])[1]
        elif not m and re.fullmatch(r"[A-Z][A-Z ]*", lab[4].strip()):  # the name alone, "MEGA ENERGY X" under it
            # (Charizard's X and Y side by side, Pixel 2026-11-27: "CHARIZARD" / "MEGA ENERGY X", and neither read)
            under = under_of(lab, r"(?:MEGA|PRIMAL)\s+ENERGY(\s+[XY])?")
            if len(under) != 1:
                continue
            name, form = ui.norm(lab[4]), (ui.norm(under[0][4]).split() + [None])[2]
        else:
            continue
        got = [ui.count_text(t[4]) for t in texts if 0.01 < lab[1] - t[1] < 0.06
               and abs((t[0] + t[2] / 2) - (lab[0] + lab[2] / 2)) < 0.12 and ui.count_text(t[4]) is not None]
        if len(got) == 1:
            out[f"{name} {form}" if form else name] = got[0]
    return out


def candy_xl_close(path, texts=None):
    """candy_xl on a 3x crop of the candy row, for a count too small to read whole. texts: the same capture's read,
    to find the row (a Dynamax one's Max Moves box pushes it down). None when the row isn't on screen"""
    from PIL import Image
    im = Image.open(path)
    W, H = im.size
    rows = [t[1] for t in texts or () if re.search(r"\bCANDY\b", ui.norm(t[4]))]
    if texts is not None and not rows:
        return None
    y0, y1 = (min(rows) - 0.08, max(rows) + 0.06) if rows else (0.55, 0.8)
    top, bottom = int(max(y0, 0) * H), int(min(y1, 1) * H)
    crop = im.crop((0, top, W, bottom)).resize((W * 3, (bottom - top) * 3), Image.LANCZOS)
    tmp = ui.TMP + "_xl.png"
    crop.save(tmp)
    k = (bottom - top) / H  # back to the whole page's fractions
    return candy_xl([(t[0], top / H + t[1] * k, t[2], t[3] * k, t[4]) for t in ui.ocr_part(tmp)])


def caught_read(texts):
    """everything bottom() and the caught date need is on the screen: one caught or hatched box, its date under it
    and clear of the screen's edge. The trade box and the place sit above that date, so they're on screen too. The page
    needn't be at its very bottom. One such read gave the same answers as the page's bottom on 55 of 55 pages, 2026-11-06
    (the only wrong one in 56 had its date at 0.977, so its place misread: DATE_LOWEST). Says nothing about what's under
    the date, so a buddy's page, with no SWAP BUDDIES there, is like any other. Both phones since 2026-11-18"""
    label = [t[1] for t in texts if re.search(r"\b(CAUGHT|HATCHED)\b", ui.norm(t[4]))]
    return len(label) == 1 and any(label[0] < t[1] <= DATE_LOWEST and re.search(r"\b\d{1,2}/\d{1,2}/20\d\d\b", t[4])
                                   for t in texts)


def bottom(reads):
    """reads: the page bottom's texts, one list per read (tagsheet.scrolled_bottom). -> {"traded", "california"}:
    True / False, or None where it can't tell (the caught or hatched box didn't read)"""
    out = {"traded": None, "california": None}
    for texts in reads:
        rows = sorted(texts, key=lambda t: t[1])
        label = [t for t in rows if re.search(r"\b(CAUGHT|HATCHED)\b", ui.norm(t[4]))]
        if len(label) != 1:
            continue
        traded = any("OBTAINED IN A TRADE" in ui.norm(t[4]) for t in rows)
        date = next((t for t in rows if t[1] > label[0][1] and re.search(r"\b\d{1,2}/\d{1,2}/20\d\d\b", t[4])), None)
        place = " ".join(t[4] for t in rows if label[0][1] < t[1] < (date[1] if date else 1) and t[0] < 0.6)
        # the page writes the state either way: "San Francisco, CA, United States" or "..., California, ..."
        california = re.search(HOME_STATE, ui.norm(place)) is not None if place.strip() else None
        for k, v in (("traded", traded), ("california", california)):
            if v is not None:
                out[k] = v if out[k] in (None, v) else None  # two reads that disagree: can't tell
    return out
