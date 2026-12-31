"""Offline stand-in for pulsard, for rehearsing the studio kit (coordinator test only, never shipped).

Speaks the pulsard JSON-line protocol on a Unix socket for the commands the kit uses: status,
save_project, load_project, load, unload, connect/disconnect (to node "trace"), set, peek. Modules
are placed with the lab's own loader (module/loader/link_image.py, re-implemented loader) and an
output slot is read by running the relocated image on lab::v10 (integration/v10probe) for two
samples (I7 = 0, then 1) with the pad values the kit set. Heap and cycle bookkeeping follow the
TRIAL-NOOP expectations. MOCK_MODE1=HEX8 (v11 probe only) sets the MODE1 modules run with. MOCK_CORRUPT=1 flips bit 0 of every peeked output word; MOCK_NOMOVE=1 leaves
outputs at their local word after connect (negative controls).
A loaded module keeps the data memory it wrote (its private words) from one run to the next, and every `set`
runs it for two samples, as the DSP keeps running while the kit sets pads one by one (D-049, stateful rows).
Cross-DSP wiring (D-052): `connect` from a module output to a module input on another DSP points the input at the
output's sync-block slot. `trace` then runs every loaded module sample by sample (DSPs in ascending order) and
records each traced output word as written in that sample. A reader on another DSP sees the slot words as they were
at the end of the previous sample (one transfer per word clock), so with I7 pairs the mock's lag is 2 samples. This
is the mock's own choice, not a prediction of the card. MOCK_EXTRA adds probe state keys (e.g. UNK=100000).
MOCK_TEAR=1 (D-052 guard): a `set` that changes a value first runs two samples with only the first half new, so a
module reads new, old, new, as reported for driver 57f785d. Without it a set arrives whole, as at the kit pin
f13e583 (pulsar_modules.py:900, pulsar_loader.py:507). Slot addresses come from module/loader/link_image.py with
--driver MOCK_DRIVER (rehearse.py: f13e583 for round 7, 739a2a6 for the earlier kits, as recorded).
Usage: mock_pulsard.py ROOT V10PROBE SOCKET DSP_DIR WORK
"""
import json
import os
import socketserver
import subprocess
import sys
import time

root, probe, sock, dsp_dir, work = sys.argv[1:6]
sys.path.insert(0, os.path.join(root, "integration"))
from g3v10 import Probe  # noqa: E402

PR = Probe(probe)
T0 = time.monotonic()
CORRUPT = os.environ.get("MOCK_CORRUPT") == "1"
TOLERANT = os.environ.get("MOCK_TOLERANT") == "1"  # T3: rows lab::v11 does not run leave outputs unchanged
MODE1 = os.environ.get("MOCK_MODE1")  # with the v11 probe: the MODE1 every module runs with (T2b rehearsal)
EXTRA = os.environ.get("MOCK_EXTRA", "")
BLOCK = (0xC080, 0xC300)  # the sync blocks of all DSPs (module/SYNC-SLOTS.md)
NULL, RET, FIRSTSYNC = 0xC514, 0x8192, 0xC406
state = {"dsps": [{"dsp": d, "modules": 0, "cycles": 0, "budget": 1020, "pm_free": 5600, "dm_free": 6900}
                  for d in range(6)],
         "nodes": {"trace": {"id": "trace", "kind": "trace"}}, "next": 1, "pm": 0x8200, "dm": 0xC520,
         "firstsync": RET, "valslot": 0xD800, "clock": 0, "xb": {}, "trace": {}}


def facts(path):
    p = subprocess.run([sys.executable, "-B", os.path.join(root, "module/writer/read_module.py"), path],
                       capture_output=True, text=True, check=True)
    return json.loads(p.stdout)


def image(n):
    key = json.dumps(n["values"], sort_keys=True)
    if n.get("img_key") == key:
        return n["img"]
    a = [sys.executable, "-B", os.path.join(root, "module/loader/link_image.py"), n["path"], "--dsp", str(n["dsp"]),
         "--pm-base", hex(n["pm"]), "--dm-base", hex(n["dm"]), "--loader", "reimpl",
         "--driver", os.environ.get("MOCK_DRIVER", "739a2a6"), "--work", os.path.join(work, n["id"])]
    os.makedirs(os.path.join(work, n["id"]), exist_ok=True)
    for i, (slot, _) in n["values"].items():
        a += ["--input", "input%s=%#x" % (i, slot)]
    img = json.loads(subprocess.run(a, capture_output=True, text=True, check=True).stdout)
    n["img"], n["img_key"] = img, key
    return img


def run_samples(n, i7s=(0, 1), xb=None):
    img = image(n)
    dm = {}
    pm = int(img["seg_sync"]["base"], 16)
    for j, w in enumerate(img["seg_mod"]["words"]):
        dm[int(img["seg_mod"]["base"], 16) + j] = int(w, 16)
    dm.update(n.setdefault("mem", {}))  # what the module wrote in earlier runs (it stays loaded)
    for i, (slot, v) in n["values"].items():
        if v is None:  # a cross-DSP input: the slot words as the last transfer brought them
            dm[slot], dm[slot + 1] = (xb or state["xb"]).get(slot, 0), (xb or state["xb"]).get(slot + 1, 0)
        else:
            dm[slot], dm[slot + 1] = v, v
    for a, v in n.get("torn", {}).items():
        dm[a + 1] = v
    dm[NULL], dm[NULL + 1] = 0, 0
    for i7 in i7s:
        t = ["pc=%x stop=%x max=200000 I7=%x L7=0 pm:%x=000000000000 region:c000:dfff:rw" % (pm, RET, i7, RET)]
        if MODE1:
            t.append("MODE1=" + MODE1)
        if EXTRA:
            t.append(EXTRA)
        t += ["pm:%x=%s" % (pm + a, w) for a, w in enumerate(img["seg_sync"]["words"])]
        t += ["dm:%x=%x" % (a, v) for a, v in dm.items()]
        head, kv = PR.state("run " + " ".join(t))
        if head["S"] != "ok":
            if TOLERANT:  # T3 rehearsal: a row outside the contract leaves the outputs as they were
                return dm
            raise RuntimeError("module stopped: %s" % head)
        w = {int(k[3:], 16): v for k, v in kv.items() if k.startswith("dm:")}
        n["mem"].update({a: v for a, v in w.items() if dm.get(a) != v})  # only words the module changed
        dm.update(w)
    return dm


def modules():
    return sorted((n for n in state["nodes"].values() if n["kind"] == "module"), key=lambda n: (n["dsp"], n["id"]))


def simulate(count):
    """Run every loaded module `count` samples (D-052 cross-DSP). Returns {trace input: [word per sample]}."""
    rec = {ch: [] for ch in state["trace"]}
    last = {}
    for _ in range(count):
        i7 = state["clock"] & 1
        xb, nxt = dict(state["xb"]), dict(state["xb"])
        for n in modules():
            dm = run_samples(n, (i7,), xb)
            last[n["id"]] = dm
            img = image(n)
            for j in range(len(img["outputs"])):
                a = int(img["outputs"]["_out%d" % j], 16)
                if BLOCK[0] <= a < BLOCK[1]:
                    nxt[a], nxt[a + 1] = dm.get(a, 0), dm.get(a + 1, 0)
        for ch, (nid, out) in state["trace"].items():
            a = int(image(state["nodes"][nid])["outputs"]["_out%d" % out], 16)
            rec[ch].append(last[nid].get(a + i7, 0) & 0xFFFFFFFF)
        state["xb"] = nxt
        state["clock"] += 1
    return rec, last


def handle(req):
    c = req["cmd"]
    d3 = state["dsps"]
    if c == "status":
        return {"board": "mock", "rate": 44100, "dsps": d3, "nodes": [dict(id=k, kind=v["kind"]) for k, v in state["nodes"].items()],
                "wires": [], "values": []}
    if c == "save_project":
        return {"project": {"mock": True}}
    if c == "load_project":
        return {"ids": {}, "errors": []}
    if c == "load":
        path = os.path.join(dsp_dir, os.path.basename(req["file"]))
        f = facts(path)
        nid = "n%d" % state["next"]
        state["next"] += 1
        d = int(req["dsp"])
        n = {"id": nid, "kind": "module", "path": path, "dsp": d, "pm": state["pm"], "dm": state["dm"], "values": {},
             "pmw": f["sections"][0]["size"] // 6, "dmw": f["sections"][1]["size"] // 5, "cyc": f["syncCycles"]}
        state["nodes"][nid] = n
        x = d3[d]
        x["modules"] += 1
        x["cycles"] += n["cyc"]
        x["pm_free"] -= n["pmw"]
        x["dm_free"] -= n["dmw"]
        state["firstsync"] = n["pm"]
        return {"id": nid}
    if c == "unload":
        n = state["nodes"].pop(req["id"])
        x = d3[n["dsp"]]
        x["modules"] -= 1
        x["cycles"] -= n["cyc"]
        x["pm_free"] += n["pmw"]
        x["dm_free"] += n["dmw"]
        state["firstsync"] = RET
        return {}
    if c in ("connect", "disconnect"):
        dst, i = req.get("dst"), int(req["in"])
        if dst != "trace":
            dn = state["nodes"][dst]
            if c == "disconnect":
                dn["values"].pop(str(i), None)
                return {}
            sn, out = state["nodes"][req["src"]], int(req["out"])
            if sn["dsp"] == dn["dsp"]:
                raise RuntimeError("mock: only cross-DSP module wiring")
            sn.setdefault("wired", set()).add(out)
            dn["values"][str(i)] = (int(image(sn)["outputs"]["_out%d" % out], 16), None)
            return {}
        if c == "disconnect":
            state["trace"].pop(i, None)
            return {}
        if os.environ.get("MOCK_NOMOVE") != "1":
            state["nodes"][req["src"]].setdefault("wired", set()).add(int(req["out"]))
            state["trace"][i] = (req["src"], int(req["out"]))
        return {}
    if c == "trace":
        chans = [int(x) for x in req["in"]]
        if req.get("since") is None:  # the card ran during the kit's settle time: so does the mock (16 samples)
            simulate(16)
            return {"from": state["clock"], "to": state["clock"], "data": [None] * len(chans)}
        start = state["clock"]
        rec, _ = simulate(int(os.environ.get("MOCK_TRACE_SAMPLES", "96")))
        import base64
        import struct
        return {"from": start, "to": state["clock"], "data": [
            base64.b64encode(struct.pack("<%dI" % len(rec[ch]), *rec[ch])).decode() if ch in rec else None for ch in chans]}
    if c == "set":
        n = state["nodes"][req["id"]]
        i = int(req["in"])
        slot = n["values"].get(str(i), (None,))[0]
        if slot is None:
            slot = state["valslot"]
            state["valslot"] += 2
        old = n["values"].get(str(i), (None, None))[1]
        n["values"][str(i)] = (slot, int(req["value"]) & 0xFFFFFFFF)
        if os.environ.get("MOCK_TEAR") == "1" and old is not None and old != n["values"][str(i)][1]:
            n["torn"] = {slot: old}
            try:
                run_samples(n)
            except RuntimeError:
                pass
            n.pop("torn")
        try:
            run_samples(n)  # the module keeps running between two sets
        except RuntimeError:
            pass  # a transient pad mix outside the contract: lab::v10/v11 cannot say what the DSP does with it
        return {}
    if c == "peek":
        if "sym" in req:
            if req["sym"] == "wclk":
                return {"words": [{"dsp": req["dsp"], "addr": 0xC400, "value": int((time.monotonic() - T0) * 44100)}]}
            if req["sym"] == "_firstsync":
                return {"words": [{"dsp": req["dsp"], "addr": FIRSTSYNC, "value": state["firstsync"]}]}
            raise RuntimeError("mock: no symbol %s" % req["sym"])
        if "id" in req:
            n = state["nodes"][req["id"]]
            j = int(req.get("index", 0))
            img = image(n)
            slot = int(img["outputs"]["_out%d" % j], 16) if j in n.get("wired", ()) else int(img["seg_mod"]["base"], 16) + 5 + j
            return {"words": [{"dsp": n["dsp"], "addr": slot, "value": 0}]}
        addr, cnt = int(req["addr"]), int(req.get("count", 1))
        mods = [n for n in state["nodes"].values() if n["kind"] == "module" and n["dsp"] == int(req["dsp"])]
        if any(v is None for n in modules() for _, v in n["values"].values()):  # cross-DSP wiring: run them all
            dm = simulate(2)[1].get(mods[-1]["id"], {}) if mods else {}
        else:
            dm = run_samples(mods[-1]) if mods else {}
        return {"words": [{"dsp": int(req["dsp"]), "addr": addr + k,
                           "value": (dm.get(addr + k, 0) ^ (1 if CORRUPT else 0))} for k in range(cnt)]}
    raise RuntimeError("mock: unsupported command %s" % c)


class H(socketserver.StreamRequestHandler):
    def handle(self):
        line = self.rfile.readline()
        if not line:  # a connection closed without a request (the kit's SO_PEERCRED probe): nothing to answer
            return
        try:
            rep = dict(ok=True, **handle(json.loads(line)))
        except Exception as e:  # noqa: BLE001
            rep = {"ok": False, "error": repr(e)}
        self.wfile.write((json.dumps(rep) + "\n").encode())


if os.path.exists(sock):
    os.remove(sock)
with socketserver.UnixStreamServer(sock, H) as srv:
    print("mock pulsard ready", flush=True)
    srv.serve_forever()
