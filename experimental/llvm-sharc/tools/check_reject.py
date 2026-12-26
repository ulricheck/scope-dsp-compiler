#!/usr/bin/env python3
"""llvm_sharc.reject: every case in negative/cases.tsv must be rejected with
exit status 2 and a diagnostic containing the expected text; no assembly may
be written. Usage: check_reject.py <sharc-kc> <llvm-sharc dir>"""
import os
import subprocess
import sys
import tempfile


def main():
    kc, root = sys.argv[1:3]
    neg = os.path.join(root, "negative")
    rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(neg, "cases.tsv"))][1:]
    bad = 0
    with tempfile.TemporaryDirectory() as td:
        for case, expect in rows:
            out = os.path.join(td, case + ".s")
            p = subprocess.run([kc, os.path.join(neg, case + ".ll"), "--abi", os.path.join(neg, case + ".abi"), "-o", out],
                               capture_output=True, text=True)
            ok = p.returncode == 2 and expect in p.stderr and not os.path.exists(out)
            print(f"{'ok  ' if ok else 'FAIL'} {case}: exit {p.returncode}: {p.stderr.strip().splitlines()[0] if p.stderr.strip() else ''}")
            if not ok:
                print(f"     expected exit 2 and text: {expect}\n     stderr: {p.stderr}")
                bad += 1
    if len(rows) < 10:
        print("FAIL: fewer than 10 negative cases")
        bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
