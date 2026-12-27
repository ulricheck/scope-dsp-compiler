#!/usr/bin/env python3
"""Linked words and TR meaning check for the contract v0.5 kernels (D-023).

SHARC Lab original code (2026-12-27).
usage: v5_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv

SRC_DIR   fixtures/v5 (K.asm, verbatim listings of integration/kernels/V5-KERNELS.md)
WORK_DIR  output of assemble_v5.sh kernels step: K.is, K.obj, K.lst, K.cdump, K.exe, K.asm.log

Hard errors (exit 1 before writing): as v4_tsv.py, except that the relocations
must be exactly the JUMP rows, all R_PCRLONG (6), because every V5 jump is
`JUMP (PC, lbl)`.
Semantic check: v4_tsv.py's TR decoder plus TR A-47 Type 8 PC-relative
(000 00111 B A COND ... J ... CI RELADDR 23:0). The decoded target is
P + sext24(RELADDR), P = the jump's own PM address (DOMAIN_V5 section 1, D-023).
The listing meaning resolves `(PC, lbl)` to lbl's linked address and states
the displacement lbl - P. A disagreement in either is a MISMATCH.
a21000 warnings are not fatal here; they are counted per row in the
asm_warnings column (the mf_overlap destinations are the case of interest).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coff21k  # noqa: E402
import v4_tsv  # noqa: E402
from make_tsv import cdump_words, listing  # noqa: E402

BASE, RET_SYNC = 0x9000, 0x8192
ORDER = ["clip_hi_pc", "repeat_gain_pc", "mf_overlap"]  # V5-KERNELS.md listing order
R_PCRLONG = 6


def sext24(v):
    return v - (1 << 24) if v >> 23 & 1 else v


def decode(w, p):
    if w >> 40 == 0x07:                                   # Type 8 PC-relative, TR A-46/A-47
        b, la, cond, j, ci = w >> 39 & 1, w >> 38 & 1, w >> 33 & 0x1F, w >> 26 & 1, w >> 24 & 1
        if b or la or ci or (w >> 25 & 1) or (w >> 27 & 0x1F) or (w >> 32 & 1):
            raise ValueError("Type 8 B/A/CI or unused bits set")
        rel = sext24(w & 0xFFFFFF)
        return "T8pc", "%sjump pc %+d -> 0x%06x%s" % (v4_tsv.pre(v4_tsv.COND[cond]), rel, p + rel,
                                                     " delayed" if j else "")
    return v4_tsv.decode(w)


def intended(text, labels, p):
    m = re.fullmatch(r"(?:IF (EQ|NE|LT|GE|LE|GT) )?JUMP \(PC, (\w+)\)( \(DB\))?;", text)
    if m:
        t = RET_SYNC if m[2] == "ret_sync" else labels[m[2]]
        return "%sjump pc %+d -> 0x%06x%s" % ("if %s: " % m[1] if m[1] else "", t - p, t, " delayed" if m[3] else "")
    return v4_tsv.intended(text, labels)


def warnings(path):
    """{line: [message]} from an a21000 log (lines '%asm21000 - K.is, line N: Warning ...')."""
    out = {}
    for s in open(path, encoding="latin-1"):
        m = re.match(r"%asm21000 - \S+, line (\d+): Warning (.*)", s.strip())
        if m:
            out.setdefault(int(m[1]), []).append(m[2].strip())
    return out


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
        jumps = [i for i, (_n, t) in enumerate(src) if re.match(r"(IF \w+ )?JUMP ", t)]
        if sorted(relocs) != jumps or set(relocs.values()) != {R_PCRLONG}:
            raise SystemExit("%s: relocations %r, expected R_PCRLONG on rows %r" % (k, relocs, jumps))
        exe = coff21k.parse(open(os.path.join(workdir, k + ".exe"), "rb").read())
        epm = {s["vaddr"]: coff21k.pm_words(s) for s in exe["sections"] if s["flags"] & coff21k.SECTION_PM and s["size"]}
        if sorted(epm) != [RET_SYNC, BASE] or epm[RET_SYNC] != [0] or len(epm[BASE]) != len(words):
            raise SystemExit("%s: executable PM layout %r" % (k, {hex(a): len(v) for a, v in epm.items()}))
        linked = epm[BASE]
        for i, ((line, text), w, c, (addr, lw, lline)) in enumerate(zip(src, words, cd, lst)):
            if w != c or addr != i or lline != line or (i not in relocs and (lw != w or linked[i] != w)):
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
                          "R_PCRLONG" if i in relocs else "-", kind, have, want, verdict,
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
        raise SystemExit("usage: v5_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv")
    sys.exit(main(*sys.argv[1:]))
