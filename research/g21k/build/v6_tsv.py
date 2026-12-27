#!/usr/bin/env python3
"""Linked words and TR meaning check for the contract v0.6 kernels (D-024).

SHARC Lab original code (2026-12-27).
usage: v6_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv

SRC_DIR   fixtures/v6 (K.asm, verbatim listings of integration/kernels/V6-KERNELS.md)
WORK_DIR  output of assemble_v6.sh kernels step: K.is, K.obj, K.lst, K.cdump, K.exe, K.asm.log

Hard errors (exit 1 before writing): as v5_tsv.py, except for the relocation
rule: relocations may sit only on branch rows (JUMP/CALL/RTS), every Type 8
branch to a label must carry one (R_ADDR24 for `CALL lbl`, R_PCRLONG for
`(PC, lbl)` without compute), and the relocation type of a Type 9 row is
recorded, not required (g21k may resolve the 6-bit field itself). The listing
may show such a Type 9 word with RELADDR 32:27 still 0 (make_tsv.short_pcrel_pending).
Semantic check: v4_tsv.py's TR compute decoder plus field layouts written from
the TR, not from g21k:
  Type 8 direct    000 00110 B(39) A(38) COND(37:33) J(26) CI(24) ADDR(23:0)      TR A-45/A-46
  Type 8 PC-rel    000 00111 B A COND J CI RELADDR(23:0)                           TR A-46/A-47
  Type 9 PC-rel    000 01001 B A COND RELADDR(32:27) J(26) E(25) CI(24) COMPUTE   TR A-48..A-51
  Type 11 RTS      000 01010 COND(37:33) J(26) E(25) LR(24) COMPUTE               TR A-55
Targets are P + sext(RELADDR), P = the branch's own PM address (DOMAIN_V6 s.3).
A, CI, LR and blank bits must be 0 (DOMAIN_V6 s.1). The listing meaning
resolves labels from the source, `ret_sync` = 0x8192.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coff21k  # noqa: E402
import v4_tsv  # noqa: E402
from make_tsv import cdump_words, listing, short_pcrel_pending  # noqa: E402
from v5_tsv import sext24, warnings  # noqa: E402

BASE, RET_SYNC = 0x9000, 0x8192
ORDER = ["call_gain", "nest_db", "loop6", "cond_call"]  # V6-KERNELS.md listing order
RTYPE = {2: "R_ADDR24", 6: "R_PCRLONG"}
BRANCH = re.compile(r"(?:IF \w+ )?(?:JUMP|CALL|RTS)\b")


def sext6(v):
    return v - 64 if v & 0x20 else v


def tail(w, j_e):
    """' delayed' and the compute clause of a Type 9/11 word."""
    j, e, c = w >> 26 & 1, w >> 25 & 1, w & 0x7FFFFF
    s = " delayed" if j else ""
    if c:
        _k, m = v4_tsv.compute(c, "TRUE")
        s += (" else " if e else " || ") + m
    elif e:
        raise ValueError("E set with an all-zero compute")
    return s


def decode(w, p):
    top = w >> 40
    if top in (0x06, 0x07):                               # Type 8, TR A-45..A-47
        b, la, cond, ci = w >> 39 & 1, w >> 38 & 1, w >> 33 & 0x1F, w >> 24 & 1
        if la or ci or (w >> 25 & 1) or (w >> 27 & 0x1F) or (w >> 32 & 1):
            raise ValueError("Type 8 A/CI or blank bits set")
        op = "call" if b else "jump"
        f = w & 0xFFFFFF
        d = " delayed" if w >> 26 & 1 else ""
        if top == 0x06:
            return "T8", "%s%s abs 0x%06x%s" % (v4_tsv.pre(v4_tsv.COND[cond]), op, f, d)
        rel = sext24(f)
        return "T8pc", "%s%s pc %+d -> 0x%06x%s" % (v4_tsv.pre(v4_tsv.COND[cond]), op, rel, p + rel, d)
    if top == 0x09:                                       # Type 9 PC-relative, TR A-48..A-51
        b, la, cond, ci = w >> 39 & 1, w >> 38 & 1, w >> 33 & 0x1F, w >> 24 & 1
        if la or ci or (w >> 23 & 1):
            raise ValueError("Type 9 A/CI or bit 23 set")
        rel = sext6(w >> 27 & 0x3F)
        return "T9pc", "%s%s pc6 %+d -> 0x%06x%s" % (v4_tsv.pre(v4_tsv.COND[cond]), "call" if b else "jump",
                                                     rel, p + rel, tail(w, True))
    if top == 0x0A:                                       # Type 11 RTS, TR A-55
        cond = w >> 33 & 0x1F
        if (w >> 38 & 3) or (w >> 27 & 0x3F) or (w >> 24 & 1) or (w >> 23 & 1):
            raise ValueError("Type 11 LR or blank bits set")
        return "T11", "%srts%s" % (v4_tsv.pre(v4_tsv.COND[cond]), tail(w, True))
    return v4_tsv.decode(w)


def intended(text, labels, p):
    def target(lbl):
        return RET_SYNC if lbl == "ret_sync" else labels[lbl]

    def clause(db, els, comp):
        s = " delayed" if db else ""
        if comp:
            s += (" else " if els else " || ") + v4_tsv.intended(comp + ";", labels)
        return s
    cnd = r"(?:IF (EQ|NE|LT|GE|LE|GT) )?"
    m = re.fullmatch(cnd + r"(JUMP|CALL) \(PC, (\w+)\)( \(DB\))?(?:, (ELSE )?(.*))?;", text)
    if m:
        t = target(m[3])
        kind = "pc6" if m[6] else "pc"
        return "%s%s %s %+d -> 0x%06x%s" % ("if %s: " % m[1] if m[1] else "", m[2].lower(), kind, t - p, t,
                                           clause(m[4], m[5], m[6]))
    m = re.fullmatch(cnd + r"CALL (\w+)( \(DB\))?;", text)
    if m:
        return "%scall abs 0x%06x%s" % ("if %s: " % m[1] if m[1] else "", target(m[2]), " delayed" if m[3] else "")
    m = re.fullmatch(cnd + r"RTS( \(DB\))?(?:, (ELSE )?(.*))?;", text)
    if m:
        return "%srts%s" % ("if %s: " % m[1] if m[1] else "", clause(m[2], m[3], m[4]))
    return v4_tsv.intended(text, labels)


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
            if r is not None and (not BRANCH.match(t) or r not in RTYPE):
                raise SystemExit("%s: relocation type %r on row %d %r" % (k, r, i, t))
            if re.fullmatch(r"(?:IF \w+ )?CALL \w+( \(DB\))?;", t) and r != 2:
                raise SystemExit("%s: CALL lbl row %d without R_ADDR24" % (k, i))
            if re.fullmatch(r"(?:IF \w+ )?(JUMP|CALL) \(PC, \w+\)( \(DB\))?;", t) and r != 6:
                raise SystemExit("%s: Type 8 (PC, lbl) row %d without R_PCRLONG" % (k, i))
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
        raise SystemExit("usage: v6_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv")
    sys.exit(main(*sys.argv[1:]))
