#!/usr/bin/env python3
"""Write (or --check) oracle/rejected_v3.json (lab.reject.v3).

Rows [op, x, y, "unsupported_number", class], y = "-" for pass_f32. Classes:
operand (not in N0), zero (e = 0), tiny (|e| < 2^-126), overflow, tie
(DOMAIN_V3 rules 1-5), ssfr_a/ssfr_b/ssfr_c (DOMAIN_V2 rule 3). The fixed
rejected rows of generate_v3.FIXED_OPS come first, then the extra cases below.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_v3 as g3  # noqa: E402
import v3_exact as v3  # noqa: E402

EXTRA = [
    ("mul_f32", "bfc00000", "3f800001", "tie", "negative tie"),
    ("mul_f32", "3f800001", "3fc00000", "tie", "operand order"),
    ("mul_f32", "40400000", "3f800001", "tie", "3(1+u) = 3+3u: 25 bits, odd"),
    ("mul_f32", "bf000000", "80800000", "tiny", "-0.5 * -2^-126 = 2^-127"),
    ("mul_f32", "00800000", "00800000", "tiny", "2^-252"),
    ("mul_f32", "ff7fffff", "40000000", "overflow", "-MAX * 2"),
    ("mul_f32", "7f000000", "7f000000", "overflow", "2^254"),
    ("mul_f32", "00000000", "00000000", "zero", "+0 * +0"),
    ("mul_f32", "00000000", "bf800000", "zero", "+0 * -1"),
    ("mul_f32", "3f800000", "ff800000", "operand", "-inf"),
    ("mul_f32", "3f800000", "7f800001", "operand", "sNaN"),
    ("mul_f32", "807fffff", "3f800000", "operand", "negative subnormal"),
    ("add_f32", "bf800000", "b3800000", "tie", "-1 - 2^-24"),
    ("add_f32", "33800000", "3f800000", "tie", "operand order"),
    ("add_f32", "ff7fffff", "f3000000", "tie", "-MAX - 2^103"),
    ("add_f32", "80800000", "00800001", "tiny", "cancellation, other order and sign"),
    ("add_f32", "ff7fffff", "ff7fffff", "overflow", "-MAX - MAX"),
    ("add_f32", "bf800000", "3f800000", "zero", "-1 + 1"),
    ("add_f32", "80000000", "3f800000", "operand", "-0 + 1"),
    ("add_f32", "3f800000", "7fc00000", "operand", "1 + NaN"),
    ("sub_f32", "bf800000", "b3000000", "tie", "-1 - (-2^-25) = -(1 - 2^-25)"),
    ("sub_f32", "00800001", "00800000", "tiny", "2^-149"),
    ("sub_f32", "7f7fffff", "ff7fffff", "overflow", "MAX - -MAX"),
    ("sub_f32", "00000000", "00000000", "zero", "+0 - +0"),
    ("sub_f32", "ff800000", "3f800000", "operand", "-inf - 1"),
    ("pass_f32", "7f800000", "-", "operand", "+inf"),
    ("pass_f32", "ffc00000", "-", "operand", "NaN"),
    ("comp_f32", "3f800000", "80000000", "operand", "1 vs -0"),
    ("comp_f32", "3f800000", "00000001", "operand", "1 vs subnormal"),
    ("mul_ssfr", "7fffffff", "40000000", "ssfr_b", "SSFR tie, operand order"),
    ("mul_ssfr", "ffffffff", "00000001", "ssfr_c", "MU region, negative"),
]


def cases():
    out = [(op, x, y, e[len("reject:"):], note) for op, x, y, e, note in g3.FIXED_OPS if e.startswith("reject:")]
    return out + EXTRA


def rows():
    res = []
    for op, x, y, cls, _ in cases():
        try:
            v3.OPS[op](v3.parse_hex(x), None if y == "-" else v3.parse_hex(y), 0)
            raise SystemExit(f"{op} {x} {y} accepted, table says {cls}")
        except v3.Rejected as e:
            if e.cls != cls:
                raise SystemExit(f"{op} {x} {y}: class {e.cls}, table says {cls}")
        res.append([op, x, y, v3.UNSUPPORTED, cls])
    if len({tuple(r[:3]) for r in res}) != len(res):
        raise SystemExit("duplicate rows")
    return res


def render():
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows())
    return '{"schema":"lab.reject.v3","rows":[\n' + body + "]}\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    a = p.parse_args(argv)
    t = HERE / "rejected_v3.json"
    text = render()
    if a.check:
        if not t.exists() or t.read_text(encoding="utf-8") != text:
            print("out of date: rejected_v3.json", file=sys.stderr)
            return 1
        return 0
    t.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
