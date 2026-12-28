"""Helpers for the lab.a8v10.v1 oracle tests."""
import json

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)

ROWS = ORACLE / "a8v10" / "rows.json"
COUNT = 160
KEYS = ["kernel", "tag", "chain", "seq", "i7", "inputs", "outcome", "error", "reject_pc", "out", "state"]
KERNELS = ("xorshift", "bitcrush", "field12", "flagrot")


def gen(seed, count=COUNT):
    return run_script("generate_a8v10.py", "--seed", seed, "--count", count).stdout


def rows(seed=21065, count=COUNT):
    return json.loads(gen(seed, count))["rows"]


def committed():
    return json.loads(ROWS.read_text(encoding="utf-8"))["rows"]


def expect(r):
    return ("ok", r["out"], r["state"]) if r["outcome"] == "ok" else ("rejected", r["error"])
