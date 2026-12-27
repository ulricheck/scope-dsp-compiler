"""Helpers for the contract v0.6 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)

ROW_IN = ("op", "cond", "delayed", "else", "cop", "imm", "regs", "in", "status_in", "stack_in",
          "slots_in", "target_in", "pc")
ROW_OUT = ("status", "taken", "computed", "result", "written", "status_out", "stack_out", "next")


def gen_v6(seed, count, mode):
    return run_script("generate_v6.py", "--seed", seed, "--count", count, "--mode", mode).stdout


def rows_v6(seed, count, mode):
    return json.loads(gen_v6(seed, count, mode))["rows"]


def outcome(row):
    return {k: row[k] for k in ROW_OUT}


def kernel_second(s6, r):
    """-> the kernel row fields from the second method (None if rejected)."""
    try:
        x = s6.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
    except s6.Reject:
        return None
    if x["result"] != "ok":
        return ("error", x["result"])
    return ({k: f"{v:08x}" for k, v in x["out"].items()}, {k: f"{v:08x}" for k, v in x["state"].items()},
            x["steps"], x["max_depth"], f"{x['st0']:05x}", f"{x['st1']:05x}")


def kernel_primary(r):
    if r["out"] is None:
        return None
    return (r["out"], r["state"], r["steps"], r["max_depth"], r["status_out_00000"], r["status_out_7ffff"])
