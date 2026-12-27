"""Helpers for the contract v0.4 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)


def gen_v4(seed, count, mode):
    return run_script("generate_v4.py", "--seed", seed, "--count", count, "--mode", mode).stdout


def rows_v4(seed, count, mode):
    return json.loads(gen_v4(seed, count, mode))["rows"]


def opnd(s):
    return None if s == "-" else int(s, 16)
