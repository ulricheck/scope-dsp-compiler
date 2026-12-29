"""Helpers for the contract v0.14 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)
from common_v13 import as_row  # noqa: F401

SEED, COUNT = 21414, 512
ROWS_FILE = ORACLE / "v14" / "ops.json"            # the committed seed-21414 output
V13_FILE = ORACLE / "v13" / "ops.json"
_cache = {}


def gen_v14(seed=SEED, count=COUNT):
    key = (seed, count)
    if key not in _cache:
        _cache[key] = run_script("generate_v14.py", "--seed", seed, "--count", count).stdout
    return _cache[key]


def data_v14(seed=SEED, count=COUNT):
    return json.loads(gen_v14(seed, count))


def flags(st_hex, unknown, names):
    """{flag: 0 / 1 / "U"} from a status word and an unknown list."""
    from v14_exact import B
    st, unk = int(st_hex, 16), set(unknown)
    return {f: ("U" if f in unk else int(bool(st & B[f]))) for f in names}
