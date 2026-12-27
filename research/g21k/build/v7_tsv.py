#!/usr/bin/env python3
"""Linked words and TR meaning check for the contract v0.7 kernels (D-025).

SHARC Lab original code (2026-12-27).
usage: v7_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv

SRC_DIR   fixtures/v7 (K.asm, verbatim listings of integration/kernels/V7-KERNELS.md)
WORK_DIR  output of assemble_v7.sh kernels step: K.is, K.obj, K.lst, K.cdump, K.exe, K.asm.log

Hard errors (exit 1 before writing): as v6_tsv.py, plus: relocations may also sit
on DO rows, and every `LCNTR = x, DO lbl UNTIL LCE;` row must carry R_PCRLONG
(a21000 assemble.c instr_type12 writes RELOC_PC_REL_LONG for a label end).
Semantic check: v6_tsv.py's decoder plus the Type 12 layouts, written from the
TR figures (pp. A-58/A-59), not from g21k:
  Type 12 immediate  000 01100 DATA(39:24) RELADDR(23:0)
  Type 12 ureg       000 01101 UREG(39:32) blank(31:24) RELADDR(23:0)
The loop end is P + sext24(RELADDR), P = the DO instruction's own address
(TR A-59 "relative to the DO LOOP instruction address", DOMAIN_V7 s.2).
UREG must be R0-R15 (codes 0x00-0x0F, TR Table A-9) for a kernel row.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coff21k  # noqa: E402
import v4_tsv  # noqa: E402
import v6_tsv  # noqa: E402
from make_tsv import cdump_words, listing, short_pcrel_pending  # noqa: E402
from v5_tsv import sext24, warnings  # noqa: E402

BASE, RET_SYNC = 0x9000, 0x8192
ORDER = ["pow_loop", "two_step", "nest_acc", "mf_loop"]  # V7-KERNELS.md listing order
RTYPE = {2: "R_ADDR24", 6: "R_PCRLONG"}
RELOC_OK = re.compile(r"(?:IF \w+ )?(?:JUMP|CALL|RTS)\b|LCNTR = \w+, DO \w+ UNTIL LCE;")
DO_RE = re.compile(r"LCNTR = (\w+), DO (?:\(PC, (-?(?:0x[0-9A-Fa-f]+|\d+))\)|(\w+)) UNTIL LCE;")


def decode(w, p):
    top = w >> 40
    if top == 0x0C:                                       # Type 12 immediate, TR A-58
        rel = sext24(w & 0xFFFFFF)
        return "T12", "do lce count %d end pc %+d -> 0x%06x" % (w >> 24 & 0xFFFF, rel, p + rel)
    if top == 0x0D:                                       # Type 12 ureg, TR A-59
        u = w >> 32 & 0xFF
        if w >> 24 & 0xFF:
            raise ValueError("Type 12 ureg blank bits 31:24 set")
        if u > 0x0F:
            raise ValueError("Type 12 UREG 0x%02x is not R0-R15" % u)
        rel = sext24(w & 0xFFFFFF)
        return "T12r", "do lce count R%d end pc %+d -> 0x%06x" % (u, rel, p + rel)
    return v6_tsv.decode(w, p)


def intended(text, labels, p):
    m = DO_RE.fullmatch(text)
    if m:
        e = p + int(m[2], 0) if m[2] is not None else labels[m[3]]
        c = m[1]
        cnt = ("R%d" % int(c[1:])) if re.fullmatch(r"R\d+", c) else "%d" % int(c, 0)
        return "do lce count %s end pc %+d -> 0x%06x" % (cnt, e - p, e)
    return v6_tsv.intended(text, labels, p)


def main(srcdir, workdir, words_tsv, check_tsv):
    wrows, crows = [], []
    names = sorted(n[:-4] for n in os.listdir(srcdir) if n.endswith(".asm"))
    if sorted(ORDER) != names:
        raise SystemExit("kernel set %r != %r" % (names, ORDER))
    nwarn = 0
    for k in ORDER:
        a_lines = open(os.path.join(srcdir, k + ".asm"), encoding="utf-8").read().split("\n")
        i_lines = open(os.path.join(workdir, k + ".is"), encoding="utf-8").read().split("\n")
        if len(a_lines) != len(i_lines):
            raise SystemExit("%s: preprocessor changed the line count" % k)
        src, labels = v4_tsv.source(os.path.join(srcdir, k + ".asm"))
        for n, t in src:
            if i_lines[n - 1].strip() != t:
                raise SystemExit("%s:%d preprocessor text %r != source %r" % (k, n, i_lines[n - 1], t))
        warn = warnings(os.path.join(workdir, k + ".asm.log"))
        bad_lines = set(warn) - {n for n, _t in src}
        if bad_lines:
            raise SystemExit("%s: warning on non-instruction line(s) %r" % (k, sorted(bad_lines)))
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
        for i, (_n, t) in enumerate(src):
            r = relocs.get(i)
            if r is not None and (not RELOC_OK.match(t) or r not in RTYPE):
                raise SystemExit("%s: relocation type %r on row %d %r" % (k, r, i, t))
            if re.fullmatch(r"(?:IF \w+ )?(JUMP|CALL) \(PC, \w+\)( \(DB\))?;", t) and \
                    not re.fullmatch(r".*\(PC, -?\d.*", t) and r != 6:
                raise SystemExit("%s: Type 8 (PC, lbl) row %d without R_PCRLONG" % (k, i))
            m = DO_RE.fullmatch(t)
            if m and m[3] is not None and r != 6:
                raise SystemExit("%s: DO lbl row %d without R_PCRLONG" % (k, i))
            if m and m[3] is None and r is not None:
                raise SystemExit("%s: DO (PC, n) row %d with a relocation" % (k, i))
        exe = coff21k.parse(open(os.path.join(workdir, k + ".exe"), "rb").read())
        epm = {s["vaddr"]: coff21k.pm_words(s) for s in exe["sections"] if s["flags"] & coff21k.SECTION_PM and s["size"]}
        if sorted(epm) != [RET_SYNC, BASE] or epm[RET_SYNC] != [0] or len(epm[BASE]) != len(words):
            raise SystemExit("%s: executable PM layout %r" % (k, {hex(a): len(v) for a, v in epm.items()}))
        linked = epm[BASE]
        for i, ((line, text), w, c, (addr, lw, lline)) in enumerate(zip(src, words, cd, lst)):
            if w != c or addr != i or lline != line or (i not in relocs and (
                    (lw != w and not short_pcrel_pending(lw, w)) or linked[i] != w)):
                raise SystemExit("%s:%d object/cdump/listing/link disagree" % (k, line))
            p = BASE + i
            try:
                kind, have = decode(linked[i], p)
            except (ValueError, KeyError) as e:
                kind, have = "-", "DECODE ERROR: %s" % e
            want = intended(text, labels, p)
            verdict = "agree" if have == want else "MISMATCH"
            wl = warn.get(line, [])
            nwarn += len(wl)
            wrows.append((k, line, "%06x" % p, text, "%012x" % linked[i]))
            crows.append((k, line, "%06x" % p, text, "%012x" % w, "%012x" % linked[i],
                          RTYPE[relocs[i]] if i in relocs else "-", kind, have, want, verdict,
                          "; ".join(wl) if wl else "-"))
    with open(words_tsv, "w", encoding="utf-8", newline="\n") as f:
        f.write("kernel\tline\tpm_addr\ttext\tlinked_word\n")
        for r in wrows:
            f.write("%s\t%d\t%s\t%s\t%s\n" % r)
    with open(check_tsv, "w", encoding="utf-8", newline="\n") as f:
        f.write("kernel\tline\tpm_addr\ttext\tobject_word\tlinked_word\treloc\ttr_ref\ttr_meaning\t"
                "listing_meaning\tverdict\tasm_warnings\n")
        for r in crows:
            f.write("\t".join(str(x) for x in r) + "\n")
    counts = {}
    for r in crows:
        counts[r[0]] = counts.get(r[0], 0) + 1
    bad = sum(r[10] != "agree" for r in crows)
    print("kernels=%d rows=%d tr_agree=%d mismatches=%d warnings=%d  per kernel: %s"
          % (len(ORDER), len(crows), len(crows) - bad, bad, nwarn, " ".join("%s=%d" % (k, counts[k]) for k in ORDER)))
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: v7_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv")
    sys.exit(main(*sys.argv[1:]))
