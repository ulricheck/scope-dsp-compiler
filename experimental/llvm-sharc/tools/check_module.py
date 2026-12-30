#!/usr/bin/env python3
"""llvm_sharc.module.asm.<kernel>: sharc-kc --module (include/lab/MODULE-PACKAGING.md
section 2, D-031) against expected/module/<k>.s, plus structural rules that do not
depend on the expected text:

- the layout (pads input<i> over the sync_in and param slots, outputs _out<j>,
  private offsets: state 1, arrays N, circ L + 1 words) is recomputed here from
  the .abi and must match the header;
- every symbol appears only in the allowed forms: input<i> / _out<j> as
  DM(sym, I7) (Type 15, no addend); _priv [+ k] as Type 14 DM(_priv + k) or as
  Type 17 Ia/Ba = _priv + k, with 0 <= k < private size;
- no absolute DM address remains (no Type 14 or I7 literal address, no Type 17
  I/B literal);
- params are read as Type 15 with I7 and never written; I7, M7, L7 and B7 are
  never written and I7 never postmodified;
- .EXTERN declares exactly ret_sync and the symbols used, in that order;
- amendment G4-A1 (MODULE-PACKAGING.md section 6): exactly one section,
  `.SEGMENT /PM seg_sync;`; no symbol difference, symbol in a shifter
  immediate, `LCNTR = sym`, `(PC, ext)`, `DO ext UNTIL`, MODIFY, PM(...) or
  `.VAR`;
- amendment G4-A4 (MODULE-PACKAGING.md section 9): a param that the absolute
  file loads straight into a DAG register (`<dag> = DM(<param addr>);`) is
  routed: exactly `Rk = DM(input<i>, I7);`, `DM(_priv + s) = Rk;`,
  `<dag> = DM(_priv + s);` in place of that one line, with s the param's
  scratch word (after the private layout, .abi order, listed in the header as
  `scratch <param> <off>`), Rk a data register the absolute file already
  writes and that is dead there (its next reference is a plain write, or there
  is none), straight-line code only; a scratch word appears in nothing else;
- the instruction selection is that of the absolute emission: mapping the
  absolute file's slot addresses to symbols (a param's Type 14 read to the
  Type 15 I7 read, and a routed param to its three lines) with this file's own
  layout gives the module body line for line, comments included; the header's
  instruction count equals the body's.

- IR-SUBSET-V13.md section 4: the spill words of a kernel with an .abi spill
  area are _priv + off right after the slot layout and the scratch words
  (header `spill <off> <n>`, counted in the private words), the absolute
  file's spill addresses map onto them in order, they appear only in Type 14
  moves, and each one is both stored and loaded.

A kernel that has no relocatable form must be refused with exit 4, no output,
and the diagnostic in expected/module/<k>.refused.
The .s comparison is byte-exact except for the LLVM version token of the
header line (check_asm.version_neutral). --expected DIR replaces the expected
module directory (used by the version tests).
Usage: check_module.py <sharc-kc> <llvm-sharc dir> <kernel> [--update] [--expected DIR]"""
import importlib.util
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("check_asm", os.path.join(HERE, "check_asm.py"))
check_asm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_asm)

PAD_KINDS = ("sync_in", "param")
PRIV_KINDS = ("state", "state_array", "param_array", "circ")


def parse_abi(path):
    slots = []
    for line in open(path):
        f = line.split("#")[0].split()
        if not f or f[0] != "slot":
            continue
        s = {"arg": int(f[1], 0), "name": f[2], "kind": f[3], "type": f[4], "addr": int(f[5], 0), "len": 1, "ptr": None}
        if s["kind"] in ("state_array", "param_array"):
            s["len"] = int(f[6], 0)
        if s["kind"] == "circ":
            s["len"], s["ptr"] = int(f[6], 0), int(f[7], 0)
        slots.append(s)
    slots.sort(key=lambda s: s["arg"])
    return slots


def parse_spill(path):
    """The .abi `spill <addr> <N>` line (IR-SUBSET-V13.md section 2), or None."""
    for line in open(path):
        f = line.split("#")[0].split()
        if f and f[0] == "spill":
            return int(f[1], 0), int(f[2], 0)
    return None


SPILL_LINE = re.compile(r"\s+(?:DM\((0x[0-9A-F]+)\) = R\d+|R\d+ = DM\((0x[0-9A-F]+)\));\s*/\* T14 spill (store|reload)")


def spill_words(abs_text, area):
    """Number of spill words the absolute file uses (dense from the area start)."""
    if area is None:
        return 0
    used = set()
    for l in abs_text.splitlines():
        m = SPILL_LINE.match(l)
        if m:
            used.add(int(m.group(1) or m.group(2), 16) - area[0])
    return max(used) + 1 if used else 0


def layout(slots):
    """Symbol per slot and the address -> operand map (independent of sharc-kc)."""
    npad = nout = priv = 0
    sym, amap = {}, {}
    for s in slots:
        if s["kind"] in PAD_KINDS:
            sym[s["arg"]] = f"input{npad}"
            amap[s["addr"]] = (f"input{npad}", s)
            npad += 1
        elif s["kind"] == "sync_out":
            sym[s["arg"]] = f"_out{nout}"
            amap[s["addr"]] = (f"_out{nout}", s)
            nout += 1
        else:
            sym[s["arg"]] = priv
            for e in range(s["len"]):
                amap[s["addr"] + e] = (priv + e, s)
            if s["kind"] == "circ":
                amap[s["ptr"]] = (priv + s["len"], s)
            priv += s["len"] + (1 if s["kind"] == "circ" else 0)
    return npad, nout, priv, sym, amap


def ptext(off):
    return "_priv" if off == 0 else f"_priv + {off}"


DAG_LOAD = re.compile(r"\s+([IMLB][0-7]) = DM\((0x[0-9A-F]+)\);")


def routed_params(abs_text, slots, amap, priv):
    """G4-A4: params the absolute file loads straight into a DAG register -> scratch offset (.abi order)."""
    names = set()
    for fl in abs_text.splitlines():
        m = DAG_LOAD.match(fl.split("/*")[0].rstrip())
        if m and int(m.group(2), 0) in amap and amap[int(m.group(2), 0)][1]["kind"] == "param":
            names.add(amap[int(m.group(2), 0)][1]["name"])
    out = {}
    for s in slots:
        if s["name"] in names:
            out[s["name"]] = priv + len(out)
    return out


def header_lines(slots, sym, npad, nout, priv, scratch=None, nspill=0):
    out = []
    for s in slots:
        if s["kind"] in PAD_KINDS:
            what = f"pad {sym[s['arg']][5:]}" + ("  (HYP-P1: a scalar param is a sync input pad)" if s["kind"] == "param" else "")
            name = sym[s["arg"]]
        elif s["kind"] == "sync_out":
            what, name = f"output {sym[s['arg']][4:]}", sym[s["arg"]]
        else:
            off = sym[s["arg"]]
            n = 1 if s["kind"] == "state" else s["len"] + (1 if s["kind"] == "circ" else 0)
            what = f"private {n} word" + ("" if n == 1 else "s")
            if s["kind"] == "circ":
                what += f"  (L = {s['len']} buffer words, index pointer word {ptext(off + s['len'])})"
            name = ptext(off)
        out.append(f" *   {name}  arg {s['arg']}  {s['name']}  {s['kind']}  {s['type']}  {what}")
    out.append(f" * Module: pads {npad}, outputs {nout}, private words {priv + len(scratch or {}) + nspill}")  # scratch, spill included
    for name, off in (scratch or {}).items():
        out.append(f" *   scratch {name} {off}")
    if nspill:
        out.append(f" *   spill {priv + len(scratch or {})} {nspill}")
    return out


REG_REF = r"\b[RF]{}\b"


def reg_dead_after(lines, j, k):
    """True if data register k is not read after lines[j]: its next reference is a plain write."""
    for l in lines[j + 1:]:
        refs = re.findall(REG_REF.format(k), l)
        if not refs:
            continue
        return len(refs) == 1 and bool(re.match(rf"[RF]{k} = ", l))  # a plain (unconditional) write
    return True


def routing_rules(code, comments, scratch, sym, slots, abs_written):
    """G4-A4 structural rule over the module body (code: statements without comments)."""
    errors = []
    if not scratch:
        return errors
    if any(l.endswith(":") for l in code) or any(re.match(r"(IF \w+ )?(JUMP \(PC|JUMP [^r]|CALL|RTS|LCNTR)", l) for l in code):
        errors.append("G4-A4 routing in a kernel with branches, loops or calls")
    pad = {s["name"]: sym[s["arg"]] for s in slots if s["kind"] == "param"}
    by_off = {off: name for name, off in scratch.items()}
    seen = set()
    j = 0
    stmts = [l for l in code if not l.endswith(":")]
    triples = set()
    for j, l in enumerate(stmts):
        for g in re.findall(r"_priv \+ (\d+)", l):
            if int(g) in by_off and j not in triples:
                errors.append(f"scratch word _priv + {g} outside its routing triple: {l}")
        m = re.match(r"R(\d+) = DM\((input\d+), I7\);$", l)
        if not m or j + 2 >= len(stmts) or not re.match(r"DM\(_priv \+ (\d+)\) = R\d+;$", stmts[j + 1]):
            continue
        k, p = int(m.group(1)), m.group(2)
        m2 = re.match(r"DM\(_priv \+ (\d+)\) = R(\d+);$", stmts[j + 1])
        m3 = re.match(r"([IMLB][0-7]) = DM\(_priv \+ (\d+)\);$", stmts[j + 2])
        off = int(m2.group(1))
        if off not in by_off:
            continue
        triples |= {j + 1, j + 2}
        name = by_off[off]
        if name in seen:
            errors.append(f"scratch word _priv + {off} of param {name} is stored and loaded more than once (G4-A4: one store, one load)")
        seen.add(name)
        where = f"routing of param {name}: {l} / {stmts[j + 1]} / {stmts[j + 2]}"
        if p != pad[name] or int(m2.group(2)) != k or not m3 or int(m3.group(2)) != off:
            errors.append(f"G4-A4 triple is not `Rk = DM({pad[name]}, I7); DM(_priv + {off}) = Rk; <dag> = DM(_priv + {off});`: {where}")
            continue
        if not comments[j].startswith("T15") or not comments[j + 1].startswith("T14") or not comments[j + 2].startswith("T14"):
            errors.append(f"G4-A4 triple type comments are not T15/T14/T14: {where}")
        if k not in abs_written:
            errors.append(f"G4-A4 R{k} is not a data register the absolute emission writes: {where}")
        if not reg_dead_after(stmts, j + 2, k):
            errors.append(f"G4-A4 R{k} is live after the routing (read before it is written again): {where}")
    for name in scratch:
        if name not in seen:
            errors.append(f"scratch word of param {name} is listed but not used by a routing triple")
    return errors


SYM = re.compile(r"\b(input\d+|_out\d+|_priv)\b")
T15_SYM = re.compile(r"(?:[RF]\d+ = DM\((input\d+|_out\d+), I7\);|DM\((input\d+|_out\d+), I7\) = [RF]\d+;)$")
T14_SYM = re.compile(r"(?:[RFIMLB]\d+ = DM\(_priv(?: \+ (\d+))?\);|DM\(_priv(?: \+ (\d+))?\) = [RFIMLB]\d+;)$")
T17_SYM = re.compile(r"[IB][0-7] = _priv(?: \+ (\d+))?;$")


def module_rules(text, k, slots, npad, nout, priv, sym, scratch=None, abs_written=frozenset(), nspill=0):
    errors = []
    raw = text.splitlines()
    scratch = scratch or {}
    want_head = header_lines(slots, sym, npad, nout, priv, scratch, nspill)
    want_scr = [h for h in want_head if h.startswith(" *   scratch ")]
    if sorted(l for l in raw if l.startswith(" *   scratch ")) != sorted(want_scr):
        errors.append("scratch lines in the header differ from the routed params (G4-A4)")
    if not all(h in raw for h in want_head):
        errors.append("header layout differs from the .abi layout:\n    " + "\n    ".join(h for h in want_head if h not in raw))
    try:
        start = raw.index(f"{k}_sync:") + 1
        end = raw.index(".ENDSEG;")
    except ValueError:
        return ["missing entry label or .ENDSEG"]
    full = [l.strip() for l in raw[start:end] if not l.strip().endswith(":")]
    total = priv + len(scratch) + nspill
    if [l for l in raw if l.startswith(" *   spill ")] != [h for h in want_head if h.startswith(" *   spill ")]:
        errors.append("spill line in the header differs from the spill words of the absolute file (IR-SUBSET-V13.md section 4)")
    spill0 = priv + len(scratch)
    st, ld = set(), set()
    for l in raw[start:end]:
        c = l.split("/*")[0].strip()
        for g in re.findall(r"_priv \+ (\d+)", c):
            if spill0 <= int(g) < total:
                if not re.fullmatch(r"(DM\(_priv \+ \d+\) = R\d+|R\d+ = DM\(_priv \+ \d+\));", c) or "T14 spill" not in l:
                    errors.append(f"spill word outside a Type 14 spill store or reload: {l.strip()}")
                (st if c.startswith("DM(") else ld).add(int(g))
    for w in range(spill0, total):
        if w not in st or w not in ld:
            errors.append(f"spill word _priv + {w} is not both stored and loaded")
    errors += routing_rules([l.split("/*")[0].strip() for l in raw[start:end]],
                            [l.split("/* ", 1)[1] if "/* " in l else "" for l in full], scratch, sym, slots, abs_written)
    m = re.search(r"^ \* Instructions: (\d+) \(body (\d+), jump 1, nop (\d+)\)", text, re.M)
    if not m or int(m.group(1)) != len(full) or int(m.group(2)) + 1 + int(m.group(3)) != len(full):
        errors.append(f"header instruction count does not match the {len(full)} body instructions")
    used = []
    params = {sym[s["arg"]] for s in slots if s["kind"] == "param"}
    for fl in full:
        l = fl.split("/*")[0].strip()
        typ = fl.split("/* ", 1)[1].split()[0] if "/* " in fl else ""
        names = SYM.findall(l)
        for n in names:
            if n not in used:
                used.append(n)
        if names:
            m15, m14, m17 = T15_SYM.match(l), T14_SYM.match(l), T17_SYM.match(l)
            if len(names) != 1 or not (m15 or m14 or m17):
                errors.append(f"symbol outside the Type 14/15 address or Type 17 data forms: {l}")
                continue
            if m15 and typ != "T15" or m14 and typ != "T14" or m17 and typ != "T17":
                errors.append(f"type comment {typ} does not match the form: {fl}")
            if m15 and names[0] in params and not l.startswith(("R", "F")):
                errors.append(f"param pad not read into a data register: {l}")
            if m15 and names[0] in params and l.startswith("DM("):
                errors.append(f"param pad written: {l}")
            if m15 and names[0].startswith("input") and l.startswith("DM("):
                errors.append(f"input pad written: {l}")
            for g in ((m14 or m17).groups() if (m14 or m17) else ()):
                if g is not None and not 0 <= int(g) < total:
                    errors.append(f"_priv addend outside the private region and scratch words (0..{total - 1}): {l}")
                if g is not None and int(g) >= priv and not m14:
                    errors.append(f"scratch word used outside a Type 14 move: {l}")
            if (m14 or m17) and total == 0:
                errors.append(f"_priv used with an empty private region: {l}")
        # no absolute DM address left
        if re.search(r"DM\((0x[0-9A-Fa-f]+|\d+)\)", l) or re.search(r"DM\((0x[0-9A-Fa-f]+|-?\d+), I7\)", l):
            errors.append(f"absolute DM address left: {l}")
        if re.match(r"[IB][0-7] = (0x[0-9A-Fa-f]+|\d+);", l):
            errors.append(f"absolute address in a Type 17 I/B load: {l}")
        if re.search(r"DM\(I7,", l) or re.match(r"(IF \w+ )?[IMLB]7 =", l) or "MODIFY" in l:
            errors.append(f"I7, M7, L7 or B7 written or I7 postmodified: {l}")
    # Amendment G4-A1 (MODULE-PACKAGING.md section 6, Q-G4-3..6): one section, and none of the
    # forms lab.obj.v1 rejects.
    segs = [l.strip() for l in raw if l.strip().upper().startswith(".SEGMENT")]
    if segs != [".SEGMENT /PM seg_sync;"]:
        errors.append(f"exactly one section, seg_sync (PM), is allowed (G4-A1 Q-G4-3): {segs}")
    if any(l.strip().upper().startswith(".VAR") for l in raw):
        errors.append("DM .VAR initialiser (G4-A1)")
    externs = {"ret_sync"} | {n for n in used}
    symbol = r"(?:ret_sync|input\d+|_out\d+|_priv|[A-Za-z_]\w*_sync|[A-Za-z_]\w*_e\d+)"
    for fl in full:
        l = fl.split("/*")[0].strip()
        if re.search(rf"\b{symbol}\s*-\s*[A-Za-z_]", l) or re.search(rf"[A-Za-z_]\w*\s*-\s*{symbol}\b", l):
            errors.append(f"symbol difference (G4-A1): {l}")
        m = check_asm.SHIFTER.search(l)
        if m and SYM.search(m.group(5)):
            errors.append(f"symbol in a shifter immediate (G4-A1): {l}")
        if l.startswith("LCNTR") and not re.match(r"LCNTR = (R\d+|\d+),", l):
            errors.append(f"LCNTR = <symbol> (G4-A1): {l}")
        for t in re.findall(r"\(PC, ([^)]*)\)", l):
            if t in externs or SYM.search(t):
                errors.append(f"(PC, extern) (G4-A1): {l}")
        md = re.search(r"\bDO (\S+) UNTIL", l)
        if md and (md.group(1) in externs or SYM.search(md.group(1))):
            errors.append(f"DO extern UNTIL (G4-A1): {l}")
        if "MODIFY" in l.upper():
            errors.append(f"MODIFY (G4-A1): {l}")
        if re.search(r"\bPM\(", l):
            errors.append(f"PM(...) access (G4-A1): {l}")
    ext = [l for l in raw if l.startswith(".EXTERN")]
    order = (["ret_sync"] + [f"input{i}" for i in range(npad)] + [f"_out{j}" for j in range(nout)] + ["_priv"])
    want_ext = ".EXTERN " + ", ".join(n for n in order if n == "ret_sync" or n in used) + ";"
    if ext != [want_ext]:
        errors.append(f".EXTERN line {ext} != {want_ext!r}")
    return errors


def pad44(t):
    return t + " " * (44 - len(t)) if len(t) < 44 else t


def to_module(abs_text, k, amap, scratch=None, body=None):
    """The module body predicted from the absolute body and this file's layout. A routed
    param (G4-A4) becomes its three lines; Rk is read from the module body (body) at
    that position, its deadness is checked by routing_rules."""
    raw = abs_text.splitlines()
    start, end = raw.index(f"{k}_sync:") + 1, raw.index(".ENDSEG;")
    out = []
    scratch = scratch or {}
    for fl in raw[start:end]:
        if "/*" not in fl:
            out.append(fl)
            continue
        code, comment = fl.split("/*", 1)
        code_s = code.rstrip()
        md = DAG_LOAD.match(code_s)
        if md and int(md.group(2), 0) in amap and amap[int(md.group(2), 0)][1]["name"] in scratch:
            sym_, slot = amap[int(md.group(2), 0)]
            off = scratch[slot["name"]]
            dag = md.group(1)
            got = body[len(out)] if body is not None and len(out) < len(body) else ""
            mk_ = re.match(r"\s+R(\d+) = ", got)
            rk = f"R{mk_.group(1)}" if mk_ else "R?"
            out.append(pad44(f"        {rk} = DM({sym_}, I7);") +
                       f"/* T15 G4-A4: param {slot['name']} (sync pad) into the dead data register {rk} for {dag} */")
            out.append(pad44(f"        DM({ptext(off)}) = {rk};") + f"/* T14 G4-A4: param {slot['name']} to its scratch word */")
            out.append(pad44(f"        {dag} = DM({ptext(off)});") + "/*" + comment)
            continue
        def sub_addr(m, i7):
            a = int(m.group(1), 0)
            if a not in amap:
                return m.group(0)
            s, slot = amap[a]
            text = s if isinstance(s, str) else ptext(s)
            return f"DM({text}, I7)" if (i7 or slot["kind"] == "param") else f"DM({text})"
        new = re.sub(r"DM\((0x[0-9A-F]+), I7\)", lambda m: sub_addr(m, True), code_s)
        new = re.sub(r"DM\((0x[0-9A-F]+)\)", lambda m: sub_addr(m, False), new)
        m17 = re.match(r"(\s+[IB][0-7] = )(0x[0-9A-F]+);$", new)
        if m17 and int(m17.group(2), 0) in amap:
            s = amap[int(m17.group(2), 0)][0]
            new = m17.group(1) + (s if isinstance(s, str) else ptext(s)) + ";"
        if new != code_s:
            if re.search(r"= DM\(input\d+, I7\);$", new) and comment.startswith(" T14"):
                comment = " T15" + comment[4:]
            t = new
            if len(t) < 44:
                t += " " * (44 - len(t))
            fl = t + "/*" + comment
        out.append(fl)
    return out


def routing_mutations(text, scratch):
    """(name, mutated text) pairs over the routing triples of `text` (G4-A4 self-check)."""
    lines = text.splitlines(keepends=True)
    code = [l.split("/*")[0].strip() for l in lines]
    start = next(i for i, l in enumerate(code) if l.endswith("_sync:")) + 1
    triples = []
    for name, off in scratch.items():
        for i, l in enumerate(code):
            if l.startswith(f"DM({ptext(off)}) = R"):
                triples.append((name, off, i - 1, i, i + 1))
    name, off, ld, st, mv = triples[0]
    rk = re.match(r"\s+(R\d+) = ", lines[ld]).group(1)
    pad = re.search(r"DM\((input\d+), I7\)", lines[ld]).group(1)
    written = sorted({int(m.group(1)) for l in code[start:] for m in [re.match(r"[RF](\d+) = ", l)] if m})

    def sub(idx_repl, src=lines):
        out = list(src)
        for i, (a, b) in idx_repl.items():
            out[i] = out[i].replace(a, b)
        return "".join(out)

    def with_rk(t, r):  # the whole triple (comments included) with another Rk
        _, _, l0, l1, _ = t
        r0 = re.match(r"\s+(R\d+) = ", lines[l0]).group(1)
        return sub({l0: (r0, r), l1: (r0, r)})
    live = [(t, f"R{r}") for t in triples for r in written if not reg_dead_after(code[start:], t[4] - start, r)]
    if live:
        yield "Rk live afterwards", with_rk(*live[0])
    yield "Rk not written by the absolute kernel", with_rk(triples[0], f"R{max(written) + 1}")
    other = next(f"R{r}" for r in written if f"R{r}" != rk)
    yield "different register in the store", sub({st: ("= " + rk, "= " + other)})
    yield "wrong pad", sub({ld: (pad, "input0" if pad != "input0" else "input1")})
    yield "pad read without I7", sub({ld: (", I7)", ")")})
    yield "store to another word", sub({st: (ptext(off), ptext(off + 1))})
    yield "DAG load from another word", sub({mv: (ptext(off), ptext(off - 1))})
    yield "DAG load into another register", sub({mv: (re.match(r"\s+([IMLB]\d)", lines[mv]).group(1) + " =", "M5 =")})
    yield "store dropped", "".join(lines[:st] + lines[st + 1:])
    yield "store and load swapped", "".join(lines[:ld] + [lines[st], lines[ld]] + lines[mv:])
    yield "scratch word read elsewhere", "".join(lines[:mv + 1] + [f"        R2 = DM({ptext(off)});".ljust(44) + "/* T14 */\n"] + lines[mv + 1:])
    yield "scratch header line wrong", text.replace(f" *   scratch {name} {off}\n", f" *   scratch {name} {off + 5}\n")
    yield "triple repeated", "".join(lines[:mv + 1] + lines[ld:mv + 1] + lines[mv + 1:])
    yield "extra instruction in the triple", "".join(lines[:st] + ["        NOP;".ljust(44) + "/* T21 */\n"] + lines[st:])


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 1
    kc, root, k = sys.argv[1:4]
    update = "--update" in sys.argv[4:]
    src, extra = check_asm.VARIANTS.get(k, (k, []))
    # IR-SUBSET-V11.md kernels: expected/module_v11/ (expected/module/ is read
    # by the module and g21k lanes, whose kernel lists name each file there).
    v11 = k in ("gate_hyst", "gate_hyst_f", "gate_edge", "clock_div")
    v12 = k in ("chooser", "step_seq", "mul_const")  # IR-SUBSET-V12.md: expected/module_v12/
    v13 = k in ("shift16", "arp8", "chord4", "stress13")  # IR-SUBSET-V13.md: expected/module_v13/
    exp = check_asm.expected_dir(sys.argv[4:], os.path.join(root, "expected", "module_v13" if v13 else "module_v12" if v12 else
                                                                  "module_v11" if v11 else "module"))
    slots = parse_abi(os.path.join(root, "abi", src + ".abi"))
    area = parse_spill(os.path.join(root, "abi", src + ".abi"))
    npad, nout, priv, sym, amap = layout(slots)
    base = [kc, os.path.join(root, "kernels", src + ".ll"), "--abi", os.path.join(root, "abi", src + ".abi")] + extra
    with tempfile.TemporaryDirectory() as td:
        s_path, a_path = os.path.join(td, k + ".s"), os.path.join(td, k + ".abs.s")
        p = subprocess.run(base + ["--module", "-o", s_path], capture_output=True, text=True)
        q = subprocess.run(base + ["-o", a_path], capture_output=True, text=True)
        if q.returncode != 0:
            print(f"FAIL: absolute emission exit {q.returncode}\n{q.stderr}")
            return 1
        abs_text = open(a_path).read()
        refused = os.path.join(exp, k + ".refused")
        if p.returncode == 4:
            if os.path.exists(s_path):
                print("FAIL: --module refused (exit 4) but wrote an output file")
                return 1
            note = p.stderr.replace(os.path.join(root, "kernels", ""), "kernels/")
            if update:
                open(refused, "w").write(note)
                print(f"updated {refused}")
                return 0
            if not os.path.exists(refused) or open(refused).read() != note:
                print(f"FAIL: unexpected refusal\n{note}")
                return 1
            print(f"OK {k}: refused as expected: {note.strip()}")
            return 0
        if p.returncode != 0:
            print(f"FAIL: sharc-kc --module exit {p.returncode}\n{p.stderr}")
            return 1
        if os.path.exists(refused):
            print(f"FAIL: {refused} exists but the kernel was emitted")
            return 1
        text = open(s_path).read()
    scratch = routed_params(abs_text, slots, amap, priv)
    nspill = spill_words(abs_text, area)
    for j in range(nspill):  # IR-SUBSET-V13.md section 4: after the layout and the scratch words
        amap[area[0] + j] = (priv + len(scratch) + j, {"kind": "spill", "name": f"spill word {j}"})
    a_raw = abs_text.splitlines()
    abs_body = [l.split("/*")[0].strip() for l in a_raw[a_raw.index(f"{src}_sync:") + 1:a_raw.index(".ENDSEG;")]]
    abs_written = {int(m.group(1)) for l in abs_body for m in [re.match(r"[RF](\d+) = ", l)] if m}
    def check_text(t):
        errs, cnt = check_asm.structural(t, src, v9=True, v10=True)
        errs += module_rules(t, src, slots, npad, nout, priv, sym, scratch, abs_written, nspill)
        mod_raw = t.splitlines()
        try:
            body = mod_raw[mod_raw.index(f"{src}_sync:") + 1:mod_raw.index(".ENDSEG;")]
        except ValueError:
            return errs + ["missing entry label or .ENDSEG"], cnt
        predicted = to_module(abs_text, src, amap, scratch, body)
        if body != predicted:
            diff = [f"    module    {a}\n    predicted {b}" for a, b in zip(body, predicted) if a != b][:5]
            errs.append("the body is not the absolute body with symbolic slot operands:\n" + "\n".join(diff) +
                        (f"\n    ({len(body)} vs {len(predicted)} lines)" if len(body) != len(predicted) else ""))
        return errs, cnt

    errors, n = check_text(text)
    if not errors and scratch:
        # Self-check of the G4-A4 rule: each mutation of a routing triple must be flagged.
        muts = list(routing_mutations(text, scratch))
        missed = [what for what, mt in muts if mt == text or not check_text(mt)[0]]
        if not any(what == "Rk live afterwards" for what, _ in muts):
            missed.append("Rk live afterwards (no live register to try)")
        if missed:
            errors.append("G4-A4 self-check: mutations not flagged: " + ", ".join(missed))
        else:
            print(f"G4-A4 self-check: {len(muts)} mutated texts, each flagged")
    if errors:
        print("FAIL structural (module):\n  " + "\n  ".join(errors))
        return 1
    path = os.path.join(exp, k + ".s")
    if update:
        os.makedirs(exp, exist_ok=True)
        open(path, "w").write(text)
        print(f"updated {path}")
        return 0
    if not os.path.exists(path):
        print(f"FAIL: missing expected file {path}")
        return 1
    if not check_asm.golden_equal(open(path).read(), text):
        print(f"FAIL: {os.path.basename(path)} differs\n--- expected\n{open(path).read()}--- got\n{text}")
        return 1
    print(f"OK {k}: {n} instructions; pads {npad}, outputs {nout}, private words {priv + len(scratch) + nspill}" +
          (f" ({priv} slot words, scratch {', '.join(f'{a} {b}' for a, b in scratch.items())})" if scratch else "") +
          (f" (spill words _priv + {priv + len(scratch)}..{priv + len(scratch) + nspill - 1})" if nspill else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
