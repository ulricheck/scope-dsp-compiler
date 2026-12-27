"""Helpers for the contract v0.9 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)

ROW_IN = ("op", "rn", "ireg", "mreg", "imm", "dag", "dag_in", "in", "dm_in", "regions")
ROW_OUT = ("status", "rule", "address", "dag_out", "result", "dm_out")
KEYS = ["kernel", "inputs", "out", "state", "steps", "max_depth", "max_loops", "status_out_00000",
        "status_out_7ffff"]
ERR_KEYS = ["error", "reject_pc"]


def gen_v9(seed, count, mode):
    return run_script("generate_v9.py", "--seed", seed, "--count", count, "--mode", mode).stdout


def rows_v9(seed, count, mode):
    return json.loads(gen_v9(seed, count, mode))["rows"]


def outcome(row):
    return {k: row[k] for k in ROW_OUT}


def _fmt(v):
    return [f"{x:08x}" for x in v] if isinstance(v, list) else f"{v:08x}"


def _parse(v):
    return [int(x, 16) for x in v] if isinstance(v, list) else int(v, 16)


def kernel_second(s9, r):
    """-> the kernel row fields from the second method."""
    x = s9.run_kernel(r["kernel"], {k: _parse(v) for k, v in r["inputs"].items()})
    if x["result"] != "ok":
        return ("error", x["result"], f"{x['pc']:08x}")
    return ({k: _fmt(v) for k, v in x["out"].items()}, {k: _fmt(v) for k, v in x["state"].items()},
            x["steps"], x["max_depth"], x["max_loops"], f"{x['st0']:05x}", f"{x['st1']:05x}")


def kernel_primary(r):
    if r["out"] is None:
        return ("error", r["error"], r["reject_pc"])
    return (r["out"], r["state"], r["steps"], r["max_depth"], r["max_loops"], r["status_out_00000"],
            r["status_out_7ffff"])
