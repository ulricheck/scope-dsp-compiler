#!/usr/bin/env python3
"""Compares fixtures/v17_mode1_words.tsv (asm21k OBS) with `lab-asm --contract 17` (D-053).

SHARC Lab original code (2026-12-31). Needs only Python 3.10+. include/lab/DOMAIN_V17.md s.1.
usage: v17mode1_compare.py TABLE LAB_ASM
  TABLE    research/g21k/fixtures/v17_mode1_words.tsv
  LAB_ASM  the lab-asm executable
Each row's text is assembled alone: `LAB_ASM --contract 17 --format words -` with the text on stdin.
  pos, ref  lab-asm must accept (exit 0, one word) and its word must equal asm21k's
  enc       other masks: lab-asm may accept or refuse (DOMAIN_V17 s.2 refuses them at execution, and
            an assembler that refuses them early is also within the contract); if it accepts, the
            word must equal asm21k's (the encoding does not depend on the mask)
  neg       out of scope (DOMAIN_V17 s.1): lab-asm must refuse (exit 1)
Exit 0 iff every row meets its rule, 1 otherwise, 77 if LAB_ASM is missing or does not accept
`--contract 17` (exit 2, usage error, on a one-line NOP probe; any other answer runs the comparison).
"""
import csv
import os
import subprocess
import sys

SKIP = 77


def rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def run(lab_asm, text):
    p = subprocess.run([lab_asm, "--contract", "17", "--format", "words", "-"], input=text + "\n",
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
    return p.returncode, p.stdout.split(), " ".join(p.stderr.split())


def unavailable(lab_asm):
    """None if lab-asm accepts --contract 17, else the reason to skip."""
    if not lab_asm or not os.path.isfile(lab_asm) or not os.access(lab_asm, os.X_OK):
        return "lab-asm not found (%s)" % (lab_asm or "no path given")
    rc, out, err = run(lab_asm, "NOP;")
    if rc == 2:
        return "lab-asm does not accept --contract 17 yet (usage error on a NOP probe: %s)" % err[:120]
    return None


def compare(table, lab_asm):
    lines, bad = [], []
    count = {"equal": 0, "refused": 0, "accepted-enc": 0}
    for r in rows(table):
        rc, out, err = run(lab_asm, r["text"])
        w = out[0].lower() if rc == 0 and len(out) == 1 else None
        k = r["kind"]
        if k == "neg":
            if rc == 1:
                count["refused"] += 1
                lines.append("refused %-16s asm21k %s  %s" % (r["id"], r["word"], r["text"]))
            else:
                bad.append("%s: out-of-scope form not refused by lab-asm (rc %d, %s): %s"
                           % (r["id"], rc, " ".join(out) or err, r["text"]))
        elif k == "enc" and rc == 1:
            lines.append("refused %-16s (enc, allowed)  %s" % (r["id"], r["text"]))
        elif w is None:
            bad.append("%s: lab-asm rc %d, output %r, %s: %s" % (r["id"], rc, out, err, r["text"]))
        elif w != r["word"].lower():
            bad.append("%s: DIFF asm21k %s lab-asm %s: %s" % (r["id"], r["word"], w, r["text"]))
        else:
            count["equal"] += 1
            count["accepted-enc"] += k == "enc"
            lines.append("equal   %-16s %s  %s" % (r["id"], w, r["text"]))
    lines.append("summary: %d equal (%d of them enc), %d neg refused, %d problems"
                 % (count["equal"], count["accepted-enc"], count["refused"], len(bad)))
    return lines + bad, not bad


def main(argv):
    if len(argv) != 2:
        sys.stderr.write(__doc__)
        return 2
    why = unavailable(argv[1])
    if why:
        print("SKIP compare: %s" % why)
        return SKIP
    lines, ok = compare(*argv)
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
