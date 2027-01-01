#!/usr/bin/env python3
"""Screen reader + tap planner for every script, and the readers under the red GPS banner (gps_banner,
under_gps_banner, banner_tabs: the storage's and the trainer screens' tabs). Reads the phone's screen as text so
Claude doesn't need screenshots, and hands back fuzzed tap spots in screenshot coordinates.

  ui.py calib <sx> <sy>   after mouse_move to (sx, sy) in a screenshot: learn screenshot->screen scale
  ui.py read [png]        what's on screen: detail (name/CP/HP), menu, appraisal (IVs + verdict), ...
  ui.py tap <target>      "x y" to click, in screenshot coords. Targets: tile N, menu, close, dialog,
                          pencil (taps the nickname, which opens the rename box), field, search, star, or a word
                          on screen (APPRAISE, TAG, DONE, OK, CANCEL, PvpC, Nope, IVC, Pokémon tab)
  ui.py look              save the window capture to /tmp/pvpc_<phone>_cap.png (Read it if you must see it;
                          peek.py --text or peek.py --crop is cheaper)
  ui.py press <target>    plan a tap like `tap` and do it (Android: adb taps the phone, no clicking needed)

With POGO_PHONE=android the screen comes from the phone's own screenshots and taps go through adb (see android.py).
"""
import functools, json, math, os, random, re, shutil, subprocess, sys, tempfile, threading, time, unicodedata
from PIL import Image
import jsonfile

HERE = os.path.dirname(os.path.realpath(__file__))
HELPER = os.path.join(HERE, "helper")
CALIB = os.path.join(HERE, ".calib.json")
STATE = os.path.join(HERE, ".state.json")
ANDROID = os.environ.get("POGO_PHONE", "").lower() == "android"
# each phone its own temp pictures: a run on each phone at once must never read the other phone's screen
TMP = "/tmp/pvpc_android" if ANDROID else "/tmp/pvpc_iphone"
CAP = TMP + "_cap.png"
if ANDROID:
    import android

# Never produce a tap on or near these.
HAZARDS = ("TRANSFER", "POWER UP", "EVOLVE", "PURIFY", "MEGA EVOLVE", "UNLOCK", "TRADE", "BUDDY", "NEW ATTACK",
           "FUSE", "UNFUSE")
HAZARD_MARGIN = 0.02  # of window height, around each hazard box


class Refused(Exception):
    """a tap the script won't plan; message starts with REFUSED where it's a safety call"""


class Moving(Refused):
    """screen still animating: try again in a moment"""


TAPS = ("click", "drag", "scroll", "key", "type")
gate = None  # iPhone: base.yield_to_user, run before every tap (True) and look (False)
phone_back = None  # iPhone: base.wait_for_phone(texts), run by ocr() on a capture of Mirroring's "iPhone in Use" page
last_read = None  # the text of the latest capture that wasn't that page: the screen to come back to
last_input = time.time()  # when the script's own last Mac input ended. Input from before the script started never counts
PAUSE_FILE = "/tmp/pvpc_iphone_paused"  # the seconds the iPhone's run has been paused, for trade.py's other process
_seen = None  # (when, path copy, texts, bounds, screen): the latest look, until the next tap or key
_older = None  # the look before _seen
TILE_PICK = None  # (capture copy, tile) the last "tile N" was planned on: its icons, for the door
LOOK_PERIOD = 0.35  # iPhone: looks with no tap between them come this far apart, as they did when a look itself took that
TAP_SHOTS, TAP_SHOT_GAP = 6, 0.4  # looks kept after each tap, at least this many seconds apart (base.tap_missed)
tap_at = None  # when the last tap ended. None: none yet, a swipe came since, or base.tap_missed took its pictures
tap_shots = []  # (when, picture): the look before the last tap ("before") and the first ones after it ("0.4s")
captured = False  # this process took a look: CAP is its own picture, not an older run's
last_look = None  # when the last look began. None: a tap came since, so the next look goes straight away


def remember(path, texts, bounds):
    """keep a look so plan() can count it as its first one (no tap since, so it's still the screen)"""
    global _seen, _older
    _older = _seen  # the look before, if no tap came between: two that agree make plan()'s stillness check
    copy = TMP + "_seen%d.png" % (0 if _seen and _seen[1].endswith("1.png") else 1)  # take turns: _older keeps its own picture
    shutil.copyfile(path, copy)
    _seen = (time.time(), copy, texts, list(bounds), classify(texts))


def tap_ms():
    """how long a tap holds. Through iPhone Mirroring 70+ ms often reads as a long press (5 of 10), even 35 ms once: 20-30 there.
    The Pixel takes any hold: shorter is less wait and further from a long press"""
    return random.randint(25, 45) if ANDROID else random.randint(20, 30)  # (Android 50-100 till 2026-11-29)


def shot(i):
    """a copy of the latest look, in a temp file of its own -> its path"""
    dst = f"{os.path.splitext(CAP)[0]}_tap{i}.png"
    shutil.copyfile(CAP, dst)
    return dst


def new_tap(kind):
    """a tap or swipe is about to go: the pictures of the one before it are done with. A tap keeps the look it was
    aimed on. Typing and keys leave the last tap's pictures alone"""
    global tap_at, tap_shots
    if kind in ("click", "drag", "scroll"):
        tap_at, tap_shots = None, [("before", shot(0))] if kind == "click" and captured else []


def keep_look():
    """a look was just taken: keep a copy if it's one of the first after a tap. Only a file copy (~1 ms), never a
    screenshot of its own, so taps and looks go as fast as before"""
    global captured
    captured = True
    after = [float(w[:-1]) for w, _ in tap_shots if w != "before"]
    if tap_at and len(after) < TAP_SHOTS:
        since = time.time() - tap_at
        if not after or since - after[-1] >= TAP_SHOT_GAP:
            tap_shots.append((f"{since:.1f}s", shot(len(after) + 1)))


def by_adb(cmd, kind="click"):
    """a tap or swipe sent straight to adb, for the few that don't go through sh: its pictures are kept the same way"""
    global tap_at
    new_tap(kind)
    android.shell(cmd)
    if kind == "click":
        tap_at = time.time()


def sh(*a):
    global tap_at, _seen, _older, last_input, last_look
    tapping = a[:1] == (HELPER,) and len(a) > 1 and a[1] in TAPS
    if tapping and gate:
        gate(True)
    if tapping:
        _seen = _older = last_look = None
        new_tap(a[1])
    if ANDROID and a[:1] == (HELPER,) and len(a) > 1 and a[1] in android.ACTIONS:
        out = android.act(*a[1:])
        if a[1] == "click":
            tap_at = time.time()
        return out
    if a[:1] == (HELPER,) and not os.path.exists(HELPER):  # a new worktree has none yet
        ensure_helper()
    out = subprocess.run(a, capture_output=True, text=True, check=True).stdout
    if tapping:
        last_input = time.time()
        if a[1] == "click":
            tap_at = last_input
    return out


_signed_ok = False  # this process checked the helper's signed name once


def signed_name(path):
    """the name the linker signed a binary with ('helper'), or None"""
    r = subprocess.run(["codesign", "-dv", path], capture_output=True, text=True)
    m = re.search(r"^Identifier=(\S+)", r.stderr, re.M)
    return m.group(1) if m else None


def ensure_helper():
    """build the helper if it's missing or older than helper.swift. Each process builds its own copy in its own
    folder, then moves it in: /trade's two phone processes built it at once in a new worktree, into one file, and one
    swiftc failed (2026-12-01). The file is always named 'helper' when built: the linker signs it with that name, so
    every build of the same code is the same binary. Built as 'helper.<pid>' (2026-12-01 to 12-03), each copy was
    signed differently, and macOS keeps the text reader's Neural Engine model for one binary at a time: two checkouts
    reading in turn made it rebuild the model (~100 s) over and over, and every other read failed with 'e5rtError
    ... (13)' meanwhile (the 'OCR outages' of 2026-12-01 to 12-03)"""
    global _signed_ok
    src = os.path.join(HERE, "helper.swift")
    stale = not os.path.exists(HELPER) or os.path.getmtime(HELPER) < os.path.getmtime(src)
    if not stale and not _signed_ok:
        stale = signed_name(HELPER) != "helper"  # one of the helper.<pid> builds: build it again
        _signed_ok = not stale
    if stale:
        with tempfile.TemporaryDirectory(dir=HERE, prefix=".helper-build-") as tmp:
            out = os.path.join(tmp, "helper")
            sh("swiftc", "-O", src, "-o", out)
            os.replace(out, HELPER)
        _signed_ok = True


def window():
    ensure_helper()
    try:
        wid, x, y, w, h = sh(HELPER, "win").split()
    except subprocess.CalledProcessError:
        raise Refused("iPhone Mirroring window not found (is it open and on screen?)")
    return int(wid), float(x), float(y), float(w), float(h)


SIZE = (406, 890)  # every look's picture, both phones: the iPhone Mirroring window's capture is scaled to it, the
#                    Pixel's is shrunk and padded to it (android.shape). Pixel counts and boxes (icon_score, sort_arrow,
#                    gift's SORT_ICON_AT) are measured in it. Taps are fractions of the window, so they need nothing
VIEW = (390, 844)  # the iPhone 13 Pro's screen in points (1170 x 2532 at 3x)
EDGES = (16, 46)  # what the Mirroring window adds around the phone's view: 8 left, 8 right, 8 below, a 38 title bar
#                  (measured in 2026-11 captures at 7 window sizes, 400 x 878 to 441 x 966: always the same)
WINDOW = (VIEW[0] + EDGES[0], VIEW[1] + EDGES[1])  # 406 x 890: the phone's view at 1:1, one Mac point per iPhone
#                  point. Set after every open (fit_window): macOS 27 opens it a little smaller or bigger each time
#                  (320 x 704 to 441 x 966)


def fit_window():
    """the iPhone Mirroring window set to WINDOW. -> the size it had before, or None if it was right already"""
    if ANDROID:
        return None
    x, y, w, h = window()[1:]
    if (round(w), round(h)) == WINDOW:
        return None
    global _seen, _older
    _seen = _older = None  # a look from before the resize has the old boxes
    # move it up by the height it lacks first: a window low on the screen has no room to grow and stays small
    # (2026-11-25: 320 x 704 at y 735 stopped 3 runs). Its bottom stays where it was, so the new size fits
    up = max(0, WINDOW[1] - round(h))
    move = f"set position of window 1 to {{{round(x)}, {max(0, round(y) - up)}}}\n" if up else ""
    try:
        sh("osascript", "-e", f'tell application "System Events" to tell process "iPhone Mirroring"\n{move}'
                              f'set size of window 1 to {{{WINDOW[0]}, {WINDOW[1]}}}\nend tell')
    except subprocess.CalledProcessError as e:
        raise Refused(f"can't set the iPhone Mirroring window to {WINDOW[0]} x {WINDOW[1]} (it's {w:.0f} x {h:.0f}): "
                      f"{(e.stderr or '').strip()[:120]}")
    return round(w), round(h)


def to_size(path):
    """screencapture's png at path made SIZE and the LG screen's colors, in place, as the helper's own capture saves it
    (its toSize). Mirroring keeps the iPhone's shape, so it only stretches a pixel or two (397 x 871 -> 406 x 890).
    The window's bounds still fit it: they're fractions"""
    if ask_helper("fit " + os.path.abspath(path)) != ["ok"]:
        raise Refused(f"{CANT_CAPTURE} (the helper can't read screencapture's picture)")


CANT_CAPTURE = "can't capture the iPhone Mirroring window"


SHARP = TMP + "_sharp.png"  # (its own per phone too: one shared file let one phone read the other's search bar)


def near_len(got, q):
    """the iPhone's 3x look costs a capture and a big OCR: only worth it when the read is q less a symbol or two
    (a much shorter read is keys still landing, or a long search showing only its end: the 1x read handles those)"""
    return ANDROID or abs(len(re.sub(r"\s", "", got or "")) - len(re.sub(r"\s", "", q))) <= 2


def sharp():
    """a new look 3x bigger, for small symbols ('!', '&') -> its path. Android: the phone's own screenshot. iPhone:
    the Mirroring capture blown up 3x: at 1x OCR lost the '!' in '#TODO&mega&!#TODO4' 3 times running, at 3x it
    reads (2026-11-11)"""
    if ANDROID:
        return android.sharp(SHARP)
    im = Image.open(capture()[0])
    im.resize((im.width * 3, im.height * 3), Image.LANCZOS).save(SHARP, compress_level=1)
    return SHARP


def capture(paced=True):
    """a screenshot -> (path, window bounds). paced=False (iPhone): no LOOK_PERIOD wait, for a loop that watches
    for one thing to show and keeps its own pace"""
    got = take(paced)
    keep_look()
    return got


def take(paced):
    """capture()'s screenshot itself"""
    if ANDROID:
        ensure_helper()
        try:
            return android.capture(CAP)
        except android.NotReady as e:
            raise Refused(str(e))
    if gate:
        gate(False)
    global last_look
    if last_look and paced:  # wait loops count their looks, so they need the old pace
        time.sleep(max(0.0, last_look + LOOK_PERIOD - time.time()))
    last_look = time.time()
    fast = ask_helper("capture " + os.path.abspath(CAP))
    if fast and fast[0] != "no":
        return CAP, [float(v) for v in fast[0].split()]
    for wait in (0.5, 1.0, 2.0, 3.0, None):  # the window can change under the shot (crashed /gift as Mirroring opened)
        wid, *bounds = window()
        done = subprocess.run(["screencapture", "-l", str(wid), "-o", "-x", CAP], capture_output=True, text=True)
        if not done.returncode:
            to_size(CAP)
            return CAP, bounds
        if wait:
            time.sleep(wait)
    raise Refused(f"{CANT_CAPTURE} ({done.stderr.strip() or 'no reason given'})")


def band(y0, y1):
    """rows y0..y1 of the screen, 406 wide, for a loop that watches one part of it over and over. The Pixel sends
    only those rows (android.band_shot: 0.3-0.55 s, a whole look 1-2 s); the iPhone takes a whole shot, unpaced.
    y0, y1: fractions of the phone's height on the Pixel, of the capture on the iPhone (the same, within a few %).
    -> (image, (cy0, cy1): where its top and bottom sit in capture() fractions), or None when the shot failed"""
    if ANDROID:
        return android.band_shot(y0, y1)
    path, _ = capture(paced=False)
    im = Image.open(path).convert("RGB")
    im = im.crop((0, int(y0 * im.height), im.width, int(y1 * im.height)))
    if im.width != 406:
        im = im.resize((406, max(1, round(406 * im.height / im.width))))
    return im, (y0, y1)


_ocrd = None  # a helper kept running for OCR and looks: a fresh one per read cost ~1 s more than the read itself


def ask_helper(line):
    """one line to the kept-running helper (started again if it went away) -> its answer's lines, or None"""
    global _ocrd
    ensure_helper()
    for attempt in range(2):
        if not _ocrd or _ocrd.poll() is not None:
            _ocrd = subprocess.Popen([HELPER, "ocrd"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                     bufsize=1)
        try:
            _ocrd.stdin.write(line + "\n")
            _ocrd.stdin.flush()
            lines = []
            while (out := _ocrd.stdout.readline()) and out != ".\n":
                lines.append(out.rstrip("\n"))
            if out:
                return lines
        except (BrokenPipeError, OSError):
            pass
        _ocrd.kill()
        _ocrd = None
    return None


OCR_OUTAGE = 12 * 60  # seconds to wait out Vision's e5rt outage before the run crashes
OCR_RETRY_GAP = 20
OCR_DOWN = re.compile(r"e5rt|ocr on the CPU failed too")  # the outage, in the helper's stderr: helper.swift says the
# 2nd only when Vision failed on the Neural Engine and on the CPU


def ocr_lines(path):
    """the helper's OCR lines for a png. Vision sometimes fails every read for minutes ("e5rtError ...
    precompiled_compute_operation", on the Neural Engine and the CPU alike: 5 crashed runs 2026-12-01/02, one after
    5.5 min of failing). In the same outage it also says just "unknownError", taking turns with e5rt: a /hatch crashed
    2 min in, on a read where both tries said that (2026-12-14). It clears by itself (the first good read after takes
    ~1 min), so a read Vision fails both ways is waited out, up to OCR_OUTAGE. Any other helper failure crashes at once"""
    end = time.time() + OCR_OUTAGE
    while True:
        lines = ask_helper(os.path.abspath(path))
        if lines is not None:
            return lines
        try:
            return sh(HELPER, "ocr", path).splitlines()
        except subprocess.CalledProcessError as e:
            if not OCR_DOWN.search(e.stderr or "") or time.time() > end:
                raise
            print(f"{time.strftime('%H:%M:%S')}   ocr: the Mac's text reader is down: reading again in "
                  f"{OCR_RETRY_GAP} s, till {time.strftime('%H:%M', time.localtime(end))}", flush=True)
            time.sleep(OCR_RETRY_GAP)


GPS_BANNER = re.compile(r"SIGNAL\s*NOT\s*FOUND|FAILED\s*TO\s*DETECT\s*LOCATION", re.I)  # (the 2nd: same red banner, other
# words, seen once over the friend list, Pixel 2026-11-23)
_banner = threading.local()  # .up: the last ocr_once on this thread dropped the GPS banner


SHEET_TITLE = re.compile(r"TAG.*POK|A?G\s*\d*\s*POK")  # the tag sheet's 'TAG 1 POKÉMON', whole or with the GPS
# banner over its start ('AG 1 POKEMON', 'G 1 POKEMON')


def gps_banner():
    """the last read (this thread's) had the red 'GPS signal not found' banner, which ocr_once drops. It covers the
    profile's tabs: FRIENDS doesn't read under it, ME mostly does, and a tap where a tab is goes through to the tab
    (Pixel, 2026-11-22)"""
    return getattr(_banner, "up", False)


def gps_banner_solid():
    """the last read (this thread's) had the solid red 'Failed to detect location. (12)' banner: taller than the
    'GPS signal not found' one, and nothing under it reads by itself (the friend page's name, the friend list's tabs and
    count: 3 friends skipped, then 6 scrolls read as unknown, Pixel 2026-11-26). session.gps_blip takes it off"""
    return getattr(_banner, "solid", False)


def solid_ink(im):
    """the dark text under the solid 'Failed to detect location' banner, black on white. The banner lets 1% through: a
    letter under it is 1 or 2 of 255 darker in red and blue than the banner. The banner's own white words are lighter,
    so they go white. The count read as nothing on 16 looks, '(44)' this way (leftovers, Pixel 2026-12-30)"""
    from PIL import ImageChops
    im = im.convert("RGB")
    red = max(im.getcolors(im.width * im.height))[1]  # the banner's own colour: most of the crop
    r, _, b = im.split()
    ink = [c.point([max(0, min(255, (at - v) * 60)) for v in range(256)]) for c, at in ((r, red[0]), (b, red[2]))]
    return ImageChops.invert(ImageChops.add(*ink))


def under_gps_banner(path, x0, y0, x1, y1):
    """the text under the GPS banner in the box x0,y0-x1,y1 (screen fractions), as ocr() gives it: the box in grey,
    stretched to full contrast, at 3x. The friend list's '(35)' under FRIENDS read this way, and not at all from the
    plain png (Pixel, 2026-11-22). Under the solid banner: solid_ink"""
    from PIL import ImageOps
    im = Image.open(path)
    W, H = im.size
    c = im.crop((int(W * x0), int(H * y0), int(W * x1), int(H * y1)))
    c = solid_ink(c) if gps_banner_solid() else ImageOps.autocontrast(ImageOps.grayscale(c), cutoff=2)
    out = f"/tmp/pogo-banner-{os.getpid()}-{threading.get_ident()}.png"
    c.resize((c.width * 3, c.height * 3), Image.LANCZOS).save(out, compress_level=1)
    found = []
    for line in ocr_lines(out):
        box, _, text = line.partition("\t")
        x, y, w, h = map(float, box.split())
        if not GPS_BANNER.search(text):
            found.append((x0 + x * (x1 - x0), y0 + y * (y1 - y0), w * (x1 - x0), h * (y1 - y0),
                          text.strip().translate(LOOKALIKES)))
    return found


def ocr_once(path):
    """the png's text, less the game's red 'GPS signal not found. (11)' banner at the top (the Pixel's location is
    off for most runs, session.gps_off; the iPhone shows it too, right after Mirroring opens): one more text there
    tipped text-count checks like the map's"""
    ensure_helper()
    out = []
    _banner.up = _banner.solid = False
    for line in ocr_lines(path):
        box, _, text = line.partition("\t")
        x, y, w, h = map(float, box.split())
        if y < 0.15 and GPS_BANNER.search(text):
            _banner.up = True
            _banner.solid = _banner.solid or bool(re.search(r"DETECT", text, re.I))
            continue
        out.append((x, y, w, h, text.strip().translate(LOOKALIKES)))
    return out


def ocr_2x(path):
    """OCR a 2x copy: it reads white on green (a GIV chip, YES) and upside-down lines the 1x read misses"""
    im = Image.open(path)
    big = f"/tmp/pogo-ocr2x-{os.getpid()}-{threading.get_ident()}.png"  # (two phones at once: one file each)
    im.resize((im.width * 2, im.height * 2), Image.LANCZOS).save(big, compress_level=1)
    return ocr_once(big)


TOP_PART = 0.84  # the screen above the storage's round bottom buttons


def ocr_top(path, texts):
    """OCR a 2x copy of the screen without its bottom buttons. Vision can lose lines of a page it half takes for
    upside down, on the whole page at 1x, 2x and 3x alike; with the bottom off it read every line. -> its text, with
    texts' own lines from the bottom part added. The boxes are fractions of the whole screen"""
    im = Image.open(path)
    part = im.crop((0, 0, im.width, round(im.height * TOP_PART)))
    k = part.height / im.height
    cut = f"/tmp/pogo-ocrtop-{os.getpid()}-{threading.get_ident()}.png"
    part.save(cut, compress_level=1)
    return [(x, y * k, w, h * k, t) for x, y, w, h, t in ocr_2x(cut)] + [t for t in texts if t[1] >= k]


def half_read_list(texts):
    """CP labels on a screen no one knows, or a list with tiles still missing: a list with lines lost (ocr_top)"""
    kind = classify(texts)  # (a whole 'CP 695', no bare number: a scrolled page's candy count passes for a shiny's CP)
    cp = any(t[1] >= CP_TOP and re.fullmatch(r"CP\d+", t[4].upper().replace(" ", "")) for t in texts)
    return kind == "unknown" and cp or kind == "list" and bool(orphan_names(texts))


def ocr(path):
    """the png's text. A list with more tile CPs than names read: once more from a 2x copy, kept if it finds more
    tiles. A list with no TAGS or EGGS tab read: at 2x, kept if that reads one. No clock read at the top (an unknown
    screen on the Pixel): at 2x, kept if that finds the clock or another screen (top_clock).
    Rayquaza's green coils at the Pixel's 406 px: the reader took 3 rows upside down ('93 H' as 'H £6', 'Rayquaza'
    as 'ezenbley') and the list read 10 of 14, missing its 96s and 93s (2026-11-18). 2x read all 14.
    (2x for every look: worse now and then, a half-hidden top row lost.) The boxes are fractions: the same at 2x"""
    global last_read
    out = ocr_once(path)
    if not ANDROID and os.path.abspath(path) == os.path.abspath(CAP):
        if phone_back and in_use(out):  # a call came in, or the iPhone was picked up: no reader may see this page
            out = phone_back(out)  # (it read as "no berry" and gymfeed called Garchomp full, 2026-11-23)
        if not in_use(out):
            last_read = out
    kind = classify(out)
    if ANDROID and os.path.abspath(path) == os.path.abspath(CAP) and android.recut(cut_kind(out, kind), path):
        # another phone shape, cut for the last look's screen: cut again for this one, read again (android.CUTS)
        out = ocr_once(path)
        kind = classify(out)
        android.screen = cut_kind(out, kind)
    tabs, count = [], []  # the full list's TAGS and EGGS tabs and its '(7)' count, when the GPS banner hides them:
    # read from the contrast crop (the banner comes along from the map. A list read as a tag's list got its X, which
    # closed the whole Pokémon screen, over and over, and no search's count read: Pixel /dex, 2026-11-22)
    eggs_page = kind == "unknown" and any(re.search(r"/\s*\d+\s*km", t[4], re.I) for t in out)  # (the Eggs tab
    # under the banner reads as unknown: advsync's egg check stopped on 'couldn't open the Eggs tab', Pixel 2026-11-22)
    if kind == "detail" and gps_banner() and search_box(out):
        # a list whose tiles say 'n/n HP' (a nickname like '87/93 HP EP*', a hurt one), its tabs under the banner: it
        # read as a detail page, whose X tap closed the whole list (raidteam's 445&shadow, Pixel 2026-12-05 and 12-10)
        kind = classify(out + banner_tabs(path, out))
    if kind in ("unknown", "tag-tab") and gps_banner() and any("HAVE THIS TAG" in norm(t[4]) for t in out):
        # the Tags tab under the banner: its header row didn't read, so POKÉMON had no box to tap (ivc stopped on
        # 'found 0 matches for POKMON on tag-tab'), and with 2 tag rows read the screen was unknown (Pixel 2026-11-24)
        tabs = banner_tabs(path, out, pokemon=True) or solid_tabs(path, out)
        out = out + tabs
        kind = classify(out)
    elif (kind == "list" or eggs_page) and gps_banner():
        tabs = banner_tabs(path, out) or solid_tabs(path, out)
        if not any(t[1] < 0.15 and re.search(r"\(\d", t[4]) for t in out):
            # (only the middle: across the whole width the banner's own '(11)' reads on the count's line)
            # (then the count's own line alone: with the banner's words in the crop, a faint '(1)' under them was lost, and
            # /cleantrades stopped on "the search didn't come back with a count", Pixel 2026-12-25)
            # (under the solid banner only that line: the wide crop takes in pieces of TAGS, POKÉMON and EGGS, which read
            # upside down on every look, 49 log lines in one pvpc run. On 111 kept pngs it found no count the narrow
            # one missed, Pixel 2026-12-30)
            solid = gps_banner_solid()
            for crop in ((0.25, 0.06, 0.75, 0.13), (0.38, 0.1, 0.62, 0.125))[solid:]:
                for t in under_gps_banner(path, *crop):
                    # ('8557/8575', the whole list's count, with no search on: search.x_button waits for it, and every
                    # clear of a search took 12 s on the Pixel with the banner up, 2026-12-31)
                    m = re.search(r"\(\d[\d,]*\)", t[4]) or re.fullmatch(r"\d[\d,]*\s*/\s*\d[\d,]{2,}", t[4].strip())
                    if m and t[1] > 0.095 and not re.search(r"sign|found", t[4], re.I):
                        count.append(t[:4] + (m.group(0),))
                if count:
                    break
        out = out + tabs + count
    elif kind == "unknown" and gps_banner() and "DONE" in {norm(t[4]) for t in out}:
        # the tag sheet with the banner over its whole title and only 2 '•' rows read: unknown for 15 s, and pvpc
        # stopped 'while ticking tags' (Pixel 2026-12-02). Its 'TAG 1 POKEMON' reads from the contrast crop
        # (the middle only: across the whole width it read 'G 1 POKEM')
        out = out + [t for t in under_gps_banner(path, 0.1, 0.06, 0.9, 0.16) if SHEET_TITLE.match(norm(t[4]))]
        kind = classify(out)
    thin =kind == "list" and (len(tiles(out)) < len(tile_cps(out)) or not tiles(out) or orphan_names(out))
    # (orphan names: rows read upside down lose their CPs too, so CPs and names still match. Costume Zubats, Pixel
    # 2026-11-24: 'pegnzo' for Zubat, 'esınippa' for Happiny, 3 tiles of 9; the door's costume search read 9 of 15
    # and called every GIV one not sure. 2x read all 9.) (no tiles at all on a
    # list: an iPhone list's one tile read its CP and name upside down, 'GIZE' for CP 3219, and /raidteam tapped a tile
    # it couldn't see, 2026-11-19. The Pixel too: a favorite's star read 'CP 2186K' and raidteam keep stopped on a
    # 1-tile list it read as 0, 2026-11-20. 2x read both. A real 0 pays the 2nd read: about 0.1 s)
    tabless = kind == "list" and not ANDROID and not full_list(out)  # a tag's list, or tabs read upside down
    # (iPhone 2026-11-19: a 1-result list read EGGS as 'SOWI' and lost TAGS; start_search went to the full list
    # over and over till it stopped. 2x read them right. A tag's list pays the 2nd read: about 0.1 s)
    flipped = not top_clock(out) and (kind == "unknown" or not ANDROID) or kind == "unknown" and not ANDROID
    # (the iPhone's clock is always read; the Pixel's white one often isn't, so there only an unknown screen pays for
    # the 2nd read. An iPhone unknown screen pays too: 2026-11-19 a list read its clock right and the rest upside down
    # ('NOWẠO', 'SOVL'), and /cleantrades stopped on 'screen is unknown'. 2x read it as the list)
    lost = kind == "detail" and size_lost(out)  # a detail page's weight or height not read, the other one read
    # (Pixel 2026-11-19: Pinsir's '1.35m' read in no look at 1x, so dbfill couldn't find it in pokedb and appraised it
    # again every run. 2x read it. Only the lost value's box is added: the 1x read stays as it was)
    if lost:
        again = ocr_2x(path)
        out = out + [t for t in again if any(re.fullmatch(r"\d+(?:[.,]\d+)?\s*" + u, t[4].strip()) for u in lost)]
    if thin or tabless or flipped:
        again = ocr_2x(path)
        if thin and len(tiles(again)) > len(tiles(out)) or tabless and (full_list(again) or header(again) > header(out)) \
                or flipped and (top_clock(again) or classify(again) != kind or kind == "unknown" and len(again) > len(out)):
            # (an unknown screen keeps the read that saw more: the Pixel's 'Do you really want to power up' box read
            # no YES or NO, its clock read 'З:44', and /cleantrades stopped on 'the power-up didn't show', 2026-11-19)
            out = again + (tabs if not full_list(again) else []) + count
        if half_read_list(out):
            # the IVC tag's list, 5 tiles: no 'Search' and 2 of the CPs read at 1x or 2x, so it was unknown, passed for
            # a gym (pages.py), and its X closed it 3 times till /ivc stopped (iPhone 2026-12-16). Kept only if it
            # reads as a list with more tiles
            top = ocr_top(path, out)
            if classify(top) == "list" and len(tiles(top)) > (len(tiles(out)) if classify(out) == "list" else 0):
                return top
    return out


def ocr_part(path):
    """ocr() of a crop or a zoom of one. gps_banner() keeps what the whole screen's read said: a crop has no banner in
    it, so its read cleared the flag. The size badge's zoom did that on every XL page, and a power-up that took was
    never seen under the banner (cleantrades stopped on an XL Minun already CP1414, Pixel 2027-01-01)"""
    up, solid = gps_banner(), gps_banner_solid()
    try:
        return ocr(path)
    finally:
        _banner.up, _banner.solid = up, solid


STORAGE_TABS = (("TAGS", "TAGS", (0.0, 0.05, 0.5, 0.13)), ("EGGS", "EGGS", (0.55, 0.05, 1.0, 0.13)))
# the trainer screens' ME / FRIENDS / SOCIAL: FRIENDS sits right under the banner's words and never reads, and SOCIAL
# reads only as its end glued to them ('ound. (11) °CIAL'). Wider crops lost ME or 'CIAL' (Pixel /gift, 2026-11-25)
TRAINER_TABS = (("ME", "ME", (0.0, 0.06, 0.3, 0.13)), ("SOCIAL", "CIAL", (0.6, 0.06, 1.0, 0.13)))


# the dark line under the chosen ME / FRIENDS / SOCIAL tab: one pixel row at y 0.137, under the GPS banner's bottom
# edge, so it shows with the tab words hidden (Pixel, 2026-11-30: ME 0.06-0.30, FRIENDS 0.38-0.62, SOCIAL 0.69-0.94)
TAB_LINES = {"ME": (0.06, 0.30), "FRIENDS": (0.38, 0.62), "SOCIAL": (0.69, 0.94)}
TAB_LINE_Y = (0.12, 0.16)  # the rows looked at for it
TAB_LINE_FILL = 0.6  # this much of a tab's span dark on one row is its line; the other two under a sixth


def trainer_tab(path, texts):
    """which profile tab is open (ME, FRIENDS or SOCIAL), by the dark line under it, or None. It reads with the red GPS
    banner over the tab words: after the profile picture's tap, ME and FRIENDS read the same under the banner, and
    SOCIAL's picture has no words at all (Pixel, 2026-11-30: /gift's account went unread 4 runs in a row). The
    storage's tabs have the same line, so a tab word must read too (trainer_words)"""
    tab = tab_line(path)
    return tab if tab and trainer_words(path, texts) else None


def trainer_words(path, texts):
    """a ME / FRIENDS / SOCIAL tab word at the top. Under the GPS banner ME mostly reads and SOCIAL as its end
    ('OCIAL'); on the SOCIAL tab neither does, and only the banner crop reads it (Pixel, 2026-11-30)"""
    top = {norm(t[4]) for t in texts if t[1] < 0.13}
    if top & {"ME", "FRIENDS", "SOCIAL"} or any(w.endswith("CIAL") for w in top) or "FRIENDS" in tab_words(texts):
        return True
    return gps_banner() and bool(banner_tabs(path, texts, tabs=TRAINER_TABS))


def tab_line(path, lines=TAB_LINES, rows=TAB_LINE_Y, shade=300):
    """the tab with the dark line under it (lines: TAB_LINES or STORAGE_LINES), from the picture alone, or None.
    rows: where to look for it. shade: r + g + b under this is dark"""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    dark = lambda p: sum(p) < shade and max(p) - min(p) < 80  # (the line is dark grey; the banner's red isn't)
    for y in range(int(h * rows[0]), int(h * rows[1]) + 1):
        fill = {}
        for name, (x0, x1) in lines.items():
            xs = range(int(w * x0), int(w * x1))
            fill[name] = sum(dark(im.getpixel((x, y))) for x in xs) / len(xs)
        on = [n for n, f in fill.items() if f >= TAB_LINE_FILL]
        if len(on) == 1 and all(f < 1 / 6 for n, f in fill.items() if n != on[0]):
            return on[0]
    return None


# the same line on the storage screens, two rows at y 0.128, just under the solid GPS banner. A tag's list has it too,
# in the middle, under the tag's name (tab_ink tells them apart)
STORAGE_LINES = {"TAGS": (0.12, 0.28), "POKÉMON": (0.42, 0.58), "EGGS": (0.71, 0.87)}
STORAGE_LINE_Y = (0.122, 0.134)
STORAGE_BOXES = ((0.153, 0.090, 0.103, 0.017, "TAGS"), (0.400, 0.088, 0.197, 0.020, "POKÉMON"),
                 (0.741, 0.090, 0.100, 0.017, "EGGS"))  # where the three words are on the Pixel (clean reads)


def solid_tabs(path, texts):
    """the storage's three tab words under the solid 'Failed to detect location' banner, which no crop reads: placed
    where they always are, only when the open tab's line shows under the banner and TAGS and EGGS have ink under it
    (tab_ink). Location on for a moment doesn't always take that banner off. The full list then read as a tag's list,
    and its X closed the whole Pokémon screen (32 of 33 such X taps in the logs; leftovers stopped on it, Pixel
    2026-12-30)"""
    if not gps_banner_solid() or full_list(texts) or not tab_line(path, STORAGE_LINES, STORAGE_LINE_Y, 390) \
            or not tab_ink(path):
        return []
    return list(STORAGE_BOXES)


def tab_ink(path):
    """TAGS and EGGS both have letters under the solid banner (solid_ink), in the part of each word that the banner's own
    words don't cover. A tag's list has the same line under its name, and nothing at its sides: the line alone took
    #IVC's list for the full one, and TAGS was tapped 3 times on nothing (ivc, Pixel 2026-12-30). Ink there: 0.023
    and more on the full list's pngs, 0 on the tag's list"""
    im = Image.open(path)
    w, h = im.size
    ink = solid_ink(im.crop((0, int(h * 0.088), w, int(h * 0.109)))).convert("L")
    dark = lambda x0, x1: sum(ink.crop((int(w * x0), 0, int(w * x1), ink.height)).histogram()[:128]) \
        / ((int(w * x1) - int(w * x0)) * ink.height)
    return dark(0.153, 0.205) > 0.01 and dark(0.79, 0.841) > 0.01


def banner_tabs(path, texts, pokemon=False, tabs=STORAGE_TABS):
    """tabs: (word, what of it reads, crop) each. The storage's TAGS and EGGS tab words (or tabs=TRAINER_TABS: ME and
    SOCIAL) the red GPS banner hid (not in texts), read from under it
    (under_gps_banner), each its own box. pokemon: a POKÉMON box too, once TAGS and EGGS are both there: the banner's
    'signal not found' sits right on POKÉMON and no crop or colour reads it (Pixel 2026-11-24), so it is placed
    halfway between them on their row, its width from a clean read (POKÉMON 0.197 wide to TAGS 0.103), where the
    tab always is (a clean Tags tab: TAGS 0.204, POKÉMON 0.498, EGGS 0.791). A tap there goes through the banner"""
    found = []
    for word, part, box in tabs:
        if not tab(texts, word):  # (EGGS reads glued to the banner's own words: 'ound. (11) EGGS'. The word's box is
            # its share of the line's, from the end: hatch's egg check stopped on 'couldn't open the Eggs tab')
            for t in under_gps_banner(path, *box):
                s, i = t[4].strip(), t[4].strip().upper().rfind(part)
                if i >= 0 and len(s) - i - len(part) <= 1:
                    found.append((t[0] + t[2] * i / len(s), t[1], t[2] * len(part) / len(s), t[3], word))
                    break
    tags, eggs = tab(texts + found, "TAGS"), tab(texts + found, "EGGS")
    if pokemon and tags and eggs and not tab(texts, "POKMON"):
        w = tags[2] * 1.9
        mid = (center(tags)[0] + center(eggs)[0]) / 2
        found.append((mid - w / 2, tags[1], w, tags[3], "POKÉMON"))
    return found


def orphan_names(texts):
    """a list's text lower than a CP label could hide under the search bar (y 0.38+), above the round buttons, that is
    no CP label and no tile name under one, 2+ in one row, each in a CP label's column: a row the reader took upside
    down, CPs and all. (A trade screen, a search panel's labels: in no column, or 1 to a row)"""
    cps = tile_cps(texts)
    cols = [c[0] + c[2] / 2 for c in cps]
    lost = [t for t in texts if 0.38 < t[1] < 0.88 and t not in cps and not any(under(t, c) for c in cps)
            and any(abs(t[0] + t[2] / 2 - x) < 0.06 for x in cols)]
    return any(sum(abs(u[1] - t[1]) < 0.01 for u in lost) >= 2 for t in lost)


def size_lost(texts):
    """the units ('kg', 'm') whose value didn't read while the other's value or a WEIGHT / HEIGHT label did (the
    size row is on screen). A lost value loses its label too: Pinsir read '41.76kg' and WEIGHT, no '1.35m', no HEIGHT"""
    words = {norm(t[4]) for t in texts}
    got = {u for u in ("kg", "m") if any(re.fullmatch(r"\d+(?:[.,]\d+)?\s*" + u, t[4].strip()) for t in texts)}
    if not got and not words & {"WEIGHT", "HEIGHT"}:
        return []
    return [u for u in ("kg", "m") if u not in got]


def header(texts):
    """the POKÉMON header at the top reads (the trade picker has it with no TAGS or EGGS beside it: iPhone 2026-11-19
    read it upside down, 'NOWĄYOd', and /trade stopped on 'the search bar doesn't show'. 2x read it right)"""
    return any(t[1] < 0.15 and norm(t[4]).replace("É", "").startswith("POKMON") for t in texts)


MENU_WORDS = {"POKDEX", "ITEMS", "SHOP", "BATTLE", "SETTINGS"}


def main_menu(texts):
    """the main menu (the Poke Ball's screen): its POKEMON and 2 more of its buttons. Not all four: the iPhone read
    ITEMS upside down ('SWELI') on a menu it read right otherwise, and the count stopped there (2026-11-19)"""
    words = {norm(t[4]).replace("É", "") for t in texts}
    return "POKMON" in words and len(words & MENU_WORDS) >= 2


def top_clock(texts):
    """the phone's clock read at the top. Gone on an unknown screen: the reader may have taken the whole screen
    upside down. A 1-result list on the iPhone read as '•SASd A OOTe | ZI/OI | SOVI | - 80:10' (the clock 01:08 at
    the bottom, 2026-11-19), and its 2x copy read right. The same read of a 0-or-1-result list missed its TAGS and
    EGGS tabs, and start_search went to the full list over and over till it stopped (the raid count's 890&!shadow)"""
    return any(t[1] < 0.1 and re.search(r"\d:\d\d", t[4]) for t in texts)


# OCR now and then reads a Latin letter as its Cyrillic twin ('сP 927', 'AТК', 'Pvp Uц46'), and a 3 as Cyrillic Ze
# ('Pvp UЗ0' stopped /pvpc's rename, the clock 'З:44', 2026-11-21). The iPhone reads a comma as a low quote '‚'
# ('#Rerol|&O*‚1*‚2*&' for '#Reroll&0*,1*,2*&', 3 search stops in a row, 2026-12-09): the game never shows one
LOOKALIKES = str.maketrans("АВЕКМНОРСТХаеорсухіІцЗз‚", "ABEKMHOPCTXaeopcyxiIu33,")


def find(texts, pred):
    return [t for t in texts if pred(t[4])]


def up(t):
    return t[4].upper().strip()


def in_use(texts):
    """iPhone Mirroring's "iPhone in Use" page: the iPhone itself is being used (a call, or picked up). Once it's
    locked, the page's Connect button brings it back (base.wait_for_phone)"""
    return "IPHONE IN USE" in joined(texts)


def joined(texts):
    """all the screen's text in one upper-case line"""
    return " ".join(t[4].upper() for t in texts)


def summary(texts, n=250):
    """the screen's text for a log line"""
    return " | ".join(t[4] for t in texts)[:n]


def rows(texts, gap=0.012):
    """OCR boxes -> [(y, joined text)]: rows top to bottom, each row's words left to right"""
    out = []
    for x, y, w, h, t in sorted(texts, key=lambda b: b[1] + b[3] / 2):
        mid = y + h / 2
        if out and mid - out[-1][0] < gap:
            out[-1][1].append((x, t))
        else:
            out.append([mid, [(x, t)]])
    return [(mid, "  ".join(t for _, t in sorted(r))) for mid, r in out]


# OCR sometimes reads a Latin letter as its Cyrillic or Greek twin ('нootHooT'): map them back before dropping non A-Z
LOOKALIKE = str.maketrans("АВСЕНІЈКМОРЅТХУаbesнікмопрѕтхуΑΒΕΗΙΚΜΝΟΡΤΧΥΖ",
                          "ABCEHIJKMOPSTXYabesнikmonpstxyABEHIKMNOPTXYZ".replace("н", "h"))


def norm(s):
    """upper case, letters and spaces only. The É is dropped, so POKÉMON reads POKMON. A read with a plain E
    (the iPhone's 'POKEMON' on the main menu, 2026-12-02: /mega stuck on an unknown screen) folds to the same"""
    return re.sub(r"POKE(MON|DEX)", r"POK\1", re.sub(r"[^A-Z ]", "", s.translate(LOOKALIKE).upper())).strip()


def count_text(s):
    """a count under its icon: '144', or with the icon read as a glyph before it ('• 144', '§ 12,789,117').
    -> the int, or None for anything else (a letter or a second number in it)"""
    m = re.fullmatch(r"[^\w\s]{0,2}\s*(\d[\d,.]*)", (s or "").strip())  # (Pixel 2026-11-27: the candy icon as '•',
    # and cleantrades passed 11 of 50 with "can't read the candy owned: []")
    return int(re.sub(r"\D", "", m.group(1))) if m else None


def alnum(s):
    """lower-case letters and digits only, None as '': one name OCR'd two ways ('98 ADC*X ^' / '98 AD C* X'),
    'Farfetch\'d' as 'farfetchd'. (Not ui.letters: that keeps no digits and folds é to e)"""
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


AS_LETTER = {"0": "O", "1": "I", "|": "I", "!": "I"}  # in a word, a digit or bar is OCR's: 'CANCE1', '0K', 'CLA|M'
# words of the game's screens that are one letter apart or one is the other plus a letter or two: a read that says
# one of them exactly is never the other (WEIGHT is not a misread HEIGHT)
KNOWN = {"HEIGHT", "WEIGHT", "CANDY", "CANDY XL", "NO", "NOT NOW", "SEND", "SEND GIFT", "OPEN GIFT", "MEGA",
         "MEGA EVOLVE", "EVOLVE", "TRADE", "REMOTE TRADE", "DEFENDING", "TIME DEFENDING", "FAVORITE", "REWARDS",
         "CLAIM REWARD", "CLAIM REWARDS", "INCUBATE", "INCUBATORS", "GIFT", "TAGS", "XL", "XXL", "SEARCH", "RESEARCH",
         "LATER", "WATER"}
ENDINGS = {"S", "ES", "D", "ED", "R", "ER", "N"}  # a word plus one of these is another word, not a glued icon


def _tokens(s):
    """a button's text as words of bare letters: lookalikes, and digits or bars touching a letter, as letters"""
    s = s.translate(LOOKALIKE).upper()
    # (a digit next to another digit is a number: '10K' is not 'OK')
    s = re.sub(r"(?<=[A-Z])[01|!](?![\d])|(?<![\d])[01|!](?=[A-Z])", lambda m: AS_LETTER[m.group()], s)
    return [w for w in (re.sub(r"POKE(MON|DEX)", r"POK\1", re.sub(r"[^A-Z]", "", w)) for w in s.split()) if w]


def _one_off(a, b):
    """a and b differ by one letter: one swapped, one extra or one missing"""
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    if len(a) < len(b):
        a, b = b, a
    return any(a[:i] + a[i + 1:] == b for i in range(len(a)))


def is_word(s, *words):
    """OCR text s says one of words (a misread allowed: see _is_word)"""
    return any(norm(s) == w for w in words) or any(_is_word(s, w) for w in words)


@functools.lru_cache(maxsize=20000)
def _is_word(s, word):
    """a button or label's OCR text s says word (upper case, as norm gives it), allowing the misreads seen so far,
    so a new spelling of an old misread doesn't stop a run:
      - Cyrillic or Greek twins, digits or bars for letters ('CANCE1', '0K', 'CLA|M'), spaces lost ('LETSGO')
      - an icon glued on as up to 2 letters at either end ('QSEARCH', 'SEND GIFTI'), for words of 4+ letters
      - one letter off ('CANCFL', 'DISMSS'), for words of 5+ letters
    Short words (OK, NO, XL) must still read exactly: one letter off is another word. A read that is exactly another
    KNOWN word is that word, and the glued letters can't be a word of their own ('CANDY XL' is not CANDY).
    Only for fixed button and label words: searches, counts, numbers and tag names must read exactly (#293)."""
    if norm(s) == word:
        return True
    if re.search(r"[&,!|]\s?[\w#@!*]", s) and re.search(r"[\d#@&]", s) and not re.search(r"\s&\s", s):
        return False  # a typed search ('Q 4,5,6&favorite'), never a button
    toks = _tokens(s)
    got, want = "".join(toks), "".join(_tokens(word))
    if got == want:
        return True
    if " ".join(toks) in KNOWN or got in {k.replace(" ", "") for k in KNOWN}:
        return False
    if got.startswith(want) and got[len(want):] in ENDINGS:  # another word: TRADED, FAVORITES, CLOSED
        return False
    if len(want) >= 4 and 0 < len(got) - len(want) <= 2:
        lone = {w for w in toks if len(w) >= 2}  # glued letters that OCR read as a word of their own are a word
        if got.startswith(want) and got[len(want):] not in lone or got.endswith(want) and got[:-len(want)] not in lone \
                or got[1:-1] == want:
            return True
    # one letter off: unless it's as near another KNOWN word ('MEIGHT' is HEIGHT or WEIGHT: it can't tell)
    return len(want) >= 5 and _one_off(got, want) and not any(
        k.replace(" ", "") != want and _one_off(got, k.replace(" ", "")) for k in KNOWN)


def has_word(texts, *words):
    """some box on the screen says one of words (is_word)"""
    return any(is_word(t[4], *words) for t in texts)


class Words(set):
    """the screen's boxes as norm'd words, for 'X in words' checks: 'in' allows what is_word allows ('CANCE1' is
    in it as CANCEL). Set maths (&, <=) stays exact"""

    def __init__(self, texts):
        super().__init__(norm(t[4]) for t in texts)
        self.raw = [t[4] for t in texts]

    def __contains__(self, word):
        return set.__contains__(self, word) or any(is_word(r, word) for r in self.raw)


def label(texts, word):
    """the text box that says word, or None. A box that reads exactly word wins; else one is_word allows"""
    return next((t for t in texts if norm(t[4]) == word), None) or next((t for t in texts if is_word(t[4], word)), None)


def center(t):
    """a text box's middle"""
    return t[0] + t[2] / 2, t[1] + t[3] / 2


def is_label(s, label):
    """OCR sometimes tacks a stray letter onto a bar label (Duskull's read 'Attack l'), or glues the cursor on ('Defensel')"""
    return re.fullmatch(re.escape(label) + r"( [A-Z]|[LI])?", norm(s)) is not None


def tab(texts, word):
    """the storage's tab word at the top (TAGS, POKMON, EGGS), or None. One stray letter is fine: the open tab's
    underline can read as I ('EGGSI'). Pixel, 2026-11-20 to 11-22: 4 of hatch's last 5 "couldn't open the Eggs tab"
    stops had the Eggs tab on screen, read 'EGGSI'"""
    return next((t for t in texts if t[1] < 0.15 and is_label(t[4], word)), None)


def full_list(texts):
    """the Pokémon screen's TAGS or EGGS tab shows: the full list (or its Tags tab), no tag's list (a tag's list has
    neither). One stray letter is fine ('EGGSI', Pixel 2026-11-18: an exact match backed out of the list three times
    and stopped). Either one: a 0-result search's pale screen read TAGS but not EGGS, and the search went to the full
    list over and over till it stopped (iPhone, 2026-11-19)"""
    return any(is_label(t[4], w) for t in texts if t[1] < 0.15 for w in ("TAGS", "EGGS"))


# ---------- screen classification ----------

def profile_tabs(texts):
    """any tab of the profile (ME, FRIENDS or SOCIAL): its three tab names across the top. The round X at the bottom
    closes each. (The iPhone came back on SOCIAL once and the start stopped there: 2026-11-02)"""
    return {"ME", "FRIENDS", "SOCIAL"} <= tab_words(texts)


def tab_words(texts):
    """the words across the profile's top (above 0.2), with FRIENDS read whole when OCR dropped or changed one letter
    ('RIENDS': iPhone, 2026-11-28, /gift read its own ME tab as unknown 3 times and stopped)"""
    ws = {norm(t[4]) for t in texts if t[1] < 0.2}
    return ws | {"FRIENDS"} if any(friends_word(w) for w in ws) else ws


def friends_word(w):
    """w is FRIENDS, maybe with one letter dropped, added or read wrong"""
    import difflib
    return 5 <= len(w) <= 8 and difflib.SequenceMatcher(None, "FRIENDS", w).ratio() >= 0.85


BANNER_WORDS = ("SENT YOU A", "OPENED YOUR", "FROM YOUR GIFT", "FRIENDSHIP LEVEL WITH")
BANNER_LOW = 0.2  # the banner's box ends above this (iPhone, 2026-11-19: to 0.17)


def gift_banner(texts):
    """a friend's banner across the top of any screen for a few seconds: 'X sent you a Gift!', 'X and 3 other friends
    have opened your Gifts!', 'X received 5 items / from your Gift!' (iPhone, 2026-11-19: /gift read the friend list
    under it as unknown and reopened the game), 'Friendship level with X / increased!' (over the profile). It hides what's under it (the
    profile's tabs). The same words in the Friends tab's rows sit lower down, under the tabs and the search box"""
    return any(t[1] < BANNER_LOW and (any(w in t[4].upper() for w in BANNER_WORDS)
                                      or re.search(r"\bRECEIVED \d+ ITEMS?\b", t[4].upper())) for t in texts)


def below_banners(texts):
    """the text under the strip where the game's boxes drop in at the top (a friend's gift banner, the GPS banner,
    'Friendship level increased', any new one), whatever its words: for counts like the map's few words, which one
    box up there tipped to unknown"""
    return [t for t in texts if t[1] >= BANNER_LOW]


def profile_page(texts):
    """the profile (ME / FRIENDS / SOCIAL tabs across the top) or the Scopely Explore page its EXPLORE button opens.
    Both have text where the list's search bar sits (a friend's hearts '000', 'Scopely Explore Profile!'): read as
    the list, a search tap there opened Scopely Explore, which Back can't close (Pixel, 2026-11-03)"""
    return profile_tabs(texts) or scopely(texts)


def scopely(texts):
    """the Scopely Explore page (a web page over the game): 'Return to Pokémon GO' at the top"""
    return any(norm(t[4]).endswith("RETURN TO POKMON GO") and t[1] < 0.1 for t in texts)


def cut_kind(texts, kind):
    """the kind a capture is cut for on another phone shape (android.CUTS): classify's kind, or a /gymfeed screen's
    own. classify calls those unknown, gym, or now and then list (a gym view's CP labels, 2026-12-12 replay of the
    kept pngs), and the list's cut pins rows to the top that a gym's bottom buttons sit in. A list with its tabs or
    its SHOW EVOLUTIONARY LINE stays a list: a list's tiles under a typed search pass for a gym view (108 kept pngs)"""
    if kind == "list" and any(norm(t[4]) in TABS or "EVOLUTIONARY" in up(t)
                              for t in texts):
        return kind
    import pages
    for name, read in (("gym-sortmenu", pages.gym_sortmenu), ("gym-badge", pages.gym_badge),
                       ("gym-badgelist", pages.gym_badgelist), ("gym-berrymenu", pages.gym_berrymenu),
                       ("gym-feed", pages.gym_feed), ("gym-view", pages.gym_view_alone)):
        if read(texts):
            return name
    return kind


def classify(texts):
    if profile_page(texts):
        return "unknown"  # never the list: home.start closes the profile, home.unstick leaves Scopely Explore
    words, says = [norm(t[4]) for t in texts], Words(texts)  # says: with misreads allowed
    if "WEEKLY CHALLENGE" in says:  # its title sits where the list's search bar does: popups.challenge closes it
        return "unknown"
    if any("SPECIAL TRADES REMAINING" in w for w in words):  # the trade's Pokémon list, left up by /trade: pages.py leaves it
        return "unknown"
    # a trade's waiting screen or lobby ('Me Lv. 76' bottom left): its 'Waiting for X to be' line sits where the list's
    # search bar does, so search_box took it for a typed search (Pixel 2026-11-30: /gift tapped the storage X for 90 s
    # and stopped). pages.py's exit door leaves it
    if any(re.match(r"ME LV", w) for w in words) or any(w.startswith("WAITING FOR") for w in words) \
            and any("TRADING" in w for w in words):
        return "unknown"
    if "TOTAL KM EXPLORED" in says:  # a party's summary: its 'Me & friend' line sits there too. popups.party_summary closes it
        return "unknown"
    if "SEARCH" in says and sum(bool(re.match(r"CP\s*\d", w.upper())) for w in [t[4] for t in texts]) >= 3:
        return "list"
    # a stray cursor can glue on: "Set Nicknamel". A friend's page scrolled down has a '• SET NICKNAME' row too, over
    # REMOVE FRIEND (Pixel 2026-12-03: home.start took it for an open box and stopped on its CANCEL)
    if any(w.startswith("SET NICKNAME") for w in words) \
            and not any("REMOVE FRIEND" in w or "TOTAL ACTIVITY" in w for w in words):
        return "rename"
    # (the red GPS banner over a multi-select's sheet leaves only the end of its title: 'G 1 POKEMON', Pixel 2026-11-24)
    # (or all of it: then the tag rows, '• IVC', '• GIV'..., and the Remote Trade row's 'Visible to Forever Friends')
    if "DONE" in says and (any(SHEET_TITLE.match(w) for w in words)
                            or "VISIBLE TO FOREVER FRIENDS" in says
                            or sum(t[4].lstrip().startswith("•") for t in texts) >= 4):
        return "tags"
    if any(is_label(w, "ATTACK") for w in words) and any(is_label(w, "DEFENSE") for w in words):
        return "appraisal"
    if any(w.startswith("APPRAISE") for w in words) and any(w.startswith("TRANSFER") for w in words):
        return "menu"
    # (a hurt Pokémon's tile in the list shows '82/91 HP' too: the list has its TAGS / EGGS tabs and search bar)
    if any(re.search(r"\d+\s*/\s*\d+\s*HP", t[4]) for t in texts) \
            and not (full_list(texts) and search_box(texts)):
        return "detail"
    # a Pokémon defending a gym opens its own screen: no HP line, tags or weight, just its gym record
    # ("Raid in progress!" shows only during a raid, so not that)
    if "TIME DEFENDED" in says or "VICTORIES" in says and "TREATS" in says:
        return "gym"
    if ("TAGS" in says or "EGGS" in says) and any("HAVE THIS TAG" in w for w in words) \
            or sum("HAVE THIS TAG" in w for w in words) >= 3:  # scrolled: header may be gone
        return "tag-tab"
    # a typed search with few (or no) results: the search bar ("Q 4&shadow") is still on top.
    # (A friend's page has a line where the bar sits too, its buddy '& Kyurem': SEND GIFT / TOTAL ACTIVITY tell it)
    friend = any("SEND GIFT" in w or "TOTAL ACTIVITY" in w for w in words)
    if search_box(texts) and not friend and not any(is_label(w, "ATTACK") for w in words):
        return "list"
    # list scrolled so the search bar is off screen (or a search is typed in): still a grid of CPs
    if sum(bool(re.fullmatch(r"CP\s*\d+", t[4].upper().replace(" ", ""))) for t in texts) >= 6:
        return "list"
    return "unknown"


def clean_name(s):
    """OCR sometimes reads the pencil icon after the name as ' /', a dot ('Shinx.') or a Cyrillic letter ('Raltsр').
    No species name ends in punctuation; done names keep their * and ^.
    After a digit or + it can read as i or l ('Pvp Gs79i', 'Pvp Gs79 i'): no name ends in a letter stuck to a number.
    After a space too ('Baltoy i'): no name ends in a lone i or l"""
    s = re.sub(r"[\u0400-\u04ff]+$", "", s)
    s = re.sub(r"(?<=[\d+]) ?[il]$", "", s)
    s = re.sub(r" [il]$", "", s)
    return re.sub(r"[\s/|\\.,:;'`’]+$", "", s).strip()


def tile_name(name):
    """a tile name without the tag icon in front, which OCR reads as •, $, or a 9 ('996 HD' is icon + '96 HD')"""
    n = re.sub(r"^[^\w(]+", "", (name or "").strip())
    lead = re.match(r"\d+", n)
    if lead and (int(lead.group()) > 100 or len(lead.group()) == 3 and lead.group()[0] == "0"):  # icon read as 0: "098"
        n = n[1:]
    n = re.sub(r"^(\d+(?:/\d+)?)\s*(?=[A-Za-z])", r"\1 ", n)  # OCR drops or keeps the space: '13h' is '13 h'
    return re.sub(r"\s+", " ", n)


def name_box(texts, hp_line):
    """nickname = the lowest text right above the HP line that spans its centre (not stray icons at the side)"""
    mid = hp_line[0] + hp_line[2] / 2
    above = [t for t in texts if t[1] < hp_line[1] and hp_line[1] - t[1] < 0.1 and t[0] < mid < t[0] + t[2]
             and not norm(t[4]).startswith("LUCKY POK")]  # lucky ones have a LUCKY POKÉMON line under the name
    return max(above, key=lambda t: t[1]) if above else None


def hp_lines(texts):
    """the detail page's 'n / n HP' lines: the bare ones if any, since a name like '87/93 HP EP*' (a /pvpc name)
    holds 'n/n HP' too and sits just above (CyrillJan's shadow Garchomp, 2026-11-22: HP 93 read, no name)"""
    lines = [t for t in texts if re.search(r"\d+\s*/\s*\d+\s*HP", t[4])]
    return [t for t in lines if re.fullmatch(r"\d+\s*/\s*\d+\s*HP", t[4].strip())] or lines


def hp_line(texts):
    """the detail page's HP line (hp_lines). StopIteration when there is none, as next() gave before"""
    return next(iter(hp_lines(texts)))


def detail_info(texts):
    hpl = hp_line(texts)
    hp = int(re.search(r"/\s*(\d+)\s*HP", hpl[4]).group(1))
    # "cP1426" (2026-11-13). A sparkle read as a symbol in front ('*CP1026', 2026-12-16) leaves the digits whole; one
    # after them may be a lost digit, so that CP stays unread
    cpt = next((t for t in texts if re.fullmatch(r"\W{0,2}CP\d+", t[4].upper().replace(" ", ""))), None)
    if cpt is None:  # a lucky one's sparkles hide the C: 'P2709' (2026-11-18). Only the CP sits up there, mid-screen
        cpt = next((t for t in texts if t[1] < 0.2 and 0.3 < t[0] + t[2] / 2 < 0.7
                    and re.fullmatch(r"P\d{2,4}", t[4].upper().replace(" ", ""))), None)
    cp = int(re.sub(r"\D", "", cpt[4])) if cpt else None
    box = name_box(texts, hpl)
    name = clean_name(box[4]) if box else None
    tags = [t[4] for t in texts if hpl[1] < t[1] < hpl[1] + 0.06]
    return {"name": name, "cp": cp, "hp": hp, "tags": tags, "texts": [t[4] for t in texts]}


CP_TOP = 0.1  # no tile's CP sits above this: the status bar (0.06) and the tabs do. The highest CP on any kept list: 0.17


def tile_cps(texts):
    """the CP labels of the list's tiles. Nothing above CP_TOP: the iPhone's battery reads as a shiny's CP ('(951',
    '.574', '÷ 919'), and on an empty list the search bar's (×) under it was its name. The walk tapped between the two,
    on the EGGS tab, and cleantrades stopped there (iPhone, 2026-12-15)"""
    texts = [t for t in texts if t[1] >= CP_TOP]
    # (EP: the C read as E, iPhone, raidteam keep stopped on 'EP2549', 2026-11-19. One glyph after the digits: a
    # favorite's gold star read as 'K', 'CP 2186K', Pixel, raidteam keep stopped on a 1-tile list it read as 0, 2026-11-20)
    cps = [t for t in texts if re.fullmatch(r"[CE]P\d+[^\d•·]?", t[4].upper().replace(" ", ""))]
    # a shiny's sparkles cover the 'CP': '$1636', 'ф1629', '$2256,', ':P393', 'c2554,', or just '2168' (that one only in a
    # row of CPs, or over a name when the screen has no real CP to go by: a list of only shinies). Not a tagged name
    # ('•96') under a real CP. After the digits too: 'c2696к' (a sparkle read as a Cyrillic letter, Pixel, raidteam keep
    # stopped on a 1-tile list it read as 0 tiles, 2026-11-20): one letter outside ASCII, never a Latin one
    label = r"([^\dA-Z•·\s]{0,2}[CP]?)\d{2,4}[.,]?[^\x00-\x7f•·]?"
    def shiny(t):
        m = re.fullmatch(label, t[4].upper().replace(" ", ""))
        return m and (m.group(1) or any(abs(t[1] - c[1]) < 0.01 for c in cps)
                      or not cps and any(re.search(r"[A-Za-z]", n[4]) and under(n, t)
                                         and not re.fullmatch(label, n[4].upper().replace(" ", "")) for n in texts))
    return cps + [t for t in texts if shiny(t)
                  and not any(0.08 < t[1] - c[1] < 0.13 and abs((t[0] + t[2] / 2) - (c[0] + c[2] / 2)) < 0.1 for c in cps)]


def under(t, c):
    """text t is the name under CP label c: its middle under c's, or a row's names run into one box over c"""
    cx = c[0] + c[2] / 2
    return 0.08 < t[1] - c[1] < 0.13 and (abs((t[0] + t[2] / 2) - cx) < 0.1 or "•" in t[4][1:] and t[0] < cx < t[0] + t[2])


def tiles(texts):
    """Pokémon tiles in the list, in reading order: (name, cp, x, y) with x, y = middle of the tile image"""
    cps = tile_cps(texts)
    out = []
    for c in cps:
        # under 0.9: lower down, the round buttons (+, X, A-Z) cover the names and read as 'L+', '2'
        cx = c[0] + c[2] / 2
        # (not multi-select's 'TAG (1)' button over the bottom row: read as a Pokémon once, 2026-11-02)
        below = [t for t in texts if t[1] < 0.9 and not re.fullmatch(r"TAG\s*\(\d+\)", t[4].strip()) and under(t, c)]
        if below:
            n = below[0]
            name = n[4]
            # OCR can run a row's names into one box ('Pvp Gp70Up70 •Pvp Gp87U82+ •Pvp Gp83U77+', 2026-11-02,
            # Pixel): one part per CP label over the box, in order, when the counts match
            over = sorted((d for d in cps if abs(d[1] - c[1]) < 0.03 and n[0] - 0.05 < d[0] + d[2] / 2 < n[0] + n[2] + 0.05),
                          key=lambda d: d[0])
            parts = [x for x in re.split(r"\s*[•·]\s*", name) if x.strip()]
            if len(over) > 1 and len(parts) == len(over) and c in over:
                name = parts[over.index(c)]
            x = cx if len(over) > 1 else n[0] + n[2] / 2  # a box over several tiles: its middle is another tile's
            out.append((name.lstrip("•· ").strip(), int(re.sub(r"\D", "", c[4])), x, (c[1] + c[3] + n[1]) / 2))
    # rows by the gap between them: rounding y to steps of 0.05 split a row at 0.8202 / 0.8256 (16.4 / 16.5 steps),
    # and the 3rd tile came before the 2nd (Pixel 2026-11-18). Rows sit 0.13+ apart, a row's tiles within 0.01
    rows = []
    for t in sorted(out, key=lambda t: t[3]):
        if rows and t[3] - rows[-1][0][3] < ROW_GAP:
            rows[-1].append(t)
        else:
            rows.append([t])
    return [t for r in rows for t in sorted(r, key=lambda t: t[2])]


ROW_GAP = 0.05  # tiles closer than this in y (from the row's top-most) are one row


OK_ABOVE_CANCEL = 0.07  # the dialog's OK sits this far above CANCEL (0.069-0.070 in every rename capture)


def dialog_ok(texts):
    """the Set Nickname dialog's OK box. Its white text on the light green button often doesn't OCR at all (Ralts
    2026-10-25, Meowth 2026-10-20): then a stand-in box where it always sits, above CANCEL. None: no CANCEL either.
    Only an OK in the dialog's middle: the Pixel keyboard's strip has its own at the right edge (x 0.85), lower down.
    With the dialog's misread, that one put it inside nickname_field's box: an emptied box read as full, and the next
    tap on the box closed the dialog (/ivc, Pixel, 2026-12-19)"""
    ok = [t for t in texts if norm(t[4]) == "OK" and abs(center(t)[0] - 0.5) < 0.15]
    if ok:
        return ok[0]
    cancel = label(texts, "CANCEL")
    if cancel is None:
        return None
    return (0.44, cancel[1] - OK_ABOVE_CANCEL, 0.12, cancel[3], "")


ROUND_X_AREA = (0.38, 0.84, 0.62, 0.96)  # where the round X sits (x0, y0, x1, y1): bottom middle, a bit higher on
# the main menu (0.921) than elsewhere (0.933), higher on an info box (0.86). Not lower: the map has teal there


def teal(r, g, b):
    """the round X's teal: its disc (most screens, ~(31-47, 122-134, 141) on the iPhone) or its thin cross and rim
    (a white disc: the main menu, a PokéStop's page; ~(83-117, 159-179, 162-180) in a small capture). The light
    green of a screen's background is too pale for it"""
    return r < 140 and g < 200 and b < 200 and g - r > 40 and b - r > 40 and b > g - 15


def round_x(path):
    """the round X at the bottom middle, seen in the picture (not guessed from the spot): a teal blob there about as
    wide as tall, the same mirrored left to right and top to bottom (a disc or a cross), 2-15% of the screen wide.
    A long teal button there (TRANSFER (1), a trade's buttons) isn't one. -> its middle (fx, fy), or None"""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    x0, y0, x1, y1 = ROUND_X_AREA
    step = max(1, W // 406)  # (look at about 406 px across, whatever the capture's size)
    cols, rows = range(int(x0 * W), int(x1 * W), step), range(int(y0 * H), int(y1 * H), step)
    on = {(i, j) for j, y in enumerate(rows) for i, x in enumerate(cols) if teal(*im.getpixel((x, y)))}
    best = None
    while on:  # each teal blob in turn (4-neighbour flood fill)
        todo, blob = [on.pop()], set()
        while todo:
            p = todo.pop()
            blob.add(p)
            for q in ((p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)):
                if q in on:
                    on.discard(q)
                    todo.append(q)
        xs, ys = [p[0] for p in blob], [p[1] for p in blob]
        bw, bh = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        if not (0.02 * W <= bw * step <= 0.15 * W and 0.75 <= bw / bh <= 1.33 and len(blob) >= 20):
            continue
        lo, hi = min(xs) + max(xs), min(ys) + max(ys)
        mirror = sum((lo - i, j) in blob for i, j in blob) / len(blob)
        flip = sum((i, hi - j) in blob for i, j in blob) / len(blob)
        fx, fy = cols[0] / W + lo / 2 * step / W, rows[0] / H + hi / 2 * step / H
        if mirror >= 0.75 and flip >= 0.75 and abs(fx - 0.5) < 0.03 and (not best or len(blob) > best[0]):
            best = (len(blob), fx, fy)
    return best and (best[1], best[2])


def green_button(path, box):
    """is the green OK button behind this box? Most of a line across the dialog through its middle is green
    (the button runs ~0.12-0.88 across, light green on the left to teal on the right)"""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    y = int((box[1] + box[3] / 2) * H)
    xs = range(int(0.2 * W), int(0.8 * W), max(1, W // 100))
    green = sum(1 for x in xs if (lambda r, g, b: g > r + 35 and g > b + 35)(*im.getpixel((x, y))))
    return green > len(xs) * 0.8


def nickname_field(texts):
    """the text box in the Set Nickname dialog (a stand-in box if it's empty). Only texts in the box's left half
    count: whatever is behind the dialog can show through beside it ('GREAT BALL' over '87 A', 2026-10-23). The
    bottom stops 0.03 above OK: an OK that reads a bit off ('0K') falls back to a stand-in a hair lower than the real
    button, and the real one then counted as the box, so an emptied box read as full and its tap hit OK (/ivc,
    Pixel, 2026-12-17). The box sits ~0.09 above OK"""
    top = next(t for t in texts if norm(t[4]).startswith("SET NICKNAME"))
    ok = dialog_ok(texts)
    bottom = ok[1] if ok else top[1] + 0.12
    inside = [t for t in texts if top[1] < t[1] < bottom - 0.03 and t[0] < 0.5]
    if inside:
        return inside[0]
    return (0.2, (top[1] + bottom) / 2, 0.4, 0.02, "")


def ticked_tags(path, texts):
    """tag rows in the TAG dialog, and whether each has the green tick on the right"""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    out = []
    for x, y, w, h, t in texts:
        n = norm(t)
        if not n or n.startswith(("TAG ", "DONE", "VISIBLE")) or y < 0.2 or y > 0.83:
            continue
        cy = int((y + h / 2) * H)
        green = sum(1 for yy in range(cy - 8, cy + 9) for xx in range(int(0.8 * W), int(0.95 * W))
                    if (lambda r, g, b: g > r + 40 and g > b + 10)(*im.getpixel((xx, yy))))
        out.append((t.lstrip("•· ").strip(), green > 5))
    return out


# ---------- species from name ----------

def letters(s):
    """'Flabébé' -> 'flabebe', 'Type: Null' -> 'typenull', 'Mime Jr.' -> 'mimejr'"""
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", s).lower())


def is_nidoran(name):
    """'Nidoran' and whatever its small ♀ or ♂ read as: 'Nidoran f', 'Nidoran 7', 'NIDORAN ?', 'Nidoran +'. The sign reads
    another way on each screen, so it never tells one Nidoran from the other (the CP does)"""
    return re.fullmatch(r"nidoran\W*\w?", (name or "").strip(), re.I) is not None


def names_species(name, species):
    """a dialog's species name ('MACHOP', 'RAICHU') is one of these speciesIds' (forms too: RAICHU_ALOLA). For a page
    whose big name OCR misreads: Machop's reads 'doyew' (upside down) on the Pixel, run after run (2026-11-20 to 23)"""
    import pvp  # (here, not at the top: a script whose first argument is 'update' would run pvp.py's update)
    gm = pvp.SPECIES
    if is_nidoran(name):  # (the game master spells them 'Nidoran Female' and 'Nidoran Male')
        return any(s in ("NIDORAN_FEMALE_NORMAL", "NIDORAN_MALE_NORMAL") for s in species or ())
    return bool(letters(name or "")) and any(
        s in gm and letters(gm[s]["speciesName"].split(" (")[0]) == letters(name) for s in species or ())


def loose_match(name, texts, gm):
    """no exact name match. Try the letters only (Flabébé, Type: Null, Mime Jr.).
    Then the gender sign after the name, which can read as one stray letter ('Raltsр', cleaned to 'Raltsp'):
    drop it, but only if the 'RALTS CANDY' line names that species' family and no family member is spelled
    that way (Porygon + 'Z' is Porygon-Z)."""
    if re.search(r"[\d*]", name):  # our own nicknames ('89 HA FP*'): never a species
        return []
    import pvp  # (see names_species)
    mons = [p for p in gm["pokemon"] if pvp.plain(p["speciesId"])]
    spell = lambda p: {letters(p["speciesName"].split(" (")[0]), letters(p["speciesName"])}
    out = [p for p in mons if letters(name) in spell(p)]
    if out:
        return out
    candy = {m.group(1) for t in texts for m in [re.fullmatch(r"(.+) CANDY", norm(t))] if m}
    by_id = {p["speciesId"]: p for p in gm["pokemon"]}
    def root(p):
        while p.get("family", {}).get("parent") in by_id:
            p = by_id[p["family"]["parent"]]
        return p
    family = lambda p: (p.get("family") or {}).get("id")
    for p in mons:
        base = letters(p["speciesName"].split(" (")[0])
        if len(letters(name)) == len(base) + 1 and letters(name).startswith(base) and norm(root(p)["speciesName"].split(" (")[0]) in candy:
            if not any(letters(name) in spell(q) for q in mons if family(q) and family(q) == family(p)):
                out.append(p)
    return out


def species_for(name, texts):
    import pvp  # (see names_species)
    gm = pvp.GM
    words = {w for t in texts for w in norm(t).split()}  # the type line reads as one text: "DARK / NORMAL"
    cands = []
    for p in gm["pokemon"]:
        sid = p["speciesId"]
        if not pvp.plain(sid):
            continue
        base = p["speciesName"].split(" (")[0]
        if base.lower() == (name or "").lower():
            cands.append(p)
    if not cands and is_nidoran(name):
        cands = [p for p in gm["pokemon"] if p["speciesId"] in ("NIDORAN_FEMALE_NORMAL", "NIDORAN_MALE_NORMAL")]  # CP picks one
    if not cands and name:
        cands = loose_match(name, texts, gm)
    if (name or "").lower() == "pikachu":  # costumes all share Pikachu's base stats, so they rank the same
        return ["PIKACHU_NORMAL"]
    if len(cands) > 1:  # regional forms etc: keep those whose types match the type line
        typed = [p for p in cands if all(t.upper() in words or t == "none" for t in p["types"])]
        cands = typed or cands
    if len(cands) > 1:  # Rattata (Normal) vs Alolan (Dark/Normal): both pass above, the one using more shown types wins
        most = max(sum(t.upper() in words for t in p["types"]) for p in cands)
        cands = [p for p in cands if sum(t.upper() in words for t in p["types"]) == most]
    if len(cands) > 1:  # forms with the same stats down the whole family rank the same (Oricorio): any will do
        by_id = {p["speciesId"]: p for p in gm["pokemon"]}
        def stats(sid):
            p = by_id[sid]
            evos = sorted(stats(e) for e in p.get("family", {}).get("evolutions", []) if e in by_id)
            return (tuple(sorted(p["baseStats"].items())), tuple(evos))
        if len({stats(p["speciesId"]) for p in cands}) == 1:
            cands = cands[:1]
    return [p["speciesId"] for p in cands]


# ---------- appraisal bars ----------

def is_bar(px):
    # background is cream/white (max channel >= 240); bars are grey (~225) or coloured
    return max(px) < 240 or max(px) - min(px) > 50


def is_fill(px):
    return max(px) - min(px) > 50


def bars(path, texts):
    im = Image.open(path).convert("RGB")
    W, H = im.size
    x0, x1 = int(0.10 * W), int(0.49 * W)
    ivs, raws = [], []
    found = {}
    for label in ("ATTACK", "DEFENSE", "HP"):
        lab = [t for t in texts if is_label(t[4], label) and t[0] < 0.35]
        if not lab and label == "HP" and {"ATTACK", "DEFENSE"} <= set(found):
            # the small orange HP can go unread (Nidoran♀, 2026-11-02): the labels are evenly spaced
            (ax, ay, aw, ah, _), (dx, dy, dw, dh, _) = found["ATTACK"], found["DEFENSE"]
            lab = [(dx, dy + (dy - ay), dw, dh, "HP")]
        if not lab:
            return None, f"no {label} label"
        found[label] = max(lab, key=lambda t: t[1])  # the appraisal one is lowest
        lx, ly, lw, lh, _ = found[label]
        ys = range(int((ly + lh) * H), int((ly + lh + 0.04) * H))
        counts = {y: sum(is_bar(im.getpixel((x, y))) for x in range(x0, x1)) for y in ys}
        full = []  # first band of rows under the label that looks like a bar
        for y in ys:
            if counts[y] > 0.25 * (x1 - x0):
                full.append(y)
            elif full:
                break
        if not full:
            return None, f"{label}: no bar under the label"
        best = (None, full[len(full) // 2])  # middle row of the bar, away from blurry edges
        row = [im.getpixel((x, best[1])) for x in range(x0, x1)]
        on = [i for i, px in enumerate(row) if is_bar(px)]
        start, end = on[0], on[-1]
        if not 0.25 * W < end - start < 0.4 * W:
            return None, f"{label}: bar width {end - start}px looks wrong"
        filled = [i for i in range(start, end + 1) if is_fill(row[i])]
        raw = 15 * (filled[-1] - start + 1) / (end - start + 1) if filled else 0.0
        r, g, b = row[filled[-1] - 3] if filled else (0, 0, 0)
        if r > 200 and g < 140 and b > 100:  # a maxed stat shows as a red bar
            raw = 15.0
        raws.append(round(raw, 1))
        ivs.append(round(raw))
    return ivs, raws


def check_rows(species, cp, hp, ivs, own=False):
    """own: rank it as its own species only (pvp.OWN_ONLY)"""
    out = sh(sys.executable, os.path.join(HERE, "pvp.py"), "check", species, str(cp), str(hp), "-1",
             "--near", "/".join(map(str, ivs)), *(["--own"] if own else []))
    return out.strip()


# ---------- icons (teal circles at the bottom) ----------

def blobs(pts):
    """the 4-neighbour connected pieces of a set of (x, y) pixels -> a list of pixel lists. Each caller picks its
    own pixels and keeps its own size test (circles, sort_arrow, gymfeed's hearts)"""
    seen, out = set(), []
    for p in pts:
        if p in seen:
            continue
        stack, blob = [p], []
        seen.add(p)
        while stack:
            x, y = stack.pop()
            blob.append((x, y))
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if q in pts and q not in seen:
                    seen.add(q)
                    stack.append(q)
        out.append(blob)
    return out


TEAL_TOL = 52 if ANDROID else 24  # the Pixel: (64, 131, 146) in its own screenshot


def circles(path, top=0.82):
    """the teal round buttons in the screen's bottom part (from top down, a fraction of the height)"""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    y0 = int(top * H)
    mask = {(x, y) for y in range(y0, H) for x in range(W)
            if sum(abs(a - b) for a, b in zip(im.getpixel((x, y)), (32, 122, 141))) < TEAL_TOL}
    out = []
    for comp in blobs(mask):
        xs, ys = [c[0] for c in comp], [c[1] for c in comp]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if 0.06 * W < w < 0.25 * W and 0.7 < w / max(h, 1) < 1.4:
            c = ((min(xs) + max(xs)) / 2 / W, (min(ys) + max(ys)) / 2 / H, w / 2 / W)
            # ring and inner fill of the same button come out as separate pieces: keep the biggest
            same = [o for o in out if abs(o[0] - c[0]) < 0.02 and abs(o[1] - c[1]) < 0.02]
            if same and same[0][2] >= c[2]:
                continue
            out = [o for o in out if o not in same] + [c]
    return sorted(out)


# ---------- tapping ----------

def calib_scale():
    if not os.path.exists(CALIB):
        sys.exit("not calibrated: mouse_move to a spot in a fresh screenshot, then run: ui.py calib <x> <y>")
    return json.load(open(CALIB))["scale"]


def to_shot(fx, fy, bounds):
    x, y, w, h = bounds
    s = calib_scale()
    return round((x + fx * w) / s), round((y + fy * h) / s)


def safe(fx, fy, texts):
    for x, y, w, h, t in texts:
        if any(norm(t).startswith(z) for z in HAZARDS):
            m = HAZARD_MARGIN
            if x - m <= fx <= x + w + m and y - m <= fy <= y + h + m:
                return False
    return True


def fuzz_box(x, y, w, h, texts, frac=0.25):
    """random point in the middle of a box; frac = how far in from each edge"""
    for _ in range(50):
        fx = x + w * random.uniform(frac, 1 - frac)
        fy = y + h * random.uniform(0.3, 0.7)
        if safe(fx, fy, texts):
            return fx, fy
    raise Refused("REFUSED: every candidate spot was near a hazard button")


def fuzz_circle(cx, cy, r, texts, aspect):
    for _ in range(50):
        dx, dy = random.uniform(-0.3, 0.3) * r, random.uniform(-0.3, 0.3) * r * aspect
        if safe(cx + dx, cy + dy, texts):
            return cx + dx, cy + dy
    raise Refused("REFUSED: circle spot near a hazard button")


def search_box(texts):
    """the search bar at the top of the list: 'Search' (Q = the magnifier) or a typed search like '#IVC' / '4&shadow'"""
    # Q = the magnifier. '#Luckydex +' chips don't have it; 'Q (5)' under the POKÉMON tab is the result count
    hits = [t for t in texts if 0.09 < t[1] < 0.3 and re.match(r"(?:[<‹]\s*[Q9]|Q)[\s,.]+\S", t[4]) and not re.match(r"Q[\s,.]*\([\dO]+\)", t[4])]  # (0) can read as (O)
    # (the count can read with a comma, 'Q,(74)': iPhone 2026-11-30, a 388 px window, /mega took it for the bar)
    # (never above 0.09: the bar sits at 0.137 or lower on every shape. The Pixel's status line up top, 'Q • • 25%',
    # read as a typed search, and account.py's way to Sign Out took the main menu for the list, Pixel 2026-12-04)
    if not hits:  # the magnifier glued to an empty bar's word, mid-screen ('QSearch', Pixel 2026-11-17)
        hits = [t for t in texts if t[1] < 0.3 and re.fullmatch(r"[<‹]?\s*[Q9]Search", t[4].strip())]
    # where the bar sits: 0.155 to 0.2 of the height, or the same distance under the TAGS / EGGS tabs. On a Pixel set
    # to another screen shape (wm size 1080x2400) the whole top moves (tabs 0.05, bar 0.137) and SHOW EVOLUTIONARY LINE
    # (0.198) fell in the fixed band (2026-11-30). The bar sits 0.085 to 0.095 under the tabs on both phones, every shape
    tabs = tab(texts, "TAGS") or tab(texts, "EGGS")
    lo = 0.155 + (tabs[1] - 0.085 if tabs else 0)
    band = lambda t: lo < t[1] < lo + 0.045 and norm(t[4]) != "SHOW EVOLUTIONARY LINE"
    if not hits:  # the magnifier read as a bare 9 ('9 Search'): only where the bar's text starts, as tile names under it
        # read the tag icon as a 9 too ('9 96 HD'), and a result count is '9 (5)'
        hits = [t for t in texts if band(t) and 0.35 < t[0] < 0.5 and re.match(r"9\s+[^\s(]", t[4])]
    if not hits:  # the magnifier glued to the text ('Q4&shadow', '< 9113&!#Nope'): go by where the bar sits
        hits = [t for t in texts if band(t) and t[0] < 0.35 and t[4].strip() not in ("<", "‹", "Q", "9", "< 9", "‹ 9")]
        # the magnifier as its own box, read as 'a', in front of the text ('a' + '6&!shadow', Pixel 2026-11-18). Only
        # with text to its right: the iPhone's bar_ready types an A alone
        hits.sort(key=lambda t: t[0])
        if len(hits) == 2 and hits[0][4].strip() in ("a", "< a", "‹ a"):
            hits = hits[1:]
        # a lone number there with no TAGS / EGGS tabs: the map's friend row ('Me' over '10', 2026-11-03), not a bar.
        # A temperature too: the iPhone home screen's weather widget ('52°', 2026-11-23: read as the list, a whole
        # run dragged and tapped the home screen for 6 min instead of opening the game)
        # The map's catch counter too, a Poké Ball and '11/35' ('1O 11/35', Pixel 2026-11-26: account.py's way to Sign
        # Out took the map for the list and stopped). No search has a '/'
        # The map's countdown bubble over the trainer too ('15:03:11', Pixel 2026-12-11: home.trainer took the map
        # for a tag's list, its X and the Pokémon list again 6 times, and stopped short of the profile)
        # The map's score card's own name too, a person icon and 'Me' ('• Me', '2 Me', '¿ Me' over '7', next to a
        # friend's 'CPD' over '0', iPhone 2026-12-12: home.trainer went round the same way 6 times and stopped)
        if not (tab(texts, "TAGS") or tab(texts, "EGGS")):
            hits = [t for t in hits if not re.fullmatch(r"\d+\s*°?\s*[FC]?|(\S{1,2}\s+)?\d+\s*/\s*\d+|\d{1,2}(:\d\d){1,2}"
                                                        r"|(\S{1,2}\s+)?[Mm]e", t[4].strip())]
    return hits[0] if len(hits) == 1 else None


def search_panel(texts):
    """the filter panel that opens (with the keyboard) when the search bar is tapped. Its See More page (Recent, See
    Less) has no Recommended (Pixel 2026-11-24: home.start pressed Back on it and the game went to the back)"""
    words = {norm(t[4]) for t in texts}
    cps = sum(bool(re.match(r"CP\s*\d", t[4].upper())) for t in texts)
    return (bool(words & {"RECOMMENDED", "SEE MORE"}) or {"RECENT", "SEE LESS"} <= words) and cps < 3


def see_less(texts):
    """the search panel's See More page (Recent, See Less) -> its SEE LESS box, the tap back to the saved shortcuts
    (Favorite), or None. The game opens the panel again on the page it was left on (Pixel 2026-11-28: savedsearches
    stopped, no FAVORITE on it)"""
    words = {norm(t[4]) for t in texts}
    return label(texts, "SEE LESS") if "RECENT" in words and "FAVORITE" not in words else None


BAR_X_EDGE = 0.9  # the typed text ends at 0.87 or before on every kept png; the bar's (x) ends at 0.92


def no_bar_x(box):
    """the box's text without the search bar's round (x), when the box reaches the (x)'s spot: '977& (x', '977& *', or
    the (x) in a box of its own, '(×)' -> '' (both iPhone 2026-12-16)"""
    return re.sub(r"\s*\(?[xX×*⊗]\)?\s*$", "", box[4]) if box[0] + box[2] > BAR_X_EDGE else box[4]


def search_text(box):
    """what's typed in the search bar, as OCR reads it ('' if it just says Search)"""
    t = no_bar_x(box)
    t = re.sub(r"^(?:[<‹]\s*[Q9]|Q)[\s,.]+|^[<‹]\s*Q?|^Q(?=\d)|^[Q9](?=Search$)|^9\s+", "", t).strip()  # 9: the magnifier misread
    t = re.sub(r"\s*\|$", "", t)  # the blinking text cursor, read as a last | ('#Nope&4hp|', iPhone 2026-10-28)
    return "" if t.lower() in ("search", "9", "q") else t


def sort_arrow(path, right_most=False):
    """'down' / 'up' / None: the small arrow on a sort button (bottom right), light teal on dark teal. It's a blob of
    its own, about 8-10 px square (Pixel and iPhone captures). right_most: the friend list's gift icon has an arrow of
    its own, so take the right-most blob. Else it has to be the only one"""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    light = {(x, y) for x in range(int(W * .86), int(W * .99)) for y in range(int(H * .89), int(H * .98))
             if im.getpixel((x, y))[0] >= 120 and min(im.getpixel((x, y))) <= 200}
    found = []
    for blob in blobs(light):
        xs, ys = [b[0] for b in blob], [b[1] for b in blob]
        w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        if 6 <= w <= 14 and 6 <= h <= 14 and len(blob) >= 15:
            found.append((min(xs), blob, min(ys), h))
    if not found or len(found) != 1 and not right_most:
        return None
    _, blob, top, h = max(found)
    # The head's end holds more of the ink, so the middle of the ink sits on its side of the blob's middle. Counting
    # the top and bottom thirds tied on a blurry down arrow whose darker tip fell under the 120 (iPhone, /trade
    # 2026-12-22 and /ivc 2026-12-02): None, and the caller's next tap flipped a list that was sorted right
    off = sum(y - top for x, y in blob) / len(blob) - (h - 1) / 2
    return "up" if off < 0 else "down" if off > 0 else None


def icon_score(path, icon, at, slack=0):
    """how well the green picture on a sort button matches icon (a png cut from a SIZE capture): 0 to 1.
    at: the icon's top left in the capture. slack: how many pixels it may sit off. None: no picture. A saved png of
    another size is scaled to SIZE first"""
    try:
        want = Image.open(icon).convert("1")
        im = Image.open(path).convert("RGB")
    except OSError:
        return None
    if im.size != SIZE:
        im = im.resize(SIZE, Image.LANCZOS)
    green = lambda c: c[1] > 150 and c[1] > c[0] + 40
    ox, oy = at
    lit = {(x, y) for x in range(ox - slack, ox + want.width + slack) for y in range(oy - slack, oy + want.height + slack)
           if green(im.getpixel((x, y)))}
    need = {(x, y) for x in range(want.width) for y in range(want.height) if want.getpixel((x, y))}
    best = 0
    for dx in range(-slack, slack + 1):
        for dy in range(-slack, slack + 1):
            have = {(x - ox - dx, y - oy - dy) for x, y in lit
                    if 0 <= x - ox - dx < want.width and 0 <= y - oy - dy < want.height}
            best = max(best, len(have & need) / max(1, len(have | need)))
    return best


def evo_box(texts):
    """the SHOW EVOLUTIONARY LINE tick circle under the search bar: (x, y) centre, or None"""
    t = [t for t in texts if t[1] < 0.4 and norm(t[4]) == "SHOW EVOLUTIONARY LINE"]
    if len(t) != 1:
        return None
    x, y, w, h, s = t[0]
    # Measured from the words' right end, the one edge OCR never moves. Its left edge wanders: the ring read as a
    # glyph in front (') SHOW…', iPhone), glued on with no glyph (x 0.271, iPhone), or the box just starting 0.018
    # early (x 0.2857 w 0.4975, Pixel '#PvpC&costume&', 2026-12-02). Each time the centre came out on the ring's edge,
    # whose ink read as a tick 3 times running. The ring also sits further left of the words on the Pixel
    return x + w - (EVO_RING_FROM_END_ANDROID if ANDROID else EVO_RING_FROM_END_IPHONE), y + h / 2


# the ring's centre, left of the words' right end. Over 30 saved reads (406 px wide) the right end is 0.7771-0.7833 on
# the Pixel with the ring at 0.2315 (81-107 px), and 0.7707-0.7734 on the iPhone with the ring at 0.2414 (86-110 px)
EVO_RING_FROM_END_ANDROID, EVO_RING_FROM_END_IPHONE = 0.552, 0.532


def evo_ticked(path, texts):
    """True if SHOW EVOLUTIONARY LINE is ticked (a tick inside the ring), None if it isn't on screen"""
    c = evo_box(texts)
    if not c:
        return None
    im = Image.open(path).convert("RGB")
    W, H = im.size
    cx, cy, r = int(c[0] * W), int(c[1] * H), int(0.014 * W)
    ink = sum(1 for x in range(cx - r, cx + r + 1) for y in range(cy - r, cy + r + 1)
              if (x - cx) ** 2 + (y - cy) ** 2 <= r * r and (lambda R, G, B: R < 150 and G > 100)(*im.getpixel((x, y))))
    return ink > 6


def star_by_cp(texts):
    """favorite star: top right of the detail screen, level with the CP (the camera button sits below it)"""
    # the C can misread (S, G, &). A shiny's sparkle beside the CP can read as a symbol on it: '*CP1026' hid the star
    # and stopped /ivc (iPhone, 2026-12-16). Only the spot is used here, so a symbol after the digits is fine too
    cpt = [t for t in texts if re.fullmatch(r"\W{0,2}(\S?P\d{2,}|CP\d{2,}\W)", t[4].upper().replace(" ", "")) and t[1] < 0.2]
    if not cpt:  # 'CP' and the number read as two texts ('CP:', '957'): the number is level with the star
        cpt = [t for t in texts if re.fullmatch(r"\d{2,5}", t[4].strip()) and 0.06 < t[1] < 0.2 and t[0] < 0.75]
    return (0.895, cpt[0][1] + cpt[0][3] / 2 + 0.004) if len(cpt) == 1 else None


ANDROID_STAR = (0.901, 0.104)  # the Pixel's star in the capture layout, for when a lucky's sparkles hide the CP
# iPhone: the star sits this far above the HP line (0.369-0.371 over 69 captures; a lucky's extra line: 0.390-0.392).
# The HP line rests at 0.481-0.485 (a lucky: 0.505)
IPHONE_STAR_ABOVE_HP, IPHONE_STAR_ABOVE_HP_LUCKY = 0.370, 0.391
IPHONE_HP_REST, IPHONE_HP_REST_LUCKY = 0.484, 0.505


def star_guess(texts):
    """the star's usual spot, for when the CP beside it can't be read (a lucky's sparkles, sun glare behind the
    Pokémon). Only on a detail screen at the top"""
    if not unscrolled(texts):
        return None
    if ANDROID:
        return ANDROID_STAR
    hp = hp_line(texts)
    lucky = any(norm(t[4]).startswith("LUCKY POK") for t in texts)
    if abs(hp[1] - (IPHONE_HP_REST_LUCKY if lucky else IPHONE_HP_REST)) > 0.006:
        return None  # scrolled a little, or a LUCKY POKÉMON line went unread: the guess would land off the star
    return 0.895, hp[1] - (IPHONE_STAR_ABOVE_HP_LUCKY if lucky else IPHONE_STAR_ABOVE_HP)


def star_spot(texts):
    return star_by_cp(texts) or star_guess(texts)


def unscrolled(texts):
    """the detail screen sits at the top: its HP line is where it always is"""
    hp = hp_lines(texts)
    return len(hp) == 1 and 0.45 < hp[0][1] < 0.56


SOLID_STAR = (0.041, 0.0205, 0.005)  # on the Pixel: the star's outer and inner radius, and how far its middle sits
# under ANDROID_STAR, as parts of the screen's width


def solid_star(im, spot):
    """the favorite star under the solid 'Failed to detect location' banner, on ui.android.sharp()'s picture: True
    (gold), False (an outline), None (neither shape for sure). The banner lets 1% through: gold is 1-2 of 255 more red
    and no more blue than the banner, the white outline more red and more blue (Pixel, 2027-01-01). The star toggles,
    so the whole shape has to fit: inside, edge and the space around it"""
    from PIL import ImageChops, ImageDraw
    W, H = im.size
    if W < 1000:  # a capture's own picture blurs a difference this small away
        return None
    R, r, low = (round(W * k) for k in SOLID_STAR)
    cx, cy = int(spot[0] * W), int(spot[1] * H) + low
    side = R + 12

    def star(size, dx, dy):
        mask = Image.new("1", (2 * side, 2 * side))
        pts = []
        for i in range(10):
            d, turn = (r if i % 2 else R) * size, math.radians(36 * i - 90)
            pts.append((side + dx + d * math.cos(turn), side + dy + d * math.sin(turn)))
        ImageDraw.Draw(mask).polygon(pts, fill=1)
        return mask

    box = im.crop((cx - side, cy - side, cx + side, cy + side))
    red, _, blue = box.split()
    bits = lambda mask: int.from_bytes(mask.tobytes(), "big")
    everywhere = bits(Image.new("1", box.size, 1))
    beside = ImageChops.invert(star(1.15, 0, 0).convert("L")).convert("1")

    def more(band):
        """the pixels over the band's usual value around the star: the page behind the banner can differ beside it"""
        seen = band.histogram(beside)
        at = seen.index(max(seen))
        return bits(band.point([255 * (v > at) for v in range(256)]).convert("1", dither=Image.Dither.NONE))

    redder, bluer = more(red), more(blue)
    part = lambda hit, where: (hit & where).bit_count() / max(1, where.bit_count())
    found = set()
    for dx in range(-6, 7, 2):
        for dy in range(-6, 7, 2):
            around = everywhere & ~bits(star(1.15, dx, dy))
            whole, inner = bits(star(0.92, dx, dy)), bits(star(0.6, dx, dy))
            edge = bits(star(0.9, dx, dy)) & ~bits(star(0.8, dx, dy))
            if part(redder | bluer, around) > 0.2:  # (a page with a pattern shows through too: 0.10)
                continue
            if part(redder & ~bluer, whole) > 0.95:
                found.add(True)
            elif part(redder & bluer, edge) > 0.85 and part(redder | bluer, inner) < 0.05:
                found.add(False)
    return found.pop() if len(found) == 1 else None


def star_filled(path, texts):
    """True if the star is filled in (favorite), False if just the outline, None if it can't tell"""
    spot = star_spot(texts)
    if not spot:
        return None
    im = Image.open(path).convert("RGB")
    if ANDROID and gps_banner_solid():
        return solid_star(im, ANDROID_STAR) if unscrolled(texts) else None
    W, H = im.size
    cx, cy = int(spot[0] * W), int(spot[1] * H)
    r = int(0.018 * W)
    px = [im.getpixel((x, y)) for x in range(cx - r, cx + r + 1) for y in range(cy - r, cy + r + 1)]
    gold = sum(1 for p, g, b in px if p > 200 and g > 140 and b < 90 and p - b > 120)
    # the iPhone's outline is thinner and softer: 9-23% of the box is over 200, against ~1% over 235
    no_outline = sum(1 for p in px if min(p) > 235) < len(px) * 0.03 if ANDROID else sum(1 for p in px if min(p) > 200) < len(px) * 0.05
    if not star_by_cp(texts) and gold <= len(px) * 0.15 and no_outline:
        return None  # no CP to go by, and neither a gold star nor a white outline where the star should be
    return gold > len(px) * 0.15


# confirm buttons only count on their own dialog, so a stray popup's OK is never tapped
CONFIRM_SCREENS = {"OK": ("rename",), "CANCEL": ("rename", "tags"), "DONE": ("tags",),
                   "PVPC": ("tags", "tag-tab"), "IVC": ("tags", "tag-tab"), "NOPE": ("tags",), "XLX": ("tags",), "GUARANTEEDLUCKY": ("tags",), "OLD": ("tags",), "TAG": ("menu",), "TAGS": ("list",), "APPRAISE": ("menu",), "POKMON": ("tag-tab",)}


def right_buttons(cs):
    """the round buttons on the right. The appraisal button sits just above the menu button:
    the menu button is the bottom one, so only the bottom row counts"""
    r = [c for c in cs if c[0] > 0.7]
    low = max((c[1] for c in r), default=0)
    return [c for c in r if c[1] > low - 0.04]


def appraisal_button(cs):
    """the round appraisal button (a ribbon) just above the menu button on the detail screen (2026-11-09)"""
    r = [c for c in cs if c[0] > 0.7]
    low = max((c[1] for c in r), default=0)
    up = [c for c in r if 0.04 < low - c[1] < 0.15]
    return [max(up, key=lambda c: c[2])] if up else []  # the ribbon inside can read as a second, smaller circle


def locate(T, path, texts, screen, aspect):
    """-> (centre x, centre y, fuzz()) in window fractions, or exits with REFUSED"""
    if T in ("MENU", "CLOSE", "APPRAISAL"):
        cs = circles(path, 0.7 if T == "APPRAISAL" else 0.82)  # (the appraisal button sits higher)
        if T == "MENU" and screen == "detail":
            c = right_buttons(cs)
        elif T == "APPRAISAL" and screen == "detail":
            c = appraisal_button(cs)
        elif T == "CLOSE" and screen in ("detail", "gym"):  # the gym screen has the same X and menu buttons
            c = [c for c in cs if 0.35 < c[0] < 0.65]
            menu = right_buttons(cs)
            if not c and len(menu) == 1:  # the X is see-through and can vanish into the background:
                c = [(0.5, menu[0][1], menu[0][2] * 0.8)]  # it sits bottom centre, level with the menu button
        elif T == "CLOSE" and screen == "menu":
            c = [c for c in cs if c[0] > 0.7]
        else:
            raise Refused(f"REFUSED: no {T.lower()} button on screen '{screen}'")
        if len(c) != 1:
            raise Refused(f"REFUSED: found {len(c)} {T.lower()} buttons on '{screen}'")
        return c[0][0], c[0][1], lambda: fuzz_circle(*c[0], texts, aspect)
    if T == "DIALOG":
        if screen != "appraisal":
            raise Refused(f"REFUSED: no appraisal dialog on screen '{screen}'")
        top = min(t[1] for t in texts if t[1] > 0.88)
        return 0.5, top, lambda: fuzz_box(0.2, top, 0.6, 0.03, texts, frac=0)
    if T.startswith("TILE "):
        ts = tiles(texts) if screen == "list" else []
        i = int(T.split()[1]) - 1
        if not 0 <= i < len(ts):
            raise Refused(f"REFUSED: no tile {i + 1} on screen '{screen}' ({len(ts)} tiles)")
        _, _, cx, cy = ts[i]
        global TILE_PICK
        shutil.copyfile(path, TMP + "_tile.png")  # its icons (shiny, background) for the door: pagefacts.tile_icons
        TILE_PICK = (TMP + "_tile.png", ts[i])
        return cx, cy, lambda: (cx + random.uniform(-0.04, 0.04), cy + random.uniform(-0.015, 0.015))
    if T == "FIELD":
        if screen != "rename":
            raise Refused(f"REFUSED: no nickname box on screen '{screen}'")
        box = nickname_field(texts)[:4]
        return box[0] + box[2] / 2, box[1], lambda: fuzz_box(*box, texts)
    if T == "PENCIL":
        if screen != "detail":
            raise Refused(f"REFUSED: not on detail screen ('{screen}')")
        hpl = hp_line(texts)
        name = name_box(texts, hpl)
        if not name:
            raise Refused("REFUSED: can't find the name above HP")
        # a tap on the name itself opens the rename box too, and it's a far bigger target than the pencil after it,
        # which the iPhone missed 3 times in a row (/ivc, 2026-12-16; the user's idea). The box may hold the pencil as
        # a stray '/' at its end: the middle is still on the name
        return name[0] + name[2] / 2, name[1] + name[3] / 2, lambda: fuzz_box(*name[:4], texts, frac=0.35)
    if T == "SEARCH":
        box = search_box(texts) if screen == "list" else None
        if not box:
            raise Refused(f"REFUSED: no search bar on screen '{screen}'")
        return box[0] + box[2] / 2, box[1], lambda: fuzz_box(*box[:4], texts)
    if T == "EVOLINE":
        c = evo_box(texts) if screen == "list" else None
        if not c:
            raise Refused(f"REFUSED: no SHOW EVOLUTIONARY LINE tick on screen '{screen}'")
        cx, cy = c
        return cx, cy, lambda: (cx + random.uniform(-0.006, 0.006), cy + random.uniform(-0.003, 0.003))
    if T == "STAR":
        hp = hp_lines(texts)
        spot = star_spot(texts) if screen == "detail" and hp and hp[0][1] > 0.3 else None
        if not spot:
            raise Refused(f"REFUSED: no favorite star on screen '{screen}' (or detail scrolled)")
        cx, cy = spot
        return cx, cy, lambda: (cx + random.uniform(-0.01, 0.01), cy + random.uniform(-0.005, 0.005))
    if T not in CONFIRM_SCREENS:
        raise Refused(f"REFUSED: {T} is not an allowed target")
    if screen not in CONFIRM_SCREENS[T]:
        raise Refused(f"REFUSED: {T} only allowed on {CONFIRM_SCREENS[T]}, screen is '{screen}'")
    hits = [t for t in texts if is_label(t[4], T)]
    if ANDROID and screen == "rename" and T == "OK" and not hits and label(texts, "CANCEL") is None:
        # the keyboard is up (it hides CANCEL, so no stand-in below) and neither OK read at 1x, in 8 looks in a row
        # (/ivc, Pixel, 2026-12-19). The same picture at 2x reads both
        hits = [t for t in ocr_2x(path) if is_label(t[4], T)]
    if ANDROID and screen == "rename" and T == "OK" and len(hits) == 2:
        # Android's keyboard brings its own text bar with an OK: that one keeps the typed text and hides the
        # keyboard (Back would throw the text away). The next OK tap then hits the dialog's own button.
        hits = [max(hits, key=lambda t: t[1])]
    if screen == "rename" and T == "OK" and not hits:
        box = dialog_ok(texts)  # OCR missed the OK: its stand-in above CANCEL, if the green button is there
        if box and green_button(path, box):
            hits = [box]
    if len(hits) != 1:
        raise Refused(f"REFUSED: found {len(hits)} matches for {T} on '{screen}': {[h[4] for h in hits]}")
    box = hits[0][:4]
    if T in TABS:  # a tab's tap goes under its word (TAB_DY)
        box = (box[0], box[1] + TAB_DY, box[2], box[3])
    return box[0] + box[2] / 2, box[1], lambda: fuzz_box(*box, texts)


TABS = ("TAGS", "POKMON", "EGGS")  # the storage's tabs, at the window's top
TAB_DY = 0.025  # a tab's tap: this much under its word. The iPhone missed its word 6 of 6 times (Mirroring takes
# taps that high for itself) and landed 6 of 6 this much lower; the Pixel took 6 of 6 both ways (2026-11-19).
# The profile's ME / FRIENDS / SOCIAL tabs too (gift, trade, home, gymfeed): ME stopped landing on the iPhone
PROFILE_PIC = (0.13, 0.91)  # the trainer's picture at the map's bottom left: its tap opens the profile (gift, trade,
# home, gymfeed)

RESTED = {}  # (target, screen, bounds) -> (x, y): where a button stood when two looks agreed it was still


def plan(target, rested=False):
    """-> (fx, fy, bounds, screen): a fuzzed spot in window fractions. Raises Refused / Moving.
    rested: one look that finds the button just where it stood still before this run counts as still (the menu's TAG
    after the menu opens: 0.5 s less on the iPhone, 2026-11-18). Only for go(), which taps again if a tap is lost,
    and never for tiles (a list still loading shows old tiles in the same spots)"""
    T = target.upper()
    if any(T.startswith(z) for z in HAZARDS):
        raise Refused(f"REFUSED: {target} is on the never-tap list")
    spots = []
    prev = _seen if _seen and time.time() - _seen[0] < 1.5 else None  # a look from just now counts as the first
    if rested and prev and not T.startswith("TILE "):
        key = (T, prev[4], tuple(prev[3]))
        if key in RESTED:
            try:
                x, y, fuzz = locate(T, prev[1], prev[2], prev[4], prev[3][2] / prev[3][3])
            except Refused:
                x = y = None
            if x is not None and abs(x - RESTED[key][0]) <= 0.01 and abs(y - RESTED[key][1]) <= 0.01:
                fx, fy = fuzz()
                return fx, fy, prev[3], prev[4]
    if prev and _older and 0.3 < prev[0] - _older[0] < 1.5:  # and the one before it as well, if they agree
        try:
            pair = [(o[4], locate(T, o[1], o[2], o[4], o[3][2] / o[3][3])) for o in (_older, prev)]
        except Refused:  # the older one caught the screen mid-change: take a new look as usual
            pair = None
        if pair:
            (s1, (x1, y1, _)), (s2, (x2, y2, fuzz)) = pair
            if s1 == s2 and abs(x1 - x2) <= 0.01 and abs(y1 - y2) <= 0.01 and _older[3] == prev[3]:
                RESTED[(T, s2, tuple(prev[3]))] = (x2, y2)
                fx, fy = fuzz()
                return fx, fy, prev[3], s2
    for i in range(2):  # two looks 0.4s apart: refuse if the screen is still animating
        if not i and prev:
            _, path, texts, bounds, screen = prev
            spots.append((screen, locate(T, path, texts, screen, bounds[2] / bounds[3])))
            continue
        if i:
            gap = 0.05 if ANDROID else 0.4  # base.ANDROID_WAIT (ui can't import base)
            time.sleep(max(0.0, gap - (time.time() - prev[0])) if prev else gap)
        path, bounds = capture()
        texts = ocr(path)
        screen = classify(texts)
        spots.append((screen, locate(T, path, texts, screen, bounds[2] / bounds[3])))
    remember(path, texts, bounds)
    (s1, (x1, y1, _)), (s2, (x2, y2, fuzz)) = spots
    if s1 != s2 or abs(x1 - x2) > 0.01 or abs(y1 - y2) > 0.01:
        raise Moving("REFUSED: screen still moving, wait and try again")
    RESTED[(T, s2, tuple(bounds))] = (x2, y2)
    fx, fy = fuzz()
    return fx, fy, bounds, s2


def cmd_tap(target):
    fx, fy, bounds, _ = plan(target)
    print(*to_shot(fx, fy, bounds))


def cmd_press(target):
    fx, fy, bounds, _ = plan(target)
    x, y, w, h = bounds
    sh(HELPER, "click", f"{x + fx * w:.1f}", f"{y + fy * h:.1f}", str(tap_ms()))
    print(f"pressed {target}")


def cmd_read(path=None):
    bounds = None
    if not path:
        path, bounds = capture()
    texts = ocr(path)
    screen = classify(texts)
    state = jsonfile.read(STATE, {})
    if screen == "detail":
        info = detail_info(texts)
        sp = species_for(info["name"], info["texts"])
        state = {k: info[k] for k in ("name", "cp", "hp")}
        state["species"] = sp
        jsonfile.write(STATE, state)
        print(f"detail  name={info['name']}  CP={info['cp']}  HP={info['hp']}  tags={info['tags']}  species={sp or '?'}")
    elif screen == "appraisal":
        ivs, raws = bars(path, texts)
        if ivs is None:
            print(f"appraisal  BARS UNREADABLE: {raws}")
            return
        print(f"appraisal  bars={'/'.join(map(str, ivs))}  raw={raws}  (for {state.get('name')} CP{state.get('cp')} HP{state.get('hp')})")
        sp = state.get("species") or []
        if len(sp) == 1 and state.get("cp"):
            print(check_rows(sp[0], state["cp"], state["hp"], ivs))
        else:
            print(f"species unclear {sp}: run pvp.py check yourself")
    elif screen == "list":
        print("list  " + " | ".join(f"{i}:{n} CP{c}" for i, (n, c, _, _) in enumerate(tiles(texts), 1)))
    elif screen == "rename":
        print(f"rename  field={nickname_field(texts)[4]!r}")
    elif screen == "tags":
        print("tags  " + "  ".join(f"[{'x' if on else ' '}] {n}" for n, on in ticked_tags(path, texts)))
    elif screen == "unknown":
        print("unknown  " + " | ".join(t[4] for t in texts)[:400])
    else:
        print(screen)


def cmd_calib(sx, sy):
    ensure_helper()
    mx, my = map(float, sh(HELPER, "mouse").split())
    scale = (mx / sx + my / sy) / 2
    jsonfile.write(CALIB, {"scale": scale})
    print(f"scale={scale:.4f}")


def main(a):
    if a[0] == "read":
        cmd_read(a[1] if len(a) > 1 else None)
    elif a[0] == "tap":
        cmd_tap(" ".join(a[1:]))
    elif a[0] == "press":
        if ANDROID:
            android.ready()
        cmd_press(" ".join(a[1:]))
    elif a[0] == "calib":
        cmd_calib(float(a[1]), float(a[2]))
    elif a[0] == "look":
        print(capture()[0])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    try:
        main(a)
    except Refused as e:
        sys.exit(str(e))
    except Exception as e:
        if ANDROID and isinstance(e, android.NotReady):
            sys.exit(f"NOT READY: {e}")
        raise
