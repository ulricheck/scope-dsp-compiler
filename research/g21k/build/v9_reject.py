#!/usr/bin/env python3
"""Negative and out-of-contract forms for contract v0.9 (D-029): what a21000/ld21k emit.

SHARC Lab original code (2026-12-27).
usage: v9_reject.py REJECT_V9.tsv NEG_DIR OUT.tsv

Exactly v7_reject.py (same inputs, layout and columns), with tr_check.SAME_DAG_RULE set:
the TR rule "the ureg may not be from the same DAG as Ia/Mb" (TR A-33, A-65) makes
such rows not-in-tr.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tr_check  # noqa: E402
import v7_reject  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: v9_reject.py REJECT_V9.tsv NEG_DIR OUT.tsv")
    tr_check.SAME_DAG_RULE = True
    sys.exit(v7_reject.main(*sys.argv[1:]))
