"""Helpers for the contract v0.13 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)

COUNT = 1024
ROWS_FILE = ORACLE / "v13" / "ops.json"            # the committed seed-21065 output
V12_FILE = ORACLE / "v12" / "ops.json"
OBSERVED = ROOT / "integration" / "studio_kit" / "observed"
_cache = {}


def gen_v13(seed=21065, count=COUNT):
    key = (seed, count)
    if key not in _cache:
        _cache[key] = run_script("generate_v13.py", "--seed", seed, "--count", count).stdout
    return _cache[key]


def data_v13(seed=21065, count=COUNT):
    return json.loads(gen_v13(seed, count))


def as_row(out):
    """A second-method single-instruction outcome as the outcome keys of a row."""
    if out[0] == "err":
        return {"status": out[1], "computed": None, "result": None, "dag_out": None, "dm_out": None,
                "status_out": None}
    _, computed, result, st, unk, dag_out, dm_out = out
    res = {}
    for k in sorted(result):
        r, x = result[k]
        res[f"R{k}"], res[f"X{k}"] = f"{r:08x}", f"{x:02x}"
    res["unknown"] = unk
    return {"status": "ok", "computed": computed, "result": res,
            "dag_out": {k: f"{v:08x}" for k, v in dag_out.items()},
            "dm_out": {f"{a:08x}": f"{v:08x}" for a, v in sorted(dm_out.items())}, "status_out": f"{st:06x}"}
