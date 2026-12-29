#!/usr/bin/env python3
"""Writes the D-040 probe-ext asm21k probes (fixtures/probe_ext/*.s).

SHARC Lab original code (2026-12-29). The probes are original synthetic one-form files for the
probe-only lab-asm extension of include/lab/PROBE-EXT.md (forms P1-P5); they are assembled by
asm21k (build/assemble_probe_ext.sh) as a test reference only. Not kernels; never run.

File name prefixes:
  p1_ ... p5_  the PROBE-EXT forms (every row is a form of that ID, plus NOP fillers that set
               label distances)
  c_           neighbours: TR-valid forms outside PROBE-EXT (COND TRUE, ELSE, DAG2, loads, ...)
  x_           negatives: one text per file (a rejected line rejects the whole file), operands
               outside the TR ranges and spellings the TR excludes
usage: gen_probe_ext.py OUT_DIR      (OUT_DIR is created; it must not exist)
       gen_probe_ext.py --check DIR  (exit 1 unless DIR holds exactly the generated files)
"""
import os
import sys

DATE = "2026-12-29"
CONDS = ("EQ", "NE", "LT", "GE", "LE", "GT")
SREGS = ("ASTAT", "STKY", "CURLCNTR", "LCNTR")
COPS = ("F1 = F2 + F3", "R1 = R2 + R3", "R1 = LSHIFT R2 BY R3", "F4 = F5 * F6")


def body(desc, lines, externs=()):
    out = ["/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (%s)." % DATE,
           " * %s" % desc, " * Not a kernel; never run. */", ".SEGMENT /PM seg_sync;"]
    out += [".EXTERN %s;" % e for e in externs]
    out += [".GLOBAL sync;", "sync:"]
    out += [ln if ln.endswith(":") else "        " + ln for ln in lines]
    out.append(".ENDSEG;")
    return "\n".join(out) + "\n"


def nops(n):
    return ["NOP;"] * n


def probes():
    p = {}
    # ---- P1: ASTAT/STKY/CURLCNTR/LCNTR stores, Type 14 and Type 15 --------------------------
    for s in SREGS:
        k = s.lower()
        p["p1_%s_abs" % k] = body("P1 Type 14 DM(<addr32>) = %s: extremes and a symbol." % s, [
            "DM(0xC106)=%s;" % s, "DM(0)=%s;" % s, "DM(0xFFFFFFFF)=%s;" % s,
            "DM(_out0)=%s;" % s, "DM(_out0+1)=%s;" % s], externs=("_out0",))
        p["p1_%s_ireg" % k] = body("P1 Type 15 DM(<data32>, Ia) = %s, Ia = I0..I7." % s,
                                   ["DM(0xC106,I%d)=%s;" % (i, s) for i in range(8)])
        p["p1_%s_data" % k] = body("P1 Type 15 DM(<data32>, Ia) = %s: extremes and symbols." % s, [
            "DM(0,I0)=%s;" % s, "DM(0xFFFFFFFF,I7)=%s;" % s, "DM(_out0,I7)=%s;" % s,
            "DM(_out0+3,I1)=%s;" % s, "DM(5,I4)=%s;" % s], externs=("_out0",))
    # ---- P2: IF cond JUMP (PC, n), compute; without ELSE ------------------------------------
    for c in CONDS:
        p["p2_%s_cops" % c.lower()] = body("P2 IF %s JUMP (PC, n), <compute> (Type 9), cop set and bounds." % c,
                                           ["IF %s JUMP (PC, 5), %s;" % (c, op) for op in COPS] +
                                           ["IF %s JUMP (PC, -32), R1 = R2 + R3;" % c,
                                            "IF %s JUMP (PC, 31), F1 = F2 + F3;" % c,
                                            "IF %s JUMP (PC, 0), R1 = LSHIFT R2 BY R3;" % c,
                                            "IF %s JUMP (PC, 0x1F), R1 = R2 + R3;" % c])
    # label forms: +3 forward, -2 backward, and both 6-bit bounds (+31, -32)
    p["p2_labels"] = body("P2 IF cond JUMP (PC, <label>), <compute>: label distances +3, -2, +31, -32.", [
        "back2:", "NOP;", "NOP;",
        "IF EQ JUMP (PC, back2), R1 = R2 + R3;",      # -2
        "IF NE JUMP (PC, fwd3), F1 = F2 + F3;",       # +3 (from index 3 to 6)
        "NOP;", "NOP;", "fwd3:", "NOP;"])
    p["p2_label_bounds"] = body("P2 IF cond JUMP (PC, <label>), <compute>: labels at the 6-bit bounds +31 and -32.",
                                ["lo32:"] + nops(32) +
                                ["IF LT JUMP (PC, lo32), R1 = LSHIFT R2 BY R3;",  # index 32 -> 0: -32
                                 "IF GE JUMP (PC, hi31), R1 = R2 + R3;"] +       # index 33 -> 64: +31
                                nops(30) + ["hi31:", "NOP;"])
    # ---- P3: MODIFY (Ia, Mb), a, b = 0..7 ---------------------------------------------------
    for a in range(8):
        p["p3_i%d" % a] = body("P3 MODIFY (I%d, Mb) (Type 7, DAG1), b = 0..7." % a,
                               ["MODIFY (I%d, M%d);" % (a, b) for b in range(8)])
    # ---- P4: IF cond Rn = DM(Ia, Mb); IF cond DM(Ia, Mb) = Rn (Type 3) ---------------------
    combos = ((0, 0, 0), (1, 2, 5), (7, 7, 15), (3, 6, 9))
    for c in CONDS:
        lines = []
        for i, m, r in combos:
            lines.append("IF %s R%d = DM(I%d, M%d);" % (c, r, i, m))
            lines.append("IF %s DM(I%d, M%d) = R%d;" % (c, i, m, r))
        p["p4_%s" % c.lower()] = body("P4 IF %s conditional Type 3 loads and stores, DAG1, several R." % c, lines)
    # ---- P5: DO <label> UNTIL cond (Type 13) ------------------------------------------------
    for c in CONDS:
        lines = []
        for d in (1, 2, 3, 8):
            lab = "e_%s_%d" % (c.lower(), d)
            lines += ["DO %s UNTIL %s;" % (lab, c)] + nops(d - 1) + [lab + ":", "NOP;"]
        p["p5_%s" % c.lower()] = body("P5 DO <label> UNTIL %s (Type 13), end distances 1, 2, 3, 8." % c, lines)
    p["p5_far"] = body("P5 DO <label> UNTIL cond (Type 13), end distance 40.",
                       ["DO far40 UNTIL GT;"] + nops(39) + ["far40:", "NOP;"])
    # ---- neighbours (TR-valid, outside PROBE-EXT) -------------------------------------------
    p["c_p1_loads"] = body("neighbour: P1 loads (excluded by PROBE-EXT), Type 14 / Type 15.", [
        "ASTAT=DM(0xC106);", "STKY=DM(0xC106,I7);", "CURLCNTR=DM(0xC106);", "LCNTR=DM(0xC106,I2);"])
    p["c_p1_mode1"] = body("neighbour: the v0.11 mode1_store words (anchor to v11_mode1_words.tsv).", [
        "DM(0xC106)=MODE1;", "DM(0xC106,I7)=MODE1;", "DM(0xC106)=ASTAT;"])
    p["c_p1_spelling"] = body("neighbour: P1 in lower case with spaces.", [
        "dm( 0xC106 ) = astat;", "dm( 0xC106 , i3 ) = stky;", "dm(0xc106,i0)=curlcntr;", "dm(0xC106)=lcntr;"])
    p["c_p2_true"] = body("neighbour: JUMP (PC, n), <compute> with COND TRUE (v0.6 jump_pc6).", [
        "JUMP (PC, 5), R1 = R2 + R3;", "JUMP (PC, -32), F1 = F2 + F3;"])
    p["c_p2_else"] = body("neighbour: IF cond JUMP (PC, n), ELSE <compute> (E = 1).", [
        "IF EQ JUMP (PC, 5), ELSE R1 = R2 + R3;", "IF GT JUMP (PC, 5), ELSE F1 = F2 + F3;"])
    p["c_p2_mods"] = body("neighbour: IF cond JUMP (PC, n) (DB) / (LA), <compute>.", [
        "IF EQ JUMP (PC, 5) (DB), R1 = R2 + R3;", "IF NE JUMP (PC, 5) (LA), R1 = R2 + R3;"])
    p["c_p2_othercond"] = body("neighbour: conditions outside the PROBE-EXT list.", [
        "IF SV JUMP (PC, 5), R1 = R2 + R3;", "IF NOT SZ JUMP (PC, 5), R1 = R2 + R3;",
        "IF AC JUMP (PC, 5), R1 = R2 + R3;"])
    p["c_p2_nocop"] = body("neighbour: IF cond JUMP (PC, n) without compute (Type 9 or Type 8?).", [
        "IF EQ JUMP (PC, 5);", "IF EQ JUMP (PC, 0x100);"])
    p["c_p3_dag2"] = body("neighbour: MODIFY (Ic, Md) with DAG2 (G = 1).", [
        "MODIFY (I8, M8);", "MODIFY (I15, M15);", "MODIFY (I12, M9);"])
    p["c_p3_cond"] = body("neighbour: Type 7 with a COND.", ["IF EQ MODIFY (I0, M0);", "IF GT MODIFY (I7, M1);"])
    p["c_p3_cop_after"] = body("neighbour: Type 7 with a compute after MODIFY.", ["MODIFY (I1, M2), R1 = R2 + R3;"])
    p["c_p3_cop_first"] = body("neighbour: Type 7 with a compute before MODIFY.", ["R1 = R2 + R3, MODIFY (I1, M2);"])
    p["c_p3_cond_cop"] = body("neighbour: Type 7 with a COND and a compute before MODIFY.",
                              ["IF NE F1 = F2 + F3, MODIFY (I3, M4);"])
    p["c_p3_imm"] = body("neighbour: MODIFY (Ia, <data32>) (Type 19, excluded by PROBE-EXT).", [
        "MODIFY (I0, 3);", "MODIFY (I7, -1);"])
    p["c_p4_true"] = body("neighbour: P4 without a condition (v0.9 Type 3).", [
        "R1 = DM(I0, M0);", "DM(I0, M0) = R1;"])
    p["c_p4_premod"] = body("neighbour: IF cond Rn = DM(Mb, Ia) (premodify, U = 0).", [
        "IF EQ R1 = DM(M0, I0);", "IF NE DM(M2, I1) = R5;"])
    p["c_p4_compute"] = body("neighbour: conditional Type 3 with a compute (compute first).", [
        "IF EQ R2 = R3 + R4, R1 = DM(I0, M0);", "IF LT F7 = F8 + F9, DM(I1, M1) = R6;"])
    p["c_p4_cop_after"] = body("neighbour: conditional Type 3 with the compute after the transfer.",
                               ["IF EQ R1 = DM(I0, M0), R2 = R3 + R4;"])
    p["c_p4_freg"] = body("neighbour: conditional Type 3 with F registers and a ureg.", [
        "IF GE F1 = DM(I0, M0);", "IF LE DM(I2, M3) = F14;", "IF GT DM(I4, M5) = ASTAT;"])
    p["c_p4_pm"] = body("neighbour: conditional Type 3 on PM with DAG2.", [
        "IF EQ R1 = PM(I8, M8);", "IF NE PM(I9, M10) = R2;"])
    p["c_p5_lce"] = body("neighbour: DO <label> UNTIL LCE / FOREVER / SV (Type 13 terms outside the list).", [
        "DO e1 UNTIL LCE;", "e1:", "NOP;", "DO e2 UNTIL FOREVER;", "e2:", "NOP;",
        "DO e3 UNTIL SV;", "e3:", "NOP;", "DO e4 UNTIL NOT AC;", "e4:", "NOP;"])
    p["c_p5_back"] = body("neighbour: DO <label> UNTIL cond with a backward or self label.", [
        "bk0:", "NOP;", "DO bk0 UNTIL EQ;", "self:", "DO self UNTIL NE;"])
    p["c_p5_pc"] = body("neighbour: DO (PC, n) UNTIL cond.", [
        "DO (PC, 1) UNTIL EQ;", "DO (PC, 8) UNTIL NE;"])
    p["c_p5_pc_max"] = body("neighbour: DO (PC, 0x7FFFFF) UNTIL cond (24-bit bound).", [
        "DO (PC, 0x7FFFFF) UNTIL LT;"])
    p["c_p5_pc_min"] = body("neighbour: DO (PC, -0x800000) UNTIL cond (24-bit bound).", [
        "DO (PC, -8388608) UNTIL GE;"])
    p["c_p5_ext"] = body("neighbour: DO <extern> UNTIL cond (relocation of a Type 13 end).", [
        "DO ret_sync UNTIL EQ;"], externs=("ret_sync",))
    p["c_p2_ext"] = body("neighbour: IF cond JUMP (PC, <extern>), <compute>.", [
        "IF EQ JUMP (PC, ret_sync), R1 = R2 + R3;"], externs=("ret_sync",))
    # ---- negatives: one text per file -------------------------------------------------------
    neg = {
        "x_p1_addr33": ("TR forbids: addr32 above 2^32-1.", "DM(0x100000000)=ASTAT;"),
        "x_p1_addr_neg": ("TR forbids: negative addr32.", "DM(-1)=STKY;"),
        "x_p1_addr_wrap": ("TR forbids: addr32 2^32 + 0xC106.", "DM(0x10000C106)=CURLCNTR;"),
        "x_p1_data33": ("TR forbids: data32 above 2^32-1.", "DM(0x100000000,I3)=LCNTR;"),
        "x_p1_data_neg": ("Type 15 data -1 (mod 2^32 modifier).", "DM(-1,I5)=CURLCNTR;"),
        "x_p1_data_min": ("Type 15 data -2^31 - 1.", "DM(-2147483649,I6)=ASTAT;"),
        "x_p1_i8": ("TR forbids: DM with a DAG2 index.", "DM(0xC106,I8)=ASTAT;"),
        "x_p1_i16": ("no such register I16.", "DM(0xC106,I16)=STKY;"),
        "x_p1_pm_i7": ("TR forbids: PM with a DAG1 index.", "PM(0xC106,I7)=STKY;"),
        "x_p1_cond_abs": ("TR forbids: IF on Type 14.", "IF EQ DM(0xC106)=ASTAT;"),
        "x_p1_cond_i": ("TR forbids: IF on Type 15.", "IF EQ DM(0xC106,I7)=LCNTR;"),
        "x_p1_compute": ("TR forbids: compute on Type 15.", "DM(0xC106,I2)=ASTAT, R1=R2+R3;"),
        "x_p1_postmod": ("TR forbids: DM(Ia, <data32>) postmodify spelling.", "DM(I2,0xC106)=STKY;"),
        "x_p2_rel32": ("TR forbids: reladdr6 +32.", "IF EQ JUMP (PC, 32), R1 = R2 + R3;"),
        "x_p2_rel_m33": ("TR forbids: reladdr6 -33.", "IF NE JUMP (PC, -33), R1 = R2 + R3;"),
        "x_p2_rel_big": ("TR forbids: reladdr6 0x100 with a compute.", "IF LT JUMP (PC, 0x100), F1 = F2 + F3;"),
        "x_p2_shimm": ("TR forbids: immediate shifter op in a compute field.",
                       "IF GE JUMP (PC, 5), R1 = LSHIFT R2 BY 3;"),
        "x_p2_dm": ("TR forbids: data access in a Type 9 compute (Type 10 needs ELSE).",
                    "IF LE JUMP (PC, 5), R1 = DM(I0, M0);"),
        "x_p2_else_true": ("TR forbids: ELSE without a condition.", "JUMP (PC, 5), ELSE R1 = R2 + R3;"),
        "x_p2_badcond": ("no such condition.", "IF FOO JUMP (PC, 5), R1 = R2 + R3;"),
        "x_p2_undef": ("undeclared label.", "IF EQ JUMP (PC, nowhere), R1 = R2 + R3;"),
        "x_p1_dec_2g": ("Type 14 decimal addr32 2^31 (in TR range).", "DM(2147483648)=STKY;"),
        "x_p1_dec_4g": ("Type 15 decimal data32 2^32-1 (in TR range).", "DM(4294967295,I0)=ASTAT;"),
        "x_p3_i8_m0": ("TR forbids: I and M from different DAGs.", "MODIFY (I8, M0);"),
        "x_p3_i0_m8": ("TR forbids: I and M from different DAGs.", "MODIFY (I0, M8);"),
        "x_p3_i16": ("no such register I16.", "MODIFY (I16, M0);"),
        "x_p3_m16": ("no such register M16.", "MODIFY (I0, M16);"),
        "x_p3_swap": ("TR forbids: MODIFY (Mb, Ia).", "MODIFY (M0, I0);"),
        "x_p4_mixdag": ("TR forbids: I and M from different DAGs.", "IF EQ R1 = DM(I0, M8);"),
        "x_p4_dm_i8": ("TR forbids: DM with a DAG2 index.", "IF NE DM(I8, M8) = R1;"),
        "x_p4_r16": ("no such register R16.", "IF LT R16 = DM(I0, M0);"),
        "x_p4_pm_i0": ("TR forbids: PM with a DAG1 index.", "IF GE R1 = PM(I0, M0);"),
        "x_p4_badcond": ("no such condition.", "IF FOO R1 = DM(I0, M0);"),
        "x_p5_undef": ("undeclared label.", "DO nowhere UNTIL EQ;"),
        "x_p5_badcond": ("no such termination condition.", "DO (PC, 1) UNTIL FOO;"),
        "x_p5_pc_big": ("TR forbids: reladdr24 0x800000.", "DO (PC, 0x800000) UNTIL EQ;"),
        "x_p5_pc_small": ("TR forbids: reladdr24 -0x800001.", "DO (PC, -8388609) UNTIL NE;"),
    }
    for name, (desc, text) in neg.items():
        p[name] = body(desc, [text])
    p["x_label_regname"] = body("a label spelled like a register (B0) before a DO.", ["b0:", "NOP;", "DO b0 UNTIL EQ;"])
    p["x_p2_label32"] = body("TR forbids: IF cond JUMP (PC, <label>) at distance +32.",
                             ["IF EQ JUMP (PC, hi32), R1 = R2 + R3;"] + nops(31) + ["hi32:", "NOP;"])
    p["x_p2_label_m33"] = body("TR forbids: IF cond JUMP (PC, <label>) at distance -33.",
                               ["lo33:"] + nops(33) + ["IF NE JUMP (PC, lo33), R1 = R2 + R3;"])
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
