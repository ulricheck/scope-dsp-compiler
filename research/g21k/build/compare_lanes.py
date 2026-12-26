#!/usr/bin/env python3
"""Compare g21k a21000 words with the lab's G1/G2/G3 fixtures (read-only).
SHARC Lab original (2026-12-26). Reads lane TSVs; never writes outside stdout.
usage: compare_lanes.py ASM_WORDS.tsv LINKED.tsv REPO_ROOT [CASES_V2.tsv LANE_WORDS.tsv]
  CASES_V2/LANE_WORDS: a cases_v2.tsv snapshot and the g21k words of the text generated from
  its ok rows by lane_rows_asm.py (rows in file order).
Agreement means "consistent with ADI's historical assembler", not hardware truth."""
import csv, os, re, sys

def rows(p):
    return list(csv.DictReader(open(p, encoding="utf-8"), delimiter="\t"))

def norm(t):
    return t.upper().replace(" ", "").rstrip(";")

asm, linked, root = sys.argv[1:4]
v2 = sys.argv[4:6]
A = rows(asm)
by_word = {}
by_text = {}
for r in A:
    by_word.setdefault(r["word"], []).append(r)
    by_text.setdefault(norm(r["text"]), r)
L = rows(linked)
tot = {}
def out(*f):
    print("\t".join(str(x) for x in f))
def tally(k):
    tot[k] = tot.get(k, 0) + 1

print("fixture\tkey\tlane_word\tasm_word\tverdict\tdetail")
lane_words = rows(v2[1]) if v2 else []
for name in ("decoder/cases.tsv", "integration/review_cases.tsv", "decoder/cases_v2.tsv"):
    p = os.path.join(root, name)
    if name == "decoder/cases_v2.tsv" and v2:
        p, name = v2[0], os.path.basename(v2[0])
    lw = iter(lane_words)
    if not os.path.exists(p):
        out(name, "-", "-", "-", "absent", "file not present at this commit")
        continue
    for r in rows(p):
        w = r["word"]
        if r["status"] == "ok" and r.get("dst", "---") != "---" and "op" not in r:
            text = "F%s=F%s*F%s" % (r["dst"], r["lhs"], r["rhs"])
            a = by_text.get(text)
            if not a:
                out(name, text, w, "-", "no-asm-row", ""); tally("no-asm-row"); continue
            v = "agree" if a["word"] == w else "DISAGREE"
            first = "" if v == "agree" else "first differing nibble %d" % next(i for i in range(12) if a["word"][i] != w[i])
            out(name, text, w, a["word"], v, first); tally(v)
        elif r["status"] == "ok" and lane_words and "op" in r:
            a = next(lw)
            v = "agree" if a["word"] == w else "DISAGREE"
            out(name, "%s: %s" % (r["op"], a["text"]), w, a["word"], v, ""); tally(v)
        elif r["status"] == "ok":
            out(name, w, w, "-", "uncovered", "op=%s" % r.get("op")); tally("uncovered")
        else:
            hits = by_word.get(w, [])
            if hits:
                h = hits[0]
                out(name, w, w, w, "valid-other-instruction", "%s:%s %s" % (h["source"], h["line"], h["text"])); tally("neg-is-valid-g21k-instruction")
            else:
                out(name, w, w, "-", "not-emitted", "g21k fixtures never emit this word (%s)" % r["status"]); tally("neg-not-emitted")
gain = os.path.join(root, "integration/kernels/gain.tsv")
G = rows(gain)
gl = [r for r in L if r["source"] == "f09_gain.asm"]
for g, a in zip(G, gl):
    v = "agree" if (g["word"] == a["word"] and int(g["pm_addr"], 16) == int(a["pm_addr"], 16)) else "DISAGREE"
    out("integration/kernels/gain.tsv", "PM 0x%s %s" % (g["pm_addr"], g["source"]), g["word"], a["word"], v, a["text"]); tally(v)
sys.stderr.write(" ".join("%s=%d" % kv for kv in sorted(tot.items())) + "\n")
