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
Round 8 (D-053): the modules of one DSP run in load order (pulsard's host list = sync chain order), each sample, and
each starts from the MODE1 the module before it left (the v17 probe reports MODE1 after a run), from MOCK_MODE1 at the
start of every sample. `peek` on a DSP with more than one module runs them all. MOCK_LEAK=1 (negative control):
after a module that sets RND32 (a BIT SET MODE1 word), the next module starts with RND32 set, as if the module had
not restored MODE1.
MOCK_REORDER=1 (review N2 control): every load sets _firstsync, as if pulsard put the new module first.
MOCK_SLOW=SECONDS (review S1 rehearsal): load and unload reply that much later (the DSP work is already done).
MOCK_VSLOTS=1 (round 8): the lab loader links every module on its own, so modules loaded together on one DSP would
get the same slot addresses. The mock then hands each output wired to `trace` its own slot of the DSP's block
(lowest free even word from base + 4, freed on unload), reports that address, and maps a peek of it back to the
module's own output word.
Round 9 (async_in): an async_in pad (seg_desc type & 0xC000 == 0) gets a 1-word value, as the pin's set_in_pad gives
it (fork f13e583 pulsar_modules.py:896-902); the word after it holds the value's complement, so an I7 read of it would
show. MOCK_RING=1: every simulated sample of a traced output goes into a ring (at most 0x7000 samples, as pulsard's
RECORD_MAX), `trace` with `since` returns the ring from there, and a `set` runs every loaded module one sample before
the write and 3 after it (the DSP runs while the kit sets pads one after the other), so a trace sees the words the kit set. MOCK_TEAR_ASYNC=1 (negative
control): a `set` that changes an async_in word first runs one sample with the low half new and the high half old.
MOCK_DROP=N (negative control): every Nth `set` of an async_in pad is answered but not written (a lost message).
A peek of DM 0xC40D (round 9 M1, D-055) returns a plausible _tcount: the lowest of -(140 + DSP cycles + 0..8) over
all its peeks, a negative high-water mark that never goes back (no test judges it).
Round 10 (output pairs, MOCK_DMALLOC=1): each module gets its own DM range after the modules already on its DSP (as
the pin's first fit), and a same-DSP wire links the reader's input to the writer's own local output word
(seg_mod + 5 + pad, no slot; only outputs wired to the trace are linked into slots): in every sample the reader reads the writer's words as the
writer left them, this sample if it ran before, the sample before if it runs after (the chain runs in load order).
So a reader before a multi-output writer sees its neighbours' words with the default layout and its own 2-sample-old
word with pairs, from the modules' own code. A `peek` of {id, pad: in} gives the address the input points at.
MOCK_PAIRS_BREAK=1 (negative control): a wired same-DSP input reads the writer's I7 = 0 word in both samples.
MOCK_PREMISE_BREAK=1 (review S1): a `peek` of {id, pad: in} gives the null word, so the wiring premise fails;
MOCK_REFUSE_UNLOAD=FILE: every unload of a module loaded from FILE is refused, so DSP 3 never gets back to baseline.
Timing (round 9 review NIT-2): a `set` in the mock takes effect after one simulated sample; on the card round 9 saw a
set word first 81 to 130 samples after the trace position read after the reply. Nothing judges the mock's timing.
MOCK_COALESCE=1 (review S1): a `set` of an async_in pad that already has a value is answered and held in a queue, as
the pin's fifo_send posts a word and returns (pulsar_loader.py:451-467); a second such `set` in a row is applied
together with the held one in the same sample, and any other request applies a held one first. Sets sent back to back
thus reach the module two at a time; a set followed by another request (the paced phase's trace reads) arrives alone.
Round 11 (M2, MOCK_POKE=1): `status` offers "poke": [0xC40D] and `poke` clears a DSP's _tcount, refusing any other
address or value and any DSP outside 0-5, as the pin's Graph.poke (fork 53ea7cdb). _tcount is then the lowest of
-(140 + MOCK_TICKS x (the DSP's header cycles + MOCK_BSET_EXTRA per BIT SET MODE1 word of its modules) + 0..8) over the
states since its last clear: each load and unload first marks the state that ends, and a peek marks the current one.
So after a clear the word moves towards 0 only if a longer state ran since the last clear. MOCK_LOST_CLEAR=N: every Nth
poke is answered but not applied (a clear the DSP's own store overwrote; N = 1: every one). MOCK_TC_JITTER=N: the jitter is
0..N ticks (default 8; 0 makes a run's retries, and so its duration, the same every time). MOCK_NOPOKE=1 (negative
control): no "poke" in `status` and `poke` is an unknown command, as at f13e583. Nothing judges the values.
Usage: mock_pulsard.py ROOT V10PROBE SOCKET DSP_DIR WORK
"""
import json
import os
import random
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
         "firstsync": RET, "valslot": 0xD800, "clock": 0, "xb": {}, "trace": {}, "vmap": {}}
VSLOTS = os.environ.get("MOCK_VSLOTS") == "1"
RING = os.environ.get("MOCK_RING") == "1"
DMALLOC = os.environ.get("MOCK_DMALLOC") == "1"  # round 10: see the docstring
PAIRS_BREAK = os.environ.get("MOCK_PAIRS_BREAK") == "1"
M1_RNG = random.Random(55)  # the _tcount jitter (round 9 M1): seeded, reproducible
POKE = os.environ.get("MOCK_POKE") == "1" and os.environ.get("MOCK_NOPOKE") != "1"  # round 11
TICKS = float(os.environ.get("MOCK_TICKS", "1"))
BSET_EXTRA = float(os.environ.get("MOCK_BSET_EXTRA", "0"))
LOST_CLEAR = int(os.environ.get("MOCK_LOST_CLEAR", "0") or 0)
TC_JITTER = int(os.environ.get("MOCK_TC_JITTER", "8"))  # _tcount jitter 0..N ticks (0: a fixed value per state)
state["pokes"] = 0
RECORD_MAX = 0x7000
state["ring"], state["async_sets"] = [], 0


def is_async(n, i):
    t = n.get("ptypes", [])
    return int(i) < len(t) and int(t[int(i)], 16) & 0xC000 == 0


def vslot(n, j):
    """MOCK_VSLOTS: the block slot the mock gives output j of node n (allocated once, while it stays loaded)."""
    vo = n.setdefault("vout", {})
    if j not in vo:
        base = 0xC080 + 0x40 * n["dsp"] + 4
        a = base
        while (n["dsp"], a) in state["vmap"]:
            a += 2
        state["vmap"][(n["dsp"], a)] = (n["id"], int(image(n)["outputs"]["_out%d" % j], 16))
        vo[j] = a
    return vo[j]


def facts(path):
    p = subprocess.run([sys.executable, "-B", os.path.join(root, "module/writer/read_module.py"), path],
                       capture_output=True, text=True, check=True)
    return json.loads(p.stdout)


def image(n):
    shared = ["--shared-outputs", ",".join(str(j) for j in sorted(n.get("wired", ()))) or "none"] if DMALLOC else []
    key = json.dumps([n["values"], shared], sort_keys=True)
    if n.get("img_key") == key:
        return n["img"]
    a = [sys.executable, "-B", os.path.join(root, "module/loader/link_image.py"), n["path"], "--dsp", str(n["dsp"]),
         "--pm-base", hex(n["pm"]), "--dm-base", hex(n["dm"]), "--loader", "reimpl",
         "--driver", os.environ.get("MOCK_DRIVER", "739a2a6"), "--work", os.path.join(work, n["id"]), *shared]
    os.makedirs(os.path.join(work, n["id"]), exist_ok=True)
    for i, (slot, _) in n["values"].items():
        a += ["--input", "input%s=%#x" % (i, slot)]
    img = json.loads(subprocess.run(a, capture_output=True, text=True, check=True).stdout)
    n["img"], n["img_key"] = img, key
    return img


def run_samples(n, i7s=(0, 1), xb=None, mode1=None):
    img = image(n)
    m1 = ("%08x" % mode1) if mode1 is not None else MODE1
    dm = {}
    pm = int(img["seg_sync"]["base"], 16)
    for j, w in enumerate(img["seg_mod"]["words"]):
        dm[int(img["seg_mod"]["base"], 16) + j] = int(w, 16)
    dm.update(n.setdefault("mem", {}))  # what the module wrote in earlier runs (it stays loaded)
    for i, (slot, v) in n["values"].items():
        if isinstance(v, list):  # round 10: a same-DSP wire, the writer's words as it left them
            dm[slot], dm[slot + 1] = live_word(v[1], slot), live_word(v[1], slot + (0 if PAIRS_BREAK else 1))
        elif v is None:  # a cross-DSP input: the slot words as the last transfer brought them
            dm[slot], dm[slot + 1] = (xb or state["xb"]).get(slot, 0), (xb or state["xb"]).get(slot + 1, 0)
        else:
            dm[slot], dm[slot + 1] = v, (v ^ 0xFFFFFFFF if is_async(n, i) else v)
    for a, v in n.get("tornw", {}).items():  # MOCK_TEAR_ASYNC: this sample sees a half-new word
        dm[a] = v
    for a, v in n.get("torn", {}).items():
        dm[a + 1] = v
    dm[NULL], dm[NULL + 1] = 0, 0
    for i7 in i7s:
        t = ["pc=%x stop=%x max=200000 I7=%x L7=0 pm:%x=000000000000 region:c000:dfff:rw" % (pm, RET, i7, RET)]
        if m1:
            t.append("MODE1=" + m1)
        if EXTRA:
            t.append(EXTRA)
        t += ["pm:%x=%s" % (pm + a, w) for a, w in enumerate(img["seg_sync"]["words"])]
        t += ["dm:%x=%x" % (a, v) for a, v in dm.items()]
        head, kv = PR.state("run " + " ".join(t))
        if head["S"] != "ok":
            if TOLERANT:  # T3 rehearsal: a row outside the contract leaves the outputs as they were
                return dm
            raise RuntimeError("module stopped: %s" % head)
        if "MODE1" in kv:
            n["mode1_out"] = kv["MODE1"]
        w = {int(k[3:], 16): v for k, v in kv.items() if k.startswith("dm:")}
        n["mem"].update({a: v for a, v in w.items() if dm.get(a) != v})  # only words the module changed
        dm.update(w)
    return dm




def live_word(nid, addr):
    """Round 10: a word of module nid's memory as the module left it (its image, then what it wrote since)."""
    n = state["nodes"][nid]
    img = image(n)
    base = int(img["seg_mod"]["base"], 16)
    init = int(img["seg_mod"]["words"][addr - base], 16) if 0 <= addr - base < len(img["seg_mod"]["words"]) else 0
    return n.get("mem", {}).get(addr, init)


def modules():
    return sorted((n for n in state["nodes"].values() if n["kind"] == "module"), key=lambda n: (n["dsp"], int(n["id"][1:])))


def sets_rnd32(n):
    return any(w.startswith("140b00010000") for w in image(n)["seg_sync"]["words"])


def simulate(count):
    """Run every loaded module `count` samples (D-052 cross-DSP). Returns {trace input: [word per sample]}."""
    rec = {ch: [] for ch in state["trace"]}
    last = {}
    for _ in range(count):
        i7 = state["clock"] & 1
        xb, nxt = dict(state["xb"]), dict(state["xb"])
        dsp, m1 = None, None
        for n in modules():
            if n["dsp"] != dsp:  # every sample starts every DSP's chain with the OS's MODE1
                dsp, m1 = n["dsp"], int(MODE1, 16) if MODE1 else None
            n.pop("mode1_out", None)
            dm = run_samples(n, (i7,), xb, m1)
            if m1 is not None and n.get("mode1_out") is not None:
                m1 = n["mode1_out"] | (0x10000 if os.environ.get("MOCK_LEAK") == "1" and sets_rnd32(n) else 0)
            last[n["id"]] = dm
            img = image(n)
            for j in range(len(img["outputs"])):
                a = int(img["outputs"]["_out%d" % j], 16)
                if BLOCK[0] <= a < BLOCK[1]:
                    nxt[a], nxt[a + 1] = dm.get(a, 0), dm.get(a + 1, 0)
        row = {}
        for ch, (nid, out) in state["trace"].items():
            a = int(image(state["nodes"][nid])["outputs"]["_out%d" % out], 16)
            rec[ch].append(last[nid].get(a + i7, 0) & 0xFFFFFFFF)
            row[ch] = rec[ch][-1]
        if RING:
            state["ring"].append((state["clock"], row))
            del state["ring"][:-RECORD_MAX]
        state["xb"] = nxt
        state["clock"] += 1
    return rec, last


def write_set(n, i, slot, value):
    n["values"][str(i)] = (slot, value)


def flush_queue():
    """MOCK_COALESCE: apply the held set, then the DSP runs."""
    q = state.get("queue")
    if q:
        state["queue"] = []
        simulate(1)  # as a plain set: the DSP runs a sample with the words as they were
        for args in q:
            write_set(*args)
        simulate(3)


def bset_words(n):
    return sum(w.startswith("140b00010000") for w in image(n)["seg_sync"]["words"])


def tcount_mark(dd):
    """Round 9/11: fold the current state of DSP dd into its _tcount (the lowest -chain time since the last clear)."""
    cyc = sum(n["cyc"] + BSET_EXTRA * bset_words(n) for n in modules() if n["dsp"] == dd) if BSET_EXTRA else \
        next(e for e in state["dsps"] if e["dsp"] == dd)["cycles"]
    now = -int(round(140 + TICKS * cyc + M1_RNG.randrange(0, TC_JITTER + 1)))  # OS overhead + the modules' cycles + jitter
    tc = state.setdefault("tcount", {})
    tc[dd] = min(tc.get(dd, 0), now)
    return tc[dd]


def handle(req):
    c = req["cmd"]
    d3 = state["dsps"]
    coalesce = os.environ.get("MOCK_COALESCE") == "1" and RING and state["trace"]
    if coalesce and c != "set":
        flush_queue()
    if c == "poke" and POKE:  # round 11: fork 53ea7cdb Graph.poke
        dd, addr, value = int(req["dsp"]), int(req["addr"]), int(req["value"])
        if not 0 <= dd < 6 or addr != 0xC40D or value != 0:
            raise RuntimeError("poke only clears DM 0xC40D")
        state["pokes"] += 1
        if not (LOST_CLEAR and state["pokes"] % LOST_CLEAR == 0):
            state.setdefault("tcount", {})[dd] = 0
        return {}
    if c == "status":
        return {"board": "mock", "rate": 44100, "dsps": d3, **({"poke": [0xC40D]} if POKE else {}),
                "nodes": [dict(id=k, kind=v["kind"], **({"dsp": v["dsp"], "title": v.get("title")} if v["kind"] == "module" else {}))
                          for k, v in state["nodes"].items()],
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
        tcount_mark(d)  # the state that ends with this load
        # a module loaded while others stay on the DSP goes after them in PM (as first fit would put it)
        pm0 = state["pm"] + sum(m["pmw"] for m in modules() if m["dsp"] == d)
        dm0 = state["dm"] + (sum(m["dmw"] for m in modules() if m["dsp"] == d) if DMALLOC else 0)
        n = {"id": nid, "kind": "module", "path": path, "dsp": d, "pm": pm0, "dm": dm0, "values": {},
             "pmw": f["sections"][0]["size"] // 6, "dmw": f["sections"][1]["size"] // 5, "cyc": f["syncCycles"],
             "title": req.get("name"), "ptypes": [p["type"] for p in f.get("pads", [])][:f.get("numIn", 0)]}
        state["nodes"][nid] = n
        x = d3[d]
        x["modules"] += 1
        x["cycles"] += n["cyc"]
        x["pm_free"] -= n["pmw"]
        x["dm_free"] -= n["dmw"]
        if os.environ.get("MOCK_REORDER") == "1" or not any(m["dsp"] == d for m in modules() if m["id"] != nid):
            # pulsar_modules.py:675-677: only the first sync module sets _firstsync (MOCK_REORDER: every one does)
            state["firstsync"] = n["pm"]
        if os.environ.get("MOCK_SLOW"):  # S1 rehearsal: the load is done, the reply comes late
            time.sleep(float(os.environ["MOCK_SLOW"]))
        return {"id": nid}
    if c == "unload":
        if os.path.basename(state["nodes"][req["id"]].get("path", "")) == os.environ.get("MOCK_REFUSE_UNLOAD"):
            raise RuntimeError("mock: unload refused (MOCK_REFUSE_UNLOAD)")
        tcount_mark(state["nodes"][req["id"]]["dsp"])  # the state that ends with this unload
        n = state["nodes"].pop(req["id"])
        state["vmap"] = {k: v for k, v in state["vmap"].items() if v[0] != n["id"]}
        x = d3[n["dsp"]]
        x["modules"] -= 1
        x["cycles"] -= n["cyc"]
        x["pm_free"] += n["pmw"]
        x["dm_free"] += n["dmw"]
        left = [m for m in modules() if m["dsp"] == n["dsp"]]
        state["firstsync"] = left[0]["pm"] if left else RET
        if os.environ.get("MOCK_SLOW"):
            time.sleep(float(os.environ["MOCK_SLOW"]))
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
                if not DMALLOC:
                    raise RuntimeError("mock: only cross-DSP module wiring")
                # round 10: the writer's own local output word (no slot), read live (see the docstring)
                dn["values"][str(i)] = (int(image(sn)["seg_mod"]["base"], 16) + 5 + out, ["wire", sn["id"]])
                return {}
            sn.setdefault("wired", set()).add(out)
            dn["values"][str(i)] = (int(image(sn)["outputs"]["_out%d" % out], 16), None)
            return {}
        if c == "disconnect":
            state["trace"].pop(i, None)
            return {}
        if os.environ.get("MOCK_NOMOVE") != "1":
            state["nodes"][req["src"]].setdefault("wired", set()).add(int(req["out"]))
            if VSLOTS:
                vslot(state["nodes"][req["src"]], int(req["out"]))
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
        if RING:  # the card's ring: every sample since `since` (at most RECORD_MAX)
            rows = [r for c_, r in state["ring"] if c_ >= int(req["since"])]
            start = state["clock"] - len(rows)
            rec = {ch: [r.get(ch, 0) for r in rows] for ch in chans if ch in state["trace"]}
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
        if coalesce and is_async(n, i) and old is not None:
            state.setdefault("queue", []).append((n, i, slot, int(req["value"]) & 0xFFFFFFFF))
            if len(state["queue"]) >= 2:
                flush_queue()  # two posted words drained in one sample
            return {}
        if coalesce:
            flush_queue()
        if RING and state["trace"]:
            simulate(1)  # the request takes time: the DSP runs a sample with the word as it was
        if is_async(n, i) and os.environ.get("MOCK_DROP"):
            state["async_sets"] += 1
            if state["async_sets"] % int(os.environ["MOCK_DROP"]) == 0 and old is not None:
                return {}  # answered, never written (negative control)
        n["values"][str(i)] = (slot, int(req["value"]) & 0xFFFFFFFF)
        new = n["values"][str(i)][1]
        if RING and state["trace"]:
            if os.environ.get("MOCK_TEAR_ASYNC") == "1" and is_async(n, i) and old is not None and old != new:
                n["tornw"] = {slot: (new & 0xFFFF) | (old & 0xFFFF0000)}
                simulate(1)
                n.pop("tornw")
            simulate(3)
            return {}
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
            if req.get("pad") == "in":  # round 10: the input's pointer (the address it reads)
                slot = n["values"].get(str(j), (NULL, None))[0]
                if os.environ.get("MOCK_PREMISE_BREAK") == "1":
                    slot = NULL
                return {"words": [{"dsp": n["dsp"], "addr": int(image(n)["seg_mod"]["base"], 16) + 6 + j, "value": slot}]}
            img = image(n)
            slot = int(img["outputs"]["_out%d" % j], 16) if j in n.get("wired", ()) else int(img["seg_mod"]["base"], 16) + 5 + j
            if VSLOTS and j in n.get("wired", ()):
                slot = vslot(n, j)
            return {"words": [{"dsp": n["dsp"], "addr": slot, "value": 0}]}
        addr, cnt = int(req["addr"]), int(req.get("count", 1))
        if addr == 0xC40D:  # round 9 M1: the OS word _tcount, a high-water mark of the chain time (HYP), kept negative
            dd = int(req["dsp"])
            state.setdefault("m1_peeks", 0)
            state["m1_peeks"] += 1
            return {"words": [{"dsp": dd, "addr": addr, "value": tcount_mark(dd) & 0xFFFFFFFF}]}
        mods = [n for n in state["nodes"].values() if n["kind"] == "module" and n["dsp"] == int(req["dsp"])]
        if VSLOTS and (int(req["dsp"]), addr & ~1) in state["vmap"]:
            nid, real = state["vmap"][(int(req["dsp"]), addr & ~1)]
            dm = simulate(2)[1].get(nid, {}) if len(mods) > 1 else run_samples(state["nodes"][nid])
            return {"words": [{"dsp": int(req["dsp"]), "addr": addr + k, "value": (dm.get(real + (addr & 1) + k, 0) ^
                                                                                (1 if CORRUPT else 0))} for k in range(cnt)]}
        if any(v is None for n in modules() for _, v in n["values"].values()) or len(mods) > 1:
            # cross-DSP wiring, or a chain of modules on one DSP (round 8): run them all, read the output's owner
            own = next((n for n in mods for j in range(len(image(n)["outputs"]))
                        if int(image(n)["outputs"]["_out%d" % j], 16) in (addr, addr - 1)), mods[-1] if mods else None)
            dm = simulate(2)[1].get(own["id"], {}) if own else {}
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
