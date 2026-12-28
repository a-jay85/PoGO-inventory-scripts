#!/usr/bin/env python3
"""Each player's own names, from ~/.config/pogo/settings.json: their two accounts and the home state.
A key left out keeps the repo owner's value, so a friend's file holds only what's different. Standard library only:
rules.py reads it. POGO_SETTINGS points at another file (a test's).

  python3 settings.py         print the settings in use, and which ones the file set
  python3 settings.py init    write a settings.json with every key, to fill in (never over one that's there)

Keys:
  giver        the account whose Tradeable pile is judged for the taker; it gets the free trade evolutions' XP
  taker        the completionist account: Luckydex, 100% copies, the roster
  storage      each account's storage limit: which one is signed in, read off the Pokémon screen's header
  home_state   the state's names on a city line or a catch place ("California", "CA"). A catch place there counts
               as near (under 100 km) in the trade rules, and /gift --in-state sends only its gifts
  home_tz      the time zone at home ("America/Los_Angeles"). /trade takes any other clock time on the Mac as being on
               a trip. "" (or left out of a file that sets home_state): never on a trip
  gift_wait    accounts that send a gift to a friend tagged WAIT too
  goplus_for   the account the GO Plus+ is paired with
"""
import json, os, sys

PATH = os.path.expanduser(os.environ.get("POGO_SETTINGS") or "~/.config/pogo/settings.json")
DEFAULTS = {
    "giver": "CyrillJan",
    "taker": "HashTagAJay",
    "storage": {"HashTagAJay": 12900, "CyrillJan": 7875},
    "home_state": ["California", "CA"],
    "home_tz": "America/Los_Angeles",
    "gift_wait": ["HashTagAJay"],
    "goplus_for": "CyrillJan",
}
RETIRED = {"gift_city", "whole_state"}  # /gift sends any city since 2026-12-23. An older file may still have these


def load(path=PATH):
    """DEFAULTS with the file's keys over them. A key the file has that DEFAULTS doesn't is an error: a typo"""
    try:
        with open(path) as f:
            mine = json.load(f)
    except FileNotFoundError:
        mine = {}
    except ValueError as e:
        sys.exit(f"{path} isn't JSON: {e}")
    mine = {k: v for k, v in mine.items() if k not in RETIRED}
    unknown = sorted(set(mine) - set(DEFAULTS))
    if unknown:
        sys.exit(f"{path} has keys settings.py doesn't know: {', '.join(unknown)} (known: {', '.join(DEFAULTS)})")
    got = {**DEFAULTS, **mine}
    if "home_state" in mine and "home_tz" not in mine:
        got["home_tz"] = ""  # another state, its time zone not given: the owner's would read as a trip every day
    if got["giver"] == got["taker"]:
        sys.exit(f"{path}: giver and taker are both {got['giver']}")
    if set(got["storage"]) != {got["giver"], got["taker"]}:
        sys.exit(f"{path}: storage needs a limit for {got['giver']} and {got['taker']}, has {sorted(got['storage'])}")
    return got, set(mine)


S, SET = load()
GIVER, TAKER = S["giver"], S["taker"]
TRAINERS = (TAKER, GIVER)


def main():
    if sys.argv[1:] == ["init"]:
        if os.path.exists(PATH):
            sys.exit(f"{PATH} is there already: edit it")
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        with open(PATH, "w") as f:
            json.dump(DEFAULTS, f, indent=2)
        print(f"wrote {PATH}: put your own names in it")
        return
    if sys.argv[1:]:
        sys.exit(__doc__)
    print(f"{PATH}{'' if os.path.exists(PATH) else ' (not there: every value is the default)'}")
    for k, v in S.items():
        print(f"  {k:12} {json.dumps(v)}{'' if k in SET else '  (default)'}")


if __name__ == "__main__":
    main()
