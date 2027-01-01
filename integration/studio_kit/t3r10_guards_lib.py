"""Round 10 request guard (D-055; shared by rehearse.py and t3r10_guards.py): from a studio_kit.py log.jsonl of the
pairs step, list every request the step must not send.

Allowed: status, save_project, peek, trace, load (only the kit's pairs modules, DSP 3), unload, connect, disconnect,
and `set` of the writer's pad 0 (d) to the plan's value. A connect must be writer -> reader on the plan's pad (never
a _w2 pad, never another pad) or reader output 0 -> trace. A disconnect must name the trace or a node the step loaded. Nothing else: no set_many, set_param, load_project, reset,
export, load_device, clock, load_preset, set_gui, and no write to any DSP address (the pin has no such command).
"""
READ_ONLY = {"status", "save_project", "peek", "trace"}
GRAPH = {"load", "unload", "connect", "disconnect", "set"}


def request_problems(events, ex):
    p = ex["pairs"]
    writers = {r["writer"]: r for r in p["runs"]}
    readers = {p["reader_before"], p["reader_after"]}
    node_file, pending, bad = {}, None, []
    for e in events:
        if e.get("kind") == "reply" and e.get("req") == "load" and pending:
            node_file[e["rep"].get("id")] = pending
            pending = None
            continue
        if e.get("kind") != "request":
            continue
        r = e["req"]
        c = r.get("cmd")
        if c in READ_ONLY:
            if c == "peek" and "addr" in r and r.get("dsp") != 3:
                bad.append(("peek of another DSP", r))
            continue
        if c not in GRAPH:
            bad.append(("command not allowed", r))
            continue
        if c == "load":
            if r.get("dsp") != 3 or r.get("file") not in set(writers) | readers:
                bad.append(("load", r))
            pending = r.get("file")
        elif c == "set":
            f = node_file.get(r.get("id"))
            if f not in writers or r.get("in") != p["d_pad"] or r.get("value") != p["d"]:
                bad.append(("set", r))
        elif c == "disconnect":  # review N2: only the trace and nodes this step loaded
            if r.get("dst") != "trace" and r.get("dst") not in node_file:
                bad.append(("disconnect of a node the step did not load", r))
        elif c == "connect":
            src, dst = node_file.get(r.get("src")), r.get("dst")
            if src in writers:
                names = ex["modules"][src]["out_pad_names"]
                out = r.get("out")
                if node_file.get(dst) not in readers or out != writers[src]["out_pad"] or \
                        not isinstance(out, int) or names[out].endswith("_w2") or r.get("in") != 0:
                    bad.append(("connect", r))
            elif src in readers:
                if dst != "trace" or r.get("out") != 0:
                    bad.append(("connect", r))
            else:
                bad.append(("connect from an unknown node", r))
    return bad
