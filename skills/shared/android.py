#!/usr/bin/env python3
"""Android phone for the /pvpc and /ivc scripts. Turned on with POGO_PHONE=android.
Sees the phone with its own screenshots (adb screencap) and taps and types with adb, so the Mac's mouse and
keyboard stay free. ui.py sends its helper calls (click, drag, scroll, key, type, front) here.

  POGO_PHONE=android python3 android.py check   phone plugged in (or on Wi-Fi, see adbwifi.py), Pokémon GO in front
  POGO_PHONE=android python3 android.py type <text>
  POGO_PHONE=android python3 android.py key <delete|return|back|clear|one character>
"""
import gzip, os, random, re, shlex, struct, subprocess, sys, threading, time, zlib
from PIL import Image

PKG = "com.nianticlabs.pokemongo"
WIDTH = 406  # captures get shrunk to the width of an iPhone Mirroring capture: some checks count pixels
IPHONE_H = 890  # ...and padded to its height: the iPhone's insets are taller. With the strips the search bar, tabs,
PIXEL_SHAPE = 3040 / 1440  # the Pixel's own height / width: the strips are measured for it
BOTTOM_PAD = 8  # dialogs, bottom buttons and the map's Poké Ball land within a few pixels of where the iPhone code expects them
CHECK_EVERY = 10  # seconds between ready() checks


class NotReady(Exception):
    """phone or game not in a state the scripts can work with"""


_picked = []  # pick() has run in this process
_last_adb = [0.0]  # when the last adb command (a tap, key, swipe...) finished: an older screenshot is stale


INPUT_MARK = "/tmp/pogo-android-input"  # its mtime: when any script last sent the Pixel a tap, key or swipe
_first_input = [0.0]  # when this process sent its first one


def adb(*a, timeout=30):
    if not _picked:
        pick()
    try:
        r = subprocess.run(["adb", *a], capture_output=True, text=True, timeout=timeout)
    finally:
        _last_adb[0] = time.time()
        if a and a[0] == "shell" and "input " in " ".join(a[1:]):
            mark_input()
    return r.stdout


def mark_input():
    """a script's tap, key or swipe just went to the Pixel: the phone counts it as a touch, so by_hand() must not"""
    _first_input[0] = _first_input[0] or time.time()
    try:
        with open(INPUT_MARK, "a"):
            os.utime(INPUT_MARK)
    except OSError:
        pass


def by_hand(slack=2.0):
    """-> seconds since a person last touched the Pixel, or None when its last touch came from a script (adb input)
    or can't be read. A touch newer than every script's last input is a person's. The age is the phone's own
    "(N ms ago)", whose clock leaves out deep sleep: a phone that slept reads its touch as newer than it was, so a
    caller asks this of an unlocked phone (the user, 2026-11-27: a Claude test pressed Back through their raid)"""
    out = shell("dumpsys power | grep -m1 ' lastUserActivityTime='")
    m = re.search(r"lastUserActivityTime=\d+ \((\d+) ms ago\)", out)
    if not m:
        return None
    ago = int(m.group(1)) / 1000
    try:
        ours = os.path.getmtime(INPUT_MARK)
    except OSError:
        ours = 0.0
    return ago if time.time() - ago > ours + slack else None


def touched_mid_run():
    """-> seconds since a person touched the Pixel after this run's first tap, or None. A touch from before the run
    (the user opening the game, then starting the script) doesn't count"""
    if not _first_input[0]:
        return None
    ago = by_hand()
    return ago if ago is not None and time.time() - ago > _first_input[0] else None


def pick():
    """which link to the phone adb uses: USB first, then Wi-Fi (adbwifi.py keeps that one up). It goes in
    ANDROID_SERIAL, so every adb call goes to it: with both links up, a plain adb says "more than one device".
    Nothing up: connects the saved Wi-Fi address once. -> the serial, or None"""
    import adbwifi
    _picked.append(1)
    usb, wifi = adbwifi.devices()
    s = (usb or wifi or [adbwifi.connect()])[0]
    if s:
        os.environ["ANDROID_SERIAL"] = s
    return s


def shell(cmd, timeout=60):
    return adb("shell", cmd, timeout=timeout)


BRIGHT_FILE = os.path.expanduser("~/.config/pogo/android-brightness")  # "mode level" from before a run


def dim():
    """every run, on USB or Wi-Fi: screen brightness to the lowest the phone goes for the run. That is 1 on the
    0-255 setting: Android turns 1 into the lowest the screen goes (0.0), and quietly drops a 0, so a run that
    wrote 0 kept the old brightness (the Pixel, 2026-11-15: setting 0, screen still at 10). The old brightness goes
    in BRIGHT_FILE first, and a file already there is kept: a run that ended before restore() left the phone dim,
    and the file still holds the real one. Right after the PIN goes in, `settings get` can answer nothing (the
    Pixel, 2026-11-16 and 2026-11-20): it is read again for a few seconds, and still nothing leaves the
    brightness as it is for this run"""
    if not os.path.exists(BRIGHT_FILE):
        import base
        cmd = "settings get system screen_brightness_mode; settings get system screen_brightness"
        got = base.settle(lambda: shell(cmd).split(), lambda v: len(v) == 2 and all(x.isdigit() for x in v),
                          timeout=5)
        if not (len(got) == 2 and all(x.isdigit() for x in got)):
            base.log(f"couldn't read the phone's brightness ({' '.join(got) or 'no answer'}): it stays as it is")
            return
        mode, level = got
        os.makedirs(os.path.dirname(BRIGHT_FILE), exist_ok=True)
        with open(BRIGHT_FILE, "w") as f:
            f.write(f"{mode} {level}\n")
    shell("settings put system screen_brightness_mode 0; settings put system screen_brightness 1")


def restore():
    """the brightness dim() saved back on the phone. -> True if there was one"""
    try:
        mode, level = open(BRIGHT_FILE).read().split()
    except (OSError, ValueError):
        return False
    shell(f"settings put system screen_brightness {int(level)}; settings put system screen_brightness_mode {int(mode)}")
    os.remove(BRIGHT_FILE)
    return True


GPS_FILE = os.path.expanduser("~/.config/pogo/android-gps")  # there: a run turned location off, and it goes back on


def gps_on():
    """the phone's location switch -> True on, False off, None (no answer)"""
    out = shell("cmd location is-location-enabled").strip().lower()
    return {"true": True, "false": False}.get(out)


def gps_off():
    """location off for the run, once the game is up (most scripts never need it; the user, 2026-11-22). Only if it
    was on: GPS_FILE marks that, so gps_back() puts it on again, even after a run that ended before it could"""
    gps_return()  # a killed run that needs location left it on for you: it was off, so off it stays, with no GPS_FILE
    if os.path.exists(GPS_FILE) or gps_on() is not True:
        return False
    os.makedirs(os.path.dirname(GPS_FILE), exist_ok=True)
    open(GPS_FILE, "w").write("on\n")
    shell("cmd location set-location-enabled false")
    return True


def gps_back():
    """location on again if a run turned it off. -> True if it did"""
    if not os.path.exists(GPS_FILE):
        return False
    shell("cmd location set-location-enabled true")
    os.remove(GPS_FILE)
    return True


LENT_FILE = os.path.expanduser("~/.config/pogo/android-gps-lent")  # there: a run turned location on, and it goes off


def gps_lend():
    """location on for a run that needs it (session.NEEDS_GPS), when you left it off: '!distance100-' found 0 and
    every Transfer search read 0 with it off (the user, 2026-12-14). LENT_FILE marks that, so gps_return() puts it
    off again at the end, even after a run that ended before it could. -> True if it did"""
    if os.path.exists(LENT_FILE) or gps_on() is not False:
        return False
    os.makedirs(os.path.dirname(LENT_FILE), exist_ok=True)
    open(LENT_FILE, "w").write("off\n")
    shell("cmd location set-location-enabled true")
    return True


def gps_return():
    """location off again if a run turned it on (gps_lend). -> True if it did"""
    if not os.path.exists(LENT_FILE):
        return False
    shell("cmd location set-location-enabled false")
    os.remove(LENT_FILE)
    return True


_size = None


def size():
    """phone screen in pixels, the space adb input works in ('Override size' wins if set)"""
    global _size
    if not _size:
        m = re.findall(r"(\d+)x(\d+)", shell("wm size"))
        if not m:
            raise NotReady("can't read the phone's screen size (is it plugged in with USB debugging on?)")
        w, h = map(int, m[-1])
        _size = (min(w, h), max(w, h))  # the game runs in portrait
    return _size


# ---------- seeing ----------

bounds = None  # the padded picture of the latest capture, in Mac points (what ui.py's fractions are of)
phone = None  # where the phone itself sits, in Mac points: taps are converted with this


OWN_H = 857  # the Pixel's own screen, 406 wide: the rows every spot in the code was measured on
# Each screen kind's cut rows (a, b), in those 857 rows: rows above a stay pinned to the top, rows from b down to the
# bottom, and rows between them to the middle (the game's dialogs). Measured with shapes.py on 6 shapes (2026-12-12):
# the detail page is top-pinned down to its moves (792), the appraisal's panel bottom-pinned from its name (589), the
# list's tiles top-pinned to 780 with the sort button (812) on the bottom, the map bottom-pinned from 694, and the exit
# box middle-pinned. Kinds not measured yet get the middle band, so a dialog lands right.
# A kind can give columns their own cuts instead: [(x0, x1, a, b)], x0..x1 fractions of the width, covering 0..1. The
# detail page's round buttons (the X in the middle, appraisal and menu on the right) float over its text, pinned to the
# bottom from row 690, while the text is top-pinned down to its moves
CUTS = {"detail": [(0, 0.44, 840, 840), (0.44, 0.56, 690, 690), (0.56, 0.76, 840, 840), (0.76, 1, 690, 690)],
        "appraisal": (540, 540), "list": (800, 800), "tag-tab": (800, 800),
        "map": (300, 300), "tags": (300, 300), "menu": (300, 300),
        "gym-badgelist": (760, 760), "gym-badge": (760, 760), "gym-sortmenu": (300, 300),
        "gym-berrymenu": (450, 450)}
# the gym kinds (ui.cut_kind), Pixel set to 6 shapes (shapes.py, SHAPES_SET=gym, 2026-12-12): the badge list's grid
# and a badge's page pin to the top, their sort button and X (row 780 and lower) to the bottom. The sort menu pins to
# the bottom, and so does the BERRIES menu (from row 490) under the defender's name. A gym view and a defender's page
# keep MIDDLE: their 3D scene grows with the screen's height (the hearts at 0.48 of it on 16:9 and on the Pixel), so
# no pin fits it, and their hearts, CP labels and berry are read on the capture and tapped where read
MIDDLE = (300, 600)
screen = None  # the kind ui.classify gave the latest look (ui.ocr sets it): the next look is cut for it


def own_shape(W, H):
    return abs(H / W - PIXEL_SHAPE) <= 0.01 * PIXEL_SHAPE


def missing_rows():
    """rows of the Pixel's own screen (OWN_H, at 406 wide) this phone doesn't show: 0 on the Pixel's shape and on a
    taller phone, 135 on a 16:9 one. A page the game lets scroll has those rows below the screen's bottom"""
    W, H = size()
    return 0 if own_shape(W, H) else max(0, OWN_H - round(WIDTH * H / W))


def columns(kind):
    """the kind's cuts as columns -> [(x0, x1, a, b)]"""
    cut = CUTS.get(kind, MIDDLE)
    return cut if isinstance(cut, list) else [(0, 1) + tuple(cut)]


def runs(h, kind, x=0.5):
    """for a phone h rows tall (406 wide): which of its rows go where in the 857 rows, in the column at x (a fraction
    of the width) -> [(p0, p1, src0)]: picture rows p0..p1 show phone rows src0... Bottom rows go first, then the
    middle, then the top, and a phone row goes in once: on a shorter phone the rows between the parts are left blank,
    on a taller one the extra rows are left out"""
    a, b = next((a, b) for x0, x1, a, b in columns(kind) if x0 <= x < x1 or x1 == 1 and x >= 1)
    d = h - OWN_H
    parts = [(b, OWN_H, d), (a, b, d // 2), (0, a, 0)]
    taken, out = [], []
    for p0, p1, off in parts:
        s0, s1 = max(p0 + off, 0), min(p1 + off, h)
        free = [(s0, s1)]
        for t0, t1 in taken:
            free = [piece for f0, f1 in free for piece in ((f0, min(f1, t0)), (max(f0, t1), f1)) if piece[0] < piece[1]]
        for f0, f1 in free:
            out.append((f0 - off, f1 - off, f0))
        taken.append((s0, s1))
    return sorted(out)


def layout(W, H, scale=1):
    """where a W x H screen's own rows go in a capture -> (their height, the top strip above them). The Pixel's own
    shape gets the strips the iPhone code was measured with. Any other shape is cut into the 857 rows (runs()), under
    the same top strip"""
    hh = round(WIDTH * scale * H / W)
    pad = max(0, IPHONE_H * scale - hh)
    if not own_shape(W, H):
        return OWN_H * scale, (IPHONE_H - OWN_H - BOTTOM_PAD) * scale
    return hh, pad - min(BOTTOM_PAD * scale, pad)


VEIL = 178  # a white page's grey under the game's stuck veil: 30% black over the whole screen
veiled = False  # the latest picture was grey all over, and shape() brought it back to full brightness
_veil_said = [False]  # lift_veil has said so (once a run)


def lift_veil(im):
    """the game can leave every page 30% dark till it restarts (white 178, the round buttons' teal (45, 91, 102)).
    Taps still land under it (X and tiles, 2026-12-16), but every reader that goes by colour fails: 'found 0 close
    buttons on 'detail'' stopped /pvpc (2026-10-29, 2026-12-12) and /ivc (2026-12-16). -> the picture at full
    brightness, or as it is. Veiled: a quarter of it that one grey and next to nothing brighter (a box over a dimmed
    page is bright; of 6,325 kept pngs only veiled ones match). Once seen, the next screens count with less white too
    (a menu), till something bright shows. /gift's lighter grey (198: the game is busy, taps do nothing) isn't this
    one, and a dimmed map has its own reader (search.ball_white)"""
    global veiled
    W, H = im.size
    hist = im.crop((0, int(0.08 * H), W, int(0.97 * H))).convert("L").histogram()  # (not the status bar: its white stays)
    total = sum(hist)
    grey, bright = sum(hist[VEIL - 6:VEIL + 6]) / total, sum(hist[VEIL + 8:]) / total
    veiled = bright < 0.003 and (grey > 0.25 or veiled and grey > 0.02)
    if not veiled:
        return im
    if not _veil_said[0]:
        _veil_said[0] = True
        print("android: the game left a grey veil over the screen: reading the picture at full brightness",
              file=sys.stderr)
    return im.point([min(255, round(v * 255 / VEIL)) for v in range(256)] * 3)


def shape(im, scale=1):
    """shrink to WIDTH, then add the strips (top one in the top row's colour, bottom one in the bottom row's), as
    layout() says. Another phone shape is cut first (runs()). scale > 1: the same layout, bigger, for reading small
    text. -> (image, height of the top strip)"""
    W = WIDTH * scale
    own = own_shape(im.width, im.height)
    hh, top = layout(im.width, im.height, scale)
    im = im.resize((W, round(W * im.height / im.width) if not own else hh), Image.LANCZOS)
    if not own:
        cut = Image.new("RGB", (W, hh), im.getpixel((W // 2, 0)))
        for x0, x1, _, _ in columns(screen):
            c0, c1 = round(x0 * W), round(x1 * W)
            for p0, p1, s0 in runs(round(WIDTH * im.height / im.width), screen, (x0 + x1) / 2):
                cut.paste(im.crop((c0, s0 * scale, c1, (s0 + p1 - p0) * scale)), (c0, p0 * scale))
        bottom = im.getpixel((W // 2, im.height - 1))
        im = cut
    else:
        bottom = im.getpixel((W // 2, hh - 1))
    pad = IPHONE_H * scale - hh
    out = Image.new("RGB", (W, IPHONE_H * scale), im.getpixel((W // 2, 0)))
    out.paste(Image.new("RGB", (W, pad - top), bottom), (0, top + hh))
    out.paste(im, (0, top))
    return lift_veil(out), top


def to_row(W, H, py):
    """a phone pixel row -> its row in a capture (857 rows space, under the top strip), or None where it isn't shown"""
    h = round(WIDTH * H / W)
    r = py * h / H
    return next((p0 + r - s0 for p0, p1, s0 in runs(h, screen) if s0 <= r < s0 + p1 - p0), None)


def raw_shot():
    """the phone's own screenshot (~0.3 s). adb can fail now and then (exit 255): once when looks came back to back
    (2026-10-25), twice on the first look after unlocking the phone (2026-11-01, 2026-11-03), where a second try
    after 0.5 s failed too. So a few tries over about 10 s before giving up, and the last error says what adb said.
    It can also hang with the phone fine (2026-10-27, 2026-11-10, 2026-11-11: no answer in 30 s, the next one took
    under 1 s), so a try that takes over 10 s is a failed try too (a shot takes 0.3-0.8 s). And it can say yes with
    a cut-short picture, right after the USB link dropped and adb moved to Wi-Fi (2026-11-21: gzip 'ended before the
    end-of-stream marker'), so a picture that doesn't unpack whole is a failed try too"""
    for wait in (1, 2, 3, 4, None):  # seconds before the next try
        try:
            if not _picked:
                pick()
            r = subprocess.run(["adb", "exec-out", "screencap | gzip -1"], capture_output=True, timeout=10)
        except subprocess.TimeoutExpired:  # (run has already killed the hung adb)
            r = subprocess.CompletedProcess([], 124, b"", b"no answer in 10 s")
        if not r.returncode:
            try:
                raw = gzip.decompress(r.stdout)
                w, h = struct.unpack("<2I", raw[:8])
                if len(raw) >= 8 + w * h * 4:
                    break
                why = f"{len(raw)} bytes for {w}x{h}"
            except (EOFError, OSError, zlib.error, struct.error) as e:  # (gzip.BadGzipFile is an OSError)
                why = str(e)
            r = subprocess.CompletedProcess([], 1, b"", f"a cut-short picture: {why}".encode())
        said = r.stderr.decode(errors="replace").strip() or "nothing"
        if wait is None:
            devices = adb("devices", "-l").strip().replace("\n", " | ")
            raise subprocess.CalledProcessError(r.returncode, f"adb screenshot (said: {said}; {devices})")
        print(f"android: screenshot failed (exit {r.returncode}, said: {said}), trying again in {wait} s",
              file=sys.stderr)
        time.sleep(wait)
        pick()  # the link may have changed: unplugged (Wi-Fi now), or Wi-Fi dropped
    return Image.frombuffer("RGBA", (w, h), raw[len(raw) - w * h * 4:], "raw", "RGBA", 0, 1).convert("RGB")


PREFETCH_AGE = 0.3  # seconds: a screenshot started this recently (and after the last adb command) counts as now.
# A script whose reads all look again till right can raise it (tradeable: 0.8). Not gymfeed: its berry count read early
# once fed 41 instead of 1
_next = [None]  # (when it started, its thread, [the picture or the error])


def phone_shot():
    """the phone's own screenshot. Each one starts the next in the background, so a look that follows (while the
    last one was being read) gets it without waiting. Only one started after the last tap or key, and lately"""
    pre, _next[0] = _next[0], None
    im = None
    if pre and pre[0] > _last_adb[0] and time.time() - pre[0] < PREFETCH_AGE:
        pre[1].join()
        if isinstance(pre[2][0], Image.Image):
            im = pre[2][0]
    if im is None:
        im = raw_shot()
    box = []

    def take():
        try:
            box.append(raw_shot())
        except Exception as e:  # (an error here only means no head start)
            box.append(e)
    th = threading.Thread(target=take, daemon=True)
    _next[0] = (time.time(), th, box)
    th.start()
    return im


_full = []  # (width, height) of the phone's own screenshot, once band_shot has seen one


def band_shot(y0, y1):
    """rows y0..y1 (fractions of the phone's height) of the phone's own screenshot, shrunk to WIDTH wide. Only those
    rows cross the link: 0.3-0.75 of the screen took about 0.55 s, a whole one 0.7 s (gymdefend, 2026-11-28). For a
    script that watches one part of the screen over and over. -> (image, (cy0, cy1): where its top and bottom sit in
    capture() fractions), or None when adb fails (no retries: the next look is a moment away)"""
    if not _full:
        _full.append(raw_shot().size)  # (raw_shot picks the link first)
    W, H = _full[0]
    r0, r1 = int(y0 * H), int(y1 * H)
    cmd = f"screencap | tail -c +17 | head -c {r1 * W * 4} | tail -c {(r1 - r0) * W * 4} | gzip -1"  # 16-byte header
    try:
        r = subprocess.run(["adb", "exec-out", cmd], capture_output=True, timeout=5)
        raw = gzip.decompress(r.stdout)
    except (subprocess.TimeoutExpired, EOFError, OSError, zlib.error):
        return None
    if len(raw) < (r1 - r0) * W * 4:
        return None
    im = Image.frombuffer("RGBA", (W, r1 - r0), raw, "raw", "RGBA", 0, 1).convert("RGB")
    hh, top = layout(W, H)  # the phone's height in the capture, and its top strip (as shape() pads it)
    if not own_shape(W, H):  # another shape: where its two ends land in the cut capture (a cut inside is ignored)
        c0, c1 = to_row(W, H, r0), to_row(W, H, r1 - 1)
        if c0 is None or c1 is None:
            return None
        im = im.resize((WIDTH, max(1, round(c1 + 1 - c0))))
        return im, ((top + c0) / IPHONE_H, (top + c1 + 1) / IPHONE_H)
    im = im.resize((WIDTH, max(1, round(hh * (r1 - r0) / H))))  # stretched as shape() stretches it
    return im, ((top + r0 / H * hh) / IPHONE_H, (top + r1 / H * hh) / IPHONE_H)


def sharp(path="/tmp/pvpc_android_sharp.png"):
    """the phone's own screenshot in the capture layout, 3x bigger, for small symbols ('!', '&')"""
    shape(phone_shot(), 3)[0].save(path, compress_level=1)
    return path


_raw = [None]  # the phone's own screenshot the last capture() was made from


def sharp_last(path="/tmp/pvpc_android_sharp.png"):
    """sharp() of the last capture()'s own screenshot: no new one. Only right after that capture, so the two reads are
    of the same screen (a second read of small text at another size)"""
    shape(_raw[0], 3)[0].save(path, compress_level=1)
    return path


def capture(path):
    global bounds, screen
    _raw[0] = phone_shot()
    if isinstance(CUTS.get(screen), list):
        # column cuts slice a box that pops up over the page (the appraisal's first line read 'ck out' and the page
        # still read as detail, 2026-12-12): read its kind from a plain cut first, ui.ocr cuts again (recut)
        screen = None
    im, top = shape(_raw[0])  # Mac "points" are the phone's own pixels here, so taps need no conversion
    im.save(path, compress_level=1)  # (the default packing took ~100 ms a look)
    W, H = size()
    globals()["phone"] = [0.0, 0.0, float(W), float(H)]
    k = W / WIDTH
    hh = layout(W, H)[0]  # the phone's own rows in the picture: the rest are shape()'s strips
    bounds = [0.0, -top * k, float(W), H + (im.height - hh) * k if own_shape(W, H) else IPHONE_H * k]
    return path, list(bounds)


def recut(kind, path):
    """ui.ocr, once it knows the screen's kind: the next looks get cut for it. On another phone shape, when the
    latest capture was cut for another kind, cut it again for this one into path -> True (read it again)"""
    global screen
    was, screen = screen, kind
    W, H = size()
    if own_shape(W, H) or _raw[0] is None or CUTS.get(kind, MIDDLE) == CUTS.get(was, MIDDLE):
        return False
    shape(_raw[0])[0].save(path, compress_level=1)
    return True


# ---------- getting ready ----------

_checked = 0.0
RESUMED = "dumpsys activity activities | grep -E 'ResumedActivity'"  # the app in front: PKG in its answer = the game


def game_in_front():
    """Pokémon GO is the app in front"""
    return PKG in shell(RESUMED)


def game_running():
    """Pokémon GO is running, in front or behind another app (it has a process)"""
    return bool(shell(f"pidof {PKG}").strip())


def ready(force=False):
    """phone plugged in and awake, Pokémon GO in front. Raises NotReady."""
    global _checked
    if not force and time.time() - _checked < CHECK_EVERY:
        return
    if not pick():
        raise NotReady("phone not connected: plug it in, turn on USB debugging, and tap Allow on the phone "
                       "(unplugged: same Wi-Fi as the Mac, and plugged in once since it restarted, see adbwifi.py)")
    for attempt in range(2):
        out = shell(f"dumpsys power | grep -m1 mWakefulness=; {RESUMED}")  # (one adb call for both)
        awake = "mWakefulness=Awake" in out
        if awake or attempt:
            break
        shell("input keyevent KEYCODE_WAKEUP")
        time.sleep(1.5)
    if not awake:
        raise NotReady("phone screen is off")
    front = PKG in out
    if not front and os.path.exists(GPS_FILE):  # this run turned location off: Android's 'No location access'
        shell("input keyevent KEYCODE_BACK")  # box can come up over the game, once in a while (the Pixel, 2026-11-22:
        time.sleep(1.0)  # once in 4 turns). Back closes it, as its Close does
        front = game_in_front()
        if front:
            import base
            base.log("  closed a box over the game (Android's 'No location access', most likely) with Back")
    if not front:
        raise NotReady("Pokémon GO isn't on the phone screen (locked, or another app is in front)")
    _checked = time.time()


# ---------- doing ----------

def to_px(x, y, strict=True, kind=None):
    """Mac points (made from the latest capture's bounds) -> phone pixels. On another phone shape, the cut capture's
    row goes back to the phone's row (runs()). A tap where the capture shows nothing of this phone (a blank band:
    that spot isn't on a phone this short) stops; strict=False (a drag's ends) moves to the nearest shown row.
    kind: the screen kind whose cut to use (default: the latest look's, android.screen)"""
    if phone is None:
        W, H = size()
        globals()["phone"] = [0.0, 0.0, float(W), float(H)]
    bx, by, bw, bh = phone
    W, H = size()
    px, py = (float(x) - bx) / bw * W, (float(y) - by) / bh * H
    if not own_shape(W, H):
        h, k = round(WIDTH * H / W), W / WIDTH
        p = float(y) / k  # (bounds start at the top strip's top, -top * k: so y / k is the row under the strip)
        rs = runs(h, kind or screen, min(max(float(x) / W, 0.0), 1.0))
        hit = next(((p0, s0) for p0, p1, s0 in rs if p0 <= p < p1), None)
        if hit is None and not strict:
            p0, p1, s0 = min(rs, key=lambda r: min(abs(p - r[0]), abs(p - r[1] + 1)))
            p = min(max(p, p0), p1 - 1)
            hit = (p0, s0)
        if hit is None:
            raise NotReady(f"tap at row {p:.0f} of the capture is in a part this phone's screen doesn't have")
        py = (hit[1] + p - hit[0]) * H / h
    if not (0 <= px < W and 0 <= py < H):
        raise NotReady(f"tap at {px:.0f},{py:.0f} is off the phone screen (or in the top strip)")
    return round(px), round(py)


def own_px(fx, fy, strict=True, kind=None):
    """a spot measured as a fraction of the Pixel's own screen (fx of its width, fy of its height) -> this phone's
    pixel. On the Pixel's own shape that's just fx*W, fy*H. On another shape the spot goes through the cut (to_px),
    so it lands on the same thing the Pixel's spot did. strict, kind: as to_px (strict=False for a swipe's ends)"""
    W, H = size()
    if own_shape(W, H):
        return int(W * fx), int(H * fy)
    k = W / WIDTH
    return to_px(fx * W, fy * OWN_H * k, strict, kind)


_motion = None


def has_motionevent():
    global _motion
    if _motion is None:
        _motion = "motionevent" in shell("input 2>&1")
    return _motion


def slide():
    """(dx, dy) phone pixels a tap's finger moves while it's down: 0-3 each way, never both 0"""
    while True:
        dx, dy = random.randint(-3, 3), random.randint(-3, 3)
        if dx or dy:
            return dx, dy


def drag(p1, p2, ms, hold=None):
    """finger down, slide, pause, lift: the pause stops the list sliding on after the finger lifts.
    hold: ms to hold still first (a gym's Pokémon behind another one only follows a finger that held still)"""
    (x1, y1), (x2, y2) = p1, p2
    x2, y2 = x2 + random.randint(-4, 4), y2 + random.randint(-4, 4)
    bow = random.uniform(-0.04, 0.04)  # a thumb's path bends a little: this much of the length, sideways
    if not has_motionevent():
        shell(f"input swipe {x1} {y1} {x2} {y2} {int(ms)}")
        return
    steps = [f"input motionevent DOWN {x1} {y1}"] + ([f"sleep {hold / 1000:.2f}"] if hold else [])
    n = random.randint(5, 7)
    for i in range(1, n + 1):
        f = i / n
        e = f * f * (3 - 2 * f)
        b = bow * 4 * e * (1 - e)
        steps.append(f"input motionevent MOVE {round(x1 + (x2 - x1) * e - (y2 - y1) * b)} "
                     f"{round(y1 + (y2 - y1) * e + (x2 - x1) * b)}")
    steps += ["sleep 0.12", f"input motionevent MOVE {x2} {y2}",
              f"input motionevent UP {x2} {y2}"]
    shell("; ".join(steps))


def hold_drag(p1, p2):
    """press, hold a moment, then slide (Mac points of the latest capture, through to_px). The list's slider only
    follows a finger that held still first: a plain swipe on it moves nothing (Pixel, 2026-10-09)"""
    (x1, y1), (x2, y2) = to_px(*p1, strict=False), to_px(*p2, strict=False)
    x2, y2 = x2 + random.randint(-4, 4), y2 + random.randint(-4, 4)
    steps = [f"input motionevent DOWN {x1} {y1}", "sleep 0.35"]
    n = random.randint(4, 6)
    for i in range(1, n + 1):
        steps.append(f"input motionevent MOVE {round(x1 + (x2 - x1) * i / n)} {round(y1 + (y2 - y1) * i / n)}")
    steps += ["sleep 0.12", f"input motionevent UP {x2} {y2}"]
    shell("; ".join(steps))


KEYCODES = {"delete": 67, "return": 66, " ": 62, "back": 4, "home": 3}


def typeable(text):
    """text, or NotReady when 'input text' can't type one of its characters"""
    bad = [c for c in text if not (c.isascii() and c.isprintable()) or c in "%'\"\\`"]
    if bad:
        raise NotReady(f"can't type {bad[0]!r}")
    return text


def type_text(text, lo=35, hi=80):
    """the whole text in one adb call: 'input text' per word, a space key between words.
    (lo, hi: the Mac's key timing, not needed here: input text never drops a shift)"""
    typeable(text)
    steps = []
    for i, word in enumerate(text.split(" ")):
        if i:
            steps.append("input keyevent 62")
        if word:
            steps.append(f"input text {shlex.quote(word)}")
    shell("; ".join(steps))


def type_name(text):
    """a nickname, typed so the keyboard's autocorrect can't change it. A word followed by a space or a + got
    corrected to one the keyboard had learned, the same way each time: 'L14 ' to 'GL14', 'G46+' to 'GV46' (/pvpc
    stopped, 2026-12-29). Typing slower or moving the cursor after the word didn't stop it. So the last piece goes
    first and each one before it at the start of the box: nothing is ever typed right after a word (15 of 15).
    The box must be empty"""
    steps = []
    for piece in reversed(re.findall(r"[A-Za-z0-9]+|[^A-Za-z0-9]", text)):
        if steps:
            steps.append("input keyevent KEYCODE_MOVE_HOME")
        steps.append("input keyevent 62" if piece == " " else f"input text {shlex.quote(typeable(piece))}")
    shell("; ".join(steps + ["input keyevent KEYCODE_MOVE_END"]))


def key(name, cmd=False):
    if cmd and name == "a":  # select-all + delete on the Mac: here, jump to the end and delete everything
        name = "clear"
    elif cmd:
        raise NotReady(f"no Android version of cmd+{name}")
    if name == "clear":
        shell("input keyevent KEYCODE_MOVE_END; input keyevent " + " ".join(["67"] * 20))
    elif name in KEYCODES:
        shell(f"input keyevent {KEYCODES[name]}")
    elif len(name) == 1:
        type_text(name)
    else:
        raise NotReady(f"unknown key {name}")


ACTIONS = ("click", "drag", "scroll", "key", "type", "front")


def act(cmd, *a):
    """stand-in for the Mac helper's commands: same arguments, Mac points in, adb out"""
    if cmd == "click":  # x y hold_ms: a swipe that doesn't move is a press held that long
        x, y = to_px(a[0], a[1])
        dx, dy = slide()  # a thumb rolls a pixel or two while it's down: well under the ~20 px that makes it a drag
        shell(f"input swipe {x} {y} {x + dx} {y + dy} {int(float(a[2]))}")
    elif cmd == "drag":  # x1 y1 x2 y2 ms [hold_ms]
        drag(to_px(a[0], a[1], False), to_px(a[2], a[3], False), float(a[4]), float(a[5]) if len(a) > 5 else None)
    elif cmd == "scroll":  # x y dy steps: no wheel on a phone, drag the same way (dy < 0 moves the list down)
        drag(to_px(a[0], a[1], False), to_px(a[0], float(a[1]) + float(a[2]), False), 500)
    elif cmd == "key":
        key(a[0], len(a) > 1 and a[1] == "cmd")
    elif cmd == "type":
        type_text(a[0], float(a[1]), float(a[2]))
    elif cmd == "front":
        ready()
        return "Pokémon GO\n"
    return ""


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if a[:1] == ["check"]:
            ready(force=True)
            print(f"ok: phone {size()[0]}x{size()[1]}, Pokémon GO in front, seeing it with the phone's own screenshots")
        elif a[:1] == ["type"] and len(a) == 2:
            type_text(a[1])
        elif a[:1] == ["key"] and len(a) == 2:
            key(a[1])
        else:
            sys.exit(__doc__)
    except NotReady as e:
        sys.exit(f"NOT READY: {e}")
