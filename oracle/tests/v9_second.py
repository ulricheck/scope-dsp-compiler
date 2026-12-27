"""Second, independent method for contract v0.9 (tests only).

No code is shared with v9_exact.py or generate_v9.py.

- Ops (`row_outcome`): the row is loaded into a small register file
  (`{("I", k): v, ...}`) and checked by a decision list. The circular
  update is the modular form B + ((I - B + M) mod L), which equals the
  UM 4-10 two-branch rule inside the DOMAIN_V9 section 3 domain; the signed
  M uses an XOR trick, the 6-bit field an XOR trick as well. Region checks
  walk the region list per permission.
- Kernels (`run_kernel`): integration/kernels/V9-KERNELS.md is parsed (the
  slot lines and the listings) and executed instruction by instruction on a
  generic machine: R0-R15, I/M/L/B0-7 (I7 an ordinary register), the region
  C000-C3FF, an initialised-word set, a PC stack and a loop stack, delay
  slots, and the v0.9 address rules applied to every DAG access (including
  `DM(0xC100, I7)`, which is a Type 15 premodify like any other). Float
  arithmetic comes from tests/v3_second.py (integer significands, flag
  sets). Nothing here uses the dataflow prose.
"""
import re

import v3_second as s2
from common_v2 import ROOT

KERNELS_MD = ROOT / "integration" / "kernels" / "V9-KERNELS.md"
RET_SYNC, ENTRY, MAX_STEPS = 0x8192, 0x9000, 128
REGION = (0xC000, 0xC3FF)
MOD = 1 << 32
Reject = s2.Reject


def signed32(v):
    return (v ^ 0x80000000) - 0x80000000


def field6(v):
    return ((v & 63) ^ 32) - 32


class Stop(Exception):
    def __init__(self, status, rule=None):
        super().__init__(status)
        self.status, self.rule = status, rule


def wrap(i, m, b, ln):
    return b + (i - b + m) % ln


def post_update(i, m, ln, b, index, imm6):
    """-> the new I of a postmodify, or raise Stop (section 3 checks)."""
    checks = (
        (index == 7, "i7_post"),
        (imm6 and ln > 0, "imm6_circular"),
        (ln > 0 and ln >= 1 << 31, "l_max"),
        (ln > 0 and b + ln > MOD, "b_plus_l"),
        (ln > 0 and not (i >= b and i - b < ln), "i_outside"),
        (ln > 0 and not -ln < m < ln, "m_range"),
    )
    for bad, rule in checks:
        if bad:
            raise Stop("unsupported_state", rule)
    return (i + m) % MOD if ln == 0 else wrap(i, m, b, ln)


def allowed(addr, regions, perm):
    for r in regions:
        if r[perm] and int(r["first"], 16) <= addr <= int(r["last"], 16):
            return True
    return False


SHAPE = {   # op -> (form, direction, update)
    "dm_load_post": ("m", "ld", "post"), "dm_store_post": ("m", "st", "post"),
    "dm_load_pre": ("m", "ld", "pre"), "dm_store_pre": ("m", "st", "pre"),
    "dm_load_post6": ("d6", "ld", "post"), "dm_store_post6": ("d6", "st", "post"),
    "dm_load_pre6": ("d6", "ld", "pre"), "dm_store_pre6": ("d6", "st", "pre"),
    "dm_load": ("d32", "ld", "pre"), "dm_store": ("d32", "st", "pre"),
    "dag_load_imm": ("ureg", "imm", None), "dag_load_abs": ("ureg", "ld", None),
    "dag_store_abs": ("ureg", "st", None),
}


def row_outcome(row):
    """-> {status, rule, address, dag_out, result, dm_out} from the row inputs."""
    form, way, upd = SHAPE[row["op"]]
    regs = {(k[0], int(k[1:])): int(v, 16) for k, v in row["dag_in"].items()}
    dm = {int(a, 16): int(v, 16) for a, v in row["dm_in"].items()}
    imm = int(row["imm"], 16)
    a, b, n = row["ireg"], row["mreg"], row["rn"]
    out = {"status": None, "rule": None, "address": None, "dag_out": None, "result": None, "dm_out": None}
    try:
        if form == "d6" and imm > 63:
            raise Stop("unsupported")
        if form == "ureg" and row["dag"] not in ("i", "m", "l", "b"):
            raise Stop("unsupported")
        bad_reg = a >= 8 or (form != "ureg" and n >= 16) or (form == "m" and b >= 8)
        if bad_reg:
            raise Stop("bad_register")
        new = dict(regs)
        writes, result = {}, {}
        if form == "ureg":
            cls = row["dag"].upper()
            if way == "imm":
                addr, value = None, imm
            else:
                addr = imm
                if way == "ld":
                    if not (allowed(addr, row["regions"], "readable") and addr in dm):
                        raise Stop("bad_address")
                    value = dm[addr]
                else:
                    if not allowed(addr, row["regions"], "writable"):
                        raise Stop("bad_address")
                    writes[addr] = regs[(cls, a)]
            if way != "st":
                new[(cls, a)] = value
                if cls == "B":
                    new[("I", a)] = value
        else:
            i, ln, base = regs[("I", a)], regs[("L", a)], regs[("B", a)]
            m = {"m": lambda: signed32(regs[("M", b)]), "d6": lambda: field6(imm), "d32": lambda: imm}[form]()
            if upd == "pre":
                addr, i_new = (i + m) % MOD, i
            else:
                addr, i_new = i, post_update(i, m, ln, base, a, form == "d6")
            if way == "ld":
                if not (addr in dm and allowed(addr, row["regions"], "readable")):
                    raise Stop("bad_address")
                result[f"R{n}"] = dm[addr]
            else:
                if not allowed(addr, row["regions"], "writable"):
                    raise Stop("bad_address")
                writes[addr] = int(row["in"][f"R{n}"], 16)
            new[("I", a)] = i_new
    except Stop as e:
        out.update(status=e.status, rule=e.rule)
        return out
    out.update(status="ok", address=None if addr is None else f"{addr:08x}",
               dag_out={f"{c}{k}": f"{v:08x}" for (c, k), v in new.items()},
               result={k: f"{v:08x}" for k, v in result.items()},
               dm_out={f"{x:08x}": f"{v:08x}" for x, v in writes.items()})
    return out


# ---------------------------------------------------------------- listings

U = r"([IMLB])([0-7])"
NUM = r"(0x[0-9A-F]+|\d+)"
PATTERNS = [
    (re.compile(rf"^{U} = {NUM}$"), "ureg_imm"),
    (re.compile(rf"^{U} = DM\(0x([0-9A-F]+)\)$"), "ureg_ld"),
    (re.compile(rf"^DM\(0x([0-9A-F]+)\) = {U}$"), "ureg_st"),
    (re.compile(r"^R(\d+) = DM\(I([0-7]), M([0-7])\)$"), "ld_post_m"),
    (re.compile(r"^DM\(I([0-7]), M([0-7])\) = R(\d+)$"), "st_post_m"),
    (re.compile(r"^R(\d+) = DM\(M([0-7]), I([0-7])\)$"), "ld_pre_m"),
    (re.compile(r"^DM\(M([0-7]), I([0-7])\) = R(\d+)$"), "st_pre_m"),
    (re.compile(rf"^R(\d+) = DM\(I([0-7]), {NUM}\)$"), "ld_post_d"),
    (re.compile(rf"^R(\d+) = DM\({NUM}, I([0-7])\)$"), "ld_pre_d"),
    (re.compile(rf"^DM\({NUM}, I([0-7])\) = R(\d+)$"), "st_pre_d"),
    (re.compile(r"^R(\d+) = DM\(0x([0-9A-F]+)\)$"), "ld_abs"),
    (re.compile(rf"^R(\d+) = {NUM}$"), "r_imm"),
    (re.compile(r"^F(\d+) = F(\d+) ([*+]) F(\d+)$"), "fop"),
    (re.compile(r"^LCNTR = (\d+), DO (\w+) UNTIL LCE$"), "do"),
    (re.compile(r"^JUMP \(PC, (\w+)\) \(DB\)$"), "jump_db"),
    (re.compile(r"^NOP$"), "nop"),
]


def num(t):
    return int(t, 16) if t.startswith("0x") else int(t)


def parse_instr(text):
    for pat, kind in PATTERNS:
        m = pat.match(text)
        if m:
            return (kind,) + m.groups()
    raise ValueError(f"form outside the V9 interpreter: {text!r}")


def parse_slots(text):
    """'x C100 (sync in, ...); buf C220–C223 (state, 4 words); q C213, l C214 (sync-independent outputs ...)'
    -> {name: (first, words, kind)}."""
    slots = {}
    for seg in text.split(";"):
        km = re.search(r"\((sync in|sync out|params?|state|sync-independent outputs)[,:)]", seg)
        if not km:
            raise ValueError(f"slot kind missing in {seg!r}")
        kind = {"params": "param", "sync-independent outputs": "out"}.get(km.group(1), km.group(1))
        for name, first, last in re.findall(r"(\w+) (C[0-9A-F]{3})(?:[–-](C[0-9A-F]{3}))?\b", seg[:km.start()]):
            a = int(first, 16)
            slots[name] = (a, (int(last, 16) - a + 1) if last else 1, kind)
    return slots


def load_kernels():
    text = KERNELS_MD.read_text(encoding="utf-8")
    listings = text.split("## Listings", 1)[1].split("## Oracle row requirements", 1)[0]
    out = {}
    for sec in re.split(r"^### ", listings, flags=re.M)[1:]:
        name = sec.split()[0]
        head = " ".join(sec.split("\n```")[0].split("\n")[1:])
        sm = re.search(r"Slots: (.*?)\.(?:\s|$)", head)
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
        steps = re.search(r"\*\*Steps:\*\* (\d+)", sec)
        out[name] = (parse_slots(sm.group(1)), prog, labels, int(steps.group(1)))
    return out


class Machine:
    def __init__(self, prog, labels, mem, i7, flags):
        self.prog, self.labels = prog, labels
        self.mem = dict(mem)
        self.r = [None] * 16
        self.dag = {(c, k): 0 for c in "IMLB" for k in range(8)}
        self.dag[("I", 7)] = i7
        self.flags = set(flags)
        self.pc, self.steps, self.pending, self.target = ENTRY, 0, 0, None
        self.stack, self.loops = [], []
        self.max_depth = self.max_loops = 0
        self.fail_pc = None

    # memory
    def read(self, a):
        if not (REGION[0] <= a <= REGION[1]) or a not in self.mem:
            raise Stop("bad_address")
        return self.mem[a]

    def check_write(self, a):
        if not REGION[0] <= a <= REGION[1]:
            raise Stop("bad_address")

    def reg(self, n):
        if self.r[n] is None:
            raise ValueError(f"read of unset R{n}")
        return self.r[n]

    # DAG access: -> (address, new I)
    def access(self, k, m, post, imm6):
        i, ln, b = self.dag[("I", k)], self.dag[("L", k)], self.dag[("B", k)]
        if not post:
            return (i + m) % MOD, i
        return i, post_update(i, m, ln, b, k, imm6)

    def execute(self, ins):
        """All checks before any write (atomic)."""
        kind, g = ins[0], ins[1:]
        if kind == "ureg_imm":
            self.dag[(g[0], int(g[1]))] = num(g[2])
            if g[0] == "B":
                self.dag[("I", int(g[1]))] = num(g[2])
        elif kind == "ureg_ld":
            v = self.read(int(g[2], 16))
            self.dag[(g[0], int(g[1]))] = v
            if g[0] == "B":
                self.dag[("I", int(g[1]))] = v
        elif kind == "ureg_st":
            a = int(g[0], 16)
            self.check_write(a)
            self.mem[a] = self.dag[(g[1], int(g[2]))]
        elif kind in ("ld_post_m", "ld_pre_m", "st_post_m", "st_pre_m", "ld_post_d", "ld_pre_d", "st_pre_d"):
            load = kind.startswith("ld")
            post = "_post_" in kind
            if kind == "ld_post_m":
                rn, k, mreg = int(g[0]), int(g[1]), int(g[2])
            elif kind == "st_post_m":
                k, mreg, rn = int(g[0]), int(g[1]), int(g[2])
            elif kind == "ld_pre_m":
                rn, mreg, k = int(g[0]), int(g[1]), int(g[2])
            elif kind == "st_pre_m":
                mreg, k, rn = int(g[0]), int(g[1]), int(g[2])
            elif kind == "ld_post_d":
                rn, k, d = int(g[0]), int(g[1]), num(g[2])
            elif kind == "ld_pre_d":
                rn, d, k = int(g[0]), num(g[1]), int(g[2])
            else:
                d, k, rn = num(g[0]), int(g[1]), int(g[2])
            if kind.endswith("_m"):
                m, imm6 = signed32(self.dag[("M", mreg)]), False
            else:
                # DM(<n>, Ia) is Type 4 (data6) or Type 15 (data32); both are a
                # premodify by n. A postmodify immediate is always Type 4.
                if post and not -32 <= d <= 31:
                    raise ValueError("postmodify immediate outside 6 bits")
                m, imm6 = d, post
            addr, i_new = self.access(k, m, post, imm6)
            if load:
                v = self.read(addr)
            else:
                self.check_write(addr)
                v = self.reg(rn)
            self.dag[("I", k)] = i_new
            if load:
                self.r[rn] = v
            else:
                self.mem[addr] = v
        elif kind == "ld_abs":
            self.r[int(g[0])] = self.read(int(g[1], 16))
        elif kind == "r_imm":
            self.r[int(g[0])] = num(g[1])
        elif kind == "fop":
            d, x, o, y = int(g[0]), int(g[1]), g[2], int(g[3])
            r, self.flags = s2.op("mul_f32" if o == "*" else "add_f32", self.reg(x), self.reg(y), self.flags)
            self.r[d] = r
        elif kind == "nop":
            pass
        else:
            raise ValueError(kind)

    def step(self):
        idx = self.pc - ENTRY
        if not 0 <= idx < len(self.prog):
            raise ValueError(f"pc {self.pc:#x} outside the kernel")
        ins = self.prog[idx]
        here = self.pc
        if ins[0] == "jump_db":
            if self.pending:
                raise Stop("bad_sequence")
            if self.loops:
                raise Stop("unsupported_state")
            self.steps += 1
            self.pending, self.target = 2, RET_SYNC if ins[1] == "ret_sync" else ENTRY + self.labels[ins[1]]
            self.pc += 1
            return
        if ins[0] == "do":
            if self.pending:
                raise Stop("bad_sequence")
            n, end = int(ins[1]), ENTRY + self.labels[ins[2]]
            if not (1 <= n <= 0xFFFF and end > here):
                raise Stop("unsupported_state")
            self.stack.append(here + 1)
            self.loops.append([end, n])
            self.max_depth = max(self.max_depth, len(self.stack))
            self.max_loops = max(self.max_loops, len(self.loops))
            self.steps += 1
            self.pc += 1
            return
        self.execute(ins)
        self.steps += 1
        if self.pending:
            self.pending -= 1
            self.pc = self.target if self.pending == 0 else self.pc + 1
            return
        self.pc += 1
        if self.loops and here == self.loops[-1][0]:
            self.loops[-1][1] -= 1
            if self.loops[-1][1]:
                self.pc = self.stack[-1]
            else:
                self.loops.pop()
                self.stack.pop()

    def run(self, max_steps=MAX_STEPS):
        while not (self.pc == RET_SYNC and self.pending == 0):
            if self.steps == max_steps:
                return "step_limit"
            at = self.pc
            try:
                self.step()
            except (Stop, Reject) as e:
                self.fail_pc = at
                return e.status if isinstance(e, Stop) else e.error
        return "ok"


_KERNELS = None


def kernels():
    global _KERNELS
    if _KERNELS is None:
        _KERNELS = load_kernels()
    return _KERNELS


def run_kernel(name, inputs, max_steps=MAX_STEPS):
    """inputs: slot -> int or list of ints. -> dict(result, pc, out, state,
    steps, st0, st1, max_depth, max_loops, doc_steps). I7 in {0, 1} x start
    status {00000, 7ffff}; all four runs must agree on everything but the
    status, which must not depend on I7."""
    slots, prog, labels, doc_steps = kernels()[name]
    runs = []
    for i7 in (0, 1):
        for st in (0, (1 << 19) - 1):
            mem = {}
            for s, (a, n, kind) in slots.items():
                if kind in ("sync in", "param", "state"):
                    vals = inputs[s] if n > 1 else [inputs[s]]
                    if len(vals) != n:
                        raise ValueError(f"{name}.{s}: {n} words")
                    for j, v in enumerate(vals):
                        mem[a + j + (i7 if kind == "sync in" else 0)] = v
            m = Machine(prog, labels, mem, i7, s2.from_mask(st))
            res = m.run(max_steps)
            if res == "ok" and (m.stack or m.loops):
                raise AssertionError(f"{name}: stacks not empty at the end")
            out, state = {}, {}
            if res == "ok":
                for s, (a, n, kind) in slots.items():
                    if kind in ("sync out", "out"):
                        out[s] = m.mem[a + (i7 if kind == "sync out" else 0)]
                    elif kind == "state":
                        state[s] = [m.mem[a + j] for j in range(n)] if n > 1 else m.mem[a]
            runs.append((res, m.fail_pc, out, state, m.steps if res == "ok" else None, s2.to_mask(m.flags),
                         m.max_depth, m.max_loops))
    base = runs[0]
    for r in runs[1:]:
        if r[:5] + r[6:] != base[:5] + base[6:]:
            raise AssertionError(f"{name}: I7 or start status changes the run")
    if runs[0][5] != runs[2][5] or runs[1][5] != runs[3][5]:
        raise AssertionError(f"{name}: I7 changes the status")
    return {"result": base[0], "pc": base[1], "out": base[2], "state": base[3], "steps": base[4],
            "st0": runs[0][5], "st1": runs[1][5], "max_depth": base[6], "max_loops": base[7], "doc_steps": doc_steps}
