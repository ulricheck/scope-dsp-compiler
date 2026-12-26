#!/usr/bin/env python3
"""Turn the field columns of decoder/cases_v2.tsv `ok` rows into g21k assembly text.
SHARC Lab original (2026-12-26). Comparison aid only: the output is assembled by g21k in
a scratch directory and compared with the row's word; nothing flows back to the lanes.
usage: lane_rows_asm.py CASES_V2.tsv OUT.asm"""
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8"), delimiter="\t"))
lines = ["! generated from %s ok rows: one instruction per row, row word in the trailing comment" % sys.argv[1],
         ".SEGMENT/PM seg_pmco;"]
for r in rows:
    if r["status"] != "ok":
        continue
    op = r["op"]
    if op == "mul_f32":
        t = "F%s = F%s * F%s;" % (r["rn"], r["rx"], r["ry"])
    elif op == "mul_ssfr":
        t = "R%s = R%s * R%s (SSFR);" % (r["rn"], r["rx"], r["ry"])
    elif op == "dm_load":
        t = "R%s = DM(0x%s, I%s);" % (r["rn"], r["imm"], r["ireg"])
    elif op == "dm_store":
        t = "DM(0x%s, I%s) = R%s;" % (r["imm"], r["ireg"], r["rn"])
    elif op == "jump":
        t = "JUMP 0x%s%s;" % (r["imm"], " (DB)" if r["delayed"] == "1" else "")
    else:
        raise SystemExit("unknown op " + op)
    lines.append("%-40s ! %s" % (t, r["word"]))
lines.append(".ENDSEG;")
open(sys.argv[2], "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
