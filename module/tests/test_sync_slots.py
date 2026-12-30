#!/usr/bin/env python3
"""module.syncslots.* CTest driver: cross-DSP sync-output slots (module/SYNC-SLOTS.md, D-048).

Synthetic modules with N sync outputs (each written once, then JUMP ret_sync (DB)) are built with
the lane's writer and linked by loader/reimpl_check.link_image and loader/link_image.py. Offline
only, no upstream code unless CASE is `fork`. Exit 0 pass, 1 fail, 77 skip.

usage: test_sync_slots.py CASE --work DIR [--sndpulsar DIR]
CASE: capacity full local shared dsp5 cli fork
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
COMM_BASE, SPAN = 0xC080, 0x20


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def make_module(work: str, n: int) -> str:
    """N sync outputs, no inputs: DM(_out<j>, I7) = R0 for each j, JUMP ret_sync (DB), NOP, NOP."""
    os.makedirs(work, exist_ok=True)
    abi_path = os.path.join(work, f"so{n}.abi")
    with open(abi_path, "w", encoding="utf-8") as fh:
        fh.write(f"kernel so{n}\ncode_base 0x9000\nret_sync 0x8192\n")
        for j in range(n):
            fh.write(f"slot {j} o{j} sync_out f32 0x{0xC104 + 2 * j:04X}\n")
    words = [0xAF0000000000] * n + [0x063E04000000, 0, 0]
    relocs = [{"word": j, "type": 3, "symbol": f"_out{j}", "addend": 0} for j in range(n)]
    relocs.append({"word": n, "type": 2, "symbol": "ret_sync", "addend": 0})
    data, _ = W.build({"words": words, "relocs": relocs, "entry": f"so{n}_sync"}, W.parse_abi(abi_path))
    path = os.path.join(work, f"so{n}.dsp")
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def slot(dsp: int, k: int) -> int:
    """k-th allocated slot (k = 0, 1, ...): base + 4 + 2k (fork pulsar_modules.py:743-744)."""
    return COMM_BASE + SPAN * dsp + 4 + 2 * k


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


def t_capacity(a):
    check([R.sync_slot_capacity(d) for d in range(6)] == [12] * 5 + [236], "capacity 12 x5, 236 on DSP 5")
    check(os_stub.COMM_BASE == COMM_BASE and os_stub.TCB_SPAN == SPAN, "constants")
    for d in range(5):   # the 12th slot ends 3 words below the next block (EOM + spare word)
        check(slot(d, 11) + 2 <= COMM_BASE + SPAN * (d + 1) - 2, f"DSP{d} last slot inside its block")


def t_full(a):
    m = make_module(a.work, 17)
    for d in range(5):
        e = reject(lambda: R.link_image(m, dsp=d))
        check("sync block full" in e and "17 of 17" in e and "holds 12" in e, f"DSP{d} all 17 shared: {e!r}")
    check(R.link_image(m, dsp=3, shared=list(range(12)))["outputs"]["_out11"] == f"0x{slot(3, 11):04x}",
          "12 shared on DSP 3 fit")
    e = reject(lambda: R.link_image(m, dsp=3, shared=list(range(13))))
    check("13 of 17" in e, f"13 shared on DSP 3 refused: {e!r}")


def t_local(a):
    for n in (17, 64):
        m = make_module(a.work, n)
        for d in (0, 3):
            img = R.link_image(m, dsp=d, shared=[])
            for j in range(n):
                check(img["outputs"][f"_out{j}"] == f"0x{own(img, j):04x}" and site_addr(img, j) == own(img, j),
                      f"n={n} DSP{d} _out{j} keeps its own word")


def t_shared(a):
    m = make_module(a.work, 17)
    pick = [16, 0, 5]
    img = R.link_image(m, dsp=3, shared=pick)
    for k, j in enumerate(sorted(pick)):
        check(img["outputs"][f"_out{j}"] == f"0x{slot(3, k):04x}" and site_addr(img, j) == slot(3, k),
              f"_out{j} -> slot {k}")
    for j in set(range(17)) - set(pick):
        check(site_addr(img, j) == own(img, j), f"_out{j} unshared")
    check(R.link_image(m, dsp=3, shared=list(range(12))) == R.link_image(m, dsp=3, shared=list(range(11, -1, -1))),
          "order of the list does not matter (ascending)")
    for bad in ([17], [1, 1], [-1]):
        check("not distinct indices" in reject(lambda: R.link_image(m, dsp=3, shared=bad)), f"shared {bad} refused")
    # default (all) unchanged for a module that fits: slots in output order
    m4 = make_module(a.work, 4)
    img = R.link_image(m4, dsp=3)
    check(img == R.link_image(m4, dsp=3, shared=None) == R.link_image(m4, dsp=3, shared=[0, 1, 2, 3]), "None = all")
    check([img["outputs"][f"_out{j}"] for j in range(4)] == [f"0x{slot(3, k):04x}" for k in range(4)], "default all")


def t_dsp5(a):
    m = make_module(a.work, 64)
    img = R.link_image(m, dsp=5)
    check(img["outputs"]["_out63"] == f"0x{slot(5, 63):04x}" and slot(5, 63) + 1 < 0xC300, "64 slots on DSP 5")
    check(R.link_image(make_module(a.work, 236), dsp=5)["outputs"]["_out235"] == f"0x{slot(5, 235):04x}", "236 on DSP 5")
    check("237 of 237" in reject(lambda: R.link_image(make_module(a.work, 237), dsp=5)), "237 refused on DSP 5")


def run_li(args):
    cmd = [sys.executable, "-I", "-B", os.path.join(MOD, "loader", "link_image.py")] + args
    return subprocess.run(cmd, capture_output=True, text=True)


def t_cli(a):
    m = make_module(a.work, 17)
    r = run_li([m, "--dsp", "3"])
    check(r.returncode == 1 and "sync block full" in r.stderr, f"cli default all: rc {r.returncode} {r.stderr!r}")
    r = run_li([m, "--dsp", "3", "--shared-outputs", "none"])
    check(r.returncode == 0, f"cli none: rc {r.returncode} {r.stderr!r}")
    if r.returncode == 0:
        img = json.loads(r.stdout)
        check(img["outputs"]["_out16"] == f"0x{own(img, 16):04x}", "cli none: own word")
    r = run_li([m, "--dsp", "3", "--shared-outputs", "16,2"])
    check(r.returncode == 0 and json.loads(r.stdout)["outputs"]["_out16"] == f"0x{slot(3, 1):04x}",
          f"cli list: rc {r.returncode} {r.stderr!r}")
    for bad in ("x", "1,1", "01", ""):
        r = run_li([m, "--dsp", "3", "--shared-outputs", bad])
        check(r.returncode == 2, f"cli {bad!r}: rc {r.returncode}")


def t_fork(a):
    """--loader both against the owner's fork (pin 6a1f116): the two loaders give the same image."""
    if not a.sndpulsar:
        print("SKIP: no LAB_SNDPULSAR_FORK_DIR")
        return 77
    m = make_module(a.work, 17)
    for spec in ("none", "0,5,16", ",".join(str(j) for j in range(12))):
        r = run_li([m, "--dsp", "3", "--loader", "both", "--sndpulsar", a.sndpulsar, "--pin", "6a1f116",
                    "--shared-outputs", spec, "--work", a.work])
        if r.returncode == 77:
            print(r.stderr.strip())
            return 77
        check(r.returncode == 0, f"fork {spec}: rc {r.returncode} {r.stderr[-600:]!r}")
    r = run_li([m, "--dsp", "3", "--loader", "upstream", "--sndpulsar", a.sndpulsar, "--pin", "6a1f116",
                "--work", a.work])
    check(r.returncode == 1 and "sync block full" in r.stderr, f"fork all 17 refused too: {r.stderr[-300:]!r}")
    return 0


CASES = {"capacity": t_capacity, "full": t_full, "local": t_local, "shared": t_shared, "dsp5": t_dsp5,
         "cli": t_cli, "fork": t_fork}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=sorted(CASES))
    ap.add_argument("--work", required=True)
    ap.add_argument("--sndpulsar", default="")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    rc = CASES[a.case](a)
    if rc == 77:
        return 77
    print(f"{a.case}: {'FAIL' if FAILS else 'ok'} ({len(FAILS)} failures)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
