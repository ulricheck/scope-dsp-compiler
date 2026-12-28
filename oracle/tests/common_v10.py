"""Helpers for the contract v0.10 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)

ROW_IN = ("op", "cond", "rn", "rx", "ry", "imm", "in", "status_in")
ROW_OUT = ("status", "result", "status_out")
KEYS = ["kernel", "inputs", "out", "state", "steps", "max_depth", "max_loops", "status_out_000000",
        "status_out_3fffff"]
ERR_KEYS = ["error", "reject_pc"]
STEPS = {"shifts": 19, "fields": 17, "bits": 17}


def gen_v10(seed, count, mode):
    return run_script("generate_v10.py", "--seed", seed, "--count", count, "--mode", mode).stdout


def rows_v10(seed, count, mode):
    return json.loads(gen_v10(seed, count, mode))["rows"]


def outcome(row):
    return {k: row[k] for k in ROW_OUT}


def kernel_second(s10, r):
    """-> the kernel row fields from the second method."""
    x = s10.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
    if x["result"] != "ok":
        return ("error", x["result"], f"{x['pc']:08x}")
    return ({k: f"{v:08x}" for k, v in x["out"].items()}, x["steps"], x["st0"], x["st1"])


def kernel_primary(r):
    if r["out"] is None:
        return ("error", r["error"], r["reject_pc"])
    return (r["out"], r["steps"], r["status_out_000000"], r["status_out_3fffff"])
