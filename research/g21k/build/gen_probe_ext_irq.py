#!/usr/bin/env python3
"""Writes the D-045 probe-ext IRQ asm21k probes (fixtures/probe_ext_irq/*.s).

SHARC Lab original code (2026-12-30). D-045 extends PROBE-EXT.md form P1 to stores of IMASK, IRPTL
and IMASKP: `DM(<addr32>) = S;` (Type 14) and `DM(<data32>, Ia) = S;` (Type 15, Ia = I0..I7). The
probes are original synthetic one-form files, assembled by asm21k (build/assemble_probe_ext_irq.sh)
as a test reference only. Not kernels; never run.

File name prefixes (the form column of build/probe_ext.py follows them):
  p1_  the D-045 P1 stores of IMASK, IRPTL, IMASKP
  c_   neighbours: the D-040 ASTAT/STKY/MODE1 P1 anchors, the IMASK/IRPTL/IMASKP loads (not P1:
       PROBE-EXT excludes loads), PM forms, adjacent UREG codes, lower-case spelling
  x_   negatives: one text per file (a rejected line rejects the whole file)
usage: gen_probe_ext_irq.py OUT_DIR      (OUT_DIR is created; it must not exist)
       gen_probe_ext_irq.py --check DIR  (exit 1 unless DIR holds exactly the generated files)
"""
import os
import sys

DATE = "2026-12-30"
IREGS = ("IMASK", "IRPTL", "IMASKP")


def body(desc, lines, externs=()):
    out = ["/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (%s)." % DATE,
           " * %s" % desc, " * Not a kernel; never run. */", ".SEGMENT /PM seg_sync;"]
    out += [".EXTERN %s;" % e for e in externs]
    out += [".GLOBAL sync;", "sync:"]
    out += ["        " + ln for ln in lines]
    out.append(".ENDSEG;")
    return "\n".join(out) + "\n"


def probes():
    p = {}
    for s in IREGS:
        k = s.lower()
        p["p1_%s_abs" % k] = body("P1 Type 14 DM(<addr32>) = %s: addresses, extremes and a symbol." % s, [
            "DM(0xC106)=%s;" % s, "DM(0x0000C10E)=%s;" % s, "DM(0)=%s;" % s, "DM(0x1)=%s;" % s,
            "DM(0xFFFFFFFF)=%s;" % s, "DM(_out0)=%s;" % s, "DM(_out0+1)=%s;" % s], externs=("_out0",))
        p["p1_%s_ireg" % k] = body("P1 Type 15 DM(<data32>, Ia) = %s, Ia = I0..I7, offsets 0x1 and 0xC106." % s,
                                   ["DM(0x1,I%d)=%s;" % (i, s) for i in range(8)] +
                                   ["DM(0xC106,I%d)=%s;" % (i, s) for i in range(8)])
        p["p1_%s_data" % k] = body("P1 Type 15 DM(<data32>, Ia) = %s: offsets, extremes and symbols." % s, [
            "DM(0,I0)=%s;" % s, "DM(0xFFFFFFFF,I7)=%s;" % s, "DM(0x0000C10E,I3)=%s;" % s,
            "DM(5,I4)=%s;" % s, "DM(_out0,I7)=%s;" % s, "DM(_out0+3,I1)=%s;" % s], externs=("_out0",))
    # ---- neighbours -------------------------------------------------------------------------
    p["c_anchor"] = body("neighbour: the D-040 P1 ASTAT/STKY and v0.11 MODE1 words (anchors).", [
        "DM(0xC106)=ASTAT;", "DM(0xC106,I7)=STKY;", "DM(0xC106)=STKY;", "DM(0xC106,I0)=ASTAT;",
        "DM(0x1,I7)=ASTAT;", "DM(0x1,I7)=STKY;", "DM(0xC106)=MODE1;", "DM(0xC106,I7)=MODE1;"])
    p["c_loads"] = body("neighbour: IMASK/IRPTL/IMASKP loads (not P1: PROBE-EXT excludes loads).", [
        "IMASK=DM(0xC106);", "IRPTL=DM(0xC106);", "IMASKP=DM(0xC106);",
        "IMASK=DM(0x1,I7);", "IRPTL=DM(0x1,I7);", "IMASKP=DM(0x1,I7);"])
    p["c_spelling"] = body("neighbour: P1 IRQ stores in lower case with spaces.", [
        "dm( 0xC106 ) = imask;", "dm( 0x1 , i7 ) = irptl;", "dm(0xc106,i0)=imaskp;"])
    p["c_pm"] = body("neighbour: PM forms (G = 1; not P1).", [
        "PM(0x1234)=IMASK;", "PM(0x1,I8)=IRPTL;", "PM(0x1,I15)=IMASKP;"])
    p["c_ureg_adj"] = body("neighbour: adjacent Table A-9 group 7 codes (not in P1).", [
        "DM(0xC106)=USTAT1;", "DM(0xC106)=MODE2;", "DM(0x1,I7)=USTAT2;"])
    # ---- negatives: one text per file -------------------------------------------------------
    neg = {
        "x_irq_cond_abs": ("TR forbids: IF on Type 14.", "IF EQ DM(0xC106)=IMASK;"),
        "x_irq_cond_i": ("TR forbids: IF on Type 15.", "IF NE DM(0x1,I7)=IRPTL;"),
        "x_irq_i8": ("TR forbids: DM with a DAG2 index.", "DM(0x1,I8)=IMASKP;"),
        "x_irq_pm_i7": ("TR forbids: PM with a DAG1 index.", "PM(0x1,I7)=IMASK;"),
        "x_irq_compute": ("TR forbids: compute on Type 15.", "DM(0x1,I2)=IRPTL, R1=R2+R3;"),
        "x_irq_postmod": ("TR forbids: DM(Ia, <data32>) postmodify spelling.", "DM(I2,0x1)=IMASKP;"),
        "x_irq_addr33": ("TR forbids: addr32 above 2^32-1.", "DM(0x100000000)=IMASK;"),
        "x_irq_imaskx": ("no such register IMASKX.", "DM(0xC106)=IMASKX;"),
    }
    for name, (desc, text) in neg.items():
        p[name] = body(desc, [text])
    return p


def main(argv):
    if len(argv) == 1:
        os.mkdir(argv[0])
        for name, text in sorted(probes().items()):
            with open(os.path.join(argv[0], name + ".s"), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        return 0
    if len(argv) == 2 and argv[0] == "--check":
        want = probes()
        have = sorted(f[:-2] for f in os.listdir(argv[1]) if f.endswith(".s"))
        if have != sorted(want):
            print("FAIL: probe set differs: extra %s, missing %s" % (sorted(set(have) - set(want)),
                                                                     sorted(set(want) - set(have))))
            return 1
        for name, text in want.items():
            with open(os.path.join(argv[1], name + ".s"), encoding="utf-8", newline="") as f:
                if f.read() != text:
                    print("FAIL: %s.s differs from the generator" % name)
                    return 1
        return 0
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
