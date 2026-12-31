"""Helpers for the contract v0.17 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)
from common_v13 import as_row  # noqa: F401

SEED, COUNT = 21717, 512
ROWS_FILE = ORACLE / "v17" / "ops.json"            # the committed seed-21717 output
V16_FILE = ORACLE / "v16" / "ops.json"
_cache = {}


def gen_v17(seed=SEED, count=COUNT):
    key = (seed, count)
    if key not in _cache:
        _cache[key] = run_script("generate_v17.py", "--seed", seed, "--count", count).stdout
    return _cache[key]


def data_v17(seed=SEED, count=COUNT):
    return json.loads(gen_v17(seed, count))
