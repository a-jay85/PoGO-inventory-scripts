#!/usr/bin/env python3
"""One phone for /trade, run as its own process: trade.py starts one for the iPhone and one for the Android phone.
ui.py and android.py keep one phone's state in module globals, so each phone gets a process of its own.

  POGO_PHONE=android python3 phone.py <name>     (or no POGO_PHONE for the iPhone)

Reads one JSON request a line on stdin, answers one JSON line on stdout:
  {"op": "look"}                    -> {"path", "bounds", "texts": [[x, y, w, h, text], ...]}
  {"op": "count"}                   the picker's 'Q (7)' count off a new 3x look -> {"n": number or None}
  {"op": "tap", "fx", "fy"}         a tap at window fractions (iPhone: iPhone Mirroring brought forward first)
  {"op": "type", "text"}            {"op": "key", "name"}
                                    these three -> {"stale": "..."} if the screen changed during a pause: nothing was
                                    sent, look again
  {"op": "missed", "what"}          the last tap did nothing: save the pictures around it (base.tap_missed)
  {"op": "search", "q"}             type q into the open search panel's bar -> {"ok"}: the bar reads q
  {"op": "who"}                     -> {"who"}: the trainer signed in, off the profile (ends on its ME tab)
  {"op": "switch", "to"}            Pixel only: sign in as that trainer (account.switch) -> {"who"}
  {"op": "leftovers", "who", "found", "shortcuts"}  tag everything in PvpC1 and PvpC2 PvpC, then found's own tags on
                                    (leftover.tag_found), from the map -> {"n": {saved search or tag: how many}}.
                                    Ends on the profile's ME tab. "shortcuts" false: only found's
  {"op": "warm", "who"}             load the rule book before the first Leftovers is judged. No taps
  {"op": "appraise", "who", "texts", "far"}  the appraisal is opening over a picked Pokémon whose screen read texts:
                                    its bars, and what to do with it (leftover.judge's answer)
  {"op": "restart"}                 force-close Pokémon GO and open it again (doesn't wait for it to load;
                                    Android: waits until it's in front)
  {"op": "start", "run_dir"}        open Pokémon GO if it isn't, and wait until it's loaded -> {"screen"}
  {"op": "step", "texts"}           one sure step out of a screen as the game loads (home.safe_step: a box popups.py
                                    knows, an egg hatching; never Back) -> {"stepped": True or False}
  {"op": "unstick", "texts", "backs"}  one step out of a screen nobody knows (Android: Back; iPhone: reopen the game)
  {"op": "ready"}                   wake and unlock the Pixel, or open iPhone Mirroring (trade.py look: a run's end
                                    closed them). "close" undoes it only if the phone wasn't up before
  {"op": "close"}                   the run's end: lock the Pixel, or quit iPhone Mirroring (if "start"/"ready" opened it)
Errors come back as {"error": "..."}.
"""
import json, os, random, sys, time, traceback

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
import ui
import base
import home, search, session, popups, rules, savedsearch, leftover

popups.HANDS_OFF.update({"trade box", "manage favorite"})  # trade.py handles these itself (an expired trade: a new round)

NAME = sys.argv[1]
ui.CAP = f"/tmp/trade_{NAME}.png"  # each phone its own capture: with one shared file a phone could read the other's
last = None  # the latest look's bounds: taps are placed in it


def look():
    global last
    t0 = time.time()
    path, bounds = ui.capture()
    last = bounds
    t1 = time.time()
    texts = [list(t) for t in ui.ocr(path)]
    return {"path": path, "bounds": bounds, "texts": texts, "cap": round(t1 - t0, 2), "ocr": round(time.time() - t1, 2)}


def tap(fx, fy):
    base.front(planned=True)  # iPhone: a click while another app is in front only brings the window forward, and is lost
    # (front() before the capture below, as before. trade.py spaces its own taps: no tap gap here, and none counted)
    base.click(fx, fy, last or ui.capture()[1], bring_front=False, spaced=False, counted=False)


def stale_guard(act, *args):
    """act, unless a pause for the user changed the screen under it. trade.py looks again, so the run goes on"""
    try:
        act(*args)
    except base.Lost as e:
        base.log(f"not sent: {e}")
        return {"stale": str(e)}
    return {}


def ready():
    """the phone ready to be seen. One that was up already is left up at the end"""
    if ui.ANDROID:
        session.adb_ok()
        was_up = session.awake() and not session.locked()
    else:
        was_up = session.mirroring_running()
    session.ready()
    if was_up:
        session.opened = False  # close() leaves it alone


def restart():
    if ui.ANDROID:
        home.android_restart(why="trade.py asked")  # (back once the game is in front: trade.loaded waits for the load)
        return
    # iPhone, through iPhone Mirroring's own shortcuts: cmd+2 the App Switcher, cmd+1 the home screen
    base.key("2", cmd=True)
    time.sleep(2)
    bounds = ui.capture()[1]
    x1, y1 = base.to_points(0.5, 0.6, bounds)  # Pokémon GO's card, in the middle: swipe it off the top
    x2, y2 = base.to_points(0.5, 0.05, bounds)
    base.front()
    ui.sh(ui.HELPER, "drag", f"{x1:.1f}", f"{y1:.1f}", f"{x2:.1f}", f"{y2:.1f}", "250")
    time.sleep(1.5)
    home.iphone_open()


def leftovers(who, found, shortcuts):
    """the tags /trade's Leftovers need, from the map at the run's end: with shortcuts everything in PvpC1 and PvpC2 (the
    user, 2026-12-22), and the ones judged in a trade -> {saved search or tag: how many}"""
    home.start()
    search.to_search_list()
    out = savedsearch.tag_shortcuts(rules.PVPC_SHORTCUTS, must=True) if shortcuts else {}
    out.update(leftover.tag_found(found))
    home.trainer(fast=False, close=False)  # out of the storage, to a screen trade.py's to_friend knows
    return out


def appraise(who, texts, far):
    """the bars of the appraisal opening on the screen, two reads that agree, then leftover.judge"""
    reads = []

    def read():
        now = look()
        reads.append(ui.bars(now["path"], now["texts"]))
        return reads[-1]

    base.settle(read, lambda r: r[0] is not None and len(reads) > 1 and reads[-2][0] == r[0], timeout=8, gap=0.2)
    if reads[-1][0] is None or len(reads) < 2 or reads[-2][0] != reads[-1][0]:
        base.keep_capture("trade-bars")
        return {"trade": False, "tag": None, "why": f"bars not read: {reads[-1][1]}", "bars": False}
    return {**leftover.judge(who, texts, *reads[-1], far), "bars": True}


def main():
    proto = sys.stdout
    sys.stdout = sys.stderr  # run.log() prints: keep it off the answer line
    ui.ensure_helper()
    for line in sys.stdin:
        req = json.loads(line)
        out = {}
        try:
            op = req["op"]
            if op in ("start", "who", "switch"):  # no trade is live yet: a trade box up now is left from an earlier
                # run (a stopped one's lobby that expired: 2026-11-16 in start, 2026-12-08 in who, which left that
                # lobby) and gets its OK like in any script
                popups.HANDS_OFF.discard("trade box")
            else:
                popups.HANDS_OFF.add("trade box")
            if op == "look":
                out = look()
            elif op == "count":
                out = {"n": search.count_read(ui.ocr(ui.sharp()))[0]}
            elif op == "tap":
                out = stale_guard(tap, req["fx"], req["fy"])
            elif op == "missed":
                base.tap_missed(f"{req['what']} {NAME}")
            elif op == "type":
                out = stale_guard(base.type_text, req["text"])
            elif op == "key":
                out = stale_guard(base.key, req["name"])
            elif op == "search":  # (iPhone: typed key by key; Android: adb types it)
                try:
                    out = {"ok": search.type_into_panel(req["q"], last or ui.capture()[1])}
                except base.Lost as e:  # a pause changed the screen: same as a search that came out wrong
                    base.log(f"not sent: {e}")
                    out = {"ok": False}
            elif op in ("nudge", "reopen"):  # blank results: see search.nudge_bar. nudge: the bar is focused already
                try:
                    out = {"ok": search.nudge_bar(req["q"]) if op == "nudge"
                           else search.reopen_and_nudge(req["q"], last or ui.capture()[1])}
                except base.Lost as e:
                    base.log(f"not sent: {e}")
                    out = {"ok": False}
            elif op == "who":
                out = {"who": home.trainer(fast=False, close=False)}  # (the profile, from the map: the storage's bar
                # is left alone. Left open on ME: to_friend taps FRIENDS next, not the profile picture again)
            elif op == "switch":
                import account  # (here: only a run whose phones share one account needs it)
                out = {"who": account.switch(req["to"])}
            elif op == "leftovers":
                out = {"n": leftovers(req["who"], req["found"], req["shortcuts"])}
            elif op == "warm":
                if missing := leftover.warm(req["who"]):
                    raise base.Stop(f"can't judge Leftovers: {missing}")
            elif op == "appraise":
                out = appraise(req["who"], [tuple(t) for t in req["texts"]], req["far"])
            elif op == "ready":
                ready()
            elif op == "restart":
                try:
                    restart()
                except base.Lost:  # a pause changed the screen, and a restart doesn't care what's on it: go again
                    restart()
            elif op == "reconnect":  # iPhone Mirroring lost the iPhone mid-run: quit it and open it again
                session.quit_mirroring()
                time.sleep(2.0)
                session.connect()
            elif op == "start":
                base.new_run_dir(None, req["run_dir"])  # its log lines and captures go with trade.py's
                out = {"screen": home.start(storage=False)}
            elif op == "step":  # (ui.CAP: the latest look's capture)
                out = {"stepped": bool(home.safe_step(req["texts"], ui.CAP, last or ui.capture()[1],
                                                      leave_pages=False))}
            elif op == "unstick":
                home.backs = req["backs"]  # each trip to the friend page gets its own allowance
                home.reopened = req["backs"] > 0  # iPhone: one reopen a trip too
                home.unstick(req["texts"])
            elif op == "close":
                if session.opened:
                    session.close()
                elif ui.ANDROID and ui.android.restore():  # left up, but the run dimmed it: brightness back
                    base.log("put the phone's brightness back")
            else:
                out = {"error": f"unknown op {op}"}
        except (ui.Refused, base.Stop) as e:
            out = {"error": str(e)}
        except Exception:
            out = {"error": traceback.format_exc()}
        print(json.dumps(out), file=proto, flush=True)


if __name__ == "__main__":
    main()
