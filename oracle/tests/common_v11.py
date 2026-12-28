"""Helpers for the contract v0.11 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)

COUNT = 1024


def gen_v11(seed=21065, count=COUNT):
    return run_script("generate_v11.py", "--seed", seed, "--count", count).stdout


def rows_v11(seed=21065, count=COUNT):
    return json.loads(gen_v11(seed, count))["rows"]
