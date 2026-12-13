#!/usr/bin/env python3
"""Put HashTagAJay's missing-lucky list into CyrillJan's saved search Luckydex. Android only for now.

  POGO_PHONE=android python3 luckydex.py         CyrillJan signed in on the Pixel
  POGO_PHONE=android python3 luckydex.py check   only step 5: changes nothing

The search is the newest lucky /dex run of HashTagAJay (dex.latest) + SAFE, the terms that keep the Pokémon that
matter out of a trade. ../shared/favorites.py puts it on the phone: typed, saved from Recent, the old Luckydex
removed, the new one renamed, then run to check it finds the same.
Log in runs/<time>-luckydex/.

Run dex.py lucky on HashTagAJay first if its list is old. It stops if the list needs more than one search. A favorite
still named '369,377...' from a run that stopped early is removed at the start of the next run. About a minute a run.
"""
import os, sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import ui
import base
from base import Stop, log
import home, session
import dex
import favorites

from rules import GIVER, TAKER
OWNER, SOURCE = GIVER, TAKER  # the shortcut is OWNER's, the list SOURCE's Lucky page
NAME = "Luckydex"
from rules import NEVER_TRADE as SAFE


def script(only_check=False):
    who = home.trainer()
    if who != OWNER:
        raise Stop(f"signed in as {who}: the {NAME} shortcut is {OWNER}'s")
    missing, run = dex.latest("lucky", SOURCE)
    if not missing:
        raise Stop(f"no lucky /dex run of {SOURCE} yet: dex.py lucky on {SOURCE}")
    lists = dex.searches(missing)
    if len(lists) != 1:
        raise Stop(f"{SOURCE}'s list needs {len(lists)} searches: one saved search holds only one")
    q = lists[0] + SAFE
    log(f"{SOURCE}'s list from {os.path.basename(run)}: {len(missing)} Pokémon, {len(q)} characters\n  {q}")
    home.start()
    n = favorites.put(NAME, lists[0], SAFE, only_check)
    if only_check:
        print(f"\n{NAME} on {OWNER} holds {SOURCE}'s newest list ({os.path.basename(run)}): finds {n}")
        return
    log(f"done: {NAME} = {SOURCE}'s missing luckies + the safe terms, finds {n}")
    print(f"\n{NAME} on {OWNER}: {len(missing)} Pokémon from {os.path.basename(run)}, finds {n} now\n{q}")


def main():
    if not ui.ANDROID:
        sys.exit("Android only for now: POGO_PHONE=android")
    base.new_run_dir(os.path.join(HERE, "runs"), suffix="luckydex")
    session.main(script, sys.argv[1:] == ["check"])


if __name__ == "__main__":
    main()
