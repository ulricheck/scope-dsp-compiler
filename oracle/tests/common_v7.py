"""Helpers for the contract v0.7 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)

ROW_IN = ("op", "imm", "count", "rx", "in", "pc", "stack_in", "loops_in", "slots_in")
ROW_OUT = ("status", "stack_out", "loops_out", "next")
KEYS = ["kernel", "inputs", "out", "state", "steps", "max_depth", "max_loops", "status_out_00000",
        "status_out_7ffff"]


def gen_v7(seed, count, mode):
    return run_script("generate_v7.py", "--seed", seed, "--count", count, "--mode", mode).stdout


def rows_v7(seed, count, mode):
    return json.loads(gen_v7(seed, count, mode))["rows"]


def outcome(row):
    return {k: row[k] for k in ROW_OUT}


def kernel_second(s7, r):
    """-> the kernel row fields from the second method."""
    x = s7.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
    if x["result"] != "ok":
        return ("error", x["result"])
    return ({k: f"{v:08x}" for k, v in x["out"].items()}, {k: f"{v:08x}" for k, v in x["state"].items()},
            x["steps"], x["max_depth"], x["max_loops"], f"{x['st0']:05x}", f"{x['st1']:05x}")


def kernel_primary(r):
    if r["out"] is None:
        return ("error", r["error"])
    return (r["out"], r["state"], r["steps"], r["max_depth"], r["max_loops"], r["status_out_00000"],
            r["status_out_7ffff"])
