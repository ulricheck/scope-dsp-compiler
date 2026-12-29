"""Write an observed table (lab.studio.t3.v1) from a T3 step's log.jsonl (studio results; untrusted data).

Usage: obs_from_log.py LOG.jsonl OUT.tsv HEADER_LINE...
Each HEADER_LINE becomes a '# ' comment line. Rows: module, tag, hv (the row source up to ';'), inputs (pad order),
got (I7=0/I7=1 per output, ';' between outputs), judged (1 equal to lab::v11, 0 differs, - recorded only).
Only the fields named here are read; every value is formatted as hex, nothing in the log is executed.
"""
import json
import sys

log, out, *head = sys.argv[1:]
lines = ["# " + h for h in head]
lines.append("# columns: module tag hv inputs(pad order) got(I7=0/I7=1 per output, ';' between outputs) "
             "judged(1 equal to lab::v11, 0 differs, - recorded)")
n = 0
for raw in open(log):
    x = json.loads(raw)
    if x.get("kind") != "row":
        continue
    mod, tag, src = str(x["module"]), str(x["tag"]), str(x["source"])
    if any(c in mod + tag for c in "\t\n;/,"):
        raise SystemExit(f"unexpected characters in a row name: {mod!r} {tag!r}")
    ins = ",".join("%08x" % (int(v) & 0xFFFFFFFF) for v in x["inputs"])
    got = ";".join("%08x/%08x" % (int(a) & 0xFFFFFFFF, int(b) & 0xFFFFFFFF) for a, b in x["got"])
    judged = "-" if x.get("want") is None else ("1" if x["ok"] is True else "0")
    lines.append("\t".join([mod, tag, src.split(";")[0].replace("\t", " "), ins, got, judged]))
    n += 1
open(out, "w").write("\n".join(lines) + "\n")
print(n, "rows")
