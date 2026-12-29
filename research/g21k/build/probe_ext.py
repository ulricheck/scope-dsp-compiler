#!/usr/bin/env python3
"""D-040 probe-ext (include/lab/PROBE-EXT.md, forms P1-P5): TR-only field decode of the asm21k
words, the lane's TR word for each text, and the departures table.

SHARC Lab original code (2026-12-29). It reads only the lab tables written by reloc_table.sh /
reloc_coff.py (probe_ext_{status,words,linked}.tsv) and the probe sources (fixtures/probe_ext),
and decodes every word with the bit positions of the ADSP-21065L Technical Reference (TR,
pdftotext -layout of the manuals.sha256 copy):
  Type 3  (A-33):  010 | U 44 | I 43:41 | M 40:38 | COND 37:33 | G 32 | D 31 | UREG 30:23 | COMPUTE 22:0
  Type 7  (A-42):  000 00100 | 39 - | G 38 | COND 37:33 | I 32:30 | M 29:27 | 26:23 - | COMPUTE 22:0
  Type 8  (A-46):  000 0011x | B 39 | A 38 | COND 37:33 | 32:27 - | J 26 | 25 - | CI 24 | RELADDR/ADDR 23:0
  Type 9  (A-48..A-51, PC-relative):
                   000 01001 | B 39 | A 38 | COND 37:33 | RELADDR 32:27 | J 26 | E 25 | CI 24 | 23 - | COMPUTE 22:0
  Type 13 (A-60):  000 01110 | 39:38 - | TERM 37:33 | 32:24 - | RELADDR 23:0
  Type 14 (A-63):  000 100 | G 41 | D 40 | UREG 39:32 | ADDR 31:0
  Type 15 (A-65):  101 | G 44 | I 43:41 | D 40 | UREG 39:32 | DATA 31:0
  Type 19 (A-73):  000 10110 | BR 39 | G 38 | 37:35 - | I 34:32 | DATA 31:0
  Table A-5 (G 0 = DAG1/DM; U 1 = postmodify; D 0 read / 1 write as since v0.9), Table A-9
  (UREG = group 7:4, register 3:0), UM Table 3-4 (COND / TERM codes).
`rsv` is every bit no field of the type covers (TR blank); it must be 0.

The TR word of each text comes from build/tr_check.py (the lane's TR-only encoder, same-DAG
rule and v0.10 shifter rules on), at the ld21k-linked address, with the G4 stub values
(fixtures/reloc/link: _out0 = 0xC010 data, ret_sync = 0x8192 PM) for the externs and the
linked addresses of the source labels. A rejected source has no word; its TR verdict is taken
from the text of the line a21000 names.

usage: probe_ext.py WORDS.tsv LINKED.tsv STATUS.tsv SRC_DIR FIELDS.tsv DEPARTURES.tsv
FIELDS.tsv (one row per word): source index form text word linked type cond g d u i m ureg
  ureg_name imm reladdr compute flags rsv tr_word tr_status agree
  form p1..p5 (PROBE-EXT form files), nbr (neighbour), neg (negative); NOP fillers are type NOP;
  cond = COND/TERM name (UM Table 3-4); reladdr signed decimal of the linked word; flags =
  B A J E CI (Type 8/9) or BR (Type 19) set bits, '-' otherwise.
DEPARTURES.tsv (one row per nbr/neg text and per form row whose word is not the TR word):
  source line text asm21k word tr_word tr_status class
  asm21k ok | reject: <message> | hang | link-fail: <message>
  class agree | agree-reject | ACCEPTED-TR-EXCLUDES | ACCEPTED-UNDEFINED | VALUE-DIFFERS |
        REJECTED-TR-VALID | LINK-FAIL | HANG | tr-uncovered
"""
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tr_check  # noqa: E402

DATA_STUB = {"_out0": 0xC010}
PM_STUB = {"RET_SYNC": 0x8192}
FIELD_COLS = ("source index form text word linked type cond g d u i m ureg ureg_name imm reladdr "
              "compute flags rsv tr_word tr_status agree").split()
DEP_COLS = "source line text asm21k word tr_word tr_status class".split()
CNAME = {}
for _k, _v in tr_check.COND.items():
    CNAME.setdefault(_v, _k)  # first spelling: 15 LCE, 31 TRUE
CNAME[15] = "LCE"
A9 = {g: {r: "%s%d" % (p, r) for r in range(16)} for g, p in enumerate("RIMLB")}
A9[6] = {0: "FADDR", 1: "DADDR", 3: "PC", 4: "PCSTK", 5: "PCSTKP", 6: "LADDR", 7: "CURLCNTR", 8: "LCNTR"}
A9[7] = {0: "USTAT1", 1: "USTAT2", 9: "IRPTL", 10: "MODE2", 11: "MODE1", 12: "ASTAT", 13: "IMASK",
         14: "STKY", 15: "IMASKP"}


def bits(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


def sx(v, n):
    return v - (1 << n) if v >> (n - 1) else v


def mask(*spans):
    m = 0
    for hi, lo in spans:
        m |= ((1 << (hi - lo + 1)) - 1) << lo
    return m


# type -> (opcode test, covered bit spans incl. the opcode)
LAYOUT = {
    "T3": (lambda w: bits(w, 47, 45) == 0b010, ((47, 0),)),
    "T7": (lambda w: bits(w, 47, 40) == 0x04, ((47, 40), (38, 27), (22, 0))),
    "T8": (lambda w: bits(w, 47, 41) == 0x03, ((47, 33), (26, 26), (24, 0))),
    "T9": (lambda w: bits(w, 47, 40) == 0x09, ((47, 24), (22, 0))),
    "T13": (lambda w: bits(w, 47, 40) == 0x0E, ((47, 40), (37, 33), (23, 0))),
    "T14": (lambda w: bits(w, 47, 42) == 0b000100, ((47, 0),)),
    "T15": (lambda w: bits(w, 47, 45) == 0b101, ((47, 0),)),
    "T19": (lambda w: bits(w, 47, 40) == 0x16, ((47, 38), (34, 0))),
}


def decode(w):
    d = dict(type="other", cond="-", g="-", d="-", u="-", i="-", m="-", ureg="-", ureg_name="-", imm="-",
             reladdr="-", compute="-", flags="-", rsv="-")
    if w == 0:
        d["type"] = "NOP"
        return d
    for t, (test, spans) in LAYOUT.items():
        if test(w):
            break
    else:
        return d
    d["type"] = t
    d["rsv"] = "%012x" % (w & ~mask(*spans) & ((1 << 48) - 1))

    def ur(u):
        d["ureg"], d["ureg_name"] = "%02x" % u, A9.get(u >> 4, {}).get(u & 0xF, "-")

    def gd(g, dd):
        d["g"] = "pm" if g else "dm"
        if dd is not None:
            d["d"] = "write" if dd else "read"

    def fl(**kw):
        s = [k for k, v in kw.items() if v]
        d["flags"] = ",".join(s) if s else "-"

    if t == "T3":
        d["u"], d["i"], d["m"], d["cond"] = str(bits(w, 44, 44)), str(bits(w, 43, 41)), str(bits(w, 40, 38)), CNAME[bits(w, 37, 33)]
        gd(bits(w, 32, 32), bits(w, 31, 31))
        ur(bits(w, 30, 23))
        d["compute"] = "%06x" % bits(w, 22, 0)
    elif t == "T7":
        gd(bits(w, 38, 38), None)
        d["cond"], d["i"], d["m"], d["compute"] = CNAME[bits(w, 37, 33)], str(bits(w, 32, 30)), str(bits(w, 29, 27)), "%06x" % bits(w, 22, 0)
    elif t == "T8":
        d["cond"], d["reladdr"] = CNAME[bits(w, 37, 33)], str(sx(bits(w, 23, 0), 24))
        fl(B=bits(w, 39, 39), A=bits(w, 38, 38), J=bits(w, 26, 26), CI=bits(w, 24, 24), REL=bits(w, 40, 40))
    elif t == "T9":
        d["cond"], d["reladdr"], d["compute"] = CNAME[bits(w, 37, 33)], str(sx(bits(w, 32, 27), 6)), "%06x" % bits(w, 22, 0)
        fl(B=bits(w, 39, 39), A=bits(w, 38, 38), J=bits(w, 26, 26), E=bits(w, 25, 25), CI=bits(w, 24, 24))
    elif t == "T13":
        d["cond"], d["reladdr"] = CNAME[bits(w, 37, 33)], str(sx(bits(w, 23, 0), 24))
    elif t == "T14":
        gd(bits(w, 41, 41), bits(w, 40, 40))
        ur(bits(w, 39, 32))
        d["imm"] = "%08x" % bits(w, 31, 0)
    elif t == "T15":
        gd(bits(w, 44, 44), bits(w, 40, 40))
        d["i"] = str(bits(w, 43, 41))
        ur(bits(w, 39, 32))
        d["imm"] = "%08x" % bits(w, 31, 0)
    elif t == "T19":
        gd(bits(w, 38, 38), None)
        d["i"], d["imm"] = str(bits(w, 34, 32)), "%08x" % bits(w, 31, 0)
        fl(BR=bits(w, 39, 39))
    return d


def form(src):
    return src[:2] if re.match(r"p[1-5]_", src) else ("nbr" if src.startswith("c_") else "neg")


def substitute(text):
    """The text as linked, spelled for tr_check.py: extern data symbols as their stub value
    (+ addend), a decimal Type 14 address in hex, a hex DO (PC, n) offset in decimal."""
    t = re.sub(r"\b(_out0)\s*(?:\+\s*(\d+))?",
               lambda m: "0x%X" % (DATA_STUB[m.group(1)] + int(m.group(2) or "0")), text)
    t = re.sub(r"(?i)\b(DM|PM)\(\s*(\d+)\s*\)", lambda m: "%s(0x%X)" % (m.group(1), int(m.group(2))), t)
    return re.sub(r"(?i)(DO\s*\(\s*PC\s*,\s*)(-?0x[0-9a-f]+)", lambda m: m.group(1) + str(int(m.group(2), 0)), t)


def type7(t):
    """TR A-42 Type 7, `IF COND compute, MODIFY (Ia, Mb);` (each part optional), which
    tr_check.py does not parse with a COND or a compute: 000 00100 G(38) COND I(32:30) M(29:27)
    COMPUTE. None if the text is not of that shape."""
    m = re.fullmatch(r"(.*?)MODIFY\(I(\d+),M(\d+)\)", t)
    if not m:
        return None
    head, cond = m.group(1), 31
    if head.startswith("IF"):
        head = head[2:]
        k = next((k for k in sorted(tr_check.COND, key=len, reverse=True) if head.startswith(k)), None)
        if k is None:
            raise tr_check.Uncovered("condition")
        cond, head = tr_check.COND[k], head[len(k):]
    if head and not head.endswith(","):
        return None
    comp = tr_check.compute(head[:-1]) if head else 0
    g, i, mm = tr_check.dag(int(m.group(2)), int(m.group(3)))
    return (0x04 << 40) | (g << 38) | (cond << 33) | (i << 30) | (mm << 27) | comp


def tr_word(text, addr, labels):
    """(TR word or None, status) for a text; the checks tr_check.py lacks for these forms:
    a negative Type 14 address (TR A-63: 0..2^32-1), the 24-bit DO (PC, n) range (TR A-60),
    a label the source neither defines nor declares (no TR word: not an assembly-time value),
    and an IF on a type without a COND field (tr_check.py builds `IF EQ DM(<addr32>) = ureg` as
    a Type 14 word and ignores the IF; fixed here, not there, so older tables stay unchanged)."""
    tr_check.SAME_DAG_RULE, tr_check.V10 = True, True
    t = text.upper().replace(" ", "").rstrip(";")
    if re.fullmatch(r"(?:\w+=)?(?:DM|PM)\(-[^,]*\)(?:=\w+)?", t):
        return None, "not-in-tr: negative <addr32> (TR A-63)"
    m = re.fullmatch(r"DO\(PC,(-?\d+)\)UNTIL\w+", t)
    if m and not -(1 << 23) <= int(m.group(1)) < (1 << 23):
        return None, "not-in-tr: RELADDR outside signed 24-bit range (TR A-60)"
    try:
        try:
            w = tr_check.build(text, addr, labels)
            if t.startswith("IF") and decode(w)["type"] in ("T14", "T15", "T19"):
                return None, "not-in-tr: %s has no COND field (TR A-63/A-65/A-73)" % decode(w)["type"]
            return w, "word"
        except tr_check.Uncovered as e:
            if str(e).startswith("unknown label"):
                return None, "undefined: %s (neither defined nor .EXTERN in the probe)" % str(e)[14:]
            w = type7(t)
            if w is None:
                raise
            return w, "word"
    except tr_check.NotInTR as e:
        return None, "not-in-tr: %s" % e
    except tr_check.Uncovered as e:
        return None, "uncovered: %s" % e


def load(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def src_lines(srcdir, src):
    with open(os.path.join(srcdir, src + ".s"), encoding="utf-8") as f:
        return f.read().split("\n")


def instr_lines(srcdir, src):
    """The instruction lines of a probe, in order (after the header comment; no directives,
    no label lines). The k-th one is word index k (one PM section per probe). The words-table
    `line` column counts .is lines and is not used for this."""
    lines = src_lines(srcdir, src)
    body = lines[next(n for n, t in enumerate(lines) if t.rstrip().endswith("*/")) + 1:]
    return [t.strip() for t in body if t.strip() and not t.strip().startswith(".")]


def labels_of(srcdir, src, rows, addr):
    """label (upper case) -> linked address of the next instruction; plus the PM stub."""
    out, pending, k = dict(PM_STUB), [], 0
    for t in instr_lines(srcdir, src):
        if re.fullmatch(r"[A-Za-z_]\w*:", t):
            pending.append(t[:-1].upper())
            continue
        for p in pending:
            out[p] = addr[str(k)]
        pending, k = [], k + 1
    if k != len(rows):
        raise SystemExit("%s: %d instruction lines, %d words" % (src, k, len(rows)))
    return out


def main(argv):
    if len(argv) != 6:
        sys.stderr.write(__doc__)
        return 2
    words, linked, status = load(argv[0]), load(argv[1]), load(argv[2])
    srcdir = argv[3]
    lk = {(r["source"], r["index"]): r for r in linked}
    by_src = {}
    for r in words:
        by_src.setdefault(r["source"], []).append(r)
    fields, deps = [], []
    for st in status:
        src = st["source"]
        rows = by_src.get(src, [])
        fm = form(src)
        if st["status"] != "ok":
            m = re.search(r"line (\d+):", st["message"])
            n = int(m.group(1)) if m else 0
            cand = [t for t in instr_lines(srcdir, src) if not t.endswith(":") and t.upper() != "NOP;"]
            if len(cand) != 1:
                raise SystemExit("%s: a rejected probe needs exactly one non-NOP text" % src)
            text = cand[0]
            tw, ts = tr_word(substitute(text), 0x9000, {})
            cls = "HANG" if st["status"] == "hang" else ("REJECTED-TR-VALID" if tw is not None else "agree-reject")
            deps.append(dict(source=src, line=str(n), text=text,
                             asm21k=("hang" if st["status"] == "hang" else "reject: " + st["message"]),
                             word="-", tr_word="-" if tw is None else "%012x" % tw, tr_status=ts, **{"class": cls}))
            continue
        addr = {r["index"]: int(lk[(src, r["index"])]["address"], 16) if (src, r["index"]) in lk
                else 0x9000 + int(r["index"]) for r in rows}
        labels = labels_of(srcdir, src, rows, addr)
        for r in rows:
            lrow = lk.get((src, r["index"]))
            lw = lrow["word"] if lrow else "-"
            w = int(lw if lrow else r["word"], 16)
            row = dict(source=src, index=r["index"], form=fm, text=r["text"], word=r["word"], linked=lw)
            row.update(decode(w))
            if row["type"] == "NOP" and r["text"].strip().upper() == "NOP;":
                row.update(tr_word="-", tr_status="filler", agree="-")
                fields.append(row)
                continue
            tw, ts = tr_word(substitute(r["text"]), addr[r["index"]], labels)
            row.update(tr_word="-" if tw is None else "%012x" % tw, tr_status=ts,
                       agree="-" if tw is None else ("agree" if tw == w else "DISAGREE"))
            fields.append(row)
            if fm in ("nbr", "neg") or row["agree"] != "agree":
                if st["link"] != "ok":
                    a, cls = "link-fail: " + st["link"][6:], "LINK-FAIL"
                elif tw is None:
                    a = "ok"
                    cls = ("ACCEPTED-TR-EXCLUDES" if ts.startswith("not-in-tr") else
                           "ACCEPTED-UNDEFINED" if ts.startswith("undefined") else "tr-uncovered")
                else:
                    a, cls = "ok", "agree" if tw == w else "VALUE-DIFFERS"
                deps.append(dict(source=src, line=r["line"], text=r["text"], asm21k=a, word=lw if lrow else r["word"],
                                 tr_word=row["tr_word"], tr_status=ts, **{"class": cls}))
    with open(argv[4], "w", encoding="utf-8", newline="") as f:
        f.write("\t".join(FIELD_COLS) + "\n")
        for row in fields:
            f.write("\t".join(row[c] for c in FIELD_COLS) + "\n")
    with open(argv[5], "w", encoding="utf-8", newline="") as f:
        f.write("\t".join(DEP_COLS) + "\n")
        for row in deps:
            f.write("\t".join(row[c].replace("\t", " ") for c in DEP_COLS) + "\n")
    n = {}
    for row in fields:
        if row["form"].startswith("p"):
            n[row["agree"]] = n.get(row["agree"], 0) + 1
    c = {}
    for row in deps:
        c[row["class"]] = c.get(row["class"], 0) + 1
    sys.stderr.write("probe_ext: %d words (form rows: %s); departures table: %s\n" % (
        len(fields), ", ".join("%s %d" % kv for kv in sorted(n.items())),
        ", ".join("%s %d" % kv for kv in sorted(c.items()))))
    return 1 if n.get("DISAGREE") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
