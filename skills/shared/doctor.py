#!/usr/bin/env python3
"""Checks a Mac and its phone for what the scripts need, before any tap: for a friend setting them up (SETUP.md).
It only looks. Nothing on the phone is tapped, opened or changed. Each line is OK, MISSING (a script won't run
till it's fixed) or NOTE (some scripts need it), and each MISSING or NOTE says the fix.

  python3 pogo.py doctor                     the Mac, and the phone POGO_PHONE names (unset: the iPhone)
  POGO_PHONE=android python3 pogo.py doctor  the Mac and the Pixel (or any Android phone)
  python3 skills/shared/doctor.py            the same

Exit code: 0 when nothing is MISSING, 1 otherwise.
"""
import json, os, platform, shutil, stat, subprocess, sys

HERE = os.path.dirname(os.path.realpath(__file__))
CONF = os.path.expanduser("~/.config/pogo")
PKG = "com.nianticlabs.pokemongo"
MIN_PY = (3, 10)  # the scripts use match (gift.py)
MIN_MACOS = 15  # iPhone Mirroring came with macOS 15 Sequoia

rows = []  # (level, what, fix)


def ok(what):
    rows.append(("OK", what, ""))


def missing(what, fix):
    rows.append(("MISSING", what, fix))


def note(what, fix):
    rows.append(("NOTE", what, fix))


def run(*cmd, timeout=15):
    """-> (exit code, stdout) or (None, '') when the command isn't there or hangs"""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return None, ""


def mac():
    if sys.platform != "darwin":
        missing(f"a Mac (this is {sys.platform})", "the scripts read the screen with macOS's own text reader: "
                "they run on a Mac only")
        return
    ver = platform.mac_ver()[0]
    ok(f"macOS {ver}")
    if sys.version_info >= MIN_PY:
        ok(f"Python {platform.python_version()}")
    else:
        missing(f"Python {'.'.join(map(str, MIN_PY))} or newer (this is {platform.python_version()})",
                "brew install python, or the installer from python.org")
    try:
        import PIL
        ok(f"Pillow {PIL.__version__}")
    except ImportError:
        missing("Pillow (pictures)", "brew install pillow")
    if os.path.exists(os.path.join(HERE, "helper")) or run("xcrun", "--find", "swiftc")[0] == 0:
        ok("the Mac helper (screen reading), or swiftc to build it")
    else:
        missing("swiftc, to build the Mac helper that reads the screen", "xcode-select --install")


def data():
    gd = os.environ.get("POGO_GAMEDATA") or os.path.join(CONF, "gamedata")
    need = ("latest.json", "i18n_english.json", "rankings.json")
    gone = [f for f in need if not os.path.exists(os.path.join(gd, f))]
    if gone:
        missing(f"the game data in {gd} ({', '.join(gone)})",
                f"python3 {os.path.join(HERE, 'gamedata.py')} update")
    else:
        ok(f"the game data in {gd}")
    sys.path.insert(0, HERE)
    init = f"python3 {os.path.join(HERE, 'settings.py')} init"
    try:
        names = sorted(json.load(open(os.path.join(CONF, "accounts.json"))))
    except (OSError, ValueError):
        names = []
    try:
        import settings  # reads the file as it loads, and exits on a bad one
    except SystemExit as e:
        missing(f"a readable settings.json: {e}", f"fix the file, or move it away and run {init}")
    else:
        sets = settings.PATH
        if os.path.exists(sets):
            ok(f"your settings: {sets} (accounts {settings.TAKER} and {settings.GIVER})")
        elif names == sorted((settings.GIVER, settings.TAKER)):
            ok("settings: the repo owner's own names (accounts.json has them)")
        else:
            missing(f"your settings ({sets}): without it the scripts use the repo owner's account names",
                    f"{init}, then put your names in it")
    if not names:
        note(f"no {os.path.join(CONF, 'accounts.json')}: the account switch (Pixel) can't run",
             'write {"<trainer name>": "<its Google account email>", ...} there, one line per account')
    if shutil.which("claude"):
        ok("claude (pogo.py fixes a step that stops)")
    else:
        note("no claude command: pogo.py can't fix a step that stops", "run steps with --no-heal, or install "
             "Claude Code")
    deno = [p for p in ("/opt/homebrew/bin/deno", os.path.expanduser("~/.deno/bin/deno"), "/usr/local/bin/deno")
            if os.path.exists(p)]
    if not deno:
        note("no deno: the Max Battle rankings (Dynamax keepers) can't be built", "brew install deno")


def android():
    if not shutil.which("adb"):
        missing("adb (talks to the phone over USB)", "brew install --cask android-platform-tools")
        return
    ok("adb")
    code, out = run("adb", "devices")
    rows_ = [r.split() for r in out.splitlines()[1:] if r.strip()]
    good = [r[0] for r in rows_ if len(r) >= 2 and r[1] == "device"]
    if not good:
        if any(len(r) >= 2 and r[1] == "unauthorized" for r in rows_):
            missing("the phone lets this Mac in", "unlock the phone and tap Allow on 'Allow USB debugging?'")
        else:
            missing("a phone on USB", "plug it in, and turn on USB debugging (Settings > About phone: tap Build "
                    "number 7 times; then Settings > System > Developer options > USB debugging)")
        return
    if len(good) > 1:
        note(f"{len(good)} phones on adb ({', '.join(good)}): the scripts take a USB one first", "")
    serial = [s for s in good if ":" not in s] or good
    env = dict(os.environ, ANDROID_SERIAL=serial[0])

    def sh(cmd):
        try:
            return subprocess.run(["adb", "shell", cmd], capture_output=True, text=True, timeout=15,
                                  env=env).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return ""

    model = sh("getprop ro.product.model")
    size = sh("wm size").splitlines()
    ok(f"phone: {model or serial[0]}, {size[-1].split(':')[-1].strip() if size else 'size unknown'}")
    if PKG in sh(f"pm list packages {PKG}"):
        ok("Pokémon GO is on the phone")
    else:
        missing("Pokémon GO on the phone", "install it from the Play Store")
    loc = sh("getprop persist.sys.locale") or sh("settings get system system_locales")
    if loc and not loc.lower().startswith("en"):
        missing(f"the phone in English (it's {loc}): the scripts read the game's English words",
                "Settings > System > Languages: English first, or English in the game's own settings")
    elif loc:
        ok(f"phone language {loc}")
    pin = os.path.join(CONF, "android-pin")
    if not os.path.exists(pin):
        note(f"no {pin}: a locked phone can't be unlocked by the scripts",
             f"echo 1234 > {pin} (your PIN, digits only) && chmod 600 {pin}")
    elif stat.S_IMODE(os.stat(pin).st_mode) & 0o077:
        missing(f"{pin} readable only by you", f"chmod 600 {pin}")
    else:
        ok(f"the phone's PIN in {pin}")


def iphone():
    try:
        major = int(platform.mac_ver()[0].split(".")[0])
    except ValueError:
        major = 0
    if major < MIN_MACOS:
        missing(f"macOS {MIN_MACOS} or newer, for iPhone Mirroring", "update macOS, or use an Android phone "
                "(POGO_PHONE=android)")
        return
    if os.path.exists("/System/Applications/iPhone Mirroring.app"):
        ok("iPhone Mirroring")
        note("iPhone Mirroring must be set up once, and the terminal allowed in System Settings > Privacy & "
             "Security: Screen Recording and Accessibility", "")
    else:
        missing("iPhone Mirroring", "update macOS, or use an Android phone (POGO_PHONE=android)")


def main():
    phone = os.environ.get("POGO_PHONE", "")
    mac()
    data()
    if phone in ("android", "both"):
        android()
    if phone in ("", "ios", "iphone", "both"):
        iphone()
    width = max(len(r[0]) for r in rows)
    for level, what, fix in rows:
        print(f"{level:<{width}}  {what}")
        if fix:
            print(f"{'':<{width}}    fix: {fix}")
    bad = sum(r[0] == "MISSING" for r in rows)
    print("\nready: no taps were made" if not bad else f"\n{bad} missing: fix those, then run this again")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
