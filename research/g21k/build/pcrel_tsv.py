#!/usr/bin/env python3
"""What g21k encodes for PC-relative label references (research for contract v0.5).

SHARC Lab original code (2026-12-27). Evidence class OBS (assembler convention,
not hardware).
usage: pcrel_tsv.py SRC.asm WORK_DIR OUT.tsv

WORK_DIR holds pcrel_probe.{obj,lst,cdump,exe} from assemble_v4.sh (linked with
fixtures/a8/a8_lab.ach: seg_sync at 0x9000, ret_sync at 0x8192).
For each row the script extracts the PC-relative field of the object word and of
the linked word (TR A-47 Type 8 RELADDR 23:0, A-49 Type 9 RELADDR 32:27,
A-53 Type 10 RELADDR 32:27, A-59/A-61 Types 12/13 RELADDR 23:0) and compares the
linked field with two hypotheses:
  own   field = target - address of the instruction itself
  next  field = target - (address of the instruction + 1)
where target is the operand expression evaluated with label addresses taken from
the source (absolute expressions are taken as the displacement itself).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coff21k  # noqa: E402
from make_tsv import cdump_words, instruction_lines, listing  # noqa: E402

BASE, RET_SYNC = 0x9000, 0x8192
RTYPE = {2: "R_ADDR24", 6: "R_PCRLONG"}


def sext(v, bits):
    return v - (1 << bits) if v >> (bits - 1) & 1 else v


def field(w):
    top = w >> 40
    if top == 0x07:
        return "T8 rel", sext(w & 0xFFFFFF, 24)
    if top == 0x09:
        return "T9 rel", sext(w >> 27 & 0x3F, 6)
    if w >> 45 == 0b111:
        return "T10", sext(w >> 27 & 0x3F, 6)
    if top in (0x0C, 0x0E):
        return "T12" if top == 0x0C else "T13", sext(w & 0xFFFFFF, 24)
    if w == 0:
        return "nop", None
    raise SystemExit("word %012x not a PC-relative form" % w)


def labels_of(path):
    out, pending, idx = {"ret_sync": RET_SYNC}, [], 0
    for raw in open(path, encoding="utf-8"):
        t = raw.split("!", 1)[0].strip()
        if not t or t.startswith("."):
            continue
        if t.endswith(":"):
            pending.append(t[:-1])
            continue
        for p in pending:
            out[p] = BASE + idx
        pending, idx = [], idx + 1
    return out


def operand(text):
    m = re.search(r"\(PC, ([^)]*)\)", text) or re.search(r"DO (\w+) UNTIL", text)
    return m.group(1) if m else None


def evaluate(expr, labels):
    """-> (kind, value): kind 'abs' (constant displacement) or 'rel' (absolute target)."""
    toks = re.findall(r"-?\w+|[-+]", expr.replace(" ", ""))
    syms = [t for t in toks if t in labels]
    if re.fullmatch(r"-?(0x[0-9A-Fa-f]+|\d+)", expr.replace(" ", "")):
        return "abs", int(expr.replace(" ", ""), 0)
    m = re.fullmatch(r"(\w+)([-+])(\w+)", expr.replace(" ", ""))
    if m and m[1] in labels and m[3] in labels and m[2] == "-":
        return "abs", labels[m[1]] - labels[m[3]]
    if m and m[1] in labels and m[3].isdigit():
        return "rel", labels[m[1]] + (int(m[3]) if m[2] == "+" else -int(m[3]))
    if len(syms) == 1 and expr.strip() in labels:
        return "rel", labels[expr.strip()]
    raise SystemExit("operand %r not understood" % expr)


def main(src, work, out):
    rows = instruction_lines(src)
    labels = labels_of(src)
    stem = os.path.splitext(os.path.basename(src))[0]
    obj = coff21k.parse(open(os.path.join(work, stem + ".obj"), "rb").read())
    pm = [s for s in obj["sections"] if s["flags"] & coff21k.SECTION_PM][0]
    words = coff21k.pm_words(pm)
    relocs = {v: t for v, _s, t in pm["relocs"]}
    cd = cdump_words(os.path.join(work, stem + ".cdump"))
    lst = listing(os.path.join(work, stem + ".lst"))
    exe = coff21k.parse(open(os.path.join(work, stem + ".exe"), "rb").read())
    epm = {s["vaddr"]: coff21k.pm_words(s) for s in exe["sections"] if s["flags"] & coff21k.SECTION_PM and s["size"]}
    linked = epm[BASE]
    if not (len(rows) == len(words) == len(cd) == len(lst) == len(linked)) or words != cd:
        raise SystemExit("probe: object/cdump/listing/link counts or words disagree")
    res = []
    for i, ((line, text), w, lw) in enumerate(zip(rows, words, linked)):
        kind, lf = field(lw)
        if lf is None:
            continue
        _k, of = field(w)
        own = BASE + i
        ek, ev = evaluate(operand(text), labels)
        if ek == "abs":
            h_own = h_next = ev
            tgt = "const %d" % ev
        else:
            h_own, h_next = ev - own, ev - own - 1
            tgt = "0x%06x" % ev
        verdict = ("own" if lf == h_own else "") + ("" if h_own == h_next else ("|next" if lf == h_next else ""))
        if ek == "abs":
            verdict = "constant" if lf == ev else "DIFFERS (field %d, constant %d)" % (lf, ev)
        elif not verdict:
            verdict = "neither"
        res.append((line, "%06x" % own, text, kind, "%012x" % w, RTYPE.get(relocs.get(i), "-"), "%d" % of,
                    "%012x" % lw, "%d" % lf, tgt, "%d" % h_own, "%d" % h_next, verdict))
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("line\tpm_addr\ttext\tform\tobject_word\treloc\tobject_field\tlinked_word\tlinked_field\t"
                "target\tfield_if_own\tfield_if_next\tverdict\n")
        for r in res:
            f.write("\t".join(str(x) for x in r) + "\n")
    tally = {}
    for r in res:
        tally[r[-1]] = tally.get(r[-1], 0) + 1
    print("pcrel rows=%d %s" % (len(res), " ".join("%s=%d" % kv for kv in sorted(tally.items()))))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: pcrel_tsv.py SRC.asm WORK_DIR OUT.tsv")
    main(*sys.argv[1:])
