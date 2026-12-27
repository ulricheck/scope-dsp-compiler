"""Helpers for the contract v0.3 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)


def gen_v3(seed, count, mode):
    return run_script("generate_v3.py", "--seed", seed, "--count", count, "--mode", mode).stdout


def rows_v3(seed, count, mode):
    return json.loads(gen_v3(seed, count, mode))["rows"]
