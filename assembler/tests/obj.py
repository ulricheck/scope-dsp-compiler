#!/usr/bin/env python3
"""SHARC Lab assembler lane: checks of `lab-asm --format obj` (lab.obj.v1, include/lab/MODULE-PACKAGING.md s.3, D-031).

usage: obj.py <repo root> <lab-asm binary> forms|reject|property [seed count]

forms     assembler/tests/obj/forms_*.s: the object equals the checked-in forms_*.json byte for byte
          (relocations reviewed by hand against the source comments), has the lab.obj.v1 shape and
          satisfies the link invariant below for 4 seeded sets of extern values and bases.
reject    hand-written probes: a symbol in any other field, symbol differences and other symbol
          expressions, undeclared names, the section/entry rules, addend limits, option conflicts,
          and symbols in `--format words` that no --extern gives. Each must exit 1 (2 for usage
          errors) with no output on stdout and the expected diagnostic on stderr.
property  link invariant: for a source accepted by --format obj, replacing each relocated field of
          the object words with (value(symbol) + addend) mod 2^width, where value(sync) = BASE,
          gives exactly `--format words --base BASE --extern NAME=value ...`. Checked on <count>
          random symbolic programs (seeded) and on every research/g21k/fixtures .asm,
          experimental/llvm-sharc/expected .s and forms_*.s source that --format obj accepts.

Two relocations in one word: every contract v0.10 form has at most one symbolic field, so a
source cannot reach this rejection; lab-asm still checks it (assemble.cpp) and the probe
`LCNTR = _priv, DO ret_sync UNTIL LCE` (two symbols in one word) is rejected for its fields.

Python 3.10+, standard library only.
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
ASM = sys.argv[2] if len(sys.argv) > 2 else "lab-asm"
MODE = sys.argv[3] if len(sys.argv) > 3 else "forms"
HERE = Path(__file__).resolve().parent / "obj"
KEYS = ["schema", "section", "space", "entry", "words", "relocs", "externs"]
MASK = {2: 0xFFFFFF, 3: 0xFFFFFFFF}

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)


def run(args: list[str], source: str | None = None, path: Path | None = None) -> tuple[int, str, str]:
    target = str(path) if path is not None else "-"
    p = subprocess.run([ASM, *args, target], input=source, capture_output=True, text=True, check=False)
    return p.returncode, p.stdout, p.stderr


def check_shape(text: str, what: str) -> dict | None:
    """lab.obj.v1 structure and canonical bytes (compact JSON, keys in order, one '\\n')."""
    try:
        pairs = json.loads(text, object_pairs_hook=lambda kv: kv)
    except json.JSONDecodeError as e:
        fail(f"{what}: not JSON ({e})")
        return None
    if [k for k, _ in pairs] != KEYS:
        fail(f"{what}: keys {[k for k, _ in pairs]} != {KEYS}")
        return None
    obj = json.loads(text)
    if json.dumps(obj, separators=(",", ":")) + "\n" != text:
        fail(f"{what}: bytes are not the canonical compact form")
    if (obj["schema"], obj["section"], obj["space"]) != ("lab.obj.v1", "seg_sync", "pm"):
        fail(f"{what}: header {obj['schema']} {obj['section']} {obj['space']}")
    if not all(isinstance(w, str) and re.fullmatch(r"[0-9a-f]{12}", w) for w in obj["words"]):
        fail(f"{what}: words are not 12 lowercase hex digits")
        return None
    seen = []
    for r in obj["relocs"]:
        if list(r.keys()) != ["word", "type", "symbol", "addend"]:
            fail(f"{what}: reloc keys {list(r.keys())}")
            return None
        if r["type"] not in MASK or not 0 <= r["word"] < len(obj["words"]):
            fail(f"{what}: bad reloc {r}")
            return None
        width = 24 if r["type"] == 2 else 32
        if not -(1 << (width - 1)) <= r["addend"] < (1 << (width - 1)):
            fail(f"{what}: addend {r['addend']} outside the {width}-bit range")
        field = int(obj["words"][r["word"]], 16) & MASK[r["type"]]
        if field != r["addend"] & MASK[r["type"]]:
            fail(f"{what}: word {r['word']} field {field:x} does not hold the addend {r['addend']}")
        if r["symbol"] != "sync" and r["symbol"] not in obj["externs"]:
            fail(f"{what}: reloc symbol {r['symbol']} is not an extern")
        seen.append(r["word"])
    if seen != sorted(set(seen)):
        fail(f"{what}: relocs not sorted by word or more than one per word: {seen}")
    # G4-A1 Q-G4-8: only the referenced declared names, sorted by byte value
    used = sorted({r["symbol"] for r in obj["relocs"] if r["symbol"] != "sync"})
    if obj["externs"] != used:
        fail(f"{what}: externs {obj['externs']} != referenced names {used}")
    return obj


def link(obj: dict, base: int, values: dict[str, int]) -> list[str]:
    out = [int(w, 16) for w in obj["words"]]
    for r in obj["relocs"]:
        v = base if r["symbol"] == "sync" else values[r["symbol"]]
        m = MASK[r["type"]]
        out[r["word"]] = (out[r["word"]] & ~m) | ((v + r["addend"]) & m)
    return [f"{w:012x}" for w in out]


def invariant(obj: dict, base: int, values: dict[str, int], what: str, *, source: str | None = None,
              path: Path | None = None) -> bool:
    args = ["--format", "words", "--base", hex(base)]
    for name in obj["externs"]:
        args += ["--extern", f"{name}={values[name]:#x}"]
    rc, out, err = run(args, source, path)
    if rc != 0:
        fail(f"{what}: --format words with --extern rejected: {err.strip()[:300]}")
        return False
    got = link(obj, base, values)
    if out.split() != got:
        diffs = [(k, a, b) for k, (a, b) in enumerate(zip(got, out.split())) if a != b][:4]
        fail(f"{what}: linked object != --format words (base {base:#x}, {values}): {diffs} "
              f"lens {len(got)} {len(out.split())}")
        return False
    return True


def random_values(rng: random.Random, names: list[str], path: Path | None = None) -> tuple[int, dict[str, int]]:
    base, values = rng.randrange(0, 0x800000), {n: rng.randrange(0x1000, 0xFF0000) for n in names}
    if path is not None and path.name == "forms_range.s":
        values["ret_sync"] = 0x800000  # ret_sync + 0x7FFFFF and ret_sync - 0x800000 both in 0..0xFFFFFF
    return base, values


# ---------------------------------------------------------------------------------------- forms
def check_forms() -> None:
    srcs = sorted(HERE.glob("forms_*.s"))
    if len(srcs) != 4:
        fail(f"expected 4 forms sources, found {len(srcs)}")
    nrel = 0
    for s in srcs:
        rc, out, err = run(["--format", "obj"], path=s)
        if rc != 0:
            fail(f"{s.name}: rejected: {err.strip()[:300]}")
            continue
        golden = s.with_suffix(".json").read_text()
        if out != golden:
            fail(f"{s.name}: object differs from {s.with_suffix('.json').name}")
        if run(["--format", "obj"], path=s)[1] != out:
            fail(f"{s.name}: output not deterministic")
        obj = check_shape(out, s.name)
        if obj is None:
            continue
        nrel += len(obj["relocs"])
        rng = random.Random(f"forms:{s.name}")
        for _ in range(4):
            base, values = random_values(rng, obj["externs"], s)
            invariant(obj, base, values, s.name, path=s)
    print(f"forms: {len(srcs)} sources, {nrel} relocations, golden + shape + invariant x4")


# ---------------------------------------------------------------------------------------- reject
HDR = ".SEGMENT /PM seg_sync;\n.GLOBAL r_sync;\n.EXTERN ret_sync, _priv, input0;\nr_sync:\n        R0 = R0 + R1;\n"
FTR = "lbl:    JUMP ret_sync (DB);\n        NOP;\n        NOP;\n.ENDSEG;\n"


def body(stmt: str) -> str:
    return HDR + "        " + stmt + "\n" + FTR


OBJ = ["--format", "obj"]
# (name, args, source, expected exit status, diagnostic substring)
REJECT: list[tuple[str, list[str], str, int, str]] = [
    # a symbol in a field that lab.obj.v1 does not relocate
    ("type4-postmodify", OBJ, body("R0 = DM(I0, _priv);"), 1, "Type 4 DATA6 modifier field is not relocatable"),
    ("type4-if-true", OBJ, body("IF TRUE R0 = DM(_priv, I7);"), 1, "selects Type 4, whose DATA6 modifier field is not relocatable"),
    ("type12-count", OBJ, body("LCNTR = _priv, DO lbl UNTIL LCE;"), 1, "loop count must be an integer"),
    ("compute-operand", OBJ, body("R0 = R1 + _priv;"), 1, "expected a register for y operand, got '_priv'"),
    ("shifter-operand", OBJ, body("R0 = LSHIFT R1 BY _priv;"), 1, "expected Ry or an immediate after BY, got '_priv'"),
    ("float-dest", OBJ, body("F0 = _priv;"), 1, "symbol loaded into F0"),
    ("lcntr-load", OBJ, body("LCNTR = _priv;"), 1, "a plain LCNTR load is outside the contract"),
    ("dag2-type17", OBJ, body("I8 = _priv;"), 1, "DAG2 register"),
    ("type16-store", OBJ, body("DM(_priv) = 5;"), 1, "Type 16"),
    ("type8-pcrel-extern", OBJ, body("JUMP (PC, ret_sync);"), 1, "type 6 relocation"),
    ("type8-pcrel-call-extern", OBJ, body("CALL (PC, _priv);"), 1, "type 6 relocation"),
    ("type12-extern-end", OBJ, body("LCNTR = 2, DO ret_sync UNTIL LCE;"), 1, "type 6 relocation"),
    ("type9-extern", OBJ, body("JUMP (PC, ret_sync), R0 = R1 + R2;"), 1, "6-bit PC-relative branch to external symbol"),
    ("pcrel-label-plus", OBJ, body("JUMP (PC, lbl + 1);"), 1, "label arithmetic is not supported"),
    ("label-in-type14", OBJ, body("R0 = DM(lbl);"), 1, "label lbl in a DM address or data field"),
    ("label-in-type15", OBJ, body("R0 = DM(lbl + 1, I7);"), 1, "label lbl in a DM address or data field"),
    ("label-in-type17", OBJ, body("I0 = r_sync;"), 1, "label r_sync in a DM address or data field"),
    # G4-A1 Q-G4-4..6 negative cases (asm21k accepts these silently)
    ("g4a1-modify-extern", OBJ, body("MODIFY(I0, _priv);"), 1, "MODIFY is outside the contract"),
    ("g4a1-modify-ret-sync", OBJ, body("MODIFY(I7, ret_sync);"), 1, "MODIFY is outside the contract"),
    ("g4a1-pm-abs-load", OBJ, body("R0 = PM(_priv);"), 1, "PM data accesses are outside the contract"),
    ("g4a1-pm-abs-store", OBJ, body("PM(_priv) = R1;"), 1, "PM data accesses are outside the contract"),
    ("g4a1-pm-index-load", OBJ, body("R0 = PM(_priv, I8);"), 1, "PM data accesses are outside the contract"),
    ("g4a1-pm-index-store", OBJ, body("PM(_priv, I8) = R0;"), 1, "PM data accesses are outside the contract"),
    ("g4a1-var-in-seg-sync", OBJ, body(".VAR x = _priv;"), 1, "unsupported directive .VAR"),
    ("g4a1-var-dm-segment", OBJ, ".SEGMENT /DM seg_dmda;\n.VAR x = _priv;\n.ENDSEG;\n" + body("NOP;"), 1,
     "only /PM code segments are supported"),
    ("g4a1-lcntr-label", OBJ, body("LCNTR = lbl, DO lbl UNTIL LCE;"), 1, "loop count must be an integer 1..0xFFFF or R0-R15, got 'lbl'"),
    ("g4a1-do-pc-extern", OBJ, body("LCNTR = 2, DO (PC, ret_sync) UNTIL LCE;"), 1, "type 6 relocation"),
    ("g4a1-do-type13-extern", OBJ, body("DO ret_sync UNTIL LCE;"), 1, "DO ... UNTIL without an LCNTR load"),
    ("g4a1-shifter-bitlen", OBJ, body("R0 = FDEP R1 BY _priv:4;"), 1, "expected Ry or an immediate after BY, got '_priv'"),
    ("g4a1-shifter-btst", OBJ, body("BTST R1 BY ret_sync;"), 1, "expected Ry or an immediate after BY, got 'ret_sync'"),
    ("g4a1-label-difference-dm", OBJ, body("R0 = DM(lbl - r_sync);"), 1, "lbl - r_sync is not relocatable"),
    ("g4a1-label-difference-t17", OBJ, body("I0 = lbl - r_sync;"), 1, "lbl - r_sync is not relocatable"),
    ("g4a1-extern-difference-t8", OBJ, body("JUMP ret_sync - _priv;"), 1, "ret_sync - _priv is not relocatable"),
    ("g4a1-segment-no-pm", OBJ, ".SEGMENT seg_sync;\n.GLOBAL e;\n.EXTERN ret_sync;\ne: JUMP ret_sync;\n.ENDSEG;\n", 1,
     "write .SEGMENT /PM seg_sync"),
    ("two-symbols-one-word", OBJ, body("LCNTR = _priv, DO ret_sync UNTIL LCE;"), 1, "loop count must be an integer 1..0xFFFF or R0-R15, got '_priv'"),
    # symbol differences and other expressions
    ("difference-type14", OBJ, body("R0 = DM(_priv - input0);"), 1, "_priv - input0 is not relocatable"),
    ("difference-type8", OBJ, body("JUMP lbl - r_sync;"), 1, "lbl - r_sync is not relocatable"),
    ("sum-type17", OBJ, body("I0 = _priv + input0;"), 1, "_priv + input0 is not relocatable"),
    ("difference-type15", OBJ, body("R0 = DM(_priv - input0, I7);"), 1, "is not relocatable"),
    ("two-constants", OBJ, body("R0 = DM(_priv + 1 + 2, I7);"), 1, "only one constant"),
    ("constant-first", OBJ, body("R0 = DM(3 + _priv);"), 1, "expected ')'"),
    ("register-addend", OBJ, body("R0 = DM(_priv + R1);"), 1, "expected a constant after _priv +"),
    ("negative-constant", OBJ, body("JUMP ret_sync + -1;"), 1, "expected a constant after ret_sync +"),
    # undeclared names
    ("undeclared-type14", OBJ, body("R0 = DM(foo);"), 1, "undeclared symbol 'foo'"),
    ("undeclared-type8", OBJ, body("JUMP foo;"), 1, "undeclared symbol 'foo'"),
    ("undeclared-ret-sync", OBJ, ".GLOBAL u_sync;\nu_sync: JUMP ret_sync (DB);\nNOP;\nNOP;\n", 1,
     "undeclared symbol 'ret_sync'"),
    # section and entry rules
    ("no-global", OBJ, ".EXTERN ret_sync;\ne: JUMP ret_sync;\n", 1, "exactly one .GLOBAL entry label, found 0"),
    ("two-globals", OBJ, ".GLOBAL a, b;\n.EXTERN ret_sync;\na: NOP;\nb: JUMP ret_sync;\n", 1, "found 2"),
    ("global-not-label", OBJ, ".GLOBAL nowhere;\n.EXTERN ret_sync;\ne: JUMP ret_sync;\n", 1, "is not a label in this section"),
    ("entry-not-at-0", OBJ, ".GLOBAL e;\n.EXTERN ret_sync;\nNOP;\ne: JUMP ret_sync;\n", 1, "must be at offset 0"),
    ("sync-label-not-at-0", OBJ, body("sync: NOP;"), 1, "label sync must be at offset 0"),
    ("extern-sync", OBJ, ".GLOBAL e;\n.EXTERN ret_sync, sync;\ne: JUMP sync;\n", 1, "section start symbol"),
    ("extern-and-label", OBJ, ".GLOBAL e;\n.EXTERN ret_sync, e;\ne: JUMP ret_sync;\n", 1, "both .EXTERN and a label"),
    ("other-segment", OBJ, ".SEGMENT /PM seg_pmco;\n.GLOBAL e;\n.EXTERN ret_sync;\ne: JUMP ret_sync;\n.ENDSEG;\n", 1,
     "single section seg_sync"),
    ("two-segments", OBJ, body("NOP;") + ".SEGMENT /PM seg_sync;\nNOP;\n.ENDSEG;\n", 1, "single .SEGMENT seg_sync"),
    # addend limits (two's complement in the field width)
    ("type3-addend-high", OBJ, body("R0 = DM(_priv + 0x80000000, I7);"), 1, "outside the 32-bit two's-complement range"),
    ("type3-addend-low", OBJ, body("R0 = DM(_priv - 0x80000001);"), 1, "outside the 32-bit two's-complement range"),
    ("type3-addend-33bit", OBJ, body("R0 = _priv + 0x100000000;"), 1, "does not fit in 32 bits"),
    ("type2-addend-high", OBJ, body("JUMP ret_sync + 0x800000;"), 1, "outside the 24-bit two's-complement range"),
    ("type2-addend-low", OBJ, body("CALL ret_sync - 0x800001;"), 1, "outside the 24-bit two's-complement range"),
    ("type2-internal-high", OBJ, body("JUMP lbl + 0x7FFFFF;"), 1, "relocation addend of lbl + 0x7FFFFF"),
    # an object with errors writes nothing, also with --keep-going
    ("keep-going", ["--keep-going", "--format", "obj"], body("R0 = DM(foo);"), 1, "undeclared symbol 'foo'"),
    # option conflicts
    ("usage-extern", ["--extern", "_priv=0x10", "--format", "obj"], body("NOP;"), 2, "usage"),
    ("usage-base", ["--base", "0", "--format", "obj"], body("NOP;"), 2, "usage"),
    ("usage-object", ["--object", "--format", "obj"], body("NOP;"), 2, "usage"),
    # --format words: a symbol needs an address from --extern (ret_sync has the D-011 default)
    ("words-no-extern", ["--format", "words"], body("R0 = DM(_priv);"), 1, "external symbol '_priv' has no address in this frame"),
    ("words-no-extern-t17", ["--format", "words"], body("I0 = input0 + 1;"), 1, "external symbol 'input0' has no address"),
    ("words-undeclared", ["--format", "words"], body("R0 = DM(foo, I7);"), 1, "undefined label 'foo'"),
    ("words-label-in-dm", ["--format", "words", "--extern", "_priv=0x300"], body("R0 = DM(lbl);"), 1,
     "label lbl in a DM address or data field"),
    ("words-type14-negative", ["--format", "words", "--extern", "_priv=0x300"], body("R0 = DM(_priv - 0x400);"), 1,
     "outside 0..0xFFFFFFFF"),
    ("words-type8-negative", ["--format", "words"], body("JUMP ret_sync - 0x9000;"), 1, "outside 0..0xFFFFFF"),
    ("words-difference", ["--format", "words", "--extern", "_priv=0x300", "--extern", "input0=0x10"],
     body("R0 = DM(_priv - input0);"), 1, "is not relocatable"),
]


def check_reject() -> None:
    names = set()
    for name, args, src, status, diag in REJECT:
        if name in names:
            fail(f"duplicate probe name {name}")
        names.add(name)
        rc, out, err = run(args, src)
        if rc != status:
            fail(f"{name}: exit {rc}, expected {status}; stderr {err.strip()[:300]}")
        if out:
            fail(f"{name}: wrote to stdout: {out[:200]}")
        if diag not in err:
            fail(f"{name}: diagnostic {diag!r} not in {err.strip()[:300]!r}")
    # the probes' base source is accepted, so each rejection is due to the probed statement
    rc, out, err = run(OBJ, body("NOP;"))
    if rc != 0 or check_shape(out, "reject base") is None:
        fail(f"reject base source not accepted: {err.strip()[:300]}")
    print(f"reject: {len(REJECT)} probes")


# ---------------------------------------------------------------------------------------- property
EXTERNS = ["ret_sync", "input0", "input1", "_out0", "_out1", "_priv", "x_ext"]
CONDS = ["EQ", "NE", "LT", "GE", "LE", "GT"]


def spell(rng: random.Random, name: str) -> str:
    r = rng.random()
    return name.upper() if r < 0.15 else name.lower() if r < 0.3 else name


def expr(rng: random.Random, name: str, lo: int, hi: int) -> str:
    s = spell(rng, name)
    r = rng.random()
    if r < 0.3:
        return s
    k = rng.choice([rng.randint(lo, hi), rng.randint(max(lo, -16), min(hi, 16)), lo, hi])
    fmt = (lambda v: str(v)) if rng.random() < 0.5 else (lambda v: hex(v))
    if k < 0:
        return f"{s} - {fmt(-k)}"
    return f"{s} + {fmt(k)}" if k or rng.random() < 0.5 else s


def gen_program(rng: random.Random) -> str:
    n = rng.randint(6, 40)
    declared = ["ret_sync"] + [e for e in EXTERNS[1:] if rng.random() < 0.6]
    use = declared[:]
    label_at = sorted(set(rng.sample(range(1, n), k=min(n - 1, rng.randint(1, 5)))))
    labels = {pos: f"lab{k}" for k, pos in enumerate(label_at)}
    labels[0] = "p_sync"
    lines = [".SEGMENT /PM seg_sync;", ".GLOBAL p_sync;", ".EXTERN " + ", ".join(declared) + ";"]
    s32 = (-(1 << 31), (1 << 31) - 1)
    for pos in range(n):
        ext = rng.choice(use)
        lab_pos = rng.choice(sorted(labels))
        lab = labels[lab_pos]
        near = [p for p in labels if abs(p - pos) <= 31]
        r = rng.randrange(14)
        i, rr = rng.randrange(8), rng.randrange(16)
        if r == 0:
            st = f"R{rr} = DM({expr(rng, ext, *s32)}, I{i});"
        elif r == 1:
            st = f"DM({expr(rng, ext, *s32)}, I{i}) = {rng.choice('RF')}{rr};"
        elif r == 2:
            st = f"{rng.choice('RF')}{rr} = DM({expr(rng, ext, -0x1000, 0x7FFFFFFF)});"
        elif r == 3:
            st = f"DM({expr(rng, ext, -0x1000, 0x7FFFFFFF)}) = R{rr};"
        elif r == 4:
            d = f"{rng.choice('IMLB')}{i}"
            e = expr(rng, ext, -0x1000, 0x7FFFFFFF)
            st = f"{d} = DM({e});" if rng.random() < 0.5 else f"DM({e}) = {d};"
        elif r == 5:
            st = f"R{rr} = {expr(rng, ext, *s32)};"
        elif r == 6:
            st = f"{rng.choice('IMLB')}{i} = {expr(rng, ext, *s32)};"
        elif r == 7:
            c = f"IF {rng.choice(CONDS)} " if rng.random() < 0.3 else ""
            st = f"{c}{rng.choice(['JUMP', 'CALL'])} {expr(rng, ext, -0x1000, 0x1000)}{' (DB)' if rng.random() < 0.3 else ''};"
        elif r == 8:
            c = f"IF {rng.choice(CONDS)} " if rng.random() < 0.3 else ""
            st = f"{c}{rng.choice(['JUMP', 'CALL'])} {expr(rng, lab, -lab_pos, 64)};"
        elif r == 9:
            st = f"{rng.choice(['JUMP', 'CALL'])} (PC, {spell(rng, lab)}){' (DB)' if rng.random() < 0.3 else ''};"
        elif r == 10 and near:
            st = f"IF {rng.choice(CONDS)} JUMP (PC, {labels[rng.choice(near)]}), ELSE R{rr} = R{i} + R{rng.randrange(16)};"
        elif r == 11:
            st = f"LCNTR = {rng.randint(1, 9)}, DO {spell(rng, lab)} UNTIL LCE;"
        else:
            st = rng.choice(["R1 = R2 + R3;", "R0 = DM(0xC100, I7);", "NOP;", f"R{rr} = 0x55;", "DM(0xC300) = R2;",
                             "F2 = F3 * F4;", f"I{i} = 0xC000;"])
        lines.append((labels[pos] + ": " if pos in labels else "        ") + st)
    lines += ["        JUMP ret_sync (DB);", "        NOP;", "        NOP;", ".ENDSEG;"]
    return "\n".join(lines) + "\n"


def corpus_sources() -> list[Path]:
    fx = ROOT / "research" / "g21k" / "fixtures"
    exp = ROOT / "experimental" / "llvm-sharc" / "expected"
    return sorted(set(fx.rglob("*.asm")) | set(exp.glob("*.s")) | set(HERE.glob("*.s")))


def check_property(seed: int, count: int) -> None:
    rng = random.Random(seed)
    relocs = {2: 0, 3: 0}
    for case in range(count):
        src = gen_program(rng)
        what = f"seed {seed} case {case}"
        rc, out, err = run(OBJ, src)
        if rc != 0:
            fail(f"{what}: generated source rejected: {err.strip()[:300]}\n{src}")
            continue
        obj = check_shape(out, what)
        if obj is None:
            continue
        for r in obj["relocs"]:
            relocs[r["type"]] += 1
        base, values = random_values(rng, obj["externs"])
        if not invariant(obj, base, values, what, source=src):
            print(src)
    accepted = 0
    sources = corpus_sources()
    for path in sources:
        rc, out, _ = run(OBJ, path=path)
        if rc != 0:
            continue  # e.g. no .GLOBAL, another section, JUMP (PC, ret_sync)
        accepted += 1
        obj = check_shape(out, path.name)
        if obj is None:
            continue
        crng = random.Random(f"{seed}:{path.relative_to(ROOT)}")
        for _ in range(2):
            base, values = random_values(crng, obj["externs"], path)
            invariant(obj, base, values, str(path.relative_to(ROOT)), path=path)
    if accepted < 45:  # 41 corpus/kernel sources at main 289b9e3, plus the 4 forms sources
        fail(f"only {accepted} corpus/kernel/forms sources accepted by --format obj (expected at least 45)")
    print(f"property: seed {seed}, {count} random programs ({relocs[2]} type 2, {relocs[3]} type 3 relocations); "
          f"{accepted} of {len(sources)} corpus/kernel/forms sources accepted by --format obj, invariant x2 each")


def main() -> int:
    if MODE == "forms":
        check_forms()
    elif MODE == "reject":
        check_reject()
    elif MODE == "property":
        seed = int(sys.argv[4]) if len(sys.argv) > 4 else 31
        count = int(sys.argv[5]) if len(sys.argv) > 5 else 300
        check_property(seed, count)
    else:
        print(f"unknown mode {MODE}")
        return 2
    for f in failures[:40]:
        print("FAIL", f)
    if failures:
        print(f"{len(failures)} failures")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
