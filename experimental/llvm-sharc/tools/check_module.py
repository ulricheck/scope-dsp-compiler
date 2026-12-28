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
- the instruction selection is that of the absolute emission: mapping the
  absolute file's slot addresses to symbols (and a param's Type 14 read to the
  Type 15 I7 read) with this file's own layout gives the module body line for
  line, comments included.

A kernel that has no relocatable form must be refused with exit 4, no output,
and the diagnostic in expected/module/<k>.refused.
Usage: check_module.py <sharc-kc> <llvm-sharc dir> <kernel> [--update]"""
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


def header_lines(slots, sym, npad, nout, priv):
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
    out.append(f" * Module: pads {npad}, outputs {nout}, private words {priv}")
    return out


SYM = re.compile(r"\b(input\d+|_out\d+|_priv)\b")
T15_SYM = re.compile(r"(?:[RF]\d+ = DM\((input\d+|_out\d+), I7\);|DM\((input\d+|_out\d+), I7\) = [RF]\d+;)$")
T14_SYM = re.compile(r"(?:[RFIMLB]\d+ = DM\(_priv(?: \+ (\d+))?\);|DM\(_priv(?: \+ (\d+))?\) = [RFIMLB]\d+;)$")
T17_SYM = re.compile(r"[IB][0-7] = _priv(?: \+ (\d+))?;$")


def module_rules(text, k, slots, npad, nout, priv, sym):
    errors = []
    raw = text.splitlines()
    want_head = header_lines(slots, sym, npad, nout, priv)
    if not all(h in raw for h in want_head):
        errors.append("header layout differs from the .abi layout:\n    " + "\n    ".join(h for h in want_head if h not in raw))
    try:
        start = raw.index(f"{k}_sync:") + 1
        end = raw.index(".ENDSEG;")
    except ValueError:
        return ["missing entry label or .ENDSEG"]
    full = [l.strip() for l in raw[start:end] if not l.strip().endswith(":")]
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
                if g is not None and not 0 <= int(g) < priv:
                    errors.append(f"_priv addend outside the private region (0..{priv - 1}): {l}")
            if (m14 or m17) and priv == 0:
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


def to_module(abs_text, k, amap):
    """The module body predicted from the absolute body and this file's layout."""
    raw = abs_text.splitlines()
    start, end = raw.index(f"{k}_sync:") + 1, raw.index(".ENDSEG;")
    out = []
    for fl in raw[start:end]:
        if "/*" not in fl:
            out.append(fl)
            continue
        code, comment = fl.split("/*", 1)
        code_s = code.rstrip()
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


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 1
    kc, root, k = sys.argv[1:4]
    update = "--update" in sys.argv[4:]
    src, extra = check_asm.VARIANTS.get(k, (k, []))
    exp = os.path.join(root, "expected", "module")
    slots = parse_abi(os.path.join(root, "abi", src + ".abi"))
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
    errors, n = check_asm.structural(text, src, v9=True, v10=True)
    errors += module_rules(text, src, slots, npad, nout, priv, sym)
    mod_raw = text.splitlines()
    body = mod_raw[mod_raw.index(f"{src}_sync:") + 1:mod_raw.index(".ENDSEG;")]
    predicted = to_module(abs_text, src, amap)
    if body != predicted:
        diff = [f"    module    {a}\n    predicted {b}" for a, b in zip(body, predicted) if a != b][:5]
        errors.append("the body is not the absolute body with symbolic slot operands:\n" + "\n".join(diff) +
                      (f"\n    ({len(body)} vs {len(predicted)} lines)" if len(body) != len(predicted) else ""))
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
    if open(path).read() != text:
        print(f"FAIL: {os.path.basename(path)} differs\n--- expected\n{open(path).read()}--- got\n{text}")
        return 1
    print(f"OK {k}: {n} instructions; pads {npad}, outputs {nout}, private words {priv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
