---
name: backlog
description: "The phone backlog: things to check, verify or fix on a phone that can't be done now live as GitHub Issues in the private repo a-jay85/PoGO-inventory-scripts-backlog. Use when a run leaves something that needs a look on a phone, when filing, searching or closing one, and when both phones are free to work it (/backlog)."
last_verified: 2026-12-21
---

# Phone backlog

Issues live in the private repo `a-jay85/PoGO-inventory-scripts-backlog`. This repo is public, and an issue names
trainers, species, CPs and IVs, so none of it goes in this repo's Issues or in a markdown file here.
`backlog.py` (repo root) is the one way in. Its top comment has every command.

## File one

File when something needs a phone but can't be done now: the phone is busy, the user is using it, or a run left a
Pokémon unsure (a read that failed, a by-hand call, a list that ended early).

1. Search first: `python3 backlog.py search "<species or reader>"`. One that's open gets a comment
   (`backlog.py comment <n> "<the new run, what it saw>"`), not a new issue.
2. File: `python3 backlog.py new <phone> <kind> "<title>" "<body>"`.
   - phone: `pixel`, `iphone` or `both`. kind: `verify`, `fix` or `by-hand`.
   - The body's first line is where it came from: the run folder (`skills/cleanup/runs/<stamp>-again-giv`), a
     `/tmp/pogo-watch/<stamp>.log`, a `/tmp/pogo-heal/<stamp>.out` (heal.py files a heal that ended in "stop"),
     or a PR URL of this repo. It cites a `file:line` and says what to look at and what
     goes wrong if nobody does. `new` exits 2 and names the rule it broke otherwise.
   - Title: the Pokémon or the script step, e.g. `Rattata CP457 2/3/2 (HashTagAJay #GIV): size not read`.
3. A fix that needs a phone test while the phone is busy: don't wait for it. Open the PR, put `No phone test: phone busy,
   filed in backlog #<n>` in its body, and file a `fix` issue with the PR URL, the exact `watch.py` command and what
   to look for. The night run tests it from the worktree, then merges and closes the issue. Keep the worktree until then
   (`wt_cleanup.py` skips it while the PR is open).
4. A case that's rare on the phone (a rename, an empty search, a last time zone): before filing "wait until it shows",
   see if a probe can fake it (`.claude/rules/testing.md`, "Fake the rare case with a probe"), and put the probe's
   lines and its `watch.py --prove` command in the issue. Screens the game alone makes (a Party Play encounter, another
   trainer's Lucky Trade) can't be faked: those still wait.
5. Many of one kind from one run (50 species specieswise wasn't sure of): one issue with a checklist.

## Work it

When both phones are free, or the user says to:

1. `python3 backlog.py ready`. Exit 1 means a phone is busy or out of reach: say which, and stop.
   When only a locked Mac is in the way, it lists the Pixel's issues (exit 0): work those, and leave the iPhone's.
2. For each open issue, oldest first, read it and do what it says. Everything goes through the usual rules (CLAUDE.md):
   - verify: look with `peek.py` or the script's own read, then close with what was seen:
     `backlog.py close <n> "<what the phone showed, the run folder>"`.
   - fix: worktree, fix, tests, a `watch.py` phone run, PR, merge, pull. Close with the PR URL.
   - by-hand: the user's call. Read the facts off the phone, put them in a comment, and leave it open for the user.
     Never tag one.
3. Something that can't be settled now gets a comment saying why, and stays open.
