#!/usr/bin/env python3
"""llvm_sharc.abi: manifest/ABI mismatches are rejected (exit 1 for malformed
manifests, exit 2 for kernel/manifest disagreement).
Usage: check_abi.py <sharc-kc> <llvm-sharc dir>"""
import os
import subprocess
import sys
import tempfile

GOOD = "kernel gain_f32\nslot 0 in sync_in f32 0xC100\nslot 1 gain sync_in f32 0xC102\nslot 2 out sync_out f32 0xC104\n"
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
