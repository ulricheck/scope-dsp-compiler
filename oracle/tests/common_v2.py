"""Shared helpers for the G3 (contract v0.2) oracle tests."""
import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ORACLE = Path(__file__).resolve().parents[1]
ROOT = ORACLE.parent
sys.path.insert(0, str(ORACLE))

MASK80 = (1 << 80) - 1


def run_script(name, *args, check=True):
    return subprocess.run([sys.executable, "-I", "-B", str(ORACLE / name), *map(str, args)],
                          capture_output=True, check=check)


def gen_v2(seed, count, mode):
    return run_script("generate_v2.py", "--seed", seed, "--count", count, "--mode", mode).stdout


def rows_v2(seed, count, mode):
    return json.loads(gen_v2(seed, count, mode))["rows"]


def s32(bits):
    return bits - (1 << 32) if bits & 0x80000000 else bits


def mr_emulate(x, y):
    """Second, independent method: 80-bit MR bit emulation with integer shifts.

    Returns ("reject", cls) or ("ok", r_bits, status). x, y are signed ints.
    Product P (2.62) is shifted left one bit (UM p.2-27) into an 80-bit two's
    complement MR; fraction result = bits 63:32 (UM Fig. 2-2); rounding adds
    2^31 and truncates at bit 32 (UM p.2-30); MV per UM Table 2-10 (upper 17
    bits not all equal); MU per TR B-54 / UM Table 2-11 (upper 48 bits all 0s
    or all 1s and low 32 bits nonzero).
    """
    mr = ((x * y) << 1) & MASK80
    top17 = mr >> 63
    if top17 not in (0, (1 << 17) - 1):
        return ("reject", "a")
    lo = mr & 0xFFFFFFFF
    if lo == 0x80000000:
        return ("reject", "b")
    up48 = mr >> 32
    if up48 in (0, (1 << 48) - 1) and lo != 0:
        return ("reject", "c")
    rnd = (mr + (1 << 31)) & MASK80
    if (rnd >> 63) not in (0, (1 << 17) - 1):
        raise AssertionError("rounding overflowed MR bit 63")
    r_bits = (rnd >> 32) & 0xFFFFFFFF
    mn = (rnd >> 79) & 1          # sign of the 80-bit MR after rounding
    return ("ok", r_bits, mn)
