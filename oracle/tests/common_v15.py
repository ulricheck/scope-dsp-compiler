"""Helpers for the contract v0.15 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)
from common_v13 import as_row  # noqa: F401
from common_v14 import flags  # noqa: F401

SEED, COUNT = 21515, 512
ROWS_FILE = ORACLE / "v15" / "ops.json"            # the committed seed-21515 output
V14_FILE = ORACLE / "v14" / "ops.json"
_cache = {}


def gen_v15(seed=SEED, count=COUNT):
    key = (seed, count)
    if key not in _cache:
        _cache[key] = run_script("generate_v15.py", "--seed", seed, "--count", count).stdout
    return _cache[key]


def data_v15(seed=SEED, count=COUNT):
    return json.loads(gen_v15(seed, count))
