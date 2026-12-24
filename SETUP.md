# Setting up on your own Mac and phone

For a friend who wants to run these scripts.

## The quick way: one command

Open Terminal and paste:

    curl -fsSL https://raw.githubusercontent.com/a-jay85/PoGO-inventory-scripts/main/setup.sh | bash

It installs everything below (it asks for your Mac password once, for Homebrew), puts the scripts in `~/PoGO-inventory-scripts`, asks for your trainer names, home state and phone, and helps you connect the phone. At the end it runs `pogo.py doctor`, which says what's still missing. Run it again any time: it skips what's done, and never writes over your files.

If the questions don't take your typing, download it first and run it: `curl -fsSLO https://raw.githubusercontent.com/a-jay85/PoGO-inventory-scripts/main/setup.sh && bash setup.sh`.

## The same, by hand

Do each part once. Then run `python3 pogo.py doctor`: it checks everything below without tapping the phone, and says the fix for anything still missing.

## 1. The Mac

The scripts run on a Mac only. They read the phone's screen with macOS's own text reader.

1. Install Homebrew, from https://brew.sh.
2. Install Python 3.10 or newer, and Pillow (the one Python package the scripts need). Homebrew already put in Apple's build tools:

       brew install python pillow

3. Get the scripts:

       git clone https://github.com/a-jay85/PoGO-inventory-scripts.git ~/PoGO-inventory-scripts
       cd ~/PoGO-inventory-scripts

4. Download the game data (the game's own Pokémon list and the PvP rankings). Run it again after a big game update:

       python3 skills/shared/gamedata.py update

Optional:

- `brew install deno` lets the scripts rank Dynamax Pokémon for Max Battles.
- Claude Code (the `claude` command) lets `pogo.py` fix a step that stops by itself. Without it, run steps with `--no-heal`.

## 2. Your names

The scripts are set up for the repo owner's two accounts. Put in your own:

    python3 skills/shared/settings.py init

Then open `~/.config/pogo/settings.json` and change each value (`python3 skills/shared/setup.py` asks for them instead). `python3 skills/shared/settings.py` says what each key means and which ones you set.

To switch accounts on an Android phone (`pogo.py account`), also write `~/.config/pogo/accounts.json`. It says which Google account is which trainer:

    {"YourMainTrainer": "you@gmail.com", "YourSecondTrainer": "other@gmail.com"}

## 3. The phone

### Android (any size)

1. Install adb, the tool that talks to the phone over USB:

       brew install --cask android-platform-tools

2. On the phone, turn on USB debugging: Settings > About phone, tap Build number 7 times. Then Settings > System > Developer options > USB debugging.
3. Plug the phone into the Mac. Unlock it and tap Allow on "Allow USB debugging?".
4. So the scripts can unlock the phone, save its PIN (digits only):

       echo 1234 > ~/.config/pogo/android-pin
       chmod 600 ~/.config/pogo/android-pin

5. Run every script with `POGO_PHONE=android` in front:

       POGO_PHONE=android python3 pogo.py doctor

### iPhone

1. The Mac needs macOS 15 or newer. Open iPhone Mirroring once and set it up.
2. In System Settings > Privacy & Security, allow your terminal app under Screen Recording and Accessibility.
3. Run scripts with nothing in front: `python3 pogo.py doctor`.

The iPhone run pauses when you touch the Mac's keyboard or mouse, and goes on after 5 seconds.

## 4. The game

- The game must be in English. The scripts find buttons by their English words. Set it in the game's settings, or put English first in the phone's languages.
- The scripts work on any phone size. They were built on a Pixel 4 XL, and tested at other sizes on it.
- Each script starts from any screen, and closes the phone at the end.

## 5. Check and run

    POGO_PHONE=android python3 pogo.py doctor    # or without POGO_PHONE for the iPhone
    python3 pogo.py list                         # every step

When doctor ends with "ready", try one small step first, like `POGO_PHONE=android python3 pogo.py pvpc --limit 1`. [README.md](README.md) explains each step.
