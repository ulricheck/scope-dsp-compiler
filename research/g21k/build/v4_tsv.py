#!/usr/bin/env python3
"""Linked words and TR meaning check for the contract v0.4 kernels (D-022).

SHARC Lab original code (2026-12-27).
usage: v4_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv

SRC_DIR   fixtures/v4 (K.asm, verbatim listings of integration/kernels/V4-KERNELS.md)
WORK_DIR  output of assemble_v4.sh kernels step: K.is (asm21k -pp output), K.obj,
          K.lst, K.cdump, K.exe

Hard errors (exit 1 before writing):
  * K.is has the same line count as K.asm and every instruction line is identical;
  * object words == cdump words == listing words (listing shows 0 in relocated fields);
  * relocations are exactly the JUMP rows, all R_ADDR24 (2);
  * the executable holds ret_sync (one NOP) at PM 0x8192 and the kernel at 0x9000;
  * every unrelocated word is unchanged by linking.
Semantic check: each linked word is decoded with field layouts written from the
TR (A-45..A-47 Type 8, A-32 Type 2, A-63 Type 14, A-65 Type 15, A-69 Type 17,
B-1 ALU, B-62 float multiply, B-98 dual add/sub, B-101..B-103 Table B-9/B-10,
B-104 multiply + dual add/sub), not from g21k, and compared with the meaning
parsed from the listing text with labels resolved from the source.
Rows whose verdict is not "agree" make the exit status 1 (after writing).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coff21k  # noqa: E402
from make_tsv import cdump_words, listing  # noqa: E402

BASE, RET_SYNC = 0x9000, 0x8192
ORDER = ["mf_mac3", "mf_mac3_sub", "midside", "ms_gain", "clip_hi", "clip_lo_gain",
         "repeat_gain", "phase_wrap"]  # V4-KERNELS.md listing order
COND = {0: "EQ", 1: "LT", 2: "LE", 16: "NE", 17: "GE", 18: "GT", 31: "TRUE"}  # UM Table 3-4
ALU = {0x01: ("R", "+"), 0x81: ("F", "+"), 0x82: ("F", "-"), 0x8A: ("F", "comp"), 0xA1: ("F", "pass")}
MF_ALU = {0x18: "+", 0x19: "-"}  # TR Table B-10, float rows 011000 / 011001


def reg(code):
    if code >> 4:
        raise ValueError("ureg 0x%02x outside R0-R15" % code)
    return code


def pre(cond):
    return "" if cond == "TRUE" else "if %s: " % cond


def compute(c, cond):
    p = pre(cond)
    if c >> 22 & 1:                                       # multifunction, TR B-100..B-104
        rm, ra = c >> 12 & 0xF, c >> 8 & 0xF
        xm, ym, xa, ya = c >> 6 & 3, 4 + (c >> 4 & 3), 8 + (c >> 2 & 3), 12 + (c & 3)  # TR Table B-9
        if c >> 20 & 3 == 3:                              # 1 11 FS FM FA ..., TR B-104
            rs = c >> 16 & 0xF
            return "B-104", p + "F%d <- F%d *f F%d || F%d <- F%d +f F%d || F%d <- F%d -f F%d" % (
                rm, xm, ym, ra, xa, ya, rs, xa, ya)
        op = c >> 16 & 0x3F
        if op not in MF_ALU:
            raise ValueError("multifunction opcode 0x%02x not in checker" % op)
        return "B-101", p + "F%d <- F%d *f F%d || F%d <- F%d %sf F%d" % (rm, xm, ym, ra, xa, MF_ALU[op], ya)
    cu, op, rn, rx, ry = c >> 20 & 3, c >> 12 & 0xFF, c >> 8 & 0xF, c >> 4 & 0xF, c & 0xF
    if cu == 0 and op >> 4 == 0xF:                        # 0 00 1111 FS FA FX FY, TR B-98
        rs = op & 0xF
        return "B-98", p + "F%d <- F%d +f F%d || F%d <- F%d -f F%d" % (rn, rx, ry, rs, rx, ry)
    if cu == 0 and op in ALU:
        kind, o = ALU[op]
        if o == "comp":
            if rn:
                raise ValueError("COMP with Rn field %d" % rn)
            return "B-1", p + "flags <- compare F%d, F%d" % (rx, ry)
        if o == "pass":
            return "B-1", p + "F%d <- pass F%d" % (rn, rx)
        return "B-1", p + "%s%d <- %s%d %s%s %s%d" % (kind, rn, kind, rx, o, kind.lower(), kind, ry)
    if cu == 1 and op == 0x30:
        return "B-62", p + "F%d <- F%d *f F%d" % (rn, rx, ry)
    raise ValueError("compute cu=%d op=0x%02x not in checker" % (cu, op))


def decode(w):
    """TR Appendix A field layouts for the instruction types the v0.4 kernels use."""
    if w == 0:
        return "T21", "nop"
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
    if top == 0x01:                                       # Type 2, TR A-32: COND 37:33, COMPUTE 22:0
        if w >> 38 & 3 or w >> 23 & 0x3FF:
            raise ValueError("Type 2 unused bits set")
        kind, m = compute(w & 0x7FFFFF, COND[w >> 33 & 0x1F])
        return "T2/" + kind, m
    if top == 0x06:                                       # Type 8 direct, TR A-46: B 39, A 38, COND 37:33, J 26, CI 24
        b, la, cond, j, ci = w >> 39 & 1, w >> 38 & 1, w >> 33 & 0x1F, w >> 26 & 1, w >> 24 & 1
        if b or la or ci or (w >> 25 & 1) or (w >> 27 & 0x1F) or (w >> 32 & 1):
            raise ValueError("Type 8 B/A/CI or unused bits set")
        return "T8", "%sjump abs 0x%06x%s" % (pre(COND[cond]), w & 0xFFFFFF, " delayed" if j else "")
    raise ValueError("word %012x not in checker" % w)


F = r"F(\d+)"
R = r"R(\d+)"
MEM = r"DM\((0x[0-9A-Fa-f]+)(?:, I(\d))?\)"


def intended(text, labels):
    """Meaning of one V4-KERNELS.md listing line."""
    def mem(a, i):
        return "DM[I%s + 0x%08x]" % (i, int(a, 16)) if i else "DM[abs 0x%08x]" % int(a, 16)

    def target(lbl):
        return RET_SYNC if lbl == "ret_sync" else labels[lbl]
    c = ""
    m = re.fullmatch(r"IF (EQ|NE|LT|GE|LE|GT) (.*)", text)
    if m:
        c, text = "if %s: " % m[1], m[2]
    pats = [
        (r"NOP;", lambda m: "nop"),
        (r"%s = %s;" % (R, MEM), lambda m: "R%s <- %s" % (m[1], mem(m[2], m[3]))),
        (r"%s = %s;" % (MEM, R), lambda m: "%s <- R%s" % (mem(m[1], m[2]), m[3])),
        (r"%s = (0x[0-9A-F]{8});" % R, lambda m: "R%s <- imm 0x%08x" % (m[1], int(m[2], 16))),
        (r"%s = %s ([-+*]) %s;" % (F, F, F), lambda m: "F%s <- F%s %sf F%s" % (m[1], m[2], m[3], m[4])),
        (r"%s = %s \+ %s;" % (R, R, R), lambda m: "R%s <- R%s +r R%s" % (m[1], m[2], m[3])),
        (r"COMP\(%s, %s\);" % (F, F), lambda m: "flags <- compare F%s, F%s" % (m[1], m[2])),
        (r"%s = PASS %s;" % (F, F), lambda m: "F%s <- pass F%s" % (m[1], m[2])),
        (r"%s = %s \* %s, %s = %s ([-+]) %s;" % (F, F, F, F, F, F),
         lambda m: "F%s <- F%s *f F%s || F%s <- F%s %sf F%s" % (m[1], m[2], m[3], m[4], m[5], m[6], m[7])),
        (r"%s = %s \+ %s, %s = %s - %s;" % (F, F, F, F, F, F),
         lambda m: None if (m[2], m[3]) != (m[5], m[6]) else
         "F%s <- F%s +f F%s || F%s <- F%s -f F%s" % (m[1], m[2], m[3], m[4], m[2], m[3])),
        (r"%s = %s \* %s, %s = %s \+ %s, %s = %s - %s;" % (F, F, F, F, F, F, F, F, F),
         lambda m: None if (m[5], m[6]) != (m[8], m[9]) else
         "F%s <- F%s *f F%s || F%s <- F%s +f F%s || F%s <- F%s -f F%s" % (m[1], m[2], m[3], m[4], m[5], m[6], m[7], m[5], m[6])),
        (r"JUMP (\w+)( \(DB\))?;", lambda m: "jump abs 0x%06x%s" % (target(m[1]), " delayed" if m[2] else "")),
    ]
    for p, f in pats:
        m = re.fullmatch(p, text)
        if m:
            v = f(m)
            if v is None:
                break
            return c + v
    raise ValueError("listing text not in checker grammar: %r" % text)


def source(path):
    """(instruction rows [(line, text)], labels {name: pm address}) of one kernel .asm."""
    rows, labels, pending = [], {}, []
    for n, raw in enumerate(open(path, encoding="utf-8").read().split("\n"), 1):
        t = raw.split("!", 1)[0].strip()
        if not t or t.startswith("."):
            continue
        if t.endswith(":"):
            pending.append(t[:-1])
            continue
        for p in pending:
            labels[p] = BASE + len(rows)
        pending = []
        rows.append((n, t))
    return rows, labels


def main(srcdir, workdir, words_tsv, check_tsv):
    wrows, crows = [], []
    names = sorted(n[:-4] for n in os.listdir(srcdir) if n.endswith(".asm"))
    if sorted(ORDER) != names:
        raise SystemExit("kernel set %r != %r" % (names, ORDER))
    for k in ORDER:
        a_lines = open(os.path.join(srcdir, k + ".asm"), encoding="utf-8").read().split("\n")
        i_lines = open(os.path.join(workdir, k + ".is"), encoding="utf-8").read().split("\n")
        if len(a_lines) != len(i_lines):
            raise SystemExit("%s: preprocessor changed the line count" % k)
        src, labels = source(os.path.join(srcdir, k + ".asm"))
        for n, t in src:
            if i_lines[n - 1].strip() != t:
                raise SystemExit("%s:%d preprocessor text %r != source %r" % (k, n, i_lines[n - 1], t))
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
        jumps = [i for i, (_n, t) in enumerate(src) if re.match(r"(IF \w+ )?JUMP ", t)]
        if sorted(relocs) != jumps or set(relocs.values()) != {2}:
            raise SystemExit("%s: relocations %r, expected R_ADDR24 on rows %r" % (k, relocs, jumps))
        exe = coff21k.parse(open(os.path.join(workdir, k + ".exe"), "rb").read())
        epm = {s["vaddr"]: coff21k.pm_words(s) for s in exe["sections"] if s["flags"] & coff21k.SECTION_PM and s["size"]}
        if sorted(epm) != [RET_SYNC, BASE] or epm[RET_SYNC] != [0] or len(epm[BASE]) != len(words):
            raise SystemExit("%s: executable PM layout %r" % (k, {hex(a): len(v) for a, v in epm.items()}))
        linked = epm[BASE]
        for i, ((line, text), w, c, (addr, lw, lline)) in enumerate(zip(src, words, cd, lst)):
            if w != c or addr != i or lline != line or (i not in relocs and (lw != w or linked[i] != w)):
                raise SystemExit("%s:%d object/cdump/listing/link disagree" % (k, line))
            try:
                kind, have = decode(linked[i])
            except (ValueError, KeyError) as e:
                kind, have = "-", "DECODE ERROR: %s" % e
            want = intended(text, labels)
            verdict = "agree" if have == want else "MISMATCH"
            wrows.append((k, line, "%06x" % (BASE + i), text, "%012x" % linked[i]))
            crows.append((k, line, "%06x" % (BASE + i), text, "%012x" % w, "%012x" % linked[i],
                          "R_ADDR24" if i in relocs else "-", kind, have, want, verdict))
    with open(words_tsv, "w", encoding="utf-8", newline="\n") as f:
        f.write("kernel\tline\tpm_addr\ttext\tlinked_word\n")
        for r in wrows:
            f.write("%s\t%d\t%s\t%s\t%s\n" % r)
    with open(check_tsv, "w", encoding="utf-8", newline="\n") as f:
        f.write("kernel\tline\tpm_addr\ttext\tobject_word\tlinked_word\treloc\ttr_ref\ttr_meaning\tlisting_meaning\tverdict\n")
        for r in crows:
            f.write("%s\t%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % r)
    counts = {}
    for r in crows:
        counts[r[0]] = counts.get(r[0], 0) + 1
    bad = sum(r[10] != "agree" for r in crows)
    print("kernels=%d rows=%d tr_agree=%d mismatches=%d  per kernel: %s"
          % (len(ORDER), len(crows), len(crows) - bad, bad, " ".join("%s=%d" % (k, counts[k]) for k in ORDER)))
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: v4_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv")
    sys.exit(main(*sys.argv[1:]))
