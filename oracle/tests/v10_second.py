"""Second method for contract v0.10 (independent of v10_exact.py).

- Ops: a decision list over the DOMAIN_V10 rules, with every value held as a
  32-character bit string (MSB first): shifts are string slices with a fill
  character, bit ops edit one character, FDEP/FEXT cut and pad substrings,
  OR is character-wise. Flags are a dict of the 22 named status bits.
- Kernels: the listings of integration/kernels/V10-KERNELS.md are parsed
  (slots, every instruction, labels, the documented step count) and run
  instruction by instruction on a small machine (PC, Type 9 jump with ELSE
  compute, non-delayed and delayed jumps, DAG I7 premodify, the region
  C000-C3FF) for I7 in {0, 1} and both start statuses.
It imports nothing from the oracle models.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KERNELS_MD = ROOT / "integration" / "kernels" / "V10-KERNELS.md"
NAMES = ("az", "av", "an", "ac", "as", "ai", "af", "mn", "mv", "mu", "mi",
         "aus", "avs", "aos", "ais", "mos", "mvs", "mus", "mis", "sv", "sz", "ss")
ENTRY, RET_SYNC, MAX_STEPS = 0x9000, 0x8192, 128
REGION = (0xC000, 0xC3FF)
W = 32


class Fail(Exception):
    def __init__(self, status):
        super().__init__(status)
        self.status = status


# ---------------------------------------------------------------- status

def flags_of(text):
    v = int(text, 16)
    return {n: bool(v >> i & 1) for i, n in enumerate(NAMES)}


def text_of(flags):
    return "%06x" % sum(1 << i for i, n in enumerate(NAMES) if flags[n])


def condition(cond, f):
    if cond == "always":
        return True
    if cond == "eq":
        return f["az"]
    if cond == "ne":
        return not f["az"]
    if (f["az"] and f["an"]) or (f["av"] and not f["af"]):
        raise Fail("unsupported_state")
    return {"lt": f["an"], "ge": not f["an"], "le": f["an"] or f["az"], "gt": not f["an"] and not f["az"]}[cond]


# ---------------------------------------------------------------- bit strings

def bits(v):
    return format(v, "032b")


def word(s):
    assert len(s) == W
    return int(s, 2)


def shl(s, n, fill="0"):
    """n > 0: left by n; n < 0: right by -n with `fill`."""
    if n >= 0:
        return s[n:] + "0" * n
    return fill * -n + s[:W + n]


def bor(a, b):
    return "".join("1" if "1" in (p, q) else "0" for p, q in zip(a, b))


def signed(v, nbits):
    return v - (1 << nbits) if v >= 1 << (nbits - 1) else v


def shifter2(base, form, x, y, imm, z):
    """-> (value bit string or None, sv, sz); raise Fail("unsupported_number")."""
    sx = bits(x)
    if base in ("fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se"):
        if form == "r":
            if y >= 4096:
                raise Fail("unsupported_number")
            sp = y
        else:
            sp = imm
        pos, ln = sp % 64, sp // 64 % 64
        if ln == 0 or pos + ln > W:
            raise Fail("unsupported_number")
        se = base.endswith("_se")
        if "fdep" in base:
            field = sx[W - ln:]
            fill = field[0] if se else "0"
            v = fill * (W - ln - pos) + field + "0" * pos
        else:
            field = sx[W - pos - ln:W - pos]
            v = (field[0] if se else "0") * (W - ln) + field
        if base.startswith("or_"):
            v = bor(bits(z), v)
        return v, False, "1" not in v
    if form == "r":
        n = signed(y, 32)
    else:
        n = signed(imm % 256, 8)
    if base in ("bclr", "bset", "btgl", "btst"):
        if n < 0 or n > 127:
            raise Fail("unsupported_number")
        big = n >= W
        if base == "btst":
            return None, big, big or sx[W - 1 - n] == "0"
        if big:
            v = sx
        else:
            c = sx[W - 1 - n]
            new = {"bclr": "0", "bset": "1", "btgl": "1" if c == "0" else "0"}[base]
            v = sx[:W - 1 - n] + new + sx[W - n:]
        return v, big, "1" not in v
    if n < -31 or n > 31:
        raise Fail("unsupported_number")
    core = base.replace("or_", "")
    if core == "rot":
        k = n % W
        v = sx[k:] + sx[:k]
        sv = False
    else:
        v = shl(sx, n, sx[0] if core == "ashift" else "0")
        sv = n > 0
    if base.startswith("or_"):
        v = bor(bits(z), v)
    return v, sv, "1" not in v


def set_shf(f, sv, sz):
    g = dict(f)
    g.update(sv=bool(sv), sz=bool(sz), ss=False)
    return g


def row_outcome(row):
    """lab.v10ops.v1 row -> {status, result, status_out}."""
    op = row["op"]
    base, form = op[:-2], op[-1]
    imm = int(row["imm"], 16)
    regs = {int(k[1:]): int(v, 16) for k, v in row["in"].items()}
    f = flags_of(row["status_in"])
    bad = {"status": None, "result": None, "status_out": None}
    if form == "i" and imm >= 4096:
        return dict(bad, status="unsupported")
    if form == "i" and "fdep" not in base and "fext" not in base:
        ext, top = imm // 256, imm // 128 % 2                  # O10-1: DATAEX must copy DATA[7]
        if ext != 15 * top:
            return dict(bad, status="unsupported")
    used = [row["rx"]] + ([row["ry"]] if form == "r" else []) + ([] if base == "btst" else [row["rn"]])
    if max(used) > 15:
        return dict(bad, status="bad_register")
    try:
        if not condition(row["cond"], f):
            return {"status": "ok", "result": {}, "status_out": row["status_in"]}
        y = regs[row["ry"]] if form == "r" else 0
        z = regs[row["rn"]] if base.startswith("or_") else 0
        v, sv, sz = shifter2(base, form, regs[row["rx"]], y, imm, z)
    except Fail as e:
        return dict(bad, status=e.status)
    res = {} if v is None else {"R%d" % row["rn"]: "%08x" % word(v)}
    return {"status": "ok", "result": res, "status_out": text_of(set_shf(f, sv, sz))}


# ---------------------------------------------------------------- listings

SHF_RE = re.compile(r"^(?:R(\d+) = )?(?:R(\d+) OR )?(LSHIFT|ASHIFT|ROT|BSET|BCLR|BTGL|BTST|FEXT|FDEP) R(\d+) BY "
                    r"(R\d+|-?\d+:?\d*)( \(SE\))?$")


def parse_compute(t):
    m = SHF_RE.match(t)
    if m:
        dst, orr, mn, rx, by, se = m.groups()
        base = mn.lower() + ("_se" if se else "")
        if orr:
            if orr != dst:
                raise ValueError(t)
            base = "or_" + base
        if (dst is None) != (mn == "BTST"):
            raise ValueError(t)
        if by.startswith("R"):
            return ("shf", base, "r", int(dst or 0), int(rx), int(by[1:]), 0)
        if ":" in by:
            b6, l6 = (int(v) for v in by.split(":"))
            if not ("FEXT" == mn or "FDEP" == mn) or not (0 <= b6 < 64 and 0 <= l6 < 64):
                raise ValueError(t)
            return ("shf", base, "i", int(dst or 0), int(rx), 0, b6 + 64 * l6)
        n = int(by)
        if not -128 <= n <= 127 or mn in ("FEXT", "FDEP"):
            raise ValueError(t)
        return ("shf", base, "i", int(dst or 0), int(rx), 0, n % 4096)
    m = re.match(r"^R(\d+) = R(\d+) XOR R(\d+)$", t)
    if m:
        return ("xor",) + tuple(map(int, m.groups()))
    m = re.match(r"^R(\d+) = PASS R(\d+)$", t)
    if m:
        return ("pass",) + tuple(map(int, m.groups()))
    raise ValueError(f"unknown compute {t!r}")


def parse_instr(t):
    m = re.match(r"^R(\d+) = DM\((0x[0-9A-Fa-f]+), I(\d)\)$", t)
    if m:
        return ("ld_pre", int(m.group(1)), int(m.group(2), 16), int(m.group(3)))
    m = re.match(r"^R(\d+) = DM\((0x[0-9A-Fa-f]+)\)$", t)
    if m:
        return ("ld_abs", int(m.group(1)), int(m.group(2), 16))
    m = re.match(r"^DM\((0x[0-9A-Fa-f]+), I(\d)\) = R(\d+)$", t)
    if m:
        return ("st_pre", int(m.group(3)), int(m.group(1), 16), int(m.group(2)))
    m = re.match(r"^R(\d+) = (-?\d+)$", t)
    if m:
        return ("imm", int(m.group(1)), int(m.group(2)) % (1 << 32))
    m = re.match(r"^IF (\w+) JUMP \(PC, (\w+)\), ELSE (.+)$", t)
    if m:
        return ("if_jump_else", m.group(1).lower(), m.group(2), parse_compute(m.group(3)))
    m = re.match(r"^JUMP \(PC, (\w+)\)( \(DB\))?$", t)
    if m:
        return ("jump", m.group(1), bool(m.group(2)))
    if t == "NOP":
        return ("nop",)
    return parse_compute(t)


def parse_slots(sec):
    head = sec.split("```")[0]
    ins = re.findall(r"(\w+)\s+(C[0-9A-F]{3})\s+\((sync in|param)", head)
    om = re.search(r"Outputs\s+\((sync out)[^)]*\):\s*([^.]*)\.", head)
    outs = re.findall(r"(\w+)\s+(C[0-9A-F]{3})", om.group(2))
    return ([(n, int(a, 16), k) for n, a, k in ins], [(n, int(a, 16)) for n, a in outs])


def load_kernels():
    text = KERNELS_MD.read_text(encoding="utf-8")
    listings = text.split("## Listings")[1].split("## Oracle row requirements")[0]
    out = {}
    for sec in re.split(r"^### ", listings, flags=re.M)[1:]:
        name = sec.split()[0]
        code = re.search(r"```\n(.*?)```", sec, re.S).group(1)
        prog, labels = [], {}
        for line in code.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.endswith(":"):
                labels[line[:-1]] = len(prog)
                continue
            if not line.endswith(";"):
                raise ValueError(f"no ';' in {line!r}")
            prog.append(parse_instr(line[:-1].strip()))
        if labels.get(name) != 0:
            raise ValueError(f"{name}: entry label")
        steps = int(re.search(r"\*\*Steps:\*\* (\d+)", sec).group(1))
        out[name] = (parse_slots(sec), prog, labels, steps)
    return out


class Machine:
    def __init__(self, prog, labels, mem, i7, flags):
        self.prog, self.labels, self.mem = prog, labels, dict(mem)
        self.r = [None] * 16
        self.i = [0] * 8
        self.i[7] = i7
        self.f = dict(flags)
        self.pc, self.steps, self.pending, self.target = ENTRY, 0, 0, None
        self.fail_pc = None

    def reg(self, n):
        if self.r[n] is None:
            raise ValueError(f"read of unset R{n}")
        return self.r[n]

    def target_of(self, label):
        return RET_SYNC if label == "ret_sync" else ENTRY + self.labels[label]

    def compute(self, c):
        """-> (register, value or None, new flags); no state change."""
        if c[0] == "shf":
            _, base, form, rn, rx, ry, imm = c
            y = self.reg(ry) if form == "r" else 0
            z = self.reg(rn) if base.startswith("or_") else 0
            v, sv, sz = shifter2(base, form, self.reg(rx), y, imm, z)
            return rn, None if v is None else word(v), set_shf(self.f, sv, sz)
        _, rn, rx = c[:3]
        v = self.reg(rx) ^ self.reg(c[3]) if c[0] == "xor" else self.reg(rx)
        g = dict(self.f)
        g.update(az=v == 0, an=v >= 1 << 31, av=False, ac=False, ai=False, af=False)
        g["as"] = False
        return rn, v, g

    def load(self, a):
        if not REGION[0] <= a <= REGION[1] or a not in self.mem:
            raise Fail("bad_address")
        return self.mem[a]

    def step(self):
        ins = self.prog[self.pc - ENTRY]
        k = ins[0]
        nxt = self.pc + 1
        if k == "ld_pre":
            self.r[ins[1]] = self.load((ins[2] + self.i[ins[3]]) % (1 << 32))
        elif k == "ld_abs":
            self.r[ins[1]] = self.load(ins[2])
        elif k == "st_pre":
            a = (ins[2] + self.i[ins[3]]) % (1 << 32)
            if not REGION[0] <= a <= REGION[1]:
                raise Fail("bad_address")
            self.mem[a] = self.reg(ins[1])
        elif k == "imm":
            self.r[ins[1]] = ins[2]
        elif k == "nop":
            pass
        elif k == "jump":
            if self.pending:
                raise Fail("bad_sequence")
            if ins[2]:
                self.pending, self.target = 3, self.target_of(ins[1])    # this step + 2 delay slots
            else:
                nxt = self.target_of(ins[1])
        elif k == "if_jump_else":
            if self.pending:
                raise Fail("bad_sequence")
            if condition(ins[1], self.f):
                nxt = self.target_of(ins[2])
            else:
                rn, v, g = self.compute(ins[3])
                if v is not None:
                    self.r[rn] = v
                self.f = g
        else:
            rn, v, g = self.compute(ins)
            if v is not None:
                self.r[rn] = v
            self.f = g
        self.steps += 1
        if self.pending:
            self.pending -= 1
            if self.pending == 0:
                nxt = self.target
        self.pc = nxt

    def run(self):
        while not (self.pc == RET_SYNC and self.pending == 0):
            if self.steps == MAX_STEPS:
                return "step_limit"
            at = self.pc
            try:
                self.step()
            except Fail as e:
                self.fail_pc = at
                return e.status
        return "ok"


_K = None


def kernels():
    global _K
    if _K is None:
        _K = load_kernels()
    return _K


def run_kernel(name, inputs):
    """inputs: slot -> int. -> dict(result, pc, out, steps, st0, st1,
    doc_steps); the 4 runs (I7 x start status) must agree except the status,
    which must not depend on I7."""
    (ins, outs), prog, labels, doc_steps = kernels()[name]
    if [n for n, _, _ in ins] != list(inputs):
        raise ValueError(f"{name}: slots")
    runs = {}
    for i7 in (0, 1):
        for st in ("000000", "3fffff"):
            mem = {a + (i7 if kind == "sync in" else 0): inputs[n] for n, a, kind in ins}
            m = Machine(prog, labels, mem, i7, flags_of(st))
            res = m.run()
            out = {n: m.mem[a + i7] for n, a in outs} if res == "ok" else {}
            runs[i7, st] = (res, m.fail_pc, out, m.steps if res == "ok" else None, text_of(m.f))
    base = runs[0, "000000"]
    for key, r in runs.items():
        if r[:4] != base[:4]:
            raise AssertionError(f"{name}: I7 or the start status changes the run")
    for st in ("000000", "3fffff"):
        if runs[0, st][4] != runs[1, st][4]:
            raise AssertionError(f"{name}: I7 changes the status")
    return {"result": base[0], "pc": base[1], "out": base[2], "steps": base[3], "st0": runs[0, "000000"][4],
            "st1": runs[0, "3fffff"][4], "doc_steps": doc_steps}
