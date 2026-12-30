"""Helpers for the contract v0.16 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)
from common_v13 import as_row  # noqa: F401
from common_v14 import flags  # noqa: F401

SEED, COUNT = 21616, 512
ROWS_FILE = ORACLE / "v16" / "ops.json"            # the committed seed-21616 output
V15_FILE = ORACLE / "v15" / "ops.json"
_cache = {}


def gen_v16(seed=SEED, count=COUNT):
    key = (seed, count)
    if key not in _cache:
        _cache[key] = run_script("generate_v16.py", "--seed", seed, "--count", count).stdout
    return _cache[key]


def data_v16(seed=SEED, count=COUNT):
    return json.loads(gen_v16(seed, count))
