#!/usr/bin/env python3
"""Screenshots of the same screens with the Pixel set to other phones' shapes, to see how the game lays itself out
on each (for running the scripts on other phones). It only opens screens that change nothing: the Pokémon list, a
detail page, its appraisal, the map and the map's exit box (CANCEL).

  POGO_PHONE=android python3 shapes.py                    every shape in SHAPES, into ~/.config/pogo/shapes/<stamp>/
  POGO_PHONE=android python3 shapes.py own 1080x2400      only these
  POGO_PHONE=android SHAPES_SET=gym python3 shapes.py   /gymfeed's screens instead (nothing fed)
  python3 shapes.py reset                                 the Pixel back to its own size, density, no notch, 3 buttons
  python3 shapes.py measure ~/.config/pogo/shapes/<stamp> [slack]   each text's pin: top, bottom or middle

Each shape is its own process (android.size() is read once per process). The game is restarted after each change,
so it lays itself out again. The density goes with the size (560 x width / 1440, a real phone of that width), so the
status bar and the navigation bar come out the size they would on one. Whatever happens, the Pixel is put back.
The screenshots show trainer names: they stay in ~/.config/pogo/shapes/, never in the repo.
"""
import json, os, signal, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.expanduser("~/.config/pogo/shapes")
OWN_DENSITY = 560
CUTOUTS = ("corner", "double", "hole", "tall", "waterfall")
CUTOUT = "com.android.internal.display.cutout.emulation."
NAV = "com.android.internal.systemui.navbar."
# name: (size or None for the Pixel's own, notch or None, navigation: threebutton | gestural)
SHAPES = {
    "own": (None, None, "threebutton"),
    "1080x2400": ("1080x2400", None, "threebutton"),
    "1080x1920": ("1080x1920", None, "threebutton"),
    "1080x2400-tall": ("1080x2400", "tall", "threebutton"),
    "1080x2400-gestural": ("1080x2400", None, "gestural"),
    "1080x2400-360dp": ("1080x2400", None, "threebutton", 480),  # a narrower phone in dp (360 wide): bigger bars and UI
}


def adb(cmd):
    return subprocess.run(["adb", "shell", cmd], capture_output=True, text=True, timeout=30).stdout


def apply(size, cutout, nav, density=None):
    """density: the phone's dpi (None: the Pixel's own dp width, 560 * w / 1440)"""
    if size:
        w = int(size.split("x")[0])
        adb(f"wm size {size}")
        adb(f"wm density {density or round(OWN_DENSITY * w / 1440)}")
    for c in CUTOUTS:
        adb(f"cmd overlay {'enable' if c == cutout else 'disable'} {CUTOUT}{c}")
    adb(f"cmd overlay enable-exclusive --category {NAV}{nav}")
    time.sleep(2)
    stamp()


def stamp():
    """a size or overlay change counts as a touch on the phone (lastUserActivityTime): mark it as a script's, as
    android.mark_input does for a tap, so session.in_use_check doesn't stop the child"""
    with open("/tmp/pogo-android-input", "a"):
        os.utime("/tmp/pogo-android-input")


def reset():
    adb("wm size reset")
    adb("wm density reset")
    for c in CUTOUTS:
        adb(f"cmd overlay disable {CUTOUT}{c}")
    adb(f"cmd overlay enable-exclusive --category {NAV}threebutton")
    left = adb("wm size").strip()
    print(f"shapes: Pixel put back ({left.splitlines()[-1] if left else 'no answer'})")


def one(name, folder):
    """the child: the screens, on whatever shape the parent set"""
    sys.path.insert(0, os.path.join(HERE, "skills", "shared"))
    if os.environ.get("SHAPES_SET") == "gym":
        os.environ["POGO_GPS"] = "1"  # with location off a badge's tap went to the map, no gym (6 of 6 shapes)
    import ui, base, home, search, session
    a = ui.android
    os.makedirs(folder, exist_ok=True)

    def shot(screen):
        time.sleep(1.5)
        im = a.raw_shot()
        im.save(os.path.join(folder, f"{screen}.png"))
        print(f"  {name}: {screen} {im.size[0]}x{im.size[1]}")

    def body():
        session.ready()
        a.shell(f"am force-stop {a.PKG}")
        time.sleep(1.0)
        home.start()
        missed = []

        def step(screen, go):
            """go() reaches the screen; a stop there (the scripts' own reads can fail on a new shape: that's what this
            measures) still saves what's on the phone, as <screen>-fail.png, and the rest goes on"""
            try:
                go()
                shot(screen)
                return True
            except base.Stop as e:
                print(f"  {name}: {screen} not reached: {e}")
                shot(f"{screen}-fail")
                missed.append(screen)
                return False

        if os.environ.get("SHAPES_SET") == "gym":
            gym_screens(step, shot)
        else:
            storage_screens(step, shot)
        json.dump({"name": name, "missed": missed, "wm_size": adb("wm size"), "wm_density": adb("wm density"),
                   "shapes": SHAPES[name]}, open(os.path.join(folder, "meta.json"), "w"), indent=1)

    def gym_screens(step, shot):
        """/gymfeed's screens, none of them fed: the badge list, its sort menu (shut with its X), the first gym of
        yours, its view (with where each heart is), a defender's page and its BERRIES menu (shut with Back)"""
        sys.path.insert(0, os.path.join(HERE, "skills", "gymfeed"))
        import gymfeed as g
        if not step("badgelist", g.to_badge_list):
            return

        def sortmenu():
            base.click(*g.SORT_BUTTON, g.look()[3], fuzz=0.01)
            base.wait_for("sortmenu", look=g.look, timeout=6)

        if step("sortmenu", sortmenu):
            base.click(*g.SORT_BUTTON, g.look()[3], fuzz=0.01)
            base.wait_for("badgelist", look=g.look, timeout=6)
        got = [None]

        def badge():
            got[0] = g.pick(set())
            if not got[0]:
                raise base.Stop("no gym of yours on the badge list")
            _, (fx, fy), bounds = got[0]
            base.click(fx, fy, bounds, fuzz=0.01)
            base.wait_for("badge", look=g.look, timeout=20)
            time.sleep(0.6)

        if not step("badge", badge):
            return

        def gymview():
            if g.into_gym() != "gym":
                raise base.Stop("the gym didn't open (a raid, or none of yours)")

        if not step("gymview", gymview):
            return
        _, _, path, bounds = g.look()
        hearts = g.hearts(path)
        json.dump(hearts, open(os.path.join(folder, "hearts.json"), "w"))
        print(f"  {name}: hearts at " + ", ".join(f"{x:.3f},{y:.3f}" for x, y in hearts))

        def feed():
            spots = sorted(hearts, key=lambda c: -c[0]) or sorted(g.all_labels(), key=lambda c: -c[0])
            drops = g.HEART_DROPS if hearts else g.TAP_DROPS
            if not spots or g.open_at(*spots[0], bounds, set(), drops) is None:
                raise base.Stop("no defender's page opened")

        if not step("feed", feed):
            return

        def berrymenu():
            base.click(*g.BERRY_MENU, g.look()[3], fuzz=0.01)
            base.wait_for("berrymenu", look=g.look, timeout=4)
            time.sleep(1.0)

        step("berrymenu", berrymenu)
        a.key("back")  # (a tap above the menu could land on a berry on a shape not measured yet)
        time.sleep(1.5)
        g.to_badge_list()

    def storage_screens(step, shot):
        step("list", search.to_search_list)

        def to_detail():
            _, texts, path, bounds = home.look()
            tiles = search.read_tiles(texts, path)
            if not tiles:
                raise base.Stop("no tiles on the list")
            _, _, x, y = tiles[0]
            base.click(x, y, bounds)
            base.wait_for("detail", timeout=15)

        if step("detail", to_detail):
            step("appraisal", base.open_appraisal)
            a.key("back")
            time.sleep(1.5)
        step("map", home.to_map)
        a.key("back")
        try:
            screen, texts, path, bounds = base.wait_for("exit", timeout=5, look=home.look)
            shot("exit")
            home.press_text(texts, bounds, "CANCEL")
        except base.Lost:
            print(f"  {name}: exit box not reached")

    session.main(body)


def ocr_px(png, W=406):
    """each line of text once on the screen -> {text: (x middle, y middle, screen height)}, in pixels of the
    screenshot shrunk to W wide (the game sizes its UI by the width, so a button is the same size at W on any phone)"""
    from PIL import Image
    w, h = Image.open(png).size
    H = h * W / w
    out = subprocess.run([os.path.join(HERE, "skills", "shared", "helper"), "ocr", png], capture_output=True,
                         text=True).stdout.splitlines()
    seen = {}
    for line in out:
        try:
            box, text = line.split("\t", 1)
            x, y, bw, bh = map(float, box.split())
        except ValueError:
            continue
        seen.setdefault(text.strip(), []).append(((x + bw / 2) * W, (y + bh / 2) * H, H))
    return {t: v[0] for t, v in seen.items() if len(v) == 1 and t}


def measure(folder, slack=4.0):
    """for each screen, each line of text seen on every shape: its pin (top, bottom or middle: the distance that
    stays within slack px at 406 wide on every shape), or '?' if none does"""
    shapes = sorted(d for d in os.listdir(folder) if os.path.isdir(os.path.join(folder, d)))
    screens = sorted({f[:-4] for d in shapes for f in os.listdir(os.path.join(folder, d)) if f.endswith(".png")})
    for s in screens:
        reads = {d: ocr_px(os.path.join(folder, d, s + ".png")) for d in shapes
                 if os.path.exists(os.path.join(folder, d, s + ".png"))}
        if len(reads) < 2:
            continue
        common = set.intersection(*(set(r) for r in reads.values()))
        print(f"\n== {s} ({', '.join(reads)}: {', '.join(str(round(next(iter(r.values()))[2])) if r else '?' for r in reads.values())} px tall)")
        tally = {}
        for t in sorted(common, key=lambda t: next(iter(reads.values()))[t][1]):
            ps = [r[t] for r in reads.values()]
            spread = lambda f: max(map(f, ps)) - min(map(f, ps))
            d = {"top": spread(lambda p: p[1]), "bottom": spread(lambda p: p[2] - p[1]),
                 "middle": spread(lambda p: p[1] - p[2] / 2)}
            pin = min(d, key=d.get)
            pin = pin if d[pin] <= slack else "?"
            tally[pin] = tally.get(pin, 0) + 1
            xs = spread(lambda p: p[0])
            print(f"  {pin:6} top±{d['top']:5.1f} bottom±{d['bottom']:5.1f} middle±{d['middle']:5.1f} x±{xs:4.1f}  {t[:50]}")
        print(f"  pins: {tally}")


def main(args):
    if args[:1] == ["reset"]:
        return reset()
    if args[:1] == ["measure"]:
        return measure(args[1], *(float(a) for a in args[2:3]))
    if args[:1] == ["one"]:
        return one(args[1], args[2])
    names = args or list(SHAPES)
    folder = os.path.join(OUT, time.strftime("%Y%m%d-%H%M%S"))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(130))
    code = 0
    try:
        for n in names:
            apply(*SHAPES[n])
            print(f"shapes: {n}: {adb('wm size').strip().splitlines()[-1]}, {adb('wm density').strip().splitlines()[-1]}")
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "one", n, os.path.join(folder, n)])
            code = code or r.returncode
    finally:
        reset()
    print(f"shapes: screenshots in {folder}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
