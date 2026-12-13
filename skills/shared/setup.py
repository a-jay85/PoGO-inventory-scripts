#!/usr/bin/env python3
"""Asks a friend for their names and phone, and writes their files: the last part of setup.sh (SETUP.md).
It writes ~/.config/pogo/settings.json, accounts.json and android-pin, and never writes over one that's there. Then it
helps set up the phone, downloads the game data if it's missing, and runs doctor.py. Safe to run again.

  python3 skills/shared/setup.py
"""
import json, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CONF = os.path.expanduser("~/.config/pogo")
SETTINGS = os.path.expanduser(os.environ.get("POGO_SETTINGS") or os.path.join(CONF, "settings.json"))
ACCOUNTS = os.path.join(CONF, "accounts.json")
PIN = os.path.join(CONF, "android-pin")
ZPROFILE = os.path.expanduser("~/.zprofile")


def ask(question, default=None, ok=None):
    """one answer from the keyboard; Enter takes the default. ok(answer) -> an error to say, or None"""
    while True:
        shown = f" [{default}]" if default not in (None, "") else ""
        try:
            got = input(f"{question}{shown}: ").strip()
        except EOFError:
            sys.exit("\nno more answers: run this again in a Terminal window")
        got = got or (default if default is not None else "")
        why = ok(got) if ok else (None if got or default is not None else "this one is needed")
        if not why:
            return got
        print(f"  {why}")


def pick(question, choices, default):
    """one of choices (typing its first letter is enough)"""
    def ok(a):
        return None if match(a) else f"type one of: {', '.join(choices)}"

    def match(a):
        return next((c for c in choices if a and c.startswith(a.lower())), None)

    return match(ask(f"{question} ({'/'.join(choices)})", default, ok))


def number(a):
    return None if a.isdigit() and int(a) > 0 else "a number, like 9500"


def write(path, data, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(data)
    if mode:
        os.chmod(path, mode)
    print(f"  wrote {path}")


def settings():
    """-> (main trainer, second trainer)"""
    if os.path.exists(SETTINGS):
        mine = json.load(open(SETTINGS))
        print(f"Your settings are already in {SETTINGS}: kept. Edit that file to change them.")
        return mine.get("taker"), mine.get("giver")
    print("The scripts sort two accounts: a main one that collects (Luckydex, 100% Pokémon), and a second one that "
          "trades it Pokémon.")
    taker = ask("Main account's trainer name (as in the game)")
    giver = ask("Second account's trainer name", ok=lambda a: "a different name from the main one"
                if a.lower() == taker.lower() else None if a else "this one is needed")
    print("Storage size: on the Pokémon screen, the second number at the top (like 1234/9500: type 9500).")
    storage = {taker: int(ask(f"  {taker}'s storage size", ok=number)),
               giver: int(ask(f"  {giver}'s storage size", ok=number))}
    city = ask("The city your gifts come from (the city line on a gift, like San Francisco)")
    state = ask("Its state or region, the full name (like California)")
    short = ask("Its short name (like CA)", "")
    whole = pick("Which accounts send gifts from anywhere in that state, not only that city?",
                 ["main", "second", "both", "none"], "none")
    plus = pick("Which account is a GO Plus+ paired with?", ["main", "second", "none"], "none")
    names = {"main": [taker], "second": [giver], "both": [taker, giver], "none": []}
    mine = {"giver": giver, "taker": taker, "storage": storage, "gift_city": city,
            "home_state": [state] + ([short] if short else []), "whole_state": names[whole], "gift_wait": [],
            "goplus_for": (names[plus] or [""])[0]}
    write(SETTINGS, json.dumps(mine, indent=2, ensure_ascii=False) + "\n")
    return taker, giver


def accounts(names):
    if os.path.exists(ACCOUNTS):
        print(f"Your Google accounts are already in {ACCOUNTS}: kept.")
        return
    print("To switch accounts on an Android phone, the scripts need each trainer's Google account. Enter skips it.")
    got = {}
    for n in names:
        mail = ask(f"  {n}'s Google email", "", lambda a: None if not a or "@" in a else "an email, or Enter to skip")
        if mail:
            got[n] = mail
    if len(got) == len(names):
        write(ACCOUNTS, json.dumps(got, indent=2) + "\n", 0o600)
    else:
        print("  skipped: the account switch won't run (setup.py again adds it)")


def adb_devices():
    """-> (allowed serials, any unauthorized)"""
    try:
        out = subprocess.run(["adb", "devices"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return [], False
    rows = [r.split() for r in out.splitlines()[1:] if r.strip()]
    return [r[0] for r in rows if r[1:2] == ["device"]], any(r[1:2] == ["unauthorized"] for r in rows)


def android():
    if os.path.exists(PIN):
        print(f"The phone's PIN is already in {PIN}: kept.")
    else:
        pin = ask("The phone's PIN, so the scripts can unlock it (digits only; Enter if it has none)", "",
                  lambda a: None if not a or (a.isdigit() and 4 <= len(a) <= 16) else "4 to 16 digits")
        if pin:
            write(PIN, pin + "\n", 0o600)
    if not shutil.which("adb"):
        print("adb isn't installed: brew install --cask android-platform-tools, then run this again.")
        return
    for tries in range(3):
        good, unauth = adb_devices()
        if good:
            print(f"  ok: the phone is connected ({good[0]})")
            return
        if unauth:
            print("On the phone: unlock it, and tap Allow on 'Allow USB debugging?' (tick 'Always allow').")
        else:
            print("Turn on USB debugging on the phone, once:\n"
                  "  1. Settings > About phone: tap Build number 7 times.\n"
                  "  2. Settings > System > Developer options: turn on USB debugging.\n"
                  "  3. Plug the phone into this Mac with a USB cable, and tap Allow on the phone.")
        ask("Press Enter when that's done", "", lambda a: None)
        time.sleep(1)
    print("  The phone still isn't connected. doctor.py below says what's missing.")


def iphone():
    print("For an iPhone, once:\n"
          "  1. Open iPhone Mirroring (it opens now) and set it up with your iPhone.\n"
          "  2. System Settings > Privacy & Security: allow your Terminal app under Screen Recording, and under "
          "Accessibility.")
    subprocess.run(["open", "-a", "iPhone Mirroring"], capture_output=True)
    subprocess.run(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"],
                   capture_output=True)
    ask("Press Enter when that's done", "", lambda a: None)


def remember(phone):
    """POGO_PHONE in ~/.zprofile, so every new Terminal window runs the scripts on this phone"""
    line = "export POGO_PHONE=android"
    have = open(ZPROFILE).read() if os.path.exists(ZPROFILE) else ""
    if phone == "android" and line not in have:
        if pick("Run the scripts on this Android phone every time (adds POGO_PHONE=android to ~/.zprofile)?",
                ["yes", "no"], "yes") == "yes":
            with open(ZPROFILE, "a") as f:
                f.write(f"\n{line}  # PoGO-inventory-scripts: the phone\n")
            print(f"  added to {ZPROFILE}: new Terminal windows use it")


def gamedata():
    gd = os.environ.get("POGO_GAMEDATA") or os.path.join(CONF, "gamedata")
    if all(os.path.exists(os.path.join(gd, f)) for f in ("latest.json", "i18n_english.json", "rankings.json")):
        print(f"The game data is in {gd}: kept. (python3 skills/shared/gamedata.py update gets new data.)")
        return
    print("Downloading the game data (a minute)...")
    subprocess.run([sys.executable, os.path.join(HERE, "gamedata.py"), "update"])


def main():
    sys.stdout.reconfigure(line_buffering=True)  # each line shows before the next question, even through a pipe
    print("Setting up PoGO-inventory-scripts. Enter takes the answer in [brackets].\n")
    names = settings()
    print()
    accounts([n for n in names if n])
    print()
    phone = pick("Which phone will the scripts run on?", ["android", "iphone"], "android")
    android() if phone == "android" else iphone()
    remember(phone)
    print()
    gamedata()
    print("\nChecking everything (no taps on the phone):\n")
    env = dict(os.environ, POGO_PHONE="android" if phone == "android" else "")
    code = subprocess.run([sys.executable, os.path.join(HERE, "doctor.py")], env=env).returncode
    prefix = "POGO_PHONE=android " if phone == "android" else ""
    print(f"\nThe game must be in English. Try a small step first:\n  cd {ROOT}\n"
          f"  {prefix}python3 pogo.py list\n  {prefix}python3 pogo.py pvpc --limit 1")
    return code


if __name__ == "__main__":
    sys.exit(main())
