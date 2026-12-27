"""Helpers for the A8 kernel oracle tests (lab.a8kernels.v1)."""
from pathlib import Path

from common_v2 import ORACLE, ROOT, run_script  # noqa: F401  (sets sys.path)

A8_DIR = ORACLE / "a8"
SEED, COUNT = 21065, 150
KERNELS = ("clip_knee", "clip_knee_abs", "comp_knee", "biquad", "ms_width", "pow_n", "smooth8", "decay_nest",
           "shaper2", "q31_pan", "iclamp", "phase64", "rect_limit", "quant")
OUTCOMES = ("ok", "ok_or_rejected", "rejected")


def parse_tsv(data):
    """-> (comments, header, rows); rows are dicts keyed by the header."""
    comments, header, rows = [], None, []
    for line in data.decode("ascii").split("\n")[:-1]:
        if line.startswith("#"):
            comments.append(line)
        elif header is None:
            header = line.split("\t")
        else:
            f = line.split("\t")
            if len(f) != len(header):
                raise ValueError(f"column count: {line!r}")
            rows.append(dict(zip(header, f)))
    return comments, header, rows


def load(kernel, directory=A8_DIR):
    return parse_tsv((Path(directory) / f"{kernel}.tsv").read_bytes())


def slot_lines(comments):
    """-> list of (name, kind, type, addr) from '# slot' lines."""
    out = []
    for c in comments:
        f = c.split()
        if len(f) == 6 and f[1] == "slot":
            out.append((f[2], f[3], f[4], int(f[5], 16)))
    return out


def io_columns(comments):
    slots = slot_lines(comments)
    ins = [n for n, k, _, _ in slots if k in ("sync_in", "param", "state")]
    outs = [n + "'" if k == "state" else n for n, k, _, _ in slots if k in ("state", "sync_out")]
    return ins, outs
