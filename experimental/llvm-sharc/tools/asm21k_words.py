#!/usr/bin/env python3
"""SHARC Lab A8 (lab/llvm), original: linked PM words of sharc-kc output.

usage: asm21k_words.py G21K_BUILD_TOOLS SRC_DIR WORK_DIR OUT.tsv [--only K,K | --exclude K,K]
Reads WORK_DIR/<k>.exe (COFF, parsed with research/g21k/build/coff21k.py) for
every SRC_DIR/<k>.s and writes kernel, pm_addr, word, text rows for the kernel
segment at 0x9000. The text is the .s instruction line without its comment, in
source order (one segment, so source order is PM order). Hard errors: missing
executable, ret_sync stub not a single NOP at 0x8192, word count != number of
instruction lines, preprocessor output changing an instruction line.
"""
import os
import re
import sys

BASE, RET_SYNC = 0x9000, 0x8192


def instructions(path):
    src = re.sub(r"/\*.*?\*/", "", open(path, encoding="utf-8", errors="replace").read(), flags=re.S)
    out = []
    for line in src.split("\n"):
        t = line.strip()
        if not t or t.endswith(":") or t.startswith("."):
            continue
        out.append(t)
    return out


def main(tools, srcdir, workdir, out_tsv, mode=None, names=""):
    sys.path.insert(0, tools)
    import coff21k  # noqa: E402
    sel = {n for n in names.split(",") if n}
    rows = ["kernel\tpm_addr\tword\ttext"]
    for name in sorted(n for n in os.listdir(srcdir) if n.endswith(".s")):
        k = name[:-2]
        if (mode == "--only" and k not in sel) or (mode == "--exclude" and k in sel):
            continue
        text = instructions(os.path.join(srcdir, name))
        pre = instructions(os.path.join(workdir, k + ".is"))
        missing = [t for t in text if t not in pre] + (["<line count>"] if len(pre) != len(text) else [])
        if missing:
            raise SystemExit("%s: preprocessor changed %r" % (k, missing[:3]))
        exe = coff21k.parse(open(os.path.join(workdir, k + ".exe"), "rb").read())
        pm = {s["vaddr"]: coff21k.pm_words(s) for s in exe["sections"] if s["flags"] & coff21k.SECTION_PM and s["size"]}
        if pm.get(RET_SYNC) != [0]:
            raise SystemExit("%s: ret_sync stub %r" % (k, pm.get(RET_SYNC)))
        words = pm.get(BASE)
        if words is None or len(words) != len(text):
            raise SystemExit("%s: %s words at 0x9000 for %d instruction lines" % (k, None if words is None else len(words), len(text)))
        for i, (w, t) in enumerate(zip(words, text)):
            rows.append("%s\t%06x\t%012x\t%s" % (k, BASE + i, w, t))
    open(out_tsv, "w", encoding="utf-8").write("\n".join(rows) + "\n")
    return 0


if __name__ == "__main__":
    if len(sys.argv) not in (5, 7) or (len(sys.argv) == 7 and sys.argv[5] not in ("--only", "--exclude")):
        sys.stderr.write(__doc__)
        sys.exit(2)
    sys.exit(main(*sys.argv[1:]))
