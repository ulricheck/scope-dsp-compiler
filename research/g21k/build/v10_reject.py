#!/usr/bin/env python3
"""Negative and out-of-contract forms for contract v0.10 (D-030): what a21000/ld21k emit.

SHARC Lab original code (2026-12-28).
usage: v10_reject.py REJECT_V10.tsv NEG_DIR OUT.tsv

Exactly v7_reject.py (same inputs, layout and columns), with tr_check.V10 (the TR Table
B-6 / Type 6 reading, no DATAEX mask) and tr_check.SAME_DAG_RULE (v0.9) set.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tr_check  # noqa: E402
import v7_reject  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: v10_reject.py REJECT_V10.tsv NEG_DIR OUT.tsv")
    tr_check.SAME_DAG_RULE = tr_check.V10 = True
    sys.exit(v7_reject.main(*sys.argv[1:]))
