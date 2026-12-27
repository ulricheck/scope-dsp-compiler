"""Second, independent method for contract v0.8 (tests only).

Nothing here uses v8_exact.py (or v3..v7_exact) or the V8 dataflow
formulas. Floats come from tests/v3_second.py (integer significand/exponent,
flag-name sets); the listing machinery (DM, immediates, Type 8 jumps, DO
loops) from tests/v4_second.py .. tests/v7_second.py.

Structure (different from the primary model):
- Every value is an integer: binary32 operands are unpacked to
  (sign, significand, exponent) and conversions shift the significand with an
  explicit remainder, never with fractions.
- Flags are sets of names. Fixed-point adds use the bit formulas of a 32-bit
  adder: AV from the operand and result sign bits, AC from bit 32 of the
  33-bit sum, and the subtract forms add the one's complement of y
  (DOMAIN_V8 HV-sub) with the carry in 1 (sub) or AC (sub with borrow).
- CLIP is a clamp of x to [-|y|, |y|].
- FIX rounds by inspecting the bits shifted out (half and sticky), TRUNC
  drops them toward zero, FLOAT drops the significand bits below the 24
  highest (toward zero).
- Ops rows: a decision list (unused field, register, condition, domain),
  evaluated on a copy of the flags.
- Kernels: V8-KERNELS.md is parsed (new compute text forms, decimal and hex
  immediates, `IF c <compute>`), and run step by step with the v7 listing
  machine, I7 in {0, 1} and both start statuses.
"""
import re

import v3_second as s2
import v4_second as s4
import v6_second as s6
import v7_second as s7
from common_v2 import ROOT

KERNELS_MD = ROOT / "integration" / "kernels" / "V8-KERNELS.md"
MAX_STEPS = s4.MAX_STEPS
Reject = s2.Reject
W = 1 << 32
TOP = 1 << 31


def signed(v):
    return v - W if v >= TOP else v


def flags_from_int(r):
    out = set()
    if r == 0:
        out.add("az")
    if r & TOP:
        out.add("an")
    return out


def alu(flags, new, sticky=()):
    """Replace the ALU ASTAT names, OR in sticky names."""
    return (set(flags) - s2.ALU) | set(new) | set(sticky)


# ---------------------------------------------------------------- fixed-point

def adder(x, y, cin, subtract):
    """33-bit sum of x + (y or NOT y) + cin -> (r, set of av/ac)."""
    b = (W - 1 - y) if subtract else y
    s = x + b + cin
    r = s % W
    new = set()
    if s >= W:
        new.add("ac")
    # overflow: both addends have the same sign and the result's differs
    if not ((x ^ b) & TOP) and ((x ^ r) & TOP):
        new.add("av")
    return r, new


def fixed_op(name, x, y, flags):
    """-> (r or None, flags). Raises Reject."""
    c = 1 if "ac" in flags else 0
    if name in ("sub_i32", "add_ci_i32", "sub_ci_i32"):
        cin = {"sub_i32": 1, "add_ci_i32": c, "sub_ci_i32": c}[name]
        r, new = adder(x, y, cin, name != "add_ci_i32")
        return r, alu(flags, flags_from_int(r) | new, {"aos"} if "av" in new else ())
    if name == "comp_i32":
        a, b = signed(x), signed(y)
        return None, alu(flags, ({"az"} if a == b else set()) | ({"an"} if a < b else set()))
    if name == "clip_i32":
        if x == TOP or y == TOP:
            raise Reject("clip")
        lim = abs(signed(y))
        r = max(-lim, min(lim, signed(x))) % W
    else:
        r = {
            "pass_i32": lambda: x,
            "and_i32": lambda: x & y,
            "or_i32": lambda: x | y,
            "xor_i32": lambda: x ^ y,
            "not_i32": lambda: (W - 1) ^ x,
            "min_i32": lambda: min(signed(x), signed(y)) % W,
            "max_i32": lambda: max(signed(x), signed(y)) % W,
        }[name]()
    return r, alu(flags, flags_from_int(r))


# ---------------------------------------------------------------- float ALU

def float_alu(name, x, y, flags):
    s, m, _ = s2.unpack(x)                         # N0 check of Fx
    if name == "abs_f32":
        r = x & (TOP - 1)
        return r, alu(flags, {"af"} | ({"az"} if r == 0 else set()) | ({"as"} if s else set()))
    if name == "neg_f32":
        if m == 0:
            raise Reject("neg_zero")
        r = x ^ TOP
        return r, alu(flags, {"af"} | ({"an"} if r & TOP else set()))
    kx, ky = s2.order_key(x), s2.order_key(y)
    pick_x = kx <= ky if name == "min_f32" else kx >= ky
    r = x if pick_x else y
    return r, alu(flags, {"af"} | flags_from_int(r))


# ---------------------------------------------------------------- conversions

def scale_of(ry):
    k = signed(ry)
    if k < -128 or k > 127:
        raise Reject("scale")
    return k


def to_int(x, k, nearest):
    """(-1)^sign * sig * 2^(exp + k) -> int32 by RNE (nearest) or toward zero."""
    sign, sig, ex = s2.unpack(x)
    if sig == 0:
        return 0
    ex += k
    lead = sig.bit_length() - 1 + ex               # floor(log2 |v|)
    if lead < -126 or lead > 30:
        raise Reject("fix_range")
    if sign and not nearest and lead < 0:          # TRUNC of -1 < v < 0 (HV-truncneg)
        raise Reject("trunc_neg")
    if ex >= 0:
        mag = sig << ex
    else:
        sh = -ex
        mag, rest = sig >> sh, sig & ((1 << sh) - 1)
        if nearest:
            half = 1 << (sh - 1)
            if rest > half or (rest == half and mag & 1):
                mag += 1
    return -mag if sign else mag


def to_float(x, k):
    """int32 * 2^k -> binary32 bits, significand truncated to 24 bits."""
    v = signed(x)
    if v == 0:
        return 0
    sign, mag = (1, -v) if v < 0 else (0, v)
    lead = mag.bit_length() - 1 + k
    if lead < -126 or lead > 127:
        raise Reject("float_range")
    extra = mag.bit_length() - 24
    sig = mag >> extra if extra > 0 else mag << -extra
    return (sign << 31) | ((lead + 127) << 23) | (sig & 0x7FFFFF)


CONVERT = {"fix_f32": ("fix", False, True), "trunc_f32": ("fix", False, False),
           "fix_by_f32": ("fix", True, True), "trunc_by_f32": ("fix", True, False),
           "float_i32": ("float", False, None), "float_by_i32": ("float", True, None)}


def convert(name, x, y, flags):
    kind, by, nearest = CONVERT[name]
    k = scale_of(y) if by else 0
    if kind == "fix":
        r = to_int(x, k, nearest) % W
    else:
        r = to_float(x, k)
    return r, alu(flags, {"af"} | flags_from_int(r))


FIXED_NAMES = ("sub_i32", "add_ci_i32", "sub_ci_i32", "comp_i32", "pass_i32", "and_i32", "or_i32", "xor_i32",
               "not_i32", "min_i32", "max_i32", "clip_i32")
FLOAT_NAMES = ("abs_f32", "neg_f32", "min_f32", "max_f32")


def op8(name, x, y, flags):
    if name in FIXED_NAMES:
        return fixed_op(name, x, y, flags)
    if name in FLOAT_NAMES:
        return float_alu(name, x, y, flags)
    return convert(name, x, y, flags)


# Register fields read by each op: (writes Rn, reads Rx, reads Ry)
SHAPE = {n: (True, True, True) for n in ("sub_i32", "add_ci_i32", "sub_ci_i32", "and_i32", "or_i32", "xor_i32",
                                          "min_i32", "max_i32", "clip_i32", "min_f32", "max_f32", "fix_by_f32",
                                          "trunc_by_f32", "float_by_i32")}
SHAPE.update({n: (True, True, False) for n in ("pass_i32", "not_i32", "abs_f32", "neg_f32", "fix_f32", "trunc_f32",
                                               "float_i32")})
SHAPE["comp_i32"] = (False, True, True)


# ---------------------------------------------------------------- ops rows

def row_outcome(row):
    """Executes the input keys of a lab.v8ops.v1 row; returns the outcome
    keys in the row format."""
    out = dict.fromkeys(("status", "computed", "result", "status_out"))
    shape = SHAPE[row["op"]]
    fields = [row["rn"], row["rx"], row["ry"]]
    if any(f != 0 for f, used in zip(fields, shape) if not used):
        out["status"] = "unsupported"
        return out
    if any(f >= 16 for f, used in zip(fields, shape) if used):
        out["status"] = "bad_register"
        return out
    flags = s2.from_mask(int(row["status_in"], 16))
    regs = {int(k[1:]): int(v, 16) for k, v in row["in"].items()}
    c = None if row["cond"] == "always" else row["cond"].upper()
    try:
        run = s6.cond_value(c, flags)
        if not run:
            out.update(status="ok", computed=False, result={}, status_out=row["status_in"])
            return out
        x = regs[row["rx"]]
        y = regs[row["ry"]] if shape[2] else None
        r, new = op8(row["op"], x, y, flags)
    except Reject as e:
        out["status"] = e.error
        return out
    out.update(status="ok", computed=True, result={} if r is None else {f"R{row['rn']}": f"{r:08x}"},
               status_out=f"{s2.to_mask(new):05x}")
    return out


# ---------------------------------------------------------------- listings

R_, F_ = r"R(\d+)", r"F(\d+)"
PATTERNS = [
    (re.compile(rf"^{R_} = {R_} - {R_} \+ CI - 1$"), "sub_ci_i32", "nxy"),
    (re.compile(rf"^{R_} = {R_} \+ {R_} \+ CI$"), "add_ci_i32", "nxy"),
    (re.compile(rf"^{R_} = {R_} - {R_}$"), "sub_i32", "nxy"),
    (re.compile(rf"^COMP\({R_}, {R_}\)$"), "comp_i32", "xy"),
    (re.compile(rf"^{R_} = PASS {R_}$"), "pass_i32", "nx"),
    (re.compile(rf"^{R_} = {R_} AND {R_}$"), "and_i32", "nxy"),
    (re.compile(rf"^{R_} = {R_} OR {R_}$"), "or_i32", "nxy"),
    (re.compile(rf"^{R_} = {R_} XOR {R_}$"), "xor_i32", "nxy"),
    (re.compile(rf"^{R_} = NOT {R_}$"), "not_i32", "nx"),
    (re.compile(rf"^{R_} = MIN\({R_}, {R_}\)$"), "min_i32", "nxy"),
    (re.compile(rf"^{R_} = MAX\({R_}, {R_}\)$"), "max_i32", "nxy"),
    (re.compile(rf"^{R_} = CLIP {R_} BY {R_}$"), "clip_i32", "nxy"),
    (re.compile(rf"^{F_} = ABS {F_}$"), "abs_f32", "nx"),
    (re.compile(rf"^{F_} = -{F_}$"), "neg_f32", "nx"),
    (re.compile(rf"^{F_} = MIN\({F_}, {F_}\)$"), "min_f32", "nxy"),
    (re.compile(rf"^{F_} = MAX\({F_}, {F_}\)$"), "max_f32", "nxy"),
    (re.compile(rf"^{R_} = FIX {F_} BY {R_}$"), "fix_by_f32", "nxy"),
    (re.compile(rf"^{R_} = TRUNC {F_} BY {R_}$"), "trunc_by_f32", "nxy"),
    (re.compile(rf"^{R_} = FIX {F_}$"), "fix_f32", "nx"),
    (re.compile(rf"^{R_} = TRUNC {F_}$"), "trunc_f32", "nx"),
    (re.compile(rf"^{F_} = FLOAT {R_} BY {R_}$"), "float_by_i32", "nxy"),
    (re.compile(rf"^{F_} = FLOAT {R_}$"), "float_i32", "nx"),
]
P_DEC = re.compile(r"^R(\d+) = (\d+)$")
P_IFC = re.compile(r"^IF (EQ|NE|LT|GE|LE|GT) (?!JUMP\b|CALL\b|RTS\b)(.+)$")
UNSUPPORTED_TEXT = (re.compile(r"^R\d+ = -R\d+$"), re.compile(r"^R\d+ = ABS R\d+$"),
                    re.compile(r"^R\d+ = R\d+ [+-] 1$"), re.compile(r"^R\d+ = R\d+ \+ CI( - 1)?$"),
                    re.compile(r"\)/2$"), re.compile(r"\b(RND|SCALB|MANT|LOGB|RECIPS|RSQRTS|COPYSIGN)\b"),
                    re.compile(r"^F\d+ = CLIP"))


def parse_v8(text):
    for pat, name, shape in PATTERNS:
        m = pat.match(text)
        if m:
            g = [int(v) for v in m.groups()]
            regs = dict(zip(shape, g))
            if max(g) > 15:
                raise ValueError(f"register out of range in {text!r}")
            return ("v8", name, regs.get("n"), regs.get("x"), regs.get("y"))
    return None


def parse_instr(text):
    for pat in UNSUPPORTED_TEXT:
        if pat.search(text):
            raise ValueError(f"form outside v0.8: {text!r}")
    m = P_IFC.match(text)
    if m:
        inner = parse_instr(m.group(2))
        if inner[0] not in ("v8", "alu", "pass", "comp"):
            raise ValueError(f"not a compute after IF: {text!r}")
        return ("ifc", m.group(1), inner)
    m = P_DEC.match(text)
    if m:
        v = int(m.group(2))
        if v >= W:
            raise ValueError(text)
        return ("imm", int(m.group(1)), v)
    ins = parse_v8(text)
    if ins is not None:
        return ins
    return s7.parse_instr(text)


def parse_listing(code):
    prog, labels = [], {}
    for line in code.splitlines():
        line = line.split("!", 1)[0].strip()
        if not line:
            continue
        if line.endswith(":"):
            labels[line[:-1]] = len(prog)
            continue
        if not line.endswith(";"):
            raise ValueError(f"no ';' in {line!r}")
        prog.append(parse_instr(line[:-1].strip()))
    return prog, labels


def load_kernels():
    text = KERNELS_MD.read_text(encoding="utf-8")
    out = {}
    for sec in re.split(r"^### ", text, flags=re.M)[1:]:
        name = sec.split()[0]
        code = re.search(r"```\n(.*?)```", sec, re.S)
        body = " ".join(sec.split("\n```")[0].split("\n")[1:])
        sm = re.search(r"Slots: (.*?)\.(?:\s|$)", body)
        prog, labels = parse_listing(code.group(1))
        if labels.get(name) != 0:
            raise ValueError(f"{name}: entry label")
        out[name] = (s4.parse_slots(sm.group(1)), prog, labels)
    return out


class Machine(s7.Machine):
    """The v7 listing interpreter plus the v0.8 compute lines and `IF c
    <compute>` (a false condition changes nothing and checks nothing)."""

    def exec_compute(self, ins):
        if ins[0] == "ifc":
            self.conds = getattr(self, "conds", []) + [None]
            if self.cond(ins[1]):
                self.conds[-1] = True
                return self.exec_compute(ins[2])
            self.conds[-1] = False
            return None
        if ins[0] != "v8":
            return super().exec_compute(ins)
        _, name, n, x, y = ins
        r, self.flags = op8(name, self.reg(x), None if y is None else self.reg(y), self.flags)
        if n is not None:
            self.r[n] = r
        return None


_KERNELS = None


def kernels():
    global _KERNELS
    if _KERNELS is None:
        _KERNELS = load_kernels()
    return _KERNELS


def run_kernel(name, inputs, max_steps=MAX_STEPS):
    """-> dict(result, out, state, steps, st0, st1, trace, max_depth,
    max_loops, conds). I7 in {0, 1} x start status {00000, 7ffff}; all four
    runs must agree on everything but the status, which must not depend on
    I7."""
    slots, prog, labels = kernels()[name]
    runs = []
    for i7 in (0, 1):
        for st in (0, (1 << 19) - 1):
            mem = {}
            for s, (a, kind) in slots.items():
                if kind in ("sync in", "param", "state"):
                    mem[a + i7 if kind == "sync in" else a] = inputs[s]
            m = Machine(prog, labels, mem, i7, s2.from_mask(st))
            try:
                res = m.run(max_steps)
            except Reject as e:
                res = e.error
            if res == "ok" and (m.cpu.stack or m.ls.loops):
                raise AssertionError(f"{name}: stacks not empty at the end")
            out = {s: m.mem.get(a + i7) for s, (a, kind) in slots.items() if kind == "sync out"}
            state = {s: m.mem[a] for s, (a, kind) in slots.items() if kind == "state"}
            runs.append((res, out, state, m.steps, s2.to_mask(m.flags), tuple(m.trace), m.cpu.max_depth,
                         m.ls.max_loops, tuple(getattr(m, "conds", []))))
    base = runs[0]
    for r in runs[1:]:
        if r[:4] + r[5:] != base[:4] + base[5:]:
            raise AssertionError(f"{name}: I7 or start status changes the run")
    if runs[0][4] != runs[2][4] or runs[1][4] != runs[3][4]:
        raise AssertionError(f"{name}: I7 changes the status")
    return {"result": base[0], "out": base[1], "state": base[2], "steps": base[3], "st0": runs[0][4],
            "st1": runs[1][4], "trace": base[5], "max_depth": base[6], "max_loops": base[7], "conds": base[8]}
