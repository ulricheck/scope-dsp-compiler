#!/usr/bin/env python3
"""SHARC Lab assembler lane: contract v0.11 (D-033, DOMAIN_V11 s.1) MODE1 stores through the lab-asm CLI.

usage: v11.py <repo root> <lab-asm binary> fixtures|obj [seed count]

fixtures  Independent reference for the field layout: every asm21k Type 14/15 R-register store row
          `DM(<lit>) = Rk;` / `DM(<lit>, Ia) = Rk;` in research/g21k/fixtures/asm21k_{words,linked}*.tsv
          and every Type 14 DAG1 store `DM(<lit>) = Ia|Ma|La|Ba;` (asm21k OBS) is rewritten to `... = MODE1;`. The expected word is the asm21k word with the
          UREG field (bits 39-32, TR pp. A-63/A-66) set to 0x7B (TR Table A-9 p. A-26). The UREG code
          itself is cross-checked against the asm21k rows `DM(0xC100) = MODE1;` (117b0000c100) and
          `MODE1 = DM(0x2, I2);` (a47b00000002). The Type 3/4 R-register store rows rewritten to MODE1
          must be rejected. Each source is checked in every output format: words, listing, tsv,
          relocs, --object, --base, --keep-going, --format obj (wrapped in a section) and --encode.
obj       assembler/tests/obj/v11_mode1.s equals v11_mode1.json byte for byte, has the lab.obj.v1
          shape, `DM(_out0, I7) = MODE1` is a type 3 relocation against _out0, and the link invariant
          of obj.py holds (4 value sets); a seeded random property over symbolic MODE1 stores; and
          --format obj rejections involving MODE1.

Python 3.10+, standard library only. Reuses the helpers of tests/obj.py.
"""
from __future__ import annotations

import importlib.util
import random
import re
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location("lab_asm_obj_checks", Path(__file__).resolve().parent / "obj.py")
O = importlib.util.module_from_spec(_spec)  # noqa: N816
_spec.loader.exec_module(O)  # type: ignore[union-attr]

ROOT, ASM = O.ROOT, O.ASM
MODE = sys.argv[3] if len(sys.argv) > 3 else "fixtures"
FIX = ROOT / "research" / "g21k" / "fixtures"
HERE = Path(__file__).resolve().parent / "obj"
UREG_MASK = 0xFF << 32
MODE1 = 0x7B
fail = O.fail
run = O.run

LIT = r"-?(?:0x[0-9A-Fa-f]+|[0-9]+)"
T14 = re.compile(rf"^DM\(({LIT})\) = (?:R\d+|[IMLB][0-7]);$")  # R0-R15 and DAG1 uregs (Type 14)
T15 = re.compile(rf"^DM\(({LIT}), I([0-7])\) = R(\d+);$")
T34 = re.compile(r"^DM\((I[0-7], ?(?:M[0-7]|-?\d+)|M[0-7], ?I[0-7])\) = R(\d+);$")


def table_rows() -> list[tuple[str, str, str]]:
    """(table:line, text, asm21k word) for every row of the asm21k word and linked tables."""
    rows = []
    for t in sorted(FIX.glob("asm21k_words*.tsv")) + sorted(FIX.glob("asm21k_linked*.tsv")):
        lines = t.read_text().splitlines()
        hdr = lines[0].split("\t")
        ti, wi = hdr.index("text"), hdr.index("word")
        for n, ln in enumerate(lines[1:], 2):
            f = ln.split("\t")
            if len(f) > max(ti, wi) and re.fullmatch(r"[0-9a-f]{12}", f[wi]):
                rows.append((f"{t.name}:{n}", f[ti], f[wi]))
    return rows


def check_fixtures() -> None:
    rows = table_rows()
    if not rows:
        fail("no asm21k tables found under research/g21k/fixtures")
        return
    # 1. The UREG code from asm21k (OBS) equals TR Table A-9.
    direct = {text: word for _, text, word in rows if "MODE1" in text}
    if direct.get("DM(0xC100) = MODE1;") != "117b0000c100":
        fail(f"asm21k row DM(0xC100) = MODE1; missing or changed: {direct.get('DM(0xC100) = MODE1;')}")
    w = direct.get("MODE1 = DM(0x2, I2);")
    if w is None or (int(w, 16) >> 32) & 0xFF != MODE1:
        fail(f"asm21k row MODE1 = DM(0x2, I2); missing or its UREG is not 0x7B: {w}")

    # 2. R-register Type 14/15 store rows -> MODE1 with UREG = 0x7B.
    accept: dict[str, str] = {}
    reject: set[str] = set()
    n14 = n15 = 0
    for where, text, word in rows:
        m14, m15, m34 = T14.match(text), T15.match(text), T34.match(text)
        if m14 or m15:
            rc, out, err = run(["--format", "words"], text + "\n")
            if rc != 0 or out.strip() != word:
                continue  # an R-form row lab-asm does not accept (e.g. an out-of-range literal); not a reference
            mtext = re.sub(r"= \w+;$", "= MODE1;", text)
            want = f"{(int(word, 16) & ~UREG_MASK) | (MODE1 << 32):012x}"
            if accept.setdefault(mtext, want) != want:
                fail(f"{where}: {mtext} has two expected words {accept[mtext]} and {want}")
            n14 += bool(m14)
            n15 += bool(m15)
        elif m34:
            reject.add(re.sub(r"= R\d+;$", "= MODE1;", text))
    accept.setdefault("DM(0xC100) = MODE1;", "117b0000c100")
    accept.setdefault("DM(0xC106) = MODE1;", "117b0000c106")
    accept.setdefault("DM(0xC106, I7) = MODE1;", "af7b0000c106")
    if n14 < 10 or n15 < 20 or len(reject) < 20:
        fail(f"too few reference rows: {n14} Type 14, {n15} Type 15, {len(reject)} Type 3/4")
    texts = sorted(accept)
    src = "".join(t + "\n" for t in texts)
    want = [accept[t] for t in texts]

    # 3. Every output format.
    rc, out, err = run(["--format", "words"], src)
    if rc != 0 or out.split() != want:
        bad = [(t, a, b) for t, a, b in zip(texts, want, out.split()) if a != b][:5]
        fail(f"--format words: rc {rc} {err.strip()[:200]} first differences {bad}")
    for args in (["--object", "--format", "words"], ["--base", "0x100", "--format", "words"], ["--keep-going", "--format", "words"]):
        rc, o2, _ = run(args, src)
        if rc != 0 or o2.split() != want:
            fail(f"{' '.join(args)}: words differ")
    rc, out, _ = run(["--format", "listing"], src)
    got = [ln.split()[1] for ln in out.splitlines() if re.match(r"^[0-9a-f]{6} [0-9a-f]{12} ", ln)]
    if rc != 0 or got != want:
        fail("--format listing: words differ")
    rc, out, _ = run(["--format", "tsv"], src)
    got = [ln.split("\t")[2] for ln in out.splitlines()[1:]]
    if rc != 0 or got != want:
        fail("--format tsv: words differ")
    rc, out, _ = run(["--format", "relocs"], src)
    if rc != 0 or out.splitlines() != ["addr\tkind\texternal\tvalue\tsymbol"]:
        fail(f"--format relocs: literal MODE1 stores have relocations: {out!r}")
    wrapped = ".SEGMENT /PM seg_sync;\n.GLOBAL f_sync;\n.EXTERN ret_sync;\nf_sync:\n" + src + \
              "JUMP ret_sync (DB);\nNOP;\nNOP;\n.ENDSEG;\n"
    rc, out, err = run(["--format", "obj"], wrapped)
    obj = O.check_shape(out, "fixtures obj") if rc == 0 else None
    if obj is None or obj["words"][: len(want)] != want or [r["word"] for r in obj["relocs"]] != [len(want)]:
        fail(f"--format obj: rc {rc} {err.strip()[:200]}")
    # --encode: the same words from the logical fields (runner field order, lab::v11 names).
    enc = []
    for t in texts:
        m = re.match(rf"^DM\(({LIT})(?:, I([0-7]))?\) = MODE1;$", t)
        v = int(m.group(1), 0) & 0xFFFFFFFF
        op, ireg = ("mode1_store", m.group(2)) if m.group(2) else ("mode1_store_abs", "0")
        enc.append(f"{op} always 0 0 0 {ireg} {v:x} 0 0 0 0 0 nop 0 0")
    p = O.subprocess.run([ASM, "--encode"], input="\n".join(enc) + "\n", capture_output=True, text=True, check=False)
    if p.returncode != 0 or p.stdout.split() != want:
        fail(f"--encode: rc {p.returncode} {p.stdout[:200]}")
    p = O.subprocess.run([ASM, "--encode"], capture_output=True, text=True, check=False,
                         input="mode1_store always 0 0 0 8 0 0 0 0 0 0 nop 0 0\nmode1_store_abs eq 0 0 0 0 0 0 0 0 0 0 nop 0 0\n"
                               "rts always 0 0 0 0 0 0 0 0 0 0 mode1_store 0 0\nmode1_store_abs always 1 0 0 0 0 0 0 0 0 0 nop 0 0\n")
    if p.returncode != 1 or [ln.split()[1] for ln in p.stdout.splitlines()] != ["bad_register", "bad_cond", "bad_cop", "bad_field"]:
        fail(f"--encode rejections: {p.stdout!r}")

    # 4. Type 3/4 forms of MODE1 are rejected, one statement at a time.
    for t in sorted(reject):
        rc, out, err = run(["--format", "words"], t + "\n")
        if rc != 1 or "store of MODE1 is not in the contract" not in err or out != "":
            fail(f"{t}: want a Type 3/4 rejection, got rc {rc} {out.strip()} {err.strip()[:200]}")
    print(f"fixtures: {len(rows)} asm21k rows; {n14} Type 14 + {n15} Type 15 R-store rows -> {len(texts)} distinct MODE1 "
          f"statements, words/listing/tsv/relocs/--object/--base/--keep-going/obj/--encode; {len(reject)} Type 3/4 rejected")


OBJ = ["--format", "obj"]
HDR = ".SEGMENT /PM seg_sync;\n.GLOBAL r_sync;\n.EXTERN ret_sync, _out0, _priv;\nr_sync:\n        R0 = R0 + R1;\n"
FTR = "lbl:    JUMP ret_sync (DB);\n        NOP;\n        NOP;\n.ENDSEG;\n"
REJECT = [
    ("label-in-type14", "DM(lbl) = MODE1;", "label lbl in a DM address or data field"),
    ("label-in-type15", "DM(r_sync + 1, I7) = MODE1;", "label r_sync in a DM address or data field"),
    ("undeclared", "DM(_nope, I7) = MODE1;", "undeclared symbol '_nope'"),
    ("if-true-type4", "IF TRUE DM(_out0, I7) = MODE1;", "selects Type 4, whose DATA6 modifier field is not relocatable"),
    ("type4-symbol", "DM(I7, _out0) = MODE1;", "Type 4 DATA6 modifier field is not relocatable"),
    ("difference", "DM(_out0 - _priv) = MODE1;", "is not relocatable"),
    ("load-type14", "MODE1 = DM(_out0);", "loads into MODE1"),
    ("load-type15", "MODE1 = DM(_out0, I7);", "loads into MODE1"),
    ("load-type17", "MODE1 = _out0;", "loads into MODE1"),
    ("pm-store", "PM(_out0) = MODE1;", "PM data accesses are outside the contract"),
    ("pm-store-i8", "PM(_out0, I8) = MODE1;", "PM data accesses are outside the contract"),
    ("dag2", "DM(_out0, I8) = MODE1;", "DAG1 I0-I7"),
    ("other-sysreg", "DM(_out0, I7) = MODE2;", "store of MODE2 is not in the contract"),
    ("other-sysreg-14", "DM(_out0) = ASTAT;", "store of ASTAT is not in the contract"),
    ("addend-high", "DM(_out0 + 0x80000000, I7) = MODE1;", "outside the 32-bit two's-complement range"),
    ("addend-low", "DM(_out0 - 0x80000001) = MODE1;", "outside the 32-bit two's-complement range"),
]


def check_obj(seed: int, count: int) -> None:
    s = HERE / "v11_mode1.s"
    rc, out, err = run(OBJ, path=s)
    golden = s.with_suffix(".json").read_text()
    if rc != 0 or out != golden:
        fail(f"v11_mode1.s: rc {rc}, object differs from v11_mode1.json {err.strip()[:200]}")
    obj = O.check_shape(out, s.name) if rc == 0 else None
    if obj is not None:
        r0 = obj["relocs"][0] if obj["relocs"] else None
        if obj["words"][0] != "af7b00000000" or r0 != {"word": 0, "type": 3, "symbol": "_out0", "addend": 0}:
            fail(f"DM(_out0, I7) = MODE1: word {obj['words'][0]}, reloc {r0}; want af7b00000000 and a type 3 reloc _out0 + 0")
        rng = random.Random("v11:v11_mode1.s")
        for _ in range(4):
            base, values = O.random_values(rng, obj["externs"])
            O.invariant(obj, base, values, s.name, path=s)
    # Seeded property: random symbolic and literal MODE1 stores mixed with v0.10 statements.
    rng = random.Random(seed)
    nrel = 0
    for case in range(count):
        lines = [".SEGMENT /PM seg_sync;", ".GLOBAL p_sync;", ".EXTERN ret_sync, _out0, _out1;", "p_sync:"]
        for _ in range(rng.randint(1, 12)):
            sym = rng.choice(["_out0", "_out1", "_OUT0"])
            ix = f", I{rng.randrange(8)}" if rng.random() < 0.6 else ""
            # A Type 14 address must stay in 0..0xFFFFFFFF once linked (--format words checks it), so its
            # negative addends are small (extern values are >= 0x1000); Type 15 takes the full range.
            lo = -(1 << 31) if ix else -0x1000
            k = rng.choice([0, 0, rng.randint(-0x1000, 0x1000), rng.randint(lo, (1 << 31) - 1)])
            e = sym if k == 0 else (f"{sym} + {k:#x}" if k > 0 else f"{sym} - {-k:#x}")
            if rng.random() < 0.15:
                e = f"{rng.randrange(1 << 32):#x}"
            r = rng.random()
            st = f"DM({e}{ix}) = {rng.choice(['MODE1', 'mode1'])};" if r < 0.7 else \
                rng.choice(["R1 = R2 + R3;", f"DM({sym}{ix}) = R{rng.randrange(16)};", "NOP;", "R0 = DM(0xC100, I7);"])
            lines.append("        " + st)
        lines += ["        JUMP ret_sync (DB);", "        NOP;", "        NOP;", ".ENDSEG;"]
        src = "\n".join(lines) + "\n"
        what = f"seed {seed} case {case}"
        rc, out, err = run(OBJ, src)
        if rc != 0:
            fail(f"{what}: rejected: {err.strip()[:300]}\n{src}")
            continue
        o = O.check_shape(out, what)
        if o is None:
            continue
        nrel += len(o["relocs"])
        for k2, w in enumerate(o["words"][:-3]):
            st = lines[4 + k2]
            if "MODE1" in st.upper() and (int(w, 16) >> 32) & 0xFF != MODE1:
                fail(f"{what}: {st.strip()} -> {w} has UREG != 0x7B")
        base, values = O.random_values(rng, o["externs"])
        O.invariant(o, base, values, what, source=src)
    for name, stmt, sub in REJECT:
        rc, out, err = run(OBJ, HDR + "        " + stmt + "\n" + FTR)
        if rc != 1 or out != "" or sub not in err:
            fail(f"reject {name}: rc {rc}, stdout {out[:80]!r}, stderr {err.strip()[:200]!r}; want '{sub}'")
    print(f"obj: v11_mode1.s golden + type 3 reloc + invariant x4; seed {seed}, {count} random programs "
          f"({nrel} relocations); {len(REJECT)} rejections")


def main() -> int:
    if MODE == "fixtures":
        check_fixtures()
    elif MODE == "obj":
        seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1133
        count = int(sys.argv[5]) if len(sys.argv) > 5 else 200
        check_obj(seed, count)
    else:
        print(f"unknown mode {MODE}")
        return 2
    for f in O.failures[:40]:
        print("FAIL", f)
    if O.failures:
        print(f"{len(O.failures)} failures")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
