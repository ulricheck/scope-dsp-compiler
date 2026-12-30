#!/usr/bin/env python3
"""Writes the D-051 SZ / NOT SZ asm21k probes (fixtures/v16sz/*.s), one source line per file.

SHARC Lab original code (2026-12-30). D-051 (include/lab/DOMAIN_V16.md s.2): lab-asm's words for
IF SZ and IF NOT SZ must equal asm21k's for at least one form of each condition field. The input
lines are the `text` column of the assembler lane's assembler/V16_SZ_WORDS.tsv (its `word` column
was not read before these words were produced). Each line is assembled alone by asm21k
(build/assemble_v16sz.sh) as a test reference only. Not kernels; never run.

ROWS: (id, kind, text, asm_text)
  kind  pos  the 26 positive rows of the assembler table (same id, same text)
        neg  the 2 negative rows of the assembler table (the contract refuses them; asm21k's
             behaviour is recorded as data)
        nbr  g21k-lane control rows: IF EQ / IF NE twins of some positive rows (not in the table)
  text      the line as given; asm_text the line written into the probe. They are equal on every
            row: asm21k's dialect needed no adaptation (an adaptation would make them differ, and
            check_v16sz.py `probes` requires every difference to be listed in ADAPTED).
usage: gen_v16sz.py OUT_DIR      (OUT_DIR is created; it must not exist)
       gen_v16sz.py --check DIR  (exit 1 unless DIR holds exactly the generated files)
"""
import os
import sys

DATE = "2026-12-30"
ROWS = [
    ("t2_alu_sz", "pos", "IF SZ R5 = PASS R6;"),
    ("t2_alu_nsz", "pos", "IF NOT SZ R5 = PASS R6;"),
    ("t2_sh_sz", "pos", "IF SZ R5 = LSHIFT R6 BY R7;"),
    ("t2_sh_nsz", "pos", "IF NOT SZ R5 = LSHIFT R6 BY R7;"),
    ("t6_sz", "pos", "IF SZ R5 = LSHIFT R6 BY 3;"),
    ("t6_nsz", "pos", "IF NOT SZ R3 = FEXT R1 BY 8:4;"),
    ("t8_jump_sz", "pos", "IF SZ JUMP 0x9010;"),
    ("t8_jump_nsz", "pos", "IF NOT SZ JUMP 0x9010;"),
    ("t8_call_sz", "pos", "IF SZ CALL 0x9100 (DB);"),
    ("t8_call_nsz", "pos", "IF NOT SZ CALL 0x9100;"),
    ("t8pc_jump_sz", "pos", "IF SZ JUMP (PC, 4);"),
    ("t8pc_jump_nsz", "pos", "IF NOT SZ JUMP (PC, 4);"),
    ("t8pc_call_sz", "pos", "IF SZ CALL (PC, 0x10);"),
    ("t8pc_call_nsz", "pos", "IF NOT SZ CALL (PC, 0x10) (DB);"),
    ("t11_rts_sz", "pos", "IF SZ RTS;"),
    ("t11_rts_nsz", "pos", "IF NOT SZ RTS (DB);"),
    ("t11_else_sz", "pos", "IF SZ RTS, ELSE R0 = LSHIFT R1 BY R15;"),
    ("t11_else_nsz", "pos", "IF NOT SZ RTS, ELSE R5 = PASS R6;"),
    ("t9_b1_sz", "pos", "IF SZ JUMP (PC, 5), R1 = R2 + R3;"),
    ("t9_b1_nsz", "pos", "IF NOT SZ JUMP (PC, -3), R5 = LSHIFT R6 BY R7;"),
    ("t9_else_sz", "pos", "IF SZ JUMP (PC, 4), ELSE R12 = BSET R13 BY R14;"),
    ("t9_else_nsz", "pos", "IF NOT SZ CALL (PC, 3), ELSE R1 = R2 - R3;"),
    ("t3_load_sz", "pos", "IF SZ R1 = DM(I1, M2);"),
    ("t3_load_nsz", "pos", "IF NOT SZ R1 = DM(I1, M2);"),
    ("t3_store_sz", "pos", "IF SZ DM(I1, M2) = R3;"),
    ("t3_store_nsz", "pos", "IF NOT SZ DM(I7, M0) = R15;"),
    ("neg_do_until_sz", "neg", "DO end1 UNTIL SZ;"),
    ("neg_sv", "neg", "IF SV R5 = PASS R6;"),
    ("nbr_t2_alu_eq", "nbr", "IF EQ R5 = PASS R6;"),
    ("nbr_t2_alu_ne", "nbr", "IF NE R5 = PASS R6;"),
    ("nbr_t6_eq", "nbr", "IF EQ R5 = LSHIFT R6 BY 3;"),
    ("nbr_t8_jump_eq", "nbr", "IF EQ JUMP 0x9010;"),
    ("nbr_t8_jump_ne", "nbr", "IF NE JUMP 0x9010;"),
    ("nbr_t8pc_call_ne", "nbr", "IF NE CALL (PC, 0x10) (DB);"),
    ("nbr_t11_rts_eq", "nbr", "IF EQ RTS;"),
    ("nbr_t11_else_ne", "nbr", "IF NE RTS, ELSE R5 = PASS R6;"),
    ("nbr_t9_b1_ne", "nbr", "IF NE JUMP (PC, -3), R5 = LSHIFT R6 BY R7;"),
    ("nbr_t3_load_eq", "nbr", "IF EQ R1 = DM(I1, M2);"),
    ("nbr_t3_store_ne", "nbr", "IF NE DM(I7, M0) = R15;"),
    ("nbr_sv_not", "nbr", "IF NOT SV R5 = PASS R6;"),
]
ADAPTED = {}  # id -> asm21k-dialect text, with the reason in REPORT.md; empty: no row needed one


def asm_text(rid, text):
    return ADAPTED.get(rid, text)


def body(rid, kind, text):
    out = ["/* SHARC Lab g21k lane, original synthetic D-051 SZ / NOT SZ probe (%s)." % DATE,
           " * %s %s. Not a kernel; never run. */" % (kind, rid), ".SEGMENT /PM seg_sync;",
           ".GLOBAL sync;", "sync:", "        " + asm_text(rid, text), ".ENDSEG;"]
    return "\n".join(out) + "\n"


def probes():
    return {rid: body(rid, kind, text) for rid, kind, text in ROWS}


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
