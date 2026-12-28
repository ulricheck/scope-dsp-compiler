"""Second, independent method for contract v0.11 (tests only).

Shares no code with v11_exact.py. The new v0.11 parts are written here
differently from the primary:
- every float value is an integer triple (negative, significand, exponent);
  a 40-bit register is unpacked to a 32-bit significand, RND32 = 1 clears the
  low 8 significand bits first; rounding to p bits inspects the dropped bits
  (half and sticky); sums align the significands to the smaller exponent;
- comparisons (COMP, MIN, MAX) use a monotone integer key of the 40-bit
  pattern, not values;
- FIX/TRUNC shift the significand by exp + s with an explicit remainder;
  FLOAT left-justifies |x| into 32 bits;
- flags are sets of names, the 22-bit mask is built only at the end;
- the MODE1 rules and the load/store extension rules are a decision list.
The v0.10 parts that v0.11 does not change (the r value of every fixed-point
and shifter op, the DAG addressing) come from the earlier second methods
(v3_second, v8_second, v10_second, v9_second), with the X rules added here.
"""
import v3_second as s3
import v6_second as s6
import v8_second as s8
import v9_second as s9
import v10_second as s10

NAMES = ("az", "av", "an", "ac", "as", "ai", "af", "mn", "mv", "mu", "mi",
         "aus", "avs", "aos", "ais", "mos", "mvs", "mus", "mis", "sv", "sz", "ss")
ALU = {"az", "av", "an", "ac", "as", "ai", "af"}
MUL = {"mn", "mv", "mu", "mi"}
LOW19 = (1 << 19) - 1
REQUIRED = 0x0000A003
W32 = 1 << 32
FLOATS = {"mul_f32", "add_f32", "sub_f32", "pass_f32", "comp_f32", "abs_f32", "neg_f32", "min_f32", "max_f32",
          "fix_f32", "trunc_f32", "fix_by_f32", "trunc_by_f32", "float_i32", "float_by_i32"}
MFS = {"mf_mul_add", "mf_mul_sub", "addsub_f32", "mf_mul_addsub"}
FIXED_V3 = {"add_i32", "mul_ssfr"}
V9 = {"dm_load_post", "dm_store_post", "dm_load_pre", "dm_store_pre", "dm_load_post6", "dm_store_post6",
      "dm_load_pre6", "dm_store_pre6", "dm_load", "dm_store", "dag_load_imm", "dag_load_abs", "dag_store_abs"}


class Bad(Exception):
    def __init__(self, error="unsupported_number"):
        super().__init__(error)
        self.error = error


def flags_of(text):
    v = int(text, 16)
    return {n for i, n in enumerate(NAMES) if v >> i & 1}


def text_of(f):
    return "%06x" % sum(1 << NAMES.index(n) for n in f)


# ---------------------------------------------------------------- 40-bit floats on integers

def unpack(r, x, rnd32):
    """-> (neg, sig, exp): value (-1)^neg * sig * 2^exp, sig a 32-bit 1.31
    significand; sig = 0 for +0. Raises Bad outside N0_40."""
    if rnd32:
        x = 0
    if r == 0 and x == 0:
        return 0, 0, 0
    be = r >> 23 & 255
    if be == 0 or be == 255:
        raise Bad()
    return r >> 31, (1 << 31) | (r & 0x7FFFFF) << 8 | x, be - 158


def pack(neg, sig, exp, p):
    nb = sig.bit_length()
    top = nb - 1 + exp
    if top < -126:
        raise Bad()
    drop = nb - p
    if drop > 0:
        kept, rest, half = sig >> drop, sig & ((1 << drop) - 1), 1 << (drop - 1)
        if rest > half or (rest == half and kept & 1):
            kept += 1
            if kept == 1 << p:
                kept >>= 1
                top += 1
    else:
        kept = sig << -drop
    if top > 127:
        raise Bad()
    frac = (kept - (1 << (p - 1))) << (32 - p)
    return (neg << 31) | (top + 127) << 23 | frac >> 8, frac & 255


def key(r, x, rnd32):
    """Monotone integer key of an N0_40 operand (after the RND32 flush)."""
    unpack(r, x, rnd32)
    mag = (r & 0x7FFFFFFF) << 8 | (0 if rnd32 else x)
    return -mag if r >> 31 else mag


def fmul(a, b, rnd32):
    na, sa, ea = unpack(*a, rnd32)
    nb, sb, eb = unpack(*b, rnd32)
    if sa == 0 or sb == 0:
        if (sa and na) or (sb and nb):
            raise Bad()
        return 0, 0
    return pack(na ^ nb, sa * sb, ea + eb, 24 if rnd32 else 32)


def fadd(a, b, rnd32, minus=False):
    na, sa, ea = unpack(*a, rnd32)
    nb, sb, eb = unpack(*b, rnd32)
    if minus:
        nb ^= 1
    e = min(ea, eb)
    total = (-1 if na else 1) * (sa << (ea - e)) + (-1 if nb else 1) * (sb << (eb - e))
    if total == 0:
        raise Bad()
    return pack(1 if total < 0 else 0, abs(total), e, 24 if rnd32 else 32)


def scale_of(y):
    s = y - W32 if y >> 31 else y
    if s < -128 or s > 127:
        raise Bad()
    return s


def to_int(a, s, rnd32, nearest):
    neg, sig, exp = unpack(*a, rnd32)
    if sig == 0:
        return 0
    if sig.bit_length() - 1 + exp + s < -126 or sig.bit_length() - 1 + exp + s >= 31:
        raise Bad()
    k = exp + s
    if k >= 0:
        q, rest, half = sig << k, 0, 1
    else:
        q, rest, half = sig >> -k, sig & ((1 << -k) - 1), 1 << (-k - 1)
    if nearest:
        if rest > half or (rest == half and q & 1):
            q += 1
        if q >= 1 << 31:
            raise Bad()                           # O11-1 ruling: |RNE(v)| >= 2^31
    elif neg and q == 0:
        raise Bad()                               # -1 < v < 0 (HV-truncneg)
    return (-q if neg else q) % W32


def to_float(w, s):
    sx = w - W32 if w >> 31 else w
    if sx == 0:
        return 0, 0
    m = abs(sx)
    nb = m.bit_length()
    top = nb - 1 + s
    if top < -126 or top > 127:
        raise Bad()
    frac = (m << (32 - nb)) - (1 << 31)
    return (1 if sx < 0 else 0) << 31 | (top + 127) << 23 | frac >> 8, frac & 255


def set_alu(f, new):
    return (f - ALU) | new | {"af"}


def float_op(op, a, b, rnd32, f):
    """-> (result (r, x) or None, flags)."""
    if op == "mul_f32":
        res = fmul(a, b, rnd32)
        return res, (f - MUL) | ({"mn"} if res[0] >> 31 else set())
    if op in ("add_f32", "sub_f32"):
        res = fadd(a, b, rnd32, op == "sub_f32")
        return res, set_alu(f, {"an"} if res[0] >> 31 else set())
    if op == "comp_f32":
        ka, kb = key(*a, rnd32), key(*b, rnd32)
        return None, set_alu(f, ({"az"} if ka == kb else set()) | ({"an"} if ka < kb else set()))
    if op in ("min_f32", "max_f32"):
        ka, kb = key(*a, rnd32), key(*b, rnd32)
        pick = a if (ka <= kb) == (op == "min_f32") or ka == kb else b
        res = (pick[0], 0 if rnd32 else pick[1])
        return res, set_alu(f, ({"az"} if res == (0, 0) else set()) | ({"an"} if res[0] >> 31 else set()))
    if op in ("pass_f32", "abs_f32", "neg_f32"):
        k = key(*a, rnd32)
        r, x = a[0], 0 if rnd32 else a[1]
        if op == "pass_f32":
            return (r, x), set_alu(f, ({"az"} if k == 0 else set()) | ({"an"} if k < 0 else set()))
        if op == "abs_f32":
            return (r & 0x7FFFFFFF, x), set_alu(f, ({"az"} if k == 0 else set()) | ({"as"} if k < 0 else set()))
        if k == 0:
            raise Bad()
        return (r ^ 0x80000000, x), set_alu(f, {"an"} if not r >> 31 else set())
    if op in ("fix_f32", "trunc_f32", "fix_by_f32", "trunc_by_f32"):
        s = scale_of(b[0]) if op.endswith("_by_f32") else 0
        n = to_int(a, s, rnd32, op.startswith("fix"))
        return (n, 0), set_alu(f, ({"az"} if n == 0 else set()) | ({"an"} if n >> 31 else set()))
    s = scale_of(b[0]) if op == "float_by_i32" else 0
    res = to_float(a[0], s)
    return res, set_alu(f, ({"az"} if res == (0, 0) else set()) | ({"an"} if res[0] >> 31 else set()))


def cond_ok(cond, f):
    """DOMAIN_V3 conditions with the D-020 unsupported_state cases."""
    if cond == "always":
        return True
    z, n = "az" in f, "an" in f
    if cond == "eq":
        return z
    if cond == "ne":
        return not z
    if (z and n) or ("av" in f and "af" not in f):
        raise Bad("unsupported_state")
    return {"lt": n, "ge": not n, "le": n or z, "gt": not (n or z)}[cond]


# ---------------------------------------------------------------- one row

TWO = {"mul_f32", "add_f32", "sub_f32", "comp_f32", "min_f32", "max_f32", "fix_by_f32", "trunc_by_f32",
       "float_by_i32", "add_i32", "mul_ssfr", "sub_i32", "add_ci_i32", "sub_ci_i32", "comp_i32", "and_i32",
       "or_i32", "xor_i32", "min_i32", "max_i32", "clip_i32"}
NO_DEST = {"comp_f32", "comp_i32"}


def _fail(status):
    return {"status": status, "computed": None, "result": None, "dag_out": None, "dm_out": None, "status_out": None}


def _ok(row, result, status_out=None, dm=None, dag=None, computed=True):
    res = {}
    for k in sorted(result):
        res["R%d" % k], res["X%d" % k] = "%08x" % result[k][0], "%02x" % result[k][1]
    return {"status": "ok", "computed": computed, "result": res, "dag_out": dag or {},
            "dm_out": {"%08x" % a: "%08x" % v for a, v in sorted((dm or {}).items())},
            "status_out": row["status_in"] if status_out is None else status_out}


def _writable(addr, regions):
    return any(int(g["first"], 16) <= addr <= int(g["last"], 16) and g["writable"] for g in regions)


def row_outcome(row):
    """lab.v11ops.v1 row inputs -> the outcome keys."""
    op = row["op"]
    mode1 = int(row["mode1"], 16)
    if mode1 & REQUIRED:
        return _fail("unsupported_state")
    rnd32 = mode1 >> 16 & 1 == 1
    regs = {int(k[1:]): int(v, 16) for k, v in row["in"].items() if k[0] == "R"}
    ext = {int(k[1:]): int(v, 16) for k, v in row["in"].items() if k[0] == "X"}
    f = flags_of(row["status_in"])
    imm = int(row["imm"], 16)
    try:
        if op in FLOATS or op in FIXED_V3:
            fields = ["rx"] + (["ry"] if op in TWO else []) + ([] if op in NO_DEST else ["rn"])
            if any(row[k] > 15 for k in fields):
                return _fail("bad_register")
            if not cond_ok(row["cond"], f):
                return _ok(row, {}, computed=False)
            a = (regs[row["rx"]], ext[row["rx"]])
            b = (regs[row["ry"]], ext[row["ry"]]) if op in TWO else None
            if op in FLOATS:
                res, f2 = float_op(op, a, b, rnd32, f)
            else:
                low = s3.from_mask(int(row["status_in"], 16) & LOW19)
                v, low2 = s3.op(op, a[0], b[0], low)
                res = (v, 0)
                f2 = set(low2) | (f & {"sv", "sz", "ss"})
            return _ok(row, {} if res is None else {row["rn"]: res}, text_of(f2))
        if op in MFS:
            return mf_outcome(row, regs, ext, f, rnd32)
        if op in s8.FIXED_NAMES:
            old = {"op": op, "cond": row["cond"], "rn": row["rn"], "rx": row["rx"], "ry": row["ry"],
                   "in": {k: v for k, v in row["in"].items() if k[0] == "R"},
                   "status_in": "%05x" % (int(row["status_in"], 16) & LOW19)}
            o = s8.row_outcome(old)
            if o["status"] != "ok":
                return _fail(o["status"])
            res = {int(k[1:]): (int(v, 16), 0) for k, v in o["result"].items()}
            st = int(o["status_out"], 16) | (int(row["status_in"], 16) & ~LOW19)
            return _ok(row, res, "%06x" % st, computed=o["computed"])
        if op[-2:] in ("_r", "_i") and op[:-2] in s10_bases():
            old = {k: row[k] for k in ("op", "cond", "rn", "rx", "ry", "imm", "status_in")}
            old["in"] = {k: v for k, v in row["in"].items() if k[0] == "R"}
            o = s10.row_outcome(old)
            if o["status"] != "ok":
                return _fail(o["status"])
            res = {int(k[1:]): (int(v, 16), 0) for k, v in o["result"].items()}
            computed = bool(res) or not (row["cond"] != "always" and not cond_ok(row["cond"], f))
            return _ok(row, res, o["status_out"], computed=computed)
        if op == "load_imm":
            if row["rn"] > 15:
                return _fail("bad_register")
            return _ok(row, {row["rn"]: (imm, 0)})
        if op in ("dm_load_abs", "dm_store_abs"):
            if row["rn"] > 15:
                return _fail("bad_register")
            dm = {int(a, 16): int(v, 16) for a, v in row["dm_in"].items()}
            if op == "dm_load_abs":
                if imm not in dm or not any(int(g["first"], 16) <= imm <= int(g["last"], 16) and g["readable"]
                                            for g in row["regions"]):
                    return _fail("bad_address")
                return _ok(row, {row["rn"]: (dm[imm], 0)})
            if not _writable(imm, row["regions"]):
                return _fail("bad_address")
            return _ok(row, {}, dm={imm: regs[row["rn"]]})            # x dropped
        if op == "mode1_store_abs":
            if not _writable(imm, row["regions"]):
                return _fail("bad_address")
            return _ok(row, {}, dm={imm: mode1})
        if op == "mode1_store":
            if row["ireg"] > 7:
                return _fail("bad_register")
            a = (int(row["dag_in"]["I%d" % row["ireg"]], 16) + imm) % W32
            if not _writable(a, row["regions"]):
                return _fail("bad_address")
            return _ok(row, {}, dm={a: mode1}, dag=dict(row["dag_in"]))
        if op in V9:
            old = {k: row[k] for k in ("op", "rn", "ireg", "mreg", "imm", "dag", "dag_in", "dm_in", "regions")}
            old["in"] = {k: v for k, v in row["in"].items() if k[0] == "R"}
            o = s9.row_outcome(old)
            if o["status"] != "ok":
                return _fail(o["status"])
            res = {int(k[1:]): (int(v, 16), 0) for k, v in o["result"].items()}   # loads: x = 0
            out = _ok(row, res, dag=o["dag_out"])
            out["dm_out"] = o["dm_out"]                                           # stores: r only
            return out
    except Bad as e:
        return _fail(e.error)
    except (s3.Reject, s6.Reject) as e:
        return _fail(e.error)
    raise ValueError(f"unknown op {op}")


def s10_bases():
    return ("lshift", "ashift", "rot", "or_lshift", "or_ashift", "bclr", "bset", "btgl", "btst", "fdep", "fdep_se",
            "or_fdep", "or_fdep_se", "fext", "fext_se")


def mf_outcome(row, regs, ext, f, rnd32):
    op = row["op"]
    mul = op != "addsub_f32"
    used = (["rn", "rx", "ry"] if mul else []) + ["ra"] + (["rs"] if op in ("addsub_f32", "mf_mul_addsub") else []) \
        + ["rxa", "rya"]
    if any(row[k] > 15 for k in used):
        return _fail("bad_register")
    if mul and not (row["rx"] < 4 and 3 < row["ry"] < 8 and 7 < row["rxa"] < 12 and row["rya"] > 11):
        return _fail("bad_register")
    if "rs" in used and row["ra"] == row["rs"]:
        return _fail("bad_register")
    if not cond_ok(row["cond"], f):
        return _ok(row, {}, computed=False)

    def rd(k):
        return (regs[row[k]], ext[row[k]])
    comps, bad = {}, False
    jobs = []
    if mul:
        jobs.append(("m", lambda: fmul(rd("rx"), rd("ry"), rnd32)))
    if op != "mf_mul_sub":
        jobs.append(("a", lambda: fadd(rd("rxa"), rd("rya"), rnd32)))
    else:
        jobs.append(("a", lambda: fadd(rd("rxa"), rd("rya"), rnd32, True)))
    if op in ("addsub_f32", "mf_mul_addsub"):
        jobs.append(("s", lambda: fadd(rd("rxa"), rd("rya"), rnd32, True)))
    for name, job in jobs:
        try:
            comps[name] = job()
        except Bad:
            bad = True
    if bad:
        return _fail("unsupported_number")
    f2 = set(f)
    if mul:
        f2 = (f2 - MUL) | ({"mn"} if comps["m"][0] >> 31 else set())
    neg = any(v[0] >> 31 for k, v in comps.items() if k != "m")
    f2 = set_alu(f2, {"an"} if neg else set())
    out = {}
    if mul:
        out[row["rn"]] = comps["m"]
    out[row["ra"]] = comps["a"]                    # ALU over multiplier (UM p. 2-10)
    if "s" in comps:
        out[row["rs"]] = comps["s"]
    return _ok(row, out, text_of(f2))
