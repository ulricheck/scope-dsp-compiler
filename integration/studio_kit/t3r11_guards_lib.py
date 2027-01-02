"""Round 11 request guard (D-055 M2; shared by rehearse.py and t3r11_guards.py): from a studio_kit.py log.jsonl of the
m2 step, list every request the step must not have sent.

Allowed: status, save_project; peek of DSP 3 DM 0xC40D (count 1) and peeks by symbol (wclk, _firstsync); load of the
plan's modules on DSP 3 only; unload of a node the step loaded; and poke exactly {"cmd": "poke", "dsp": 3,
"addr": 0xC40D, "value": 0} (plain ints). Nothing else: no connect, disconnect, set, set_many, set_param,
load_project, reset, export, load_device, clock, load_preset, set_gui, trace, and no peek by address of another DSP or
word. A "refused" event (the kit's own pre-send guard) is not a request: it was never sent.
"""
POKE = {"cmd": "poke", "dsp": 3, "addr": 0xC40D, "value": 0}
SYMS = {"wclk", "_firstsync"}


def poke_ok(r):
    return set(r) == set(POKE) and all(type(r[k]) is type(v) and r[k] == v for k, v in POKE.items())


def request_problems(events, ex):
    mods = {s["module"] for s in ex["m2"]["states"] if s["module"]}
    loaded, pending, bad = set(), None, []
    for e in events:
        if e.get("kind") == "reply" and e.get("req") == "load" and pending:
            if e["rep"].get("id"):
                loaded.add(e["rep"]["id"])
            pending = None
            continue
        if e.get("kind") != "request":
            continue
        r = e["req"]
        c = r.get("cmd")
        if c in ("status", "save_project"):
            continue
        if c == "peek":
            if "sym" in r:
                if r["sym"] not in SYMS or set(r) != {"cmd", "dsp", "sym"}:
                    bad.append(("peek", r))
            elif r != {"cmd": "peek", "dsp": 3, "addr": 0xC40D, "count": 1}:
                bad.append(("peek of another word", r))
            continue
        if c == "poke":
            if not poke_ok(r):
                bad.append(("poke", r))
        elif c == "load":
            if r.get("dsp") != 3 or type(r.get("dsp")) is not int or r.get("file") not in mods:
                bad.append(("load", r))
            pending = r.get("file")
        elif c == "unload":
            if r.get("id") not in loaded:
                bad.append(("unload of a node the step did not load", r))
        else:
            bad.append(("command not allowed", r))
    return bad
