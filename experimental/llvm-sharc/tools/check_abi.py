#!/usr/bin/env python3
"""llvm_sharc.abi: manifest/ABI mismatches are rejected (exit 1 for malformed
manifests, exit 2 for kernel/manifest disagreement).
Usage: check_abi.py <sharc-kc> <llvm-sharc dir>"""
import os
import subprocess
import sys
import tempfile

GOOD = "kernel gain_f32\nslot 0 in sync_in f32 0xC100\nslot 1 gain sync_in f32 0xC102\nslot 2 out sync_out f32 0xC104\n"
HERE = os.path.dirname(os.path.abspath(__file__))
DELAYV = open(os.path.join(HERE, "..", "abi", "delayv.abi")).read()
FIR8 = open(os.path.join(HERE, "..", "abi", "fir8.abi")).read()
BIQUAD = open(os.path.join(HERE, "..", "abi", "biquad.abi")).read()
CASES = [
    # (name, manifest text, kernel, expected exit, expected text)
    ("good", GOOD, "gain_f32", 0, ""),
    ("overlap", GOOD.replace("0xC102", "0xC101"), "gain_f32", 1, "overlaps another slot"),
    ("gap", "kernel gain_f32\nslot 0 in sync_in f32 0xC100\nslot 2 out sync_out f32 0xC104\n", "gain_f32", 1, "without gaps"),
    ("badkind", GOOD.replace("sync_out", "output"), "gain_f32", 1, "unknown slot kind"),
    ("type", GOOD.replace("gain sync_in f32", "gain sync_in i32"), "gain_f32", 2, "is declared i32"),
    ("count", "kernel gain_f32\nslot 0 in sync_in f32 0xC100\nslot 1 gain sync_in f32 0xC102\n", "gain_f32", 2,
     "3 arguments but manifest declares 2"),
    ("readonly", GOOD.replace("out sync_out", "out sync_in"), "gain_f32", 2, "(read-only)"),
    ("writeonly", GOOD.replace("in sync_in", "in sync_out"), "gain_f32", 2, "(write-only)"),
    ("name", GOOD.replace("kernel gain_f32", "kernel other"), "gain_f32", 2, "manifest names kernel 'other'"),
    ("maxregs", GOOD + "max_regs 2\n", "gain_f32", 2, "register pressure exceeds max_regs=2"),
    ("state_twice", "kernel onepole\nslot 0 x sync_in f32 0xC100\nslot 1 k param f32 0xC300\n"
     "slot 2 y1 sync_out f32 0xC200\nslot 3 out sync_out f32 0xC104\n", "onepole", 2, "(write-only)"),
    # contract v0.9 array and circular slots (IR-SUBSET-V9.md §1)
    ("v9_good", DELAYV, "delayv", 0, ""),
    ("v9_circ_L", DELAYV.replace("circ     f32 0xC240 16", "circ     f32 0xC240 1025"), "delayv", 1,
     "circular buffer length L must be 2..1024"),
    ("v9_circ_L1", DELAYV.replace("circ     f32 0xC240 16", "circ     f32 0xC240 1"), "delayv", 1,
     "circular buffer length L must be 2..1024"),
    ("v9_circ_type", DELAYV.replace("circ     f32", "circ     i32"), "delayv", 1, "circular buffers hold f32 words"),
    ("v9_circ_self", DELAYV.replace("0xC240 16 0xC210", "0xC240 16 0xC24F"), "delayv", 1, "inside its own buffer"),
    ("v9_circ_overlap", DELAYV.replace("0xC240 16 0xC210", "0xC240 16 0xC302"), "delayv", 1, "overlaps another slot"),
    ("v9_circ_fields", DELAYV.replace("0xC240 16 0xC210", "0xC240 16"), "delayv", 1, "<pointer address>"),
    ("v9_array_len", FIR8.replace("0xC300 8", "0xC300 0"), "fir8", 1, "1..1024"),
    ("v9_array_overlap", FIR8.replace("0xC240 8", "0xC22F 8"), "fir8", 1, "overlaps another slot"),
    ("v9_array_short", FIR8.replace("0xC300 8", "0x1FFFC 8"), "fir8", 1, "0x10000"),
    ("v9_array_kind", FIR8.replace("snap state_array", "snap param_array"), "fir8", 2, "(read-only)"),
    ("v9_circ_kind", DELAYV.replace("buf  circ     f32 0xC240 16 0xC210", "buf  state_array f32 0xC240 16"), "delayv", 2,
     "circular buffer"),
    # IR-SUBSET-V13.md §2: the spill area
    ("v13_spill_good", BIQUAD + "max_regs 6\nspill 0xC3C0 16\n", "biquad", 0, ""),
    ("v13_spill_unused", BIQUAD + "spill 0xC3C0 16\n", "biquad", 0, ""),
    ("v13_maxregs_noarea", BIQUAD + "max_regs 6\n", "biquad", 2, "the .abi declares no spill area"),
    ("v13_spill_small", BIQUAD + "max_regs 6\nspill 0xC3C0 1\n", "biquad", 2, "needs 2 spill words, but the .abi spill area has 1"),
    ("v13_spill_len0", BIQUAD + "spill 0xC3C0 0\n", "biquad", 1, "the spill area must be 1..256 words"),
    ("v13_spill_len257", BIQUAD + "spill 0xC400 257\n", "biquad", 1, "the spill area must be 1..256 words"),
    ("v13_spill_overlap", BIQUAD + "spill 0xC1F0 17\n", "biquad", 1, "the spill area overlaps a slot word"),
    ("v13_spill_overlap_sync", BIQUAD + "spill 0xC105 4\n", "biquad", 1, "the spill area overlaps a slot word"),
    ("v13_spill_shortword", BIQUAD + "spill 0xFFFC 8\n", "biquad", 1, "short-word space"),
    ("v13_spill_wrap", BIQUAD + "spill 0xFFFFFFF0 32\n", "biquad", 1, "spill"),
    ("v13_spill_twice", BIQUAD + "spill 0xC3C0 4\nspill 0xC3D0 4\n", "biquad", 1, "duplicate spill line"),
    ("v13_spill_fields", BIQUAD + "spill 0xC3C0\n", "biquad", 1, "expected: spill <DM address> <N>"),
]


def main():
    kc, root = sys.argv[1:3]
    bad = 0
    with tempfile.TemporaryDirectory() as td:
        for name, text, kernel, code, expect in CASES:
            abi = os.path.join(td, name + ".abi")
            open(abi, "w").write(text)
            p = subprocess.run([kc, os.path.join(root, "kernels", kernel + ".ll"), "--abi", abi, "-o", os.path.join(td, name + ".s")],
                               capture_output=True, text=True)
            ok = p.returncode == code and expect in p.stderr
            print(f"{'ok  ' if ok else 'FAIL'} {name}: exit {p.returncode} {p.stderr.strip()[:140]}")
            bad += not ok
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
