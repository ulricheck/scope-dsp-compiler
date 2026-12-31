#!/usr/bin/env python3
"""Writes the D-053 contract v0.17 MODE1 asm21k probes (fixtures/v17mode1/*.s), one source line per file.

SHARC Lab original code (2026-12-31). D-053 (include/lab/DOMAIN_V17.md s.1): the three v0.17 forms
`MODE1 = DM(<addr32>)`, `BIT SET MODE1 <data32>` and `BIT CLR MODE1 <data32>`. Each line is
assembled alone by asm21k (build/assemble_v17mode1.sh) as a test reference only. Not kernels; never run.

ROWS: (id, kind, text)
  kind  pos  contract v0.17 forms the domain admits (mask exactly 0x00010000; any address)
        enc  the same two BIT forms with other masks: the encoding must not depend on the mask.
             DOMAIN_V17 s.2 refuses them at execution (unsupported_state), not as an encoding
        ref  the v0.11 MODE1 store `DM(<addr32>) = MODE1` (mode1_store_abs), for reference
        neg  out of scope (DOMAIN_V17 s.1): BIT TGL/TST/XOR MODE1, BIT SET/CLR on MODE2, and MODE1
             loads in Types 15 and 17 and from PM. asm21k's words are recorded as decoder-refusal
             fixtures (the decoder must answer `unsupported` for each of them)
Every text is fed to asm21k verbatim (no adaptation was needed; check_v17mode1.py `probes` would
flag one).
usage: gen_v17mode1.py OUT_DIR      (OUT_DIR is created; it must not exist)
       gen_v17mode1.py --check DIR  (exit 1 unless DIR holds exactly the generated files)
"""
import os
import sys

DATE = "2026-12-31"
ROWS = [
    ("ld_c106", "pos", "MODE1 = DM(0xC106);"),
    ("ld_0", "pos", "MODE1 = DM(0x0);"),
    ("ld_c010", "pos", "MODE1 = DM(0x0000C010);"),
    ("ld_12345678", "pos", "MODE1 = DM(0x12345678);"),
    ("ld_ffffffff", "pos", "MODE1 = DM(0xFFFFFFFF);"),
    ("ld_nospace", "pos", "MODE1=DM(0xC106);"),
    ("set_rnd32", "pos", "BIT SET MODE1 0x00010000;"),
    ("clr_rnd32", "pos", "BIT CLR MODE1 0x00010000;"),
    ("set_rnd32_short", "pos", "BIT SET MODE1 0x10000;"),
    ("clr_rnd32_short", "pos", "BIT CLR MODE1 0x10000;"),
    ("set_0", "enc", "BIT SET MODE1 0x00000000;"),
    ("set_1", "enc", "BIT SET MODE1 0x00000001;"),
    ("set_1000", "enc", "BIT SET MODE1 0x00001000;"),
    ("set_14fc", "enc", "BIT SET MODE1 0x000014FC;"),
    ("set_80000000", "enc", "BIT SET MODE1 0x80000000;"),
    ("set_a5a5a5a5", "enc", "BIT SET MODE1 0xA5A5A5A5;"),
    ("set_ffffffff", "enc", "BIT SET MODE1 0xFFFFFFFF;"),
    ("clr_0", "enc", "BIT CLR MODE1 0x00000000;"),
    ("clr_1", "enc", "BIT CLR MODE1 0x00000001;"),
    ("clr_14fc", "enc", "BIT CLR MODE1 0x000014FC;"),
    ("clr_5a5a5a5a", "enc", "BIT CLR MODE1 0x5A5A5A5A;"),
    ("clr_ffffffff", "enc", "BIT CLR MODE1 0xFFFFFFFF;"),
    ("st_c106", "ref", "DM(0xC106) = MODE1;"),
    ("st_0", "ref", "DM(0x0) = MODE1;"),
    ("st_ffffffff", "ref", "DM(0xFFFFFFFF) = MODE1;"),
    ("neg_tgl", "neg", "BIT TGL MODE1 0x00010000;"),
    ("neg_tst", "neg", "BIT TST MODE1 0x00010000;"),
    ("neg_xor", "neg", "BIT XOR MODE1 0x00010000;"),
    ("neg_set_mode2", "neg", "BIT SET MODE2 0x00010000;"),
    ("neg_clr_mode2", "neg", "BIT CLR MODE2 0x00010000;"),
    ("neg_ld_t15", "neg", "MODE1 = DM(0xC106, I7);"),
    ("neg_ld_t17", "neg", "MODE1 = 0x00010000;"),
    ("neg_ld_pm", "neg", "MODE1 = PM(0xC106);"),
]


def body(rid, kind, text):
    out = ["/* SHARC Lab g21k lane, original synthetic D-053 MODE1 probe (%s)." % DATE,
           " * %s %s. Not a kernel; never run. */" % (kind, rid), ".SEGMENT /PM seg_sync;",
           ".GLOBAL sync;", "sync:", "        " + text, ".ENDSEG;"]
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
