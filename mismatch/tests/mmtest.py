"""Shared test setup: import mismatch/ modules without writing bytecode."""
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
MISMATCH = Path(__file__).resolve().parents[1]
ROOT = MISMATCH.parent
sys.path.insert(0, str(MISMATCH))

import mm001lib as L  # noqa: E402
import make_stimulus as MS  # noqa: E402
import synth_capture as SC  # noqa: E402
import analyze as AN  # noqa: E402

SET_KEYS = ["cal-t1"] + [f"sweep-{s}-k{k}" for s in ("pos", "neg") for k in (1, 4, 7)]


def make_set(stim: Path, out: Path, spec: dict, keys=SET_KEYS) -> list[Path]:
    return [SC.synthesize(stim / k, out / k, spec) for k in keys]


def tmpdir():
    return tempfile.TemporaryDirectory(prefix="mm001-")
