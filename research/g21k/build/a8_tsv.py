#!/usr/bin/env python3
"""Words table and TR semantic check for A8 sharc-kc output assembled by g21k.

SHARC Lab original code (2026-12-26).
usage: a8_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv

SRC_DIR   copies of experimental/llvm-sharc/expected/*.s (and *.tsv if present)
WORK_DIR  output of assemble_a8.sh: K.cpp/K.is, K.obj, K.lst, K.cdump, K.exe

Checks, all hard errors:
  * K.is (asm21k preprocessor output) has the same line count as K.s, and every
    instruction line equals the K.s line with its /* ... */ comment removed;
  * object words == cdump words == listing words (listing 0 in relocated fields);
  * exactly one relocation per kernel, on the JUMP row, type R_ADDR24 (2);
  * the executable holds ret_sync (one NOP) at PM 0x8192 and the kernel at 0x9000;
  * every unrelocated word is unchanged by linking.
Semantic check: each linked word is decoded with the TR field layouts below
(written from the TR, not from g21k), and compared with the meaning parsed from
A8's source text, plus A8's own expected .tsv where it exists.
"""
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coff21k  # noqa: E402
from make_tsv import cdump_words, listing  # noqa: E402

BASE, RET_SYNC = 0x9000, 0x8192
COND = {0: "EQ", 1: "LT", 2: "LE", 16: "NE", 17: "GE", 18: "GT", 31: "TRUE"}  # UM Table 3-4
# TR Table B-1 (ALU) and B-3 (multiplier), single-function compute, bit 22 = 0.
ALU = {0x01: ("R", "+"), 0x81: ("F", "+"), 0x82: ("F", "-"), 0x8A: ("F", "comp"), 0xA1: ("F", "pass")}
MUL_MOD = {(1, 1, 1, 1): "SSFR", (1, 1, 1, 0): "SSF", (1, 1, 0, 0): "SSI"}  # 01yx f00r, TR Table B-4


def reg(code):
    # TR Table A-9: UREG group 0000 = R0-R15.  A8 only uses data registers.
    if code >> 4:
        raise ValueError("ureg 0x%02x outside R0-R15" % code)
    return code


def compute(c, cond):
    if c >> 22 & 1:
        raise ValueError("multifunction compute not expected")
    cu, op, rn, rx, ry = c >> 20 & 3, c >> 12 & 0xFF, c >> 8 & 0xF, c >> 4 & 0xF, c & 0xF
    pre = "" if cond == "TRUE" else "if %s: " % cond
    if cu == 0 and op in ALU:
        kind, o = ALU[op]
        if o == "comp":
            return "T2", pre + "flags <- compare F%d, F%d" % (rx, ry)
        if o == "pass":
            return "T2", pre + "F%d <- pass F%d" % (rn, rx)
        return "T2", pre + "%s%d <- %s%d %s%s %s%d" % (kind, rn, kind, rx, o, kind.lower(), kind, ry)
    if cu == 1 and op == 0x30:
        return "T2", pre + "F%d <- F%d *f F%d" % (rn, rx, ry)
    if cu == 1 and op >> 6 == 1 and op & 0x06 == 0:
        mod = MUL_MOD[(op >> 5 & 1, op >> 4 & 1, op >> 3 & 1, op & 1)]
        return "T2", pre + "R%d <- R%d *%s R%d" % (rn, rx, mod, ry)
    raise ValueError("compute cu=%d op=0x%02x not in checker" % (cu, op))


def decode(w):
    """TR Appendix A field layouts for the instruction types A8 emits."""
    if w >> 45 == 0b101:                                  # Type 15, TR A-65/A-66
        g, i, d, u, data = w >> 44 & 1, w >> 41 & 7, w >> 40 & 1, w >> 32 & 0xFF, w & 0xFFFFFFFF
        mem = "%s[I%d + 0x%08x]" % ("PM" if g else "DM", i + 8 * g, data)
        return "T15", ("%s <- R%d" % (mem, reg(u))) if d else ("R%d <- %s" % (reg(u), mem))
    top = w >> 40
    if top >> 2 == 0b000100:                              # Type 14, TR A-63
        g, d, u, addr = w >> 41 & 1, w >> 40 & 1, w >> 32 & 0xFF, w & 0xFFFFFFFF
        mem = "%s[abs 0x%08x]" % ("PM" if g else "DM", addr)
        return "T14", ("%s <- R%d" % (mem, reg(u))) if d else ("R%d <- %s" % (reg(u), mem))
    if top == 0x0F:                                       # Type 17, TR A-69
        return "T17", "R%d <- imm 0x%08x" % (reg(w >> 32 & 0xFF), w & 0xFFFFFFFF)
    if top == 0x01:                                       # Type 2, TR A-32
        return compute(w & 0x7FFFFF, COND[w >> 33 & 0x1F])
    if top == 0x06:                                       # Type 8 direct (absolute), TR A-45
        b, la, cond, j, ci = w >> 39 & 1, w >> 38 & 1, w >> 33 & 0x1F, w >> 26 & 1, w >> 24 & 1
        if b or la or ci or (w >> 25 & 1) or (w >> 27 & 0x1F) or (w >> 32 & 1):
            raise ValueError("unexpected Type 8 bits")
        return "T8", "%sjump abs 0x%06x%s" % ("" if COND[cond] == "TRUE" else "if %s: " % COND[cond],
                                             w & 0xFFFFFF, " delayed" if j else "")
    raise ValueError("word %012x not in checker" % w)


R = r"R(\d+)"
F = r"F(\d+)"
MEM = r"DM\((0x[0-9A-Fa-f]+)(?:, I(\d))?\)"


def intended(text):
    """Meaning of one A8 source line (grammar of sharc-kc codegen.cpp emit)."""
    def mem(a, i):
        return "DM[I%s + 0x%08x]" % (i, int(a, 16)) if i else "DM[abs 0x%08x]" % int(a, 16)
    pats = [
        (r"%s = %s;" % (R, MEM), lambda m: "R%s <- %s" % (m[1], mem(m[2], m[3]))),
        (r"%s = %s;" % (MEM, R), lambda m: "%s <- R%s" % (mem(m[1], m[2]), m[3])),
        (r"%s = (0x[0-9A-F]{8});" % R, lambda m: "R%s <- imm 0x%08x" % (m[1], int(m[2], 16))),
        (r"%s = %s ([-+*]) %s;" % (F, F, F),
         lambda m: "F%s <- F%s %sf F%s" % (m[1], m[2], m[3], m[4])),
        (r"%s = %s \+ %s;" % (R, R, R), lambda m: "R%s <- R%s +r R%s" % (m[1], m[2], m[3])),
        (r"%s = %s \* %s \(SSFR\);" % (R, R, R), lambda m: "R%s <- R%s *SSFR R%s" % (m[1], m[2], m[3])),
        (r"COMP\(%s, %s\);" % (F, F), lambda m: "flags <- compare F%s, F%s" % (m[1], m[2])),
        (r"IF (EQ|NE|LT|LE|GT|GE) %s = PASS %s;" % (F, F),
         lambda m: "if %s: F%s <- pass F%s" % (m[1], m[2], m[3])),
        (r"JUMP ret_sync \(DB\);", lambda m: "jump abs 0x%06x delayed" % RET_SYNC),
    ]
    for p, f in pats:
        m = re.fullmatch(p, text)
        if m:
            return f(m)
    raise ValueError("A8 text not in checker grammar: %r" % text)


def a8_fields(kind, meaning):
    """Project our decoded meaning onto A8's .tsv columns (op rn rx ry ireg imm delayed)."""
    m = re.fullmatch(r"R(\d+) <- DM\[I(\d) \+ 0x(\w+)\]", meaning)
    if m:
        return ["dm_load", m[1], "-", "-", m[2], m[3], "0"]
    m = re.fullmatch(r"DM\[I(\d) \+ 0x(\w+)\] <- R(\d+)", meaning)
    if m:
        return ["dm_store", m[3], "-", "-", m[1], m[2], "0"]
    m = re.fullmatch(r"jump abs 0x(\w+)( delayed)?", meaning)
    if m:
        return ["jump", "-", "-", "-", "-", "%08x" % int(m[1], 16), "1" if m[2] else "0"]
    m = re.fullmatch(r"F(\d+) <- F(\d+) \*f F(\d+)", meaning)
    if m:
        return ["mul_f32", m[1], m[2], m[3], "-", "-", "0"]
    m = re.fullmatch(r"R(\d+) <- R(\d+) \*SSFR R(\d+)", meaning)
    if m:
        return ["mul_ssfr", m[1], m[2], m[3], "-", "-", "0"]
    return None


def strip_c(line):
    return re.sub(r"/\*.*?\*/", "", line).strip()


def main(srcdir, workdir, words_tsv, check_tsv):
    wrows, crows, n_k = [], [], 0
    for name in sorted(os.listdir(srcdir)):
        if not name.endswith(".s"):
            continue
        k, n_k = name[:-2], n_k + 1
        s_lines = open(os.path.join(srcdir, name), encoding="utf-8").read().split("\n")
        i_lines = open(os.path.join(workdir, k + ".is"), encoding="utf-8").read().split("\n")
        if len(s_lines) != len(i_lines):
            raise SystemExit("%s: preprocessor changed the line count" % k)
        src = []
        for n, raw in enumerate(i_lines, 1):
            t = raw.strip()
            if not t or t.startswith(".") or t.endswith(":"):
                continue
            if t != strip_c(s_lines[n - 1]):
                raise SystemExit("%s:%d preprocessor text %r != source %r" % (k, n, t, s_lines[n - 1]))
            src.append((n, t))
        obj = coff21k.parse(open(os.path.join(workdir, k + ".obj"), "rb").read())
        pm = [s for s in obj["sections"] if s["flags"] & coff21k.SECTION_PM]
        if len(pm) != 1:
            raise SystemExit("%s: %d PM sections" % (k, len(pm)))
        words = coff21k.pm_words(pm[0])
        relocs = {v: t for v, _s, t in pm[0]["relocs"]}
        cd = cdump_words(os.path.join(workdir, k + ".cdump"))
        lst = listing(os.path.join(workdir, k + ".lst"))
        if not (len(src) == len(words) == len(cd) == len(lst)):
            raise SystemExit("%s: count src=%d obj=%d cdump=%d lst=%d" % (k, len(src), len(words), len(cd), len(lst)))
        jumps = [i for i, (_n, t) in enumerate(src) if t.startswith("JUMP")]
        if list(relocs) != jumps or set(relocs.values()) != {2}:
            raise SystemExit("%s: relocations %r, expected one R_ADDR24 on the JUMP" % (k, relocs))
        exe = coff21k.parse(open(os.path.join(workdir, k + ".exe"), "rb").read())
        epm = {s["vaddr"]: coff21k.pm_words(s) for s in exe["sections"] if s["flags"] & coff21k.SECTION_PM and s["size"]}
        if sorted(epm) != [RET_SYNC, BASE] or epm[RET_SYNC] != [0]:
            raise SystemExit("%s: executable PM layout %r" % (k, {hex(a): len(v) for a, v in epm.items()}))
        linked = epm[BASE]
        exp = {}
        etsv = os.path.join(srcdir, k + ".tsv")
        if os.path.exists(etsv):
            for r in csv.DictReader(open(etsv, encoding="utf-8"), delimiter="\t"):
                exp[int(r["pm_addr"], 16)] = r
        for i, ((line, text), w, c, (addr, lw, lline)) in enumerate(zip(src, words, cd, lst)):
            if w != c or addr != i or lline != line or (i not in relocs and (lw != w or linked[i] != w)):
                raise SystemExit("%s:%d object/cdump/listing/link disagree" % (k, line))
            kind, have = decode(linked[i])
            want = intended(text)
            verdict = "agree" if have == want else "MISMATCH"
            a8 = "-"
            if BASE + i in exp:
                e = exp[BASE + i]
                if e["source"] != text:
                    raise SystemExit("%s:%d A8 tsv source %r != %r" % (k, line, e["source"], text))
                cols = [e[c] for c in ("op", "rn", "rx", "ry", "ireg", "imm", "delayed")]
                a8 = "agree" if a8_fields(kind, have) == cols else "MISMATCH"
            wrows.append((name, line, text, "%012x" % w))
            crows.append((name, line, "%06x" % (BASE + i), text, "%012x" % linked[i], kind, have, want, verdict, a8))
    with open(words_tsv, "w", encoding="utf-8", newline="\n") as f:
        f.write("source\tline\ttext\tword\n")
        for r in wrows:
            f.write("%s\t%d\t%s\t%s\n" % r)
    with open(check_tsv, "w", encoding="utf-8", newline="\n") as f:
        f.write("source\tline\tpm_addr\ttext\tlinked_word\ttr_type\ttr_meaning\ta8_meaning\tverdict\ta8_tsv\n")
        for r in crows:
            f.write("%s\t%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % r)
    bad = sum(r[8] != "agree" for r in crows) + sum(r[9] == "MISMATCH" for r in crows)
    print("kernels=%d rows=%d tr_agree=%d a8_tsv_rows=%d mismatches=%d"
          % (n_k, len(crows), sum(r[8] == "agree" for r in crows), sum(r[9] != "-" for r in crows), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: a8_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv")
    sys.exit(main(*sys.argv[1:]))
