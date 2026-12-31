#!/usr/bin/env python3
"""module.kmod.* CTest driver: G4 kernel modules (include/lab/MODULE-PACKAGING.md s.4, D-031).

Kernel list: module/kernels/modules.tsv (data-driven). Every case assembles each listed
source with `lab-asm --format obj` and builds the module in its own --work directory, so
cases can run in parallel. Offline only. Exit 0 pass, 1 fail, 77 skip.

usage: test_kmod.py CASE --asm LAB_ASM --root REPO --work DIR [--sndpulsar DIR] [--pin NAME] [--require-upstream]
       [--exec MODULE_KERNEL_EXEC_V11]
CASE: build reader inspector reimpl upstream link rack negative cycles mode1_decode mode1_exec mode1_link3
--pin requires that upstream pin (ff06f21, or the fork 6a1f116 or f13e583; empty: detect). --require-upstream:
link skips (77) instead of falling back to the reimplementation when the checkout is absent.
upstream and rack write one report per kernel to WORK/reports/NAME.json.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
for sub in ("writer", "cycles", "loader"):
    sys.path.insert(0, os.path.join(MOD, sub))

import coff21k as C  # noqa: E402
import cycle_model  # noqa: E402
import flow_model  # noqa: E402
import read_module  # noqa: E402
import reimpl_check  # noqa: E402
import write_kernel_module as W  # noqa: E402

LIST = os.path.join(MOD, "kernels", "modules.tsv")
NULL, RET_SYNC, FIRSTSYNC = 0xC514, 0x8192, 0xC406
ALL_KINDS = {"sync_in", "param", "sync_out", "state", "state_array", "param_array", "circ"}
FAILS: list[str] = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def kernels() -> list[dict]:
    rows = []
    with open(LIST, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            f = line.rstrip("\n").split("\t")
            if len(f) != 6:
                raise SystemExit(f"modules.tsv: bad row {line!r}")
            rows.append(dict(zip(("name", "source", "abi", "trips", "pin", "note"), f)))
    return rows


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def assemble(a, src: str, out: str) -> str:
    r = run([a.asm, "--format", "obj", src])
    if r.returncode != 0:
        raise RuntimeError(f"lab-asm {src}: {r.stderr.strip()}")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(r.stdout)
    return out


def build_one(a, k: dict, tag: str = "") -> tuple[str, dict, dict]:
    obj = assemble(a, os.path.join(a.root, k["source"]), os.path.join(a.work, f"{k['name']}{tag}.obj.json"))
    dsp = os.path.join(a.work, f"{k['name']}{tag}.dsp")
    fj = os.path.join(a.work, f"{k['name']}{tag}.facts.json")
    cmd = [sys.executable, "-I", os.path.join(MOD, "writer", "write_kernel_module.py"), obj,
           os.path.join(a.root, k["abi"]), dsp, "--json", fj]
    if k["trips"] != "-":
        cmd += [x for t in k["trips"].split(",") for x in ("--trip", t)]
    r = run(cmd)
    if r.returncode != 0:
        raise RuntimeError(f"writer {k['name']}: {r.stderr.strip()}")
    with open(fj, encoding="utf-8") as fh, open(obj, encoding="utf-8") as fo:
        return dsp, json.load(fh), json.load(fo)


def build_all(a, tag=""):
    out = []
    for k in kernels():
        try:
            out.append((k,) + build_one(a, k, tag))
        except RuntimeError as e:
            check(False, str(e))
    return out


def read_bytes(p):
    with open(p, "rb") as fh:
        return fh.read()


def field_of(word: int, rtype: int) -> int:
    return word & (0xFFFFFF if rtype == 2 else 0xFFFFFFFF)


def expect_image(obj: dict, facts: dict, pm_base: int, dm_base: int, inputs: dict, slots: list | None) -> tuple:
    """Independent link of lab.obj.v1 (MODULE-PACKAGING.md s.1/s.3 link invariant): every relocated
    field = value(symbol) + addend, every other word unchanged; seg_mod per s.4."""
    lay = facts["layout"]
    pb = lay["priv_base"]
    val = {"sync": pm_base, "ret_sync": RET_SYNC, "_priv": dm_base + pb}
    for i in range(facts["numIn"]):
        val[f"input{i}"] = inputs.get(i, NULL)
    for j in range(facts["numSyncOut"]):
        val[f"_out{j}"] = slots[j] if slots else dm_base + 5 + j
    words = [int(w, 16) for w in obj["words"]]
    for r in obj["relocs"]:
        mask = 0xFFFFFF if r["type"] == 2 else 0xFFFFFFFF
        words[r["word"]] = (words[r["word"]] & ~mask) | ((val[r["symbol"]] + r["addend"]) & mask)
    nS, nIn = facts["numSyncOut"], facts["numIn"]
    mod = [0] * (pb + lay["priv_size"])
    mod[2] = pm_base
    for i in range(nIn):
        mod[6 + nS + i] = val[f"input{i}"]
    for p in lay["private"]:
        if p["kind"] == "circ":
            mod[pb + p["off"] + p["size"] - 1] = dm_base + pb + p["off"]
    return [f"{w:012x}" for w in words], [f"{v:08x}" for v in mod]


# ------------------------------------------------------------------ build
def t_build(a):
    rows = kernels()
    names = [k["name"] for k in rows]
    check(len(set(names)) == len(names), "duplicate kernel names in modules.tsv")
    exp = os.path.join(a.root, "experimental/llvm-sharc/expected/module")
    if os.path.isdir(exp):
        for f in sorted(os.listdir(exp)):
            stem, ext = os.path.splitext(f)
            if ext == ".s":
                check(stem in names, f"{f}: llvm --module source missing from modules.tsv")
            if ext == ".refused":
                check(stem not in names, f"{stem} is refused by sharc-kc but listed")
    kinds = set()
    for k in rows:
        if k["pin"] != "-":
            kinds |= {s["kind"] for s in W.parse_abi(os.path.join(a.root, k["abi"]))["slots"]}
    check(kinds == ALL_KINDS, f"own test sources cover {sorted(kinds)}, need {sorted(ALL_KINDS)}")
    first = build_all(a)
    check(any(f["layout"]["scratch"] for k, _, f, _ in first if k["pin"] != "-"),
          "no own test source routes a param through a scratch word (G4-A4)")
    os.environ["TZ"] = "Pacific/Kiritimati"
    os.environ["SOURCE_DATE_EPOCH"] = "1234567890"
    second = {k["name"]: d for k, d, _, _ in build_all(a, ".again")}
    for k, dsp, facts, obj in first:
        h = hashlib.sha256(read_bytes(dsp)).hexdigest()
        check(h == facts["sha256"], f"{k['name']}: facts sha256")
        check(read_bytes(dsp) == read_bytes(second[k["name"]]), f"{k['name']}: output not deterministic")
        if k["pin"] != "-":
            check(h == k["pin"], f"{k['name']}: sha256 {h} != pinned {k['pin']}")
        check(facts["syncCycles"] == max(facts["syncCycles_model"], len(obj["words"])), f"{k['name']}: syncCycles")
        check(facts["sections"]["seg_sync"]["words"] == len(obj["words"]), f"{k['name']}: seg_sync length")
        # cross-check against the layout the llvm lane writes into the .s header, when present
        with open(os.path.join(a.root, k["source"]), encoding="utf-8") as fh:
            text = fh.read()
        lay = facts["layout"]
        m = re.search(r"Module: pads (\d+), outputs (\d+), private words (\d+)", text)
        if m:   # private words = the whole region, scratch words included (coordinator, G4-A4)
            got = (facts["numIn"], facts["numSyncOut"], lay["priv_size"])
            check(got == tuple(map(int, m.groups())), f"{k['name']}: layout {got} != .s header {m.groups()}")
        # G4-A4: `scratch <param> <off>` header lines = the writer's scratch words, params in .abi slot order
        hdr = [(p, int(o, 0)) for p, o in re.findall(r"^\s*\*?\s*scratch\s+(\w+)\s+(0x[0-9a-fA-F]+|\d+)\b", text, re.M)]
        check([o for _, o in hdr] == [x["off"] for x in lay["scratch"]],
              f"{k['name']}: scratch words {lay['scratch']} != .s header {hdr}")
        params = [x["name"] for x in W.parse_abi(os.path.join(a.root, k["abi"]))["slots"] if x["kind"] == "param"]
        names = [p for p, _ in hdr]
        check(all(p in params for p in names) and names == sorted(names, key=params.index),
              f"{k['name']}: scratch params {names} are not scalar params in .abi slot order")
        check(lay["priv_size"] == lay["slot_words"] + len(lay["scratch"]), f"{k['name']}: private size")
        print(f"{k['name']}\t{facts['size']} bytes\tsyncCycles {facts['syncCycles']}\t"
              f"(model {facts['syncCycles_model']}, {len(obj['words'])} words)\t{h}")


# ------------------------------------------------------------------ reader / inspector
def t_reader(a):
    for k, dsp, facts, _ in build_all(a):
        f, errs = read_module.read(dsp, os.path.join(a.root, k["abi"]))
        check(errs == [], f"{k['name']}: reader errors {errs}")
        check((f.get("numIn"), f.get("numSyncOut"), f.get("syncCycles")) ==
              (facts["numIn"], facts["numSyncOut"], facts["syncCycles"]), f"{k['name']}: descriptor")
        check(f.get("names") == facts["names"], f"{k['name']}: names")
        check(f.get("private", {}).get("words") == facts["layout"]["priv_size"], f"{k['name']}: private size")
        check(f.get("private", {}).get("slot_words") == facts["layout"]["slot_words"]
              and f["private"].get("scratch") == [x["off"] for x in facts["layout"]["scratch"]],
              f"{k['name']}: scratch words (reader {f.get('private')})")
        check(f.get("imports") == facts["imports"], f"{k['name']}: imports")


def t_inspector(a):
    tool = os.path.join(a.root, "tools/module-inspector/modinspect.py")
    for k, dsp, facts, _ in build_all(a):
        r = run([sys.executable, "-I", tool, dsp])
        check(r.returncode == 0, f"{k['name']}: inspector exit {r.returncode}")
        rep = json.loads(r.stdout)
        coff = rep.get("coff") or {}
        check(rep["errors"] == [] and coff.get("errors") == [], f"{k['name']}: inspector errors")
        check([m["label"] for m in rep["magic"]] == ["adi21k-coff-plain"], f"{k['name']}: magic")
        check("protection" not in rep, f"{k['name']}: protection flagged")
        check(coff.get("checks") == {"headers_end_at_first_section": True, "strtab_ends_at_eof": True},
              f"{k['name']}: layout checks")
        secs = {s["name"]: s for s in coff.get("sections", [])}
        check(sorted(secs) == ["seg_desc", "seg_mod", "seg_name", "seg_sync"], f"{k['name']}: sections")


# ------------------------------------------------------------------ loaders
def t_reimpl(a):
    for k, dsp, facts, obj in build_all(a):
        rep = reimpl_check.check(dsp)
        pmb, dmb = rep["placement"]["seg_sync"], rep["placement"]["seg_mod"]
        code, mod = expect_image(obj, facts, pmb, dmb, {}, None)
        check(rep["seg_sync_relocated"] == code, f"{k['name']}: relocated seg_sync differs from the link invariant")
        check(rep["seg_mod_relocated"] == mod, f"{k['name']}: relocated seg_mod (pads, private region)")
        for x in facts["layout"]["scratch"]:
            check(rep["seg_mod_relocated"][x["seg_mod_word"]] == "00000000", f"{k['name']}: scratch {x} not 0")
        exits = [f"0x{pmb + r['word']:04x}" for r in obj["relocs"] if r["symbol"] == "ret_sync"]
        check(rep["activation_ops"] == [["patch", exits, f"0x{RET_SYNC:x}"], ["set", f"0x{FIRSTSYNC:x}",
                                                                              f"0x{pmb:x}"]], f"{k['name']}: activation")
        n_sites = sum(len(v) for kk, v in rep["sites"].items() if kk.startswith("seg_sync:"))
        check(n_sites == len(obj["relocs"]), f"{k['name']}: {n_sites} seg_sync sites, object has {len(obj['relocs'])}")
        priv = [dmb + facts["layout"]["priv_base"] + r["addend"] for r in obj["relocs"] if r["symbol"] == "_priv"]
        dm = [int(x, 16) for x in rep["dm_addrs"]] + priv
        pm = [int(x, 16) for x in rep["pm_addrs"]]
        check(cycle_model.check_placement(pm, dm) == [], f"{k['name']}: placement outside internal blocks")


def pin_driver(a) -> str:
    """Sync-block model of the checkout's pin (sha256 of its files only; no upstream code is run)."""
    import upstream_harness as H
    if H.verify_checkout(a.sndpulsar, a.pin or None):
        return reimpl_check.DEFAULT_DRIVER
    return reimpl_check.PIN_DRIVER[H.ACTIVE["pin"]]


def _harness(a, args):
    return run([sys.executable, "-I", os.path.join(MOD, "loader", "upstream_harness.py"),
                f"--sndpulsar={a.sndpulsar}", f"--pin={a.pin}"] + args)


def _report(a, name, text):
    d = os.path.join(a.work, "reports")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{name}.json"), "w", encoding="utf-8") as fh:
        fh.write(text)


def link_map(facts) -> dict:
    """Synthetic sources: inputN -> 0xC100 + 2N (a 2-word sync pair each); the last pad stays unlinked."""
    n = facts["numIn"]
    return {i: 0xC100 + 2 * i for i in range(n - 1 if n > 1 else n)}


def t_upstream(a):
    r = _harness(a, ["disasm", "000000000000"])
    if r.returncode == 77:
        print(r.stderr.strip())
        return 77
    pins = set()
    for k, dsp, facts, _ in build_all(a):
        args = ["kmod", dsp, os.path.join(a.work, f"up_{k['name']}"), "--pm-base", "0x8400", "--dm-base", "0xC700"]
        for i, v in link_map(facts).items():
            args += ["--input", f"input{i}=0x{v:x}"]
        r = _harness(a, args)
        check(r.returncode == 0, f"{k['name']}: upstream kmod exit {r.returncode}: {r.stdout[-600:]} {r.stderr[-600:]}")
        _report(a, k["name"], r.stdout)
        if r.returncode == 0:
            rep = json.loads(r.stdout)
            pins.add(rep["pin"])
            allowed = set(OP_SHAPES) | (set(OP_SHAPES_F13E583) if rep["pin"] == "f13e583" else set())
            check(set(rep["op_shapes"]) <= allowed, f"{k['name']}: op shapes {rep['op_shapes']}")
            for which in ("default", "placed"):
                h = rep["heap"][which]
                check(h["unloaded"] == BASE_HEAP, f"{k['name']}: {which} heap after unload {h['unloaded']}")
    print(f"upstream pins: {sorted(pins)}")


# pulsar_modules.py:14-19 (ff06f21, 6a1f116); f13e583 adds "both" (:18). The harness checks every op against its
# pin's list (upstream_harness.op_shapes).
OP_SHAPES_F13E583 = ("both(dsp:int,addr:int,value:int,label:str)",)
OP_SHAPES = ("code(dsp:int,addr:int,data:bytes,label:str)", "data(dsp:int,addr:int,words:list[int],label:str)",
             "patch(dsp:int,addrs:list[int],value:int,label:str)", "set(dsp:int,addr:int,value:int,label:str)",
             "sysmsg(dsp:int,type:int,a:int,b:int,label:str)")
BASE_HEAP = {"pm": [[0x8000, 0x200, 1], [0x8200, 0x1600, 0]], "dm": [[0xC400, 0x120, 1], [0xC520, 0x1AE0, 0]]}


def t_rack(a):
    """Fork pin only: the studio path Rack(board=PULSAR2).load(..., dsp=3) + set_in_pad + share_sync_output
    + unload, compared with PlutoDsp and the reimplementation (upstream_harness.py rack)."""
    r = _harness(a, ["disasm", "000000000000"])
    if r.returncode == 77:
        print(r.stderr.strip())
        return 77
    n = 0
    for k, dsp, facts, _ in build_all(a):
        r = _harness(a, ["rack", dsp, os.path.join(a.work, f"rack_{k['name']}")])
        if r.returncode == 77:
            print(r.stderr.strip())
            return 77
        check(r.returncode == 0, f"{k['name']}: rack exit {r.returncode}: {r.stdout[-600:]} {r.stderr[-600:]}")
        _report(a, k["name"], r.stdout)
        if r.returncode == 0:
            rep = json.loads(r.stdout)
            check(rep["dsp"] == 3 and all(x.startswith("DSP3 ") for x in rep["ops"] + rep["set_and_share_ops"]
                                          + rep["unload_ops"]), f"{k['name']}: ops not on DSP 3")
            check(rep["heap"]["after_unload"] == rep["heap"]["before"], f"{k['name']}: heaps")
            n += 1
    print(f"rack (DSP 3) agreed for {n} kernels")


def t_link(a):
    tool = os.path.join(MOD, "loader", "link_image.py")
    have_up = _harness(a, ["disasm", "000000000000"]).returncode == 0
    if a.require_upstream and not have_up:
        print("SKIP: upstream checkout absent or not the pinned files")
        return 77
    loader = "both" if have_up else "reimpl"
    driver = pin_driver(a) if have_up else reimpl_check.DEFAULT_DRIVER
    print(f"sync-block model: {driver}")
    for k, dsp, facts, obj in build_all(a):
        for dsp_no, pmb, dmb in ((1, 0x8400, 0xC600), (0, None, None), (5, 0x9000, 0xD000)):
            inputs = link_map(facts)
            mp = os.path.join(a.work, f"{k['name']}.map.json")
            with open(mp, "w", encoding="utf-8") as fh:
                json.dump({f"input{i}": f"0x{v:x}" for i, v in inputs.items()}, fh)
            cmd = [sys.executable, "-I", tool, dsp, "--map", mp, "--dsp", str(dsp_no), "--loader", loader,
                   "--sndpulsar", a.sndpulsar, "--work", a.work, "--abi", os.path.join(a.root, k["abi"])]
            if a.pin:
                cmd += ["--pin", a.pin]
            if pmb is not None:
                cmd += ["--pm-base", hex(pmb), "--dm-base", hex(dmb)]
            r = run(cmd)
            check(r.returncode == 0, f"{k['name']} dsp{dsp_no}: link_image exit {r.returncode}: {r.stderr.strip()}")
            if r.returncode:
                continue
            img = json.loads(r.stdout)
            check(img["loaders"] == (["reimpl", "upstream"] if have_up else ["reimpl"]), "loaders")
            pm_b, dm_b = int(img["seg_sync"]["base"], 16), int(img["seg_mod"]["base"], 16)
            if pmb is not None:
                check((pm_b, dm_b) == (pmb, dmb), f"{k['name']}: placement {img['seg_sync']['base']}")
            else:
                check((pm_b, dm_b) == (0x8200, 0xC520), f"{k['name']}: default first fit")
            tcb = reimpl_check.tcb_base(dsp_no, driver)   # DOC-3P: 0xC080 + span d (module/SYNC-SLOTS.md)
            slots = [tcb + 4 + 2 * j for j in range(facts["numSyncOut"])]
            code, mod = expect_image(obj, facts, pm_b, dm_b, inputs, slots)
            check(img["seg_sync"]["words"] == code, f"{k['name']} dsp{dsp_no}: linked seg_sync")
            check(img["seg_mod"]["words"] == mod, f"{k['name']} dsp{dsp_no}: seg_mod initial contents")
            check(img["outputs"] == {f"_out{j}": f"0x{s:04x}" for j, s in enumerate(slots)}, f"{k['name']}: slots")
            check(img["inputs"] == {f"input{i}": f"0x{inputs.get(i, NULL):04x}" for i in range(facts["numIn"])},
                  f"{k['name']}: inputs")
            lay = facts["layout"]
            pb = lay["priv_base"]
            want = ({"base": f"0x{dm_b + pb:04x}", "words": lay["priv_size"]} if lay["priv_size"]
                    else {"base": None, "words": 0})
            want.update(slot_words=lay["slot_words"],
                        scratch=[{"off": x["off"], "addr": f"0x{dm_b + x['seg_mod_word']:04x}"} for x in lay["scratch"]])
            check(img["private"] == want, f"{k['name']} dsp{dsp_no}: private {img['private']} != {want}")
            check(img["entry"] == f"0x{pm_b:04x}" and img["ret_sync"] == f"0x{RET_SYNC:04x}", "entry/ret_sync")
    print(f"link_image loaders: {loader}")


# ------------------------------------------------------------------ negative
def t_negative(a):
    rows = {k["name"]: k for k in kernels()}
    k = rows["karrays"]
    objp = assemble(a, os.path.join(a.root, k["source"]), os.path.join(a.work, "karrays.obj.json"))
    abip = os.path.join(a.root, k["abi"])
    with open(objp, encoding="utf-8") as fh:
        base_obj = json.load(fh)
    abi = W.parse_abi(abip)

    def writer_rejects(what, obj=None, ab=None, trips=None):
        o = W.read_obj(objp) if obj is None else obj
        try:
            W.build(o, ab or abi, trips)
            check(False, f"writer accepted: {what}")
        except (W.KmodError, flow_model.FlowError, C.WriterError) as e:
            print(f"writer refuses {what}: {e}")

    def objfile(name, mutate):
        o = copy.deepcopy(base_obj)
        mutate(o)
        p = os.path.join(a.work, name)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(o, separators=(",", ":")) + "\n")
        return p

    def obj_rejects(what, mutate):
        p = objfile("bad.obj.json", mutate)
        try:
            W.build(W.read_obj(p), abi)
            check(False, f"writer accepted object: {what}")
        except (W.KmodError, flow_model.FlowError, C.WriterError) as e:
            print(f"writer refuses {what}: {e}")

    def reloc(o, sym):
        return next(r for r in o["relocs"] if r["symbol"] == sym)

    def setw(o, i, w):
        o["words"][i] = f"{w:012x}"

    obj_rejects("schema", lambda o: o.update(schema="lab.obj.v0"))
    obj_rejects("dm section", lambda o: o.update(space="dm"))
    obj_rejects("unsorted relocs", lambda o: o["relocs"].reverse())
    obj_rejects("field != addend", lambda o: setw(o, 0, int(o["words"][0], 16) + 1))
    obj_rejects("externs list", lambda o: o["externs"].pop())
    obj_rejects("input addend", lambda o: (reloc(o, "input0").update(addend=1), setw(o, 4, 0xAE0000000001)))
    obj_rejects("input beyond numIn", lambda o: (reloc(o, "input0").update(symbol="input1"),
                                                 o.update(externs=["_out0", "_out1", "_priv", "input1", "ret_sync"])))
    obj_rejects("_out beyond numSyncOut", lambda o: (reloc(o, "_out1").update(symbol="_out2"),
                                                     o.update(externs=["_out0", "_out2", "_priv", "input0", "ret_sync"])))
    obj_rejects("_priv offset past the region", lambda o: (o["relocs"][0].update(addend=12), setw(o, 0, 0x0F400000000C)))
    obj_rejects("_priv negative offset", lambda o: (o["relocs"][0].update(addend=-1), setw(o, 0, 0x0F40FFFFFFFF)))
    obj_rejects("unknown symbol", lambda o: (o["relocs"][0].update(symbol="foo"),
                                             o.update(externs=sorted(o["externs"] + ["foo"]))))
    obj_rejects("input in a Type 14 word", lambda o: setw(o, 4, 0x100000000000))
    obj_rejects("_priv in a Type 17 R register", lambda o: setw(o, 6, 0x0F0100000000))
    obj_rejects("no exit", lambda o: (o["relocs"].remove(reloc(o, "ret_sync")), o["externs"].remove("ret_sync")))
    obj_rejects("internal target outside", lambda o: (reloc(o, "sync").update(addend=40), setw(o, 20, 0x062200000028)))
    obj_rejects("addend beyond 24 bits", lambda o: reloc(o, "sync").update(addend=1 << 23))
    # writer: .abi mismatches
    ab = copy.deepcopy(abi)
    ab["slots"] = [s for s in ab["slots"] if s["kind"] != "sync_out" or s["name"] != "z"]
    writer_rejects("fewer outputs than the object uses", ab=ab)
    ab = copy.deepcopy(abi)
    ab["slots"] = [s for s in ab["slots"] if s["kind"] not in W.PRIV_KINDS]
    writer_rejects("_priv without private slots", ab=ab)
    writer_rejects("trip bound for a word without LCNTR = ureg", trips={9: 4})
    reg = W.read_obj(assemble(a, os.path.join(a.root, rows["kregloop"]["source"]), os.path.join(a.work, "kr.obj.json")))
    writer_rejects("LCNTR = ureg without a trip bound", obj=reg, ab=W.parse_abi(os.path.join(a.root,
                                                                                           rows["kregloop"]["abi"])))
    for bad in ("slot 0 x sync_in f64 0xC100\n", "slot 0 x bogus f32 0xC100\n", "slot 1 x sync_in f32 0xC100\n",
                "slot 0 x state_array f32 0xC100\n", "slot 0 x circ f32 0xC100 0 0xC200\n", "frobnicate 1\n"):
        p = os.path.join(a.work, "bad.abi")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("kernel bad\n" + bad)
        try:
            W.parse_abi(p)
            check(False, f"abi accepted: {bad.strip()}")
        except (W.KmodError, ValueError):
            pass
    # reader: mutated modules
    data, facts = W.build(W.read_obj(objp), abi)
    good = os.path.join(a.work, "good.dsp")
    with open(good, "wb") as fh:
        fh.write(data)
    check(read_module.read(good, abip)[1] == [], "baseline karrays module not reader-clean")


    def reader_rejects(what, mut_secs=None, abi_path=abip, raw=None):
        o = W.read_obj(objp)
        d, _ = W.build(o, abi)
        if mut_secs is not None:
            secs, syms = rebuild_parts(o)
            mut_secs(secs, syms)
            d = C.build(secs, syms)
        if raw is not None:
            d = raw(bytearray(d))
        p = os.path.join(a.work, "mut.dsp")
        with open(p, "wb") as fh:
            fh.write(bytes(d))
        _, errs = read_module.read(p, abi_path)
        check(errs != [], f"reader accepted: {what}")
        print(f"reader rejects {what}: {errs[:2]}")

    def rebuild_parts(o):
        """Re-create the writer's sections/symbols through its public build (parse the bytes back)."""
        d, _ = W.build(o, abi)
        r = read_module.Reader(d)
        r.parse()
        secs = []
        for s in r.secs:
            space = "PM" if s["flags"] == 1 else "DM"
            ws = 6 if space == "PM" else 5
            words = [int.from_bytes(s["data"][ws * i:ws * i + (6 if space == "PM" else 4)], "big")
                     for i in range(s["size"] // ws)]
            relocs = [C.Reloc(v, r.byidx[x]["name"], t) for v, x, t in s["relocs"]]
            secs.append(C.Section(s["name"], space, words, relocs))
        names = [s.name for s in secs]
        syms = [C.Symbol(sy["name"], sy["value"], None if sy["scnum"] == 0 else names[sy["scnum"] - 1], sy["sclass"])
                for sy in r.syms]
        return secs, syms

    pb = facts["layout"]["priv_base"]
    reader_rejects("private word not zero", lambda s, y: s[1].words.__setitem__(pb + 1, 5))
    reader_rejects("circ pointer relocation removed", lambda s, y: setattr(
        s[1], "relocs", [r for r in s[1].relocs if r.symbol != "_priv"]))
    reader_rejects("circ pointer outside the region", lambda s, y: s[1].words.__setitem__(pb + 8, pb + 40))
    reader_rejects("_priv at the wrong word", lambda s, y: next(x for x in y if x.name == "_priv").__setattr__(
        "value", pb + 1))
    reader_rejects("_out1 at the wrong word", lambda s, y: next(x for x in y if x.name == "_out1").__setattr__(
        "value", 5))
    reader_rejects("f32 pad range", lambda s, y: s[2].words.__setitem__(7, 0))
    reader_rejects("pad type", lambda s, y: s[2].words.__setitem__(6, 0x8005))
    reader_rejects("input site field not 0", lambda s, y: s[0].words.__setitem__(4, s[0].words[4] | 1))
    reader_rejects("_priv site outside region", lambda s, y: s[0].words.__setitem__(0, (s[0].words[0] & ~0xFFFFFFFF)
                                                                                    | (pb + 12)))
    reader_rejects("internal jump target outside seg_sync", lambda s, y: s[0].words.__setitem__(
        20, (s[0].words[20] & ~0xFFFFFF) | 99))
    reader_rejects("conditional exit", lambda s, y: s[0].words.__setitem__(23, s[0].words[23] & ~(0x1F << 33)))
    reader_rejects("input pointer relocation missing", lambda s, y: setattr(
        s[1], "relocs", [r for r in s[1].relocs if r.symbol != "input0"]))
    reader_rejects("syncCycles below the code length", lambda s, y: s[2].words.__setitem__(3, 3))
    other = os.path.join(a.root, rows["kscalar"]["abi"])
    reader_rejects("--abi of another kernel", abi_path=other)
    # G4-A4 scratch words (kroute: s.2 layout 10 words, scratch d = 10, s = 11)
    kr = rows["kroute"]
    krp = assemble(a, os.path.join(a.root, kr["source"]), os.path.join(a.work, "kroute.obj.json"))
    kra = W.parse_abi(os.path.join(a.root, kr["abi"]))
    with open(krp, encoding="utf-8") as fh:
        kr_obj = json.load(fh)

    def kr_rejects(what, mutate, needle):
        o = copy.deepcopy(kr_obj)
        mutate(o)
        p = os.path.join(a.work, "bad_kroute.obj.json")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(o, separators=(",", ":")) + "\n")
        try:
            W.build(W.read_obj(p), kra)
            check(False, f"writer accepted: {what}")
        except (W.KmodError, flow_model.FlowError, C.WriterError) as e:
            check(needle in str(e), f"writer refuses {what} for another reason: {e}")
            print(f"writer refuses {what}: {e}")

    def priv_at(o, word, k):
        next(r for r in o["relocs"] if r["word"] == word).update(addend=k)
        o["words"][word] = f"{(int(o['words'][word], 16) & ~0xFFFFFFFF) | k:012x}"

    kr_rejects("scratch gap (s at 12, 11 unused)", lambda o: (priv_at(o, 9, 12), priv_at(o, 10, 12)), "gap")
    kr_rejects("scratch past the layout leaving a gap (d at 11 only)",
               lambda o: (priv_at(o, 4, 11), priv_at(o, 5, 11), priv_at(o, 9, 13), priv_at(o, 10, 13)), "gap")
    kr_rejects("scratch referenced only by Type 17", lambda o: priv_at(o, 0, 12), "Type 17")
    kr_rejects("scratch word never read (M1 loads d)", lambda o: priv_at(o, 10, 10), "never read")
    kr_rejects("scratch word never written (s stored to d)", lambda o: priv_at(o, 9, 10), "never written")
    data_kr, facts_kr = W.build(W.read_obj(krp), kra)
    check(facts_kr["layout"]["scratch"] == [{"off": 10, "seg_mod_word": 21}, {"off": 11, "seg_mod_word": 22}]
          and facts_kr["layout"]["slot_words"] == 10 and facts_kr["layout"]["priv_size"] == 12, "kroute scratch facts")
    good_kr = os.path.join(a.work, "good_kroute.dsp")
    with open(good_kr, "wb") as fh:
        fh.write(data_kr)
    krabi = os.path.join(a.root, kr["abi"])
    check(read_module.read(good_kr, krabi)[1] == [], "baseline kroute module not reader-clean")

    def kr_reader_rejects(what, mut, needle):
        o = W.read_obj(krp)
        d, _ = W.build(o, kra)
        r = read_module.Reader(d)
        r.parse()
        secs = []
        for sx in r.secs:
            space = "PM" if sx["flags"] == 1 else "DM"
            ws = 6 if space == "PM" else 5
            words = [int.from_bytes(sx["data"][ws * i:ws * i + (6 if space == "PM" else 4)], "big")
                     for i in range(sx["size"] // ws)]
            secs.append(C.Section(sx["name"], space, words,
                                  [C.Reloc(v, r.byidx[x]["name"], t) for v, x, t in sx["relocs"]]))
        names = [x.name for x in secs]
        syms = [C.Symbol(sy["name"], sy["value"], None if sy["scnum"] == 0 else names[sy["scnum"] - 1], sy["sclass"])
                for sy in r.syms]
        mut(secs)
        p = os.path.join(a.work, "mut_kroute.dsp")
        with open(p, "wb") as fh:
            fh.write(C.build(secs, syms))
        _, errs = read_module.read(p, krabi)
        check(any(needle in e for e in errs), f"reader accepted or other reason: {what}: {errs}")
        print(f"reader rejects {what}: {errs[:2]}")
        return p

    kpb = facts_kr["layout"]["priv_base"]
    kr_reader_rejects("unreferenced private word after the scratch words", lambda x: x[1].words.append(0),
                      "not referenced")
    kr_reader_rejects("scratch word referenced by Type 17", lambda x: x[0].words.__setitem__(
        0, (x[0].words[0] & ~0xFFFFFFFF) | (kpb + 11)), "other than Type 14")
    kr_reader_rejects("scratch word never read", lambda x: x[0].words.__setitem__(
        10, (x[0].words[10] & ~0xFFFFFFFF) | (kpb + 10)), "never read")
    nz = kr_reader_rejects("scratch word not 0", lambda x: x[1].words.__setitem__(kpb + 11, 7), "initial values")
    tool = os.path.join(MOD, "loader", "link_image.py")
    r = run([sys.executable, "-I", tool, nz, "--abi", krabi])
    check(r.returncode == 1 and "not 0" in r.stderr, f"link_image accepted a non-zero scratch word: {r.stderr}")
    big = os.path.join(a.work, "big.abi")
    with open(big, "w", encoding="utf-8") as fh:
        fh.write("kernel kroute\nslot 0 buf circ f32 0xC240 16 0xC210\n")
    r = run([sys.executable, "-I", tool, good_kr, "--abi", big])
    check(r.returncode == 1 and r.stdout == "", f"link_image accepted an .abi layout larger than the region: {r.stderr}")
    r = run([sys.executable, "-I", tool, good_kr])
    check(r.returncode == 0 and json.loads(r.stdout)["private"]["scratch"] is None, "link_image without --abi")
    # link_image: bad placements and maps
    for args, rc, what in ((["--pm-base", "0x8100"], 1, "PM placement in the OS reservation"),
                           (["--pm-base", "0x97F0"], 1, "seg_sync past the PM heap"),
                           (["--dm-base", "0xDFF0"], 1, "seg_mod past the DM heap"),
                           (["--input", "input1=0xC100"], 1, "input beyond numIn"),
                           (["--input", "input0=0x10000"], 1, "input address beyond 16 bits"),
                           (["--input", "foo=1"], 2, "bad map key"),
                           (["--dsp", "6"], 1, "dsp 6")):
        r = run([sys.executable, "-I", tool, good] + args)
        check(r.returncode == rc and r.stdout == "", f"link_image {what}: exit {r.returncode}")
    r = run([sys.executable, "-I", tool, good, "--loader", "upstream", "--sndpulsar", os.path.join(a.work, "none")])
    check(r.returncode == 77, "link_image --loader upstream without a checkout must skip (77)")
    # pins (no upstream code involved): a checkout whose files match no pin, an unknown pin, and the
    # tools/ restriction of the harness on a synthetic directory
    fake = os.path.join(a.work, "fake_checkout")
    os.makedirs(os.path.join(fake, "tools"), exist_ok=True)
    for f in ("pulsar_modules.py", "pulsar_boards.py", "sc_decode.py", "sharc_dis.py"):
        with open(os.path.join(fake, "tools", f), "w", encoding="utf-8") as fh:
            fh.write("X = 1\n")
    with open(os.path.join(fake, "tools", "unpinned.py"), "w", encoding="utf-8") as fh:
        fh.write("Y = 2\n")
    harness = os.path.join(MOD, "loader", "upstream_harness.py")
    for extra, what in (([], "matches no pin"), (["--pin=ff06f21"], "is not ff06f21"),
                        (["--pin=6a1f116"], "is not 6a1f116"), (["--pin=f13e583"], "is not f13e583"),
                        (["--pin=bogus"], "unknown pin")):
        r = run([sys.executable, "-I", harness, f"--sndpulsar={fake}"] + extra + ["disasm", "0"])
        check(r.returncode == 77 and "SKIP" in r.stderr, f"harness: checkout that {what} must skip (77)")
    r = run([sys.executable, "-I", tool, good, "--loader", "both", "--sndpulsar", fake, "--pin", "6a1f116"])
    check(r.returncode == 77, "link_image --pin 6a1f116 on a non-matching checkout must skip (77)")
    probe = ("import sys; sys.path.insert(0, sys.argv[1]); import upstream_harness as H\n"
             "sys.pycache_prefix = sys.argv[3]\n"
             "H._restrict_tools(sys.argv[2], {'sc_decode.py'}); sys.path.insert(0, sys.argv[2])\n"
             "import sc_decode\n"
             "try:\n    import unpinned\nexcept RuntimeError:\n    sys.exit(3)\nsys.exit(0)\n")
    r = run([sys.executable, "-I", "-B", "-c", probe, os.path.join(MOD, "loader"), os.path.join(fake, "tools"),
             os.path.join(a.work, "nopyc")])
    check(r.returncode == 3, f"harness: import of an unpinned tools/ file must be blocked (exit {r.returncode})")


# ------------------------------------------------------------------ flow cycle model
FLOW_CASES = [  # (name, body, trips, expected cycles or None for a refusal); all have the exit appended
    ("straight + entry stall", "R0 = DM(input0, I7);\nF1 = F0 * F0;\nJUMP ret_sync (DB);\nDM(_out0, I7) = R1;\nNOP;",
     {}, 6),
    ("1-word loop N=2 (+2)", "R1 = 0x0;\nLCNTR = 2, DO e UNTIL LCE;\ne: F1 = F1 + F1;\n" + "X", {}, 9),
    ("1-word loop N=3", "R1 = 0x0;\nLCNTR = 3, DO e UNTIL LCE;\ne: F1 = F1 + F1;\n" + "X", {}, 8),
    ("2-word loop N=1 (+2)", "R1 = 0x0;\nLCNTR = 1, DO e UNTIL LCE;\nF1 = F1 + F1;\ne: F2 = F2 + F1;\nX", {}, 9),
    ("2-word loop N=2", "R1 = 0x0;\nLCNTR = 2, DO e UNTIL LCE;\nF1 = F1 + F1;\ne: F2 = F2 + F1;\nX", {}, 9),
    ("non-delayed conditional jump", "R1 = 0x0;\nCOMP(F1, F1);\nIF EQ JUMP (PC, b);\nF1 = F1 + F1;\nb: X", {}, 8),
    ("DAG write then DAG use", "R0 = 0x0;\nM0 = 1;\nR1 = DM(I0, M0);\nX", {}, 7),
    ("CALL / RTS non-delayed", "CALL (PC, s);\nX\ns: F1 = F1 + F1;\nRTS;", {}, 10),
    ("register loop, bound 5", "R1 = 0x5;\nLCNTR = R1, DO e UNTIL LCE;\nF1 = F1 + F1;\ne: F2 = F2 + F1;\nX",
     {1: 5}, 17),
    ("nested loops", "LCNTR = 3, DO eo UNTIL LCE;\nLCNTR = 2, DO ei UNTIL LCE;\nF1 = F1 + F1;\nF2 = F2 + F2;\n"
     "ei: F3 = F3 + F3;\neo: F4 = F4 + F4;\nX", {}, 28),
    ("register loop without bound", "R1 = 0x5;\nLCNTR = R1, DO e UNTIL LCE;\ne: F1 = F1 + F1;\nX", {}, None),
    ("backward jump", "b: F1 = F1 + F1;\nIF EQ JUMP (PC, b);\nX", {}, None),
    ("branch in the last three loop words", "LCNTR = 4, DO e UNTIL LCE;\nF1 = F1 + F1;\nIF EQ JUMP (PC, x);\n"
     "F2 = F2 + F2;\ne: F3 = F3 + F3;\nx: X", {}, None),
    ("jump into a loop body", "IF EQ JUMP (PC, i);\nLCNTR = 4, DO e UNTIL LCE;\nF1 = F1 + F1;\ni: F2 = F2 + F2;\n"
     "F3 = F3 + F3;\ne: F4 = F4 + F4;\nX", {}, None),
    ("recursion", "CALL (PC, s);\nX\ns: CALL (PC, s);\nRTS;", {}, None),
    ("conditional exit", "IF EQ JUMP ret_sync (DB);\nNOP;\nNOP;\nX", {}, None),
    # G4-A4 routed param: pad read (+1 entry), store, Type 14 load into M0, then the DAG access (+1)
    ("routed param: scratch load into M0 then DAG use", "R2 = DM(input0, I7);\nDM(_priv + 0) = R2;\n"
     "M0 = DM(_priv + 0);\nR1 = DM(I0, M0);\nX", {}, 9),
    ("same, scratch load into a data register (no stall)", "R2 = DM(input0, I7);\nDM(_priv + 0) = R2;\n"
     "R3 = DM(_priv + 0);\nR1 = DM(I0, M0);\nX", {}, 8),
]
EXIT = "JUMP ret_sync (DB);\nNOP;\nNOP;"


def t_cycles(a):
    for name, body, trips, want in FLOW_CASES:
        src = (".SEGMENT /PM seg_sync;\n.EXTERN ret_sync, input0, _out0, _priv;\n.GLOBAL t_sync;\nt_sync:\n"
               + body.replace("X", EXIT) + "\n.ENDSEG;\n")
        p = os.path.join(a.work, "flow.s")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(src)
        r = run([a.asm, "--format", "obj", p])
        if r.returncode:
            check(False, f"{name}: lab-asm refused the probe: {r.stderr.strip()}")
            continue
        obj = json.loads(r.stdout)
        try:
            got = flow_model.model_words([int(w, 16) for w in obj["words"]], obj["relocs"], trips)["sync_cycles"]
        except flow_model.FlowError as e:
            got = None
            print(f"{name}: refused ({e})")
        check(got == want, f"flow model {name}: {got} != {want}")
    words = [0x013E00081000, 0x063E04000000, 0, 0]
    rel = [{"word": 1, "type": 2, "symbol": "ret_sync", "addend": 0}]
    for bad, what in ((0x200000000000, "Type 1 dual move"), (0x120000000000, "Type 14 PM access"),
                      (0xB00000000000, "Type 15 PM access")):
        try:
            flow_model.model_words([bad] + words, [dict(r, word=2) for r in rel])
            check(False, f"flow model accepted {what}")
        except flow_model.FlowError:
            pass
    try:      # LCNTR = 0 (lab-asm refuses it; raw Type 12 word with DATA 0, loop end +1)
        flow_model.model_words([0x0C0000000001] + words, [dict(r, word=2) for r in rel])
        check(False, "flow model accepted LCNTR = 0")
    except flow_model.FlowError:
        pass
    try:
        flow_model.model_words([0x013E00081000], [])
        check(False, "flow model accepted a path falling off the end")
    except flow_model.FlowError:
        pass
    m = flow_model.model_words(words[:1] + words[1:], rel, entry_margin=False)
    check(m["sync_cycles"] == 4, "plain exit without entry margin")


# ------------------------------------------------------------------ T2b labmode1 on contract v0.11
MODE1_FACTS = {"numIn": 0, "numSyncOut": 1, "syncCycles": 5, "syncCycles_model": 5, "size": 823}


# DSP 3 first fit 0x8200/0xC520; word 0 stores to the first slot of DSP 3's sync block: 0xC0E4 under 739a2a6
# (the T2b kit), 0xC144 under f13e583 (module/SYNC-SLOTS.md)
MODE1_SLOT = {"739a2a6": 0xC0E4, "f13e583": 0xC144}


def mode1_words(slot: int) -> list[str]:
    return [f"af7b0000{slot:04x}", "063e04008192", "000000000000", "000000000000"]


def _mode1_image(a, loader="reimpl"):
    """Build labmode1 (modules.tsv row), check its facts, link it on DSP 3 (default first fit)."""
    k = {r["name"]: r for r in kernels()}["labmode1"]
    dsp, facts, obj = build_one(a, k)
    check({x: facts[x] for x in MODE1_FACTS} == MODE1_FACTS, f"labmode1 facts {facts}")
    check(facts["layout"]["priv_size"] == 0 and facts["layout"]["outputs"] ==
          {"_out0": {"slot": "mode1", "type": "i32", "seg_mod_word": 5}}, "labmode1 layout")
    check(facts["sections"]["seg_sync"]["words"] == 4 and facts["sections"]["seg_mod"]["words"] == 7, "PM/DM words")
    check(obj["externs"] == ["_out0", "ret_sync"] and [r["symbol"] for r in obj["relocs"]] == ["_out0", "ret_sync"],
          "labmode1 relocations")
    cmd = [sys.executable, "-I", os.path.join(MOD, "loader", "link_image.py"), dsp, "--dsp", "3", "--loader", loader,
           "--work", a.work, "--abi", os.path.join(a.root, k["abi"]), "--sndpulsar", a.sndpulsar]
    if a.pin:
        cmd += ["--pin", a.pin]
    driver = pin_driver(a) if loader == "both" else reimpl_check.DEFAULT_DRIVER
    if loader != "both" and a.driver:
        cmd += ["--driver", a.driver]
        driver = a.driver
    r = run(cmd)
    if r.returncode == 77:
        print(r.stderr.strip())
        return None, None
    check(r.returncode == 0, f"labmode1 link_image: {r.stderr.strip()}")
    img = json.loads(r.stdout)
    check(img["loaders"] == (["reimpl", "upstream"] if loader == "both" else ["reimpl"]), f"loaders {img['loaders']}")
    check((img["seg_sync"]["base"], img["seg_mod"]["base"]) == ("0x8200", "0xc520"), "labmode1 DSP 3 placement")
    slot = MODE1_SLOT[driver]
    check(slot == reimpl_check.tcb_base(3, driver) + 4, "MODE1_SLOT")
    check(img["seg_sync"]["words"] == mode1_words(slot), f"labmode1 linked words {img['seg_sync']['words']}")
    check(img["seg_mod"]["words"] == ["00000000", "00000000", "00008200"] + ["00000000"] * 4, "labmode1 seg_mod")
    check(img["inputs"] == {} and img["exit_sites"] == ["0x8201"], "labmode1 inputs / exit")
    check(img["outputs"] == {"_out0": f"0x{slot:04x}"}, f"labmode1 slot {img['outputs']} ({driver})")
    return img, slot


def _mode1_exec(a, sub):
    img, slot = _mode1_image(a)
    if img is None:
        check(False, "labmode1 link_image (reimpl) skipped")
        return None
    words = img["seg_sync"]["words"]
    args = [a.exec, sub, f"{slot:x}", img["ret_sync"][2:]] + ([img["seg_sync"]["base"][2:]] if sub == "run" else [])
    r = run(args + words)
    print(r.stdout.strip())
    if r.returncode == 77:
        print(r.stderr.strip())
        return 77 if not FAILS else None
    check(r.returncode == 0, f"module_kernel_exec_v11 {sub}: exit {r.returncode}: {r.stderr.strip()}")
    return None


def t_mode1_link3(a):
    """link_image --dsp 3 --loader both (requires the pinned checkout; skips 77 without it)."""
    if _harness(a, ["disasm", "000000000000"]).returncode != 0:
        print("SKIP: upstream checkout absent or not the pinned files")
        return 77
    img, _ = _mode1_image(a, "both")
    if img is None:
        return 77
    print(json.dumps(img["outputs"]), img["seg_sync"]["words"])
    return None


def t_mode1_decode(a):
    return _mode1_exec(a, "decode")


def t_mode1_exec(a):
    return _mode1_exec(a, "run")


CASES = {"mode1_decode": t_mode1_decode, "mode1_link3": t_mode1_link3, "mode1_exec": t_mode1_exec, "build": t_build, "reader": t_reader, "inspector": t_inspector, "reimpl": t_reimpl,
         "upstream": t_upstream, "link": t_link, "rack": t_rack, "negative": t_negative, "cycles": t_cycles}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=sorted(CASES))
    ap.add_argument("--asm", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--sndpulsar", default="")
    ap.add_argument("--pin", default="")
    ap.add_argument("--require-upstream", action="store_true")
    ap.add_argument("--exec", default="", help="module_kernel_exec_v11 (mode1_* cases)")
    ap.add_argument("--driver", default="", choices=("",) + reimpl_check.DRIVERS,
                    help="mode1_decode/mode1_exec: link with this sync-block model (default: link_image's)")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    rc = CASES[a.case](a)
    if rc == 77:
        return 77
    print(f"{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
