---
paths:
  - "**/*.py"
  - "*.py"
  - "tests/**"
---
# Tests and the merge gate

## What the merge gate asks for

`merge_gate.py` (repo root, a hook in `.claude/settings.json`) checks every `gh pr merge` of this repo first, and blocks it with what to do. It runs every test below on the PR head. A PR that changes a `.py` under `skills/`, or `pogo.py`, `heal.py` or `watch.py`, needs a `watch.py` phone run, ended with exit 0, of the files as they are at the PR head. If one can't be done, a body line `No phone test: <why>`. Such a PR also needs a body line `Siblings: <what was checked, what it found>`. The gate lists the changed functions, their callers, and phone or account branches where only one side changed. It also lists the PR's changed lines that the phone run never reached. If most of them never ran, it blocks until the body has a line `Unreached: <why they can't be reached>`. A PR that changes a `.py` under `skills/` and talks about speed in its title or body ("faster", "fewer", "2.0 s -> 1.2 s") needs a body line `Speed elsewhere: <which other scripts got the same win, or why none can>`. The gate lists functions of the same name in other skills, which are likely copies. A PR that adds a function to a `.py` under `skills/` (outside `skills/shared/`) that looks like one `skills/shared/` already has (a name word in common, like `trainer_tabs` and `ui.banner_tabs`, or rare words in both comments, like "GPS banner") needs a body line `Shared checked: <for each new function: the look-alike and why it isn't a fit, or that it moved to shared>`. The gate lists each new function and its look-alikes. One that calls its look-alike passes. With no look-alikes, no line is needed. `python3 merge_gate.py <n>` runs the same checks by hand.

## A phone test stops once the fix has proved itself

A phone test runs only until the fix has shown it works (the user, 2026-12-03: the /gift X fix worked on the first two time zones, and the test still went on through every zone). Before the run, decide what the screen shows when the fix's action did its job, and how many times in a row is enough (2 for a tap, more for a flaky one). Right after the action, the code reads the screen fresh and calls `base.proof("<name>", ok)`. A log line that only says the code ran is no proof. Then run it with `watch.py --prove <name>:<n> python3 <script> ...`. It stops the run cleanly after n oks, or at the first FAIL. The merge gate takes a `--prove` run with its oks and no FAIL as the phone test, and nothing else from a `--prove` run. A fix that only runs late in a run (its end, the last pass) gets a probe that skips straight to it, never a whole run with `--prove` (the user, 2026-12-06: a /gift dry run for a fix to its last step). A `proof` call stays in the code after the PR. It logs nothing outside a `--prove` run for its name (watch.py sets `POGO_PROVE`), so other run logs have no PROOF lines (the user, 2026-12-06).

Never use a whole long run (a full `raidteam.py count`, a whole `/gift`) as a phone test, in a turn or in a backlog issue's command (the user, 2026-12-10: the third time it happened). Any test over about 5 minutes needs a probe: load a saved state, mark all but a few items done, and call the changed step. A 55-minute raidteam count proved what a 90-second probe did.

## Fake the rare case with a probe

Some code only runs on a rare screen or read: a friend 1-2 points from a level-up (a rename), a friend search that comes up empty, the last time zone. Don't wait days for it, and don't leave it as "not reached" in a backlog issue. Write a probe: a few lines, in the worktree's script folder, that import the script, swap one function or constant for a fake, and call `main()`. The script's own args still work after it, so a probe runs through `watch.py` like the script:

    python3 <worktree>/watch.py --prove flick-top:3 python3 <worktree>/skills/gift/probe_nick.py --dry-run --limit 4

What to fake:

- The read that picks the branch, never the tap or the screen read the fix depends on. `gift.meter = lambda: 2` makes every friend 2 points from a level-up, so the rename and the flick after it run. A fake tap proves nothing.
- A threshold or limit: `gift.ZONES_MIN = 0` walks every time zone with few friends (#772).
- A row the screen shows: wrap the lookup and drop that row for the first N looks, so the empty-search retry runs. Wrap the method on the class (`trade.Phone.find`), since the script calls it there.
- Something the script checks before a step, so it runs where the real thing isn't (any gym in place of one we defend).

Rules:

- A module name swapped this way (`gift.meter = ...`) reaches every caller inside the script, since they look it up when they run. A name another module imported with `from x import y` keeps the real one: fake it there too.
- `--dry-run` with a fake when the step would send, rename or spend something. Say what the fake does to real items before the run.
- Check what else calls the faked function (`grep -n "meter()" <file>`), and say in the PR body what the fake skipped (`meter()`'s own hearts read, here).
- A probe is never committed. Name it `probe_<what>.py`, delete it before `python3 codemap.py` (or it lands in the maps), and put it in the PR body: its lines, and that the run used it. The merge gate takes its `watch.py` run, since the probe runs the head's copy of the script.
- A backlog issue for a rare case gives the probe's lines and the `watch.py --prove` command, so the night run can test it at once.

## Which test after which change

`python3 tests/readers.py` pins what every text reader says today (search-bar checks, result counts, name matchers), from OCR text alone. Run it after any change to one. It must say "all ... the same". If an answer changed on purpose, run `--record` and say which answers changed in the PR body.

`python3 replay.py '<reader call on texts>'` runs a reader over every png the runs kept (the main checkout's `runs/`, local only), with each png's own phone. After a fix to a reader's misread: `--save before` on the old code, `--diff before` on the new, and a `Replay:` line in the PR body with what changed. Its top comment has the flags.

`python3 tests/layout.py` pins how the scripts find each other and their files: each script's names, the one shared copy of `run.py` (its run folder), where every run folder goes, and that every path and `module.name` the code uses exists. Run it after moving or renaming a file, or moving code between files. It must say "all ... the same". Same `--record` rule.

`python3 tests/lints.py` pins six bad patterns that came back after fixes, from the code alone: a typed search that ends in a thin letter (`#IVC&xxl` reads back as `#IVC&xx`), a label lookup used with no None check (`tap_text(label(...))`), hand-rolled wait loops per function (use `base.settle` or `base.wait_for`), hand-rolled "two reads in a row agree" loops (use `base.steady`), raw adb taps, and a button word compared exactly (`ui.norm(t[4]) == "CANCEL"`: use `ui.is_word`). A new one fails with its file:line and what to do instead. Run it after any change under `skills/`. It must say "all ... the same". Same `--record` rule.

`python3 tests/heal.py` checks `pogo.py`'s healing with a made-up failing step and a stand-in Claude. Run it after any change to `heal.py` or `pogo.py`.

`python3 tests/timer.py` checks `skills/shared/timer.py`'s tick with a stand-in `adb` and made-up jobs: a phone out of reach turns its timers off. Run it after any change to `timer.py`. It must say "all timer cases right".

`python3 tests/backlog.py` checks `backlog.py ready` with made-up phones (a locked Mac holds back only the iPhone). Run it after any change to `backlog.py`. It must say "all backlog cases right".

`python3 tests/gate.py` checks `merge_gate.py` with a made-up repo and PR, a stand-in `gh` and made-up phone runs. Run it after any change to `merge_gate.py`, `watch.py` or `linetrace/sitecustomize.py`. It must say "all gate cases right".

`python3 tests/verdicts.py` pins the final tag `verdict.py` gives made-up Pokémon. `python3 tests/taggers.py` runs the bulk taggers' searches (`tradeable.py tag`, `cleantrades.py`) over made-up Pokémon and checks they tag what `verdict.py` says. Run both after any change to a rule or a tag search.

`python3 tests/codemap.py` checks both code maps match the code. Run it after any change to a `.py` under `skills/` or the repo root. It must say "all code maps the same". Out of date: `python3 codemap.py`, then commit both maps.

`python3 tests/lockgate.py` checks `lock_gate.py` (the Stop hook that keeps Claude from leaving a phone open) with a stand-in `adb`, `pgrep` and `ps`. Run it after any change to `lock_gate.py`. It must say "all lock gate cases right".

`python3 tests/hundred.py` checks `dex.hundred_useful` (which forms a new 100% copy would help) on a made-up evolution tree. Run it after any change to it. It must say "all hundred cases right".

`python3 tests/counts.py` checks `tagsheet.group_hits` and `hits_again` (which families a count search finds) on made-up storages. Run it after any change to them. It must say "all counts right".

`python3 tests/raidlists.py` checks `skills/roster/dialgadex.py` with made-up lists: a broken pull never replaces a good one. Run it after any change to it. It must say "all dialgadex cases right".

`skills/cleanup/savedsearches.py` reads the saved searches off the Pixel and checks they hold the terms in `rules.SAVED`. Run it after changing one on the phone.
