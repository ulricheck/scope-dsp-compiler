"""Helpers for the contract v0.12 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)

COUNT = 1024
ROWS_FILE = ORACLE / "v12" / "ops.json"            # the committed seed-21065 output
OBSERVED = ROOT / "integration" / "studio_kit" / "observed"
_cache = {}


def gen_v12(seed=21065, count=COUNT):
    key = (seed, count)
    if key not in _cache:
        _cache[key] = run_script("generate_v12.py", "--seed", seed, "--count", count).stdout
    return _cache[key]


def rows_v12(seed=21065, count=COUNT):
    return json.loads(gen_v12(seed, count))["rows"]
