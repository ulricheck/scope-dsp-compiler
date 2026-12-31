#!/usr/bin/env python3
"""module.syncslots.* CTest driver: cross-DSP sync-output slots (module/SYNC-SLOTS.md, D-048).

Synthetic modules with N sync outputs (each written once, then JUMP ret_sync (DB)) are built with
the lane's writer and linked by loader/reimpl_check.link_image and loader/link_image.py. Offline
only, no upstream code unless CASE is `fork`. Exit 0 pass, 1 fail, 77 skip.

usage: test_sync_slots.py CASE --work DIR [--sndpulsar DIR] [--pin f13e583|6a1f116]
CASE: capacity full local shared dsp5 cli (default driver f13e583), driver739 (the same with 739a2a6), fork
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
for sub in ("writer", "cycles", "loader"):
    sys.path.insert(0, os.path.join(MOD, sub))

import os_stub  # noqa: E402
import reimpl_check as R  # noqa: E402
import write_kernel_module as W  # noqa: E402

FAILS: list[str] = []
COMM_BASE = 0xC080
# Expected per driver model (DOC-3P, module/SYNC-SLOTS.md): span between blocks, capacity DSPs 0-4, DSP 5.
MODEL = {"f13e583": (0x40, 28, 156), "739a2a6": (0x20, 12, 236)}
DRIVER = R.DEFAULT_DRIVER


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def make_module(work: str, n: int) -> str:
    """N sync outputs, no inputs: DM(_out<j>, I7) = R0 for each j, JUMP ret_sync (DB), NOP, NOP."""
    os.makedirs(work, exist_ok=True)
    path = os.path.join(work, f"so{n}.dsp")
    if os.path.exists(path):
        return path
    abi_path = os.path.join(work, f"so{n}.abi")
    with open(abi_path, "w", encoding="utf-8") as fh:
        fh.write(f"kernel so{n}\ncode_base 0x9000\nret_sync 0x8192\n")
        for j in range(n):
            fh.write(f"slot {j} o{j} sync_out f32 0x{0xC104 + 2 * j:04X}\n")
    words = [0xAF0000000000] * n + [0x063E04000000, 0, 0]
    relocs = [{"word": j, "type": 3, "symbol": f"_out{j}", "addend": 0} for j in range(n)]
    relocs.append({"word": n, "type": 2, "symbol": "ret_sync", "addend": 0})
    data, _ = W.build({"words": words, "relocs": relocs, "entry": f"so{n}_sync"}, W.parse_abi(abi_path))
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def slot(dsp: int, k: int, driver: str | None = None) -> int:
    """k-th allocated slot (k = 0, 1, ...): base + 4 + 2k (fork pulsar_modules.py 739a2a6 :742, f13e583 :743)."""
    return COMM_BASE + MODEL[driver or DRIVER][0] * dsp + 4 + 2 * k


def cap(driver: str | None = None) -> int:
    return MODEL[driver or DRIVER][1]


def own(img: dict, j: int) -> int:
    return int(img["seg_mod"]["base"], 16) + 5 + j


def site_addr(img: dict, j: int) -> int:
    return int(img["seg_sync"]["words"][j], 16) & 0xFFFFFFFF


def reject(fn) -> str:
    try:
        fn()
    except R.LoaderReject as e:
        return str(e)
    return ""


def link(m, **kw):
    return R.link_image(m, driver=DRIVER, **kw)


def t_capacity(a):
    span, each, last = MODEL[DRIVER]
    check([R.sync_slot_capacity(d, DRIVER) for d in range(6)] == [each] * 5 + [last], f"capacity {each} x5, {last} on DSP 5")
    check([R.tcb_base(d, DRIVER) for d in range(6)] == [COMM_BASE + span * d for d in range(6)], "block bases")
    check(os_stub.COMM_BASE == COMM_BASE and R.SYNC_SPAN[DRIVER] == span, "constants")
    for d in range(5):   # the last slot ends 3 words below the next block (EOM + spare word)
        check(slot(d, each - 1) + 2 <= COMM_BASE + span * (d + 1) - 2, f"DSP{d} last slot inside its block")
    check(slot(5, last - 1) + 2 <= 0xC300 - 2, "DSP 5 last slot below the PC window")
    if DRIVER == R.DEFAULT_DRIVER:
        check(R.sync_slot_capacity(3) == each and R.tcb_base(3) == COMM_BASE + span * 3, "default driver")
        check("unknown driver" in reject(lambda: R.sync_slot_capacity(3, "bogus")), "unknown driver refused")


def t_full(a):
    n = cap() + 5
    m = make_module(a.work, n)
    for d in range(5):
        e = reject(lambda: link(m, dsp=d))
        check("sync block full" in e and f"{n} of {n}" in e and f"holds {cap()}" in e, f"DSP{d} all {n} shared: {e!r}")
    check(link(m, dsp=3, shared=list(range(cap())))["outputs"][f"_out{cap() - 1}"] == f"0x{slot(3, cap() - 1):04x}",
          f"{cap()} shared on DSP 3 fit")
    e = reject(lambda: link(m, dsp=3, shared=list(range(cap() + 1))))
    check(f"{cap() + 1} of {n}" in e, f"{cap() + 1} shared on DSP 3 refused: {e!r}")


def t_local(a):
    for n in (17, 64):
        m = make_module(a.work, n)
        for d in (0, 3):
            img = link(m, dsp=d, shared=[])
            for j in range(n):
                check(img["outputs"][f"_out{j}"] == f"0x{own(img, j):04x}" and site_addr(img, j) == own(img, j),
                      f"n={n} DSP{d} _out{j} keeps its own word")


def t_shared(a):
    m = make_module(a.work, 17)
    pick = [16, 0, 5]
    img = link(m, dsp=3, shared=pick)
    for k, j in enumerate(sorted(pick)):
        check(img["outputs"][f"_out{j}"] == f"0x{slot(3, k):04x}" and site_addr(img, j) == slot(3, k),
              f"_out{j} -> slot {k}")
    for j in set(range(17)) - set(pick):
        check(site_addr(img, j) == own(img, j), f"_out{j} unshared")
    check(link(m, dsp=3, shared=list(range(12))) == link(m, dsp=3, shared=list(range(11, -1, -1))),
          "order of the list does not matter (ascending)")
    for bad in ([17], [1, 1], [-1]):
        check("not distinct indices" in reject(lambda: link(m, dsp=3, shared=bad)), f"shared {bad} refused")
    # default (all) unchanged for a module that fits: slots in output order
    m4 = make_module(a.work, 4)
    img = link(m4, dsp=3)
    check(img == link(m4, dsp=3, shared=None) == link(m4, dsp=3, shared=[0, 1, 2, 3]), "None = all")
    check([img["outputs"][f"_out{j}"] for j in range(4)] == [f"0x{slot(3, k):04x}" for k in range(4)], "default all")
    # the two models differ in the slot addresses only
    other = next(x for x in MODEL if x != DRIVER)
    o = R.link_image(m, dsp=3, shared=pick, driver=other)
    img17 = link(m, dsp=3, shared=pick)
    diff = sorted(k for k in img17 if img17[k] != o.get(k))
    check(diff == ["outputs", "seg_sync"], f"{DRIVER} vs {other}: differ in {diff}")
    check([site_addr(o, j) for j in sorted(pick)] == [slot(3, k, other) for k in range(3)], f"{other} slots")


def t_dsp5(a):
    last = MODEL[DRIVER][2]
    m = make_module(a.work, 64)
    img = link(m, dsp=5)
    check(img["outputs"]["_out63"] == f"0x{slot(5, 63):04x}" and slot(5, 63) + 1 < 0xC300, "64 slots on DSP 5")
    check(link(make_module(a.work, last), dsp=5)["outputs"][f"_out{last - 1}"] == f"0x{slot(5, last - 1):04x}",
          f"{last} on DSP 5")
    check(f"{last + 1} of {last + 1}" in reject(lambda: link(make_module(a.work, last + 1), dsp=5)),
          f"{last + 1} refused on DSP 5")


def run_li(args):
    cmd = [sys.executable, "-I", "-B", os.path.join(MOD, "loader", "link_image.py")] + args
    return subprocess.run(cmd, capture_output=True, text=True)


def t_cli(a):
    n = cap() + 5
    m = make_module(a.work, n)
    drv = ["--driver", DRIVER] if DRIVER != R.DEFAULT_DRIVER else []
    r = run_li([m, "--dsp", "3"] + drv)
    check(r.returncode == 1 and "sync block full" in r.stderr, f"cli default all: rc {r.returncode} {r.stderr!r}")
    r = run_li([m, "--dsp", "3", "--shared-outputs", "none"] + drv)
    check(r.returncode == 0, f"cli none: rc {r.returncode} {r.stderr!r}")
    if r.returncode == 0:
        img = json.loads(r.stdout)
        check(img["outputs"][f"_out{n - 1}"] == f"0x{own(img, n - 1):04x}", "cli none: own word")
    r = run_li([m, "--dsp", "3", "--shared-outputs", "16,2"] + drv)
    check(r.returncode == 0 and json.loads(r.stdout)["outputs"]["_out16"] == f"0x{slot(3, 1):04x}",
          f"cli list: rc {r.returncode} {r.stderr!r}")
    r = run_li([m, "--dsp", "3", "--shared-outputs", ",".join(map(str, range(cap())))] + drv)
    check(r.returncode == 0, f"cli {cap()} shared: rc {r.returncode} {r.stderr!r}")
    for bad in ("x", "1,1", "01", ""):
        r = run_li([m, "--dsp", "3", "--shared-outputs", bad] + drv)
        check(r.returncode == 2, f"cli {bad!r}: rc {r.returncode}")
    r = run_li([m, "--dsp", "3", "--driver", "bogus"])
    check(r.returncode == 2, f"cli --driver bogus: rc {r.returncode}")


def t_driver739(a):
    """The 739a2a6 model (kits up to round 6) stays reachable: every case above with driver 739a2a6."""
    global DRIVER
    DRIVER = "739a2a6"
    for t in (t_capacity, t_full, t_local, t_shared, t_dsp5, t_cli):
        t(a)
    check(slot(3, 0) == 0xC0E4 and slot(3, 0, "f13e583") == 0xC144, "DSP 3 first slot 0xC0E4 / 0xC144")


def t_fork(a):
    """--loader both against the owner's fork at --pin (f13e583, or 6a1f116 = the 739a2a6 loader files):
    the two loaders give the same image, and the fork refuses one output more than the block holds."""
    global DRIVER
    if not a.sndpulsar:
        print("SKIP: no fork checkout (LAB_SNDPULSAR_FORK_DIR / LAB_SNDPULSAR_FORK_DIR_OLD)")
        return 77
    DRIVER = R.PIN_DRIVER[a.pin]
    n = cap() + 1
    m = make_module(a.work, n)
    pin = ["--sndpulsar", a.sndpulsar, "--pin", a.pin, "--work", a.work]
    for spec in ("none", f"0,5,{n - 1}", ",".join(str(j) for j in range(cap()))):
        r = run_li([m, "--dsp", "3", "--loader", "both", "--shared-outputs", spec] + pin)
        if r.returncode == 77:
            print(r.stderr.strip())
            return 77
        check(r.returncode == 0, f"fork {spec}: rc {r.returncode} {r.stderr[-600:]!r}")
        if r.returncode == 0 and spec != "none":
            img = json.loads(r.stdout)
            check(img["outputs"]["_out0"] == f"0x{slot(3, 0):04x}", f"fork {spec}: first slot {img['outputs']['_out0']}")
    r = run_li([m, "--dsp", "3", "--loader", "upstream"] + pin)
    check(r.returncode == 1 and "sync block full" in r.stderr, f"fork all {n} refused too: {r.stderr[-300:]!r}")
    other = next(x for x in MODEL if x != DRIVER)
    r = run_li([m, "--dsp", "3", "--loader", "both", "--driver", other, "--shared-outputs", "none"] + pin)
    check(r.returncode == 2 and "differs from the upstream pin" in r.stderr, f"--driver {other} on pin {a.pin}: rc {r.returncode}")
    return 0


def t_bus(a):
    """f13e583 daemon bus check (pulsard.py:353-366) in reimpl_check / link_image --rate --pc-window --used."""
    check([R.bus_words(r) for r in (32000, 44100, 48000, 96000)] == [793, 536, 481, 168], "bus_words Pulsar II")
    check(R.bus_words(44100, 14) == 472 and R.bus_words(48000, 14) == 417 and R.bus_words(96000, 14) == 104,
          "bus_words SCOPE (14 DSPs), as the fork's test_sync_slots.py")
    check(R.PC_WINDOW == {"stereo": 2, "bridge16": 18, "bridge64": 66, "glide": 74}, "pc_window presets")
    # default 44.1 kHz, 64 bridge channels: 469 > 296 block slots, the blocks are the limit
    check([R.slot_limit(d) for d in range(6)] == [28] * 5 + [156], "44.1 kHz: blocks are the limit")
    check(R.slot_limit(5, rate=96000) == 101 and R.slot_limit(3, rate=96000) == 28, "96 kHz: DSP 5 bus-limited to 101")
    check(R.slot_limit(5, rate=96000, pc_window=74) == 93 and R.slot_limit(3, rate=96000, used=100) == 1
          and R.slot_limit(3, rate=96000, used=101) == 0, "96 kHz with glide lines / used slots")
    check(R.slot_limit(5, "739a2a6", rate=96000) == 236, "739a2a6: no bus check")
    m = make_module(a.work, 160)
    img = R.link_image(m, dsp=5, shared=list(range(101)), rate=96000)
    check(img["outputs"]["_out100"] == f"0x{slot(5, 100):04x}", "101 slots on DSP 5 at 96 kHz")
    e = reject(lambda: R.link_image(m, dsp=5, shared=list(range(102)), rate=96000))
    check("bus between the DSPs is full at 96000 Hz" in e and "room for 101" in e, f"102 at 96 kHz: {e!r}")
    e = reject(lambda: R.link_image(m, dsp=3, shared=list(range(29)), rate=96000))
    check("sync block full" in e, f"DSP 3 at 96 kHz: the block, not the bus: {e!r}")
    e = reject(lambda: R.link_image(m, dsp=3, shared=list(range(29)), rate=96000, used=110))
    check("bus between" in e and "room for 0" in e, f"used 110 at 96 kHz: {e!r}")
    check(R.link_image(m, dsp=5, shared=list(range(102)), rate=96000, driver="739a2a6")["outputs"]["_out101"]
          == f"0x{slot(5, 101, '739a2a6'):04x}", "739a2a6 ignores the bus")
    check(R.link_image(m, dsp=5, shared=list(range(156))) == R.link_image(m, dsp=5, shared=list(range(156)), rate=44100,
                                                                     pc_window=66, used=0), "defaults")
    for bad in (dict(rate=22050), dict(pc_window=1), dict(used=-1)):
        check("out of range" in reject(lambda: R.link_image(m, dsp=3, shared=[], **bad)), f"{bad} refused")
    r = run_li([m, "--dsp", "5", "--shared-outputs", ",".join(map(str, range(102))), "--rate", "96000"])
    check(r.returncode == 1 and "bus between" in r.stderr, f"cli --rate 96000: rc {r.returncode}")
    r = run_li([m, "--dsp", "5", "--shared-outputs", ",".join(map(str, range(93))), "--rate", "96000", "--pc-window", "glide"])
    check(r.returncode == 0, f"cli --pc-window glide, 93: rc {r.returncode} {r.stderr[-200:]}")
    r = run_li([m, "--dsp", "5", "--shared-outputs", ",".join(map(str, range(94))), "--rate", "96000", "--pc-window", "74"])
    check(r.returncode == 1 and "room for 93" in r.stderr, f"cli --pc-window 74, 94: rc {r.returncode}")
    r = run_li([m, "--dsp", "3", "--shared-outputs", "0", "--rate", "22050"])
    check(r.returncode == 2, f"cli --rate 22050: rc {r.returncode}")


def t_fork_bus(a):
    """The fork's own daemon code (pulsard.py Graph bus methods, run by upstream_harness.py bus) == the model."""
    if not a.sndpulsar:
        print("SKIP: no fork checkout (LAB_SNDPULSAR_FORK_DIR)")
        return 77
    m = make_module(a.work, 160)
    cmd = [sys.executable, "-I", "-B", os.path.join(MOD, "loader", "upstream_harness.py"), f"--sndpulsar={a.sndpulsar}",
           f"--pin={a.pin}", "bus", m, os.path.join(a.work, "bus")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode == 77:
        print(r.stderr.strip())
        return 77
    check(r.returncode == 0, f"harness bus rc {r.returncode}: {r.stdout[-1500:]} {r.stderr[-800:]}")
    if r.returncode == 0:
        rep = json.loads(r.stdout)
        kinds = {c["fork"][1] for c in rep["cases"]}
        check(len(rep["cases"]) == 96 and kinds == {"bus", "block"}, f"cases {len(rep['cases'])}, kinds {kinds}")
        check(all(c["take_back_tried"] == 1 for c in rep["cases"]),
              "the daemon tries once to take an idle slot back, at the refused slot (bus or block)")
        nb = sum(c["fork"][1] == "bus" for c in rep["cases"])
        print(f"fork_bus: {len(rep['cases'])} cases agree ({nb} bus refusals)")
    return 0


CASES = {"capacity": t_capacity, "full": t_full, "local": t_local, "shared": t_shared, "dsp5": t_dsp5,
         "cli": t_cli, "driver739": t_driver739, "fork": t_fork, "bus": t_bus, "fork_bus": t_fork_bus}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=sorted(CASES))
    ap.add_argument("--work", required=True)
    ap.add_argument("--sndpulsar", default="")
    ap.add_argument("--pin", default="f13e583", choices=sorted(R.PIN_DRIVER))
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    rc = CASES[a.case](a)
    if rc == 77:
        return 77
    print(f"{a.case}: {'FAIL' if FAILS else 'ok'} ({len(FAILS)} failures)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
