#!/usr/bin/env python3
"""Checks of the G4 relocation reference tables (fixtures/reloc_g4_*.tsv, D-031).

SHARC Lab original code (2026-12-28).
usage: check_reloc.py ROOT {fixture|consistency|findings|reader|kmod-fixture|kmod-consistency|kmod-findings}

The kmod-* modes run fixture / consistency on fixtures/reloc_kmod_*.tsv, the asm21k tables of
the sharc-kc --module outputs experimental/llvm-sharc/expected/module/*.s (build/
assemble_kmod.sh, stub fixtures/reloc_kmod_link), and kmod-findings checks them against
MODULE-PACKAGING.md s.2/s.6: every source assembles (0 warnings) and links; one section
seg_sync; the single C_EXT defined symbol (entry) at 0; the undefined symbols are exactly the
.EXTERN names of the source and only ret_sync/input<i>/_out<j>/_priv; extern relocations are
type 3 (data) or type 2 (JUMP ret_sync), with addends inside the s.6 signed ranges; internal
relocations are type 6 ((PC, lbl), DO ends) or type 2 (absolute JUMP) against local labels;
every relocation link_check agree.

fixture      if LAB_G21K_BUILD names a route-2 g21k build and the local image
             sharc-lab-g21k-multilib:1 exists (no pull), rerun build/assemble_reloc.sh
             into a temporary directory and require every committed table to be
             byte-identical with the reader output; otherwise (toolchain not available)
             run the consistency check and say so
consistency  the tables agree with each other and with fixtures/reloc/*.s: one status row
             per source, contiguous word indexes, the reloc column of reloc_g4_words.tsv =
             the rows of reloc_g4_relocs.tsv, field/field_s/addend recomputed from the word,
             linked_field and link_check recomputed from reloc_g4_linked.tsv and
             reloc_g4_symbols.tsv, unrelocated words unchanged by the link
findings     the asm21k behaviour reported in REPORT.md "G4 relocation reference":
             relocation type per instruction form, the symbol named, field = value of the
             written expression (modulo the field width; one saturating row), the
             rejected spellings, the silently unrelocated forms, unused externs absent,
             object-wide word numbering, ld21k model = link_check agree everywhere
reader       build/reloc_coff.py read_coff on synthetic COFF bytes built from the committed
             tables (both spaces, a string-table name): sections, words, relocations and
             symbols read back unchanged
Exit 0 on success, 1 with a message naming the first failing row.
"""
import csv
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

TABLES = ("status", "words", "relocs", "symbols", "linked")
REJECTED = {"x02_sym_sum_ext": "Cannot add two symbols",
            "x03_sym_scaled": "Cannot multiply a symbol",
            "x07_postmod_sym": "Relative displacement must be a constant",
            "x18_cond_move": "Relative displacement must be a constant"}
LINK_FAIL = {"x06_undeclared": "Undefined symbols encountered"}
# (source, text) -> object word: forms with a symbol operand that get NO relocation entry
SILENT = {
    ("x01_sym_diff_ext", "R0 = DM(_priv - input0);"): "100000000000",   # extern difference -> 0
    ("x08_shift_sym", "R0 = LSHIFT R1 BY _priv;"): "023e00000001",      # extern as data8 -> 1
    ("x10_lcntr_sym", "LCNTR = _priv, DO lend UNTIL LCE;"): None,       # count field 0 (end relocated)
    ("x13_label_diff", "R0 = lab_b - lab_a;"): "0f0000000001",          # label difference = constant
    ("x19_fwd_label_diff", "R0 = lab_d - lab_c;"): "0f0000000000",      # forward labels: 0, not 1
    ("x14_type9_pcrel", "IF EQ JUMP (PC, t9l), R0 = R0 + R1;"): "090010001001",  # RELADDR 2, resolved
    ("x15_type9_ext", "IF EQ JUMP (PC, ret_sync), R0 = R0 + R1;"): "090000001001",  # extern -> RELADDR 0
}
SATURATED = {("r06_wrap", "R3 = DM(_priv + 0x100000000);")}  # 2^32 -> 0xFFFFFFFF, not 0
FIELD_W = {"2": 24, "6": 24, "3": 32, "4": 32}
FIELD_LSB = {"2": 0, "6": 0, "3": 0, "4": 8}


class Fail(Exception):
    pass


STUB_G4 = {"ret_sync": 0x8192, "ext_fn": 0x8193, "_priv": 0xC018}
STUB_G4.update({"input%d" % i: 0xC000 + 2 * i for i in range(8)})
STUB_G4.update({"_out%d" % j: 0xC010 + 2 * j for j in range(4)})
STUB_KMOD = {"ret_sync": 0x8192, "_priv": 0xC020}  # fixtures/reloc_kmod_link/kmod_stub.asm
STUB_KMOD.update({"input%d" % i: 0xC000 + 2 * i for i in range(8)})
STUB_KMOD.update({"_out%d" % j: 0xC010 + 2 * j for j in range(8)})
SETS = {"g4": dict(prefix="reloc_g4", src="research/g21k/fixtures/reloc", stub=STUB_G4,
                   driver="assemble_reloc.sh"),
        "kmod": dict(prefix="reloc_kmod", src="experimental/llvm-sharc/expected/module", stub=STUB_KMOD,
                     driver="assemble_kmod.sh")}
CFG = SETS["g4"]


def load(fix, name):
    with open(os.path.join(fix, "%s_%s.tsv" % (CFG["prefix"], name)), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def sources(root):
    d = os.path.join(root, CFG["src"])
    return sorted(f[:-2] for f in os.listdir(d) if f.endswith(".s"))


def sx(v, w):
    v &= (1 << w) - 1
    return v - (1 << w) if v >> (w - 1) else v


def consistency(root):
    fix = os.path.join(root, "research/g21k/fixtures")
    t = {n: load(fix, n) for n in TABLES}
    st = t["status"]
    if [r["source"] for r in st] != sources(root):
        raise Fail("status sources != fixtures/reloc/*.s")
    ok = {r["source"] for r in st if r["status"] == "ok"}
    linked_src = {r["source"] for r in st if r["link"] == "ok"}
    for r in st:
        if r["status"] != "ok" and r["link"] != "-":
            raise Fail("%s: not assembled but link %s" % (r["source"], r["link"]))
    words = {}
    last = None
    for r in t["words"]:
        if r["source"] not in ok:
            raise Fail("words row for non-ok source %s" % r["source"])
        key = (r["source"], r["section"])
        if key != last:
            if key in words:
                raise Fail("%s/%s not contiguous" % key)
            words[key], last = [], key
        if int(r["index"]) != len(words[key]):
            raise Fail("%s/%s index %s out of order" % (key + (r["index"],)))
        hexw = 12 if r["space"] == "pm" else 10
        if not re.fullmatch("[0-9a-f]{%d}" % hexw, r["word"]):
            raise Fail("%s/%s %s: bad word %s" % (key + (r["index"], r["word"])))
        words[key].append(r)
    if {k[0] for k in words} != ok:
        raise Fail("ok sources without words: %s" % sorted(ok - {k[0] for k in words}))
    rel = {}
    for r in t["relocs"]:
        key = (r["source"], r["section"], int(r["index"]))
        if key in rel:
            raise Fail("two relocs on %s" % (key,))
        rel[key] = r
    for key, rows in words.items():
        for w in rows:
            k3 = key + (int(w["index"]),)
            if (w["reloc"] == "-") != (k3 not in rel) or (k3 in rel and rel[k3]["r_type"] != w["reloc"]):
                raise Fail("words.reloc disagrees with relocs at %s" % (k3,))
    syms = {}
    for r in t["symbols"]:
        syms.setdefault(r["source"], {}).setdefault(r["name"], r)
    linked = {}
    for r in t["linked"]:
        linked[(r["source"], r["section"], int(r["index"]))] = r
    if {k[0] for k in linked} != linked_src:
        raise Fail("linked sources != status link ok")
    names = {"2": "R_ADDR24", "3": "R_ADDR32", "4": "R_ADDR_VAR", "6": "R_PCRLONG"}
    for key, r in rel.items():
        w = words[key[:2]][key[2]]
        if r["word"] != w["word"] or r["line"] != w["line"] or r["text"] != w["text"]:
            raise Fail("%s: relocs row disagrees with words row" % (key,))
        rt = r["r_type"]
        if names.get(rt) != r["r_name"]:
            raise Fail("%s: r_type %s named %s" % (key, rt, r["r_name"]))
        wid, lsb = FIELD_W[rt], FIELD_LSB[rt]
        v = (int(r["word"], 16) >> lsb) & ((1 << wid) - 1)
        if r["field_bits"] != "%d:%d" % (lsb + wid - 1, lsb) or int(r["field"], 16) != v \
                or int(r["field_s"]) != sx(v, wid):
            raise Fail("%s: field columns do not match the word" % (key,))
        sy = syms[key[0]].get(r["symbol"])
        if sy is None or sy["value"] != r["sym_value"] or sy["scnum"] != r["scnum"] \
                or sy["sclass"] != r["sclass"]:
            raise Fail("%s: symbol %s not in reloc_g4_symbols.tsv as stated" % (key, r["symbol"]))
        sv = int(r["sym_value"], 16)
        add = sx(v, wid) if r["scnum"] == "0" else sx(v - sv, wid)
        if int(r["addend"]) != add:
            raise Fail("%s: addend %s != %d" % (key, r["addend"], add))
        if key[0] not in linked_src:
            if r["linked_field"] != "-" or r["link_check"] != "-":
                raise Fail("%s: linked columns without a link" % (key,))
            continue
        lw = linked.get(key)
        if lw is None:
            raise Fail("%s: no linked word" % (key,))
        lwv = int(lw["word"], 16)
        lv = (lwv >> lsb) & ((1 << wid) - 1)
        if int(r["linked_field"], 16) != lv:
            raise Fail("%s: linked_field != linked word" % (key,))
        # the linked value of the symbol: the stub's or the object's own (linked section base)
        target = linked_symbol(t, key[0], r["symbol"], sy) + add
        if rt == "6":
            target -= int(lw["address"], 16)
        mask = ((1 << wid) - 1) << lsb
        want = "agree" if lv == target & ((1 << wid) - 1) and not (lwv ^ int(r["word"], 16)) & ~mask else "differ"
        if r["link_check"] != want:
            raise Fail("%s: link_check %s, recomputed %s" % (key, r["link_check"], want))
    for key, lw in linked.items():
        if key not in rel:
            w = words[key[:2]][key[2]]
            if lw["word"] != w["word"]:
                raise Fail("%s: unrelocated word changed by the link" % (key,))
    return "consistency: %d sources, %d words, %d relocations, %d linked words" % (
        len(st), sum(len(v) for v in words.values()), len(rel), len(linked))


def linked_symbol(t, src, name, sy):
    """Linked value of a symbol: the set's stub address (CFG["stub"]) for undefined
    names, else the linked address of its section's first word + (value - section start)."""
    if sy["scnum"] == "0":
        return CFG["stub"][name]
    secs = [r for r in t["symbols"] if r["source"] == src and r["sclass"] == "3"
            and r["scnum"] == sy["scnum"] and r["name"].startswith("seg_")]
    sec = secs[0]
    base = [r for r in t["linked"] if r["source"] == src and r["section"] == sec["name"] and r["index"] == "0"][0]
    return int(base["address"], 16) + int(sy["value"], 16) - int(sec["value"], 16)


def operand(text):
    m = re.search(r"\(PC, ([^)]+)\)", text)
    if m:
        return m.group(1)
    m = re.search(r"\bDO (.+?) UNTIL", text)
    if m:
        return m.group(1)
    m = re.search(r"\bMODIFY\(I\d+, (.+)\);", text)
    if m:
        return m.group(1)
    i = max(text.find("DM("), text.find("PM("))
    if i >= 0:
        depth, j = 0, i + 2
        while True:
            depth += {"(": 1, ")": -1}.get(text[j], 0)
            if depth == 0:
                break
            j += 1
        return re.sub(r", ?I\d+$", "", text[i + 3:j])
    m = re.search(r"\b(?:JUMP|CALL) (.+?)(?: \(DB\))?;", text)
    if m:
        return m.group(1)
    m = re.fullmatch(r"\w+ = (.+);", text)
    if m:
        return m.group(1)
    raise Fail("no operand in %r" % text)


def evaluate(expr, values):
    e = re.sub(r"\b[A-Za-z_]\w*\b", lambda m: str(values[m.group(0)]), expr)
    if not re.fullmatch(r"[0-9a-fA-Fx+\-() ]+", e):
        raise Fail("unexpected expression %r" % expr)
    return eval(e, {"__builtins__": {}}, {})  # digits, hex, + - ( ) only


def expected_type(section_space, text):
    if section_space == "dm":
        return "4"
    if "(PC," in text or re.search(r"\bDO ", text):
        return "6"
    if re.search(r"\b(JUMP|CALL)\b", text) or "PM(" in text:
        return "2"
    return "3"


def findings(root):
    consistency(root)
    fix = os.path.join(root, "research/g21k/fixtures")
    t = {n: load(fix, n) for n in TABLES}
    for r in t["status"]:
        s = r["source"]
        if s in REJECTED:
            if r["status"] != "reject" or REJECTED[s] not in r["message"]:
                raise Fail("%s: expected rejected with %r" % (s, REJECTED[s]))
        elif r["status"] != "ok" or r["warnings"] != "0" or r["message"] != "-":
            raise Fail("%s: expected clean ok, got %s" % (s, r["status"]))
        elif s in LINK_FAIL:
            if LINK_FAIL[s] not in r["link"]:
                raise Fail("%s: expected link failure" % s)
        elif r["link"] != "ok":
            raise Fail("%s: link %s" % (s, r["link"]))
    space = {(r["source"], r["section"]): r["space"] for r in t["words"]}
    syms = {}
    for r in t["symbols"]:
        syms.setdefault(r["source"], {}).setdefault(r["name"], r)
    counts = {}
    for r in t["relocs"]:
        key = (r["source"], r["section"], r["index"], r["text"])
        sp = space[(r["source"], r["section"])]
        if r["r_type"] != expected_type(sp, r["text"]):
            raise Fail("%s: r_type %s, form rule says %s" % (key, r["r_type"], expected_type(sp, r["text"])))
        counts[r["r_type"]] = counts.get(r["r_type"], 0) + 1
        if r["link_check"] not in ("agree", "-") or (r["link_check"] == "-" and r["source"] not in LINK_FAIL):
            raise Fail("%s: link_check %s" % (key, r["link_check"]))
        if r["text"] == "-":
            continue  # DM .VAR initialisers have no listing row
        expr = operand(r["text"])
        if not re.search(r"\b%s\b" % re.escape(r["symbol"]), expr):
            raise Fail("%s: relocation names %s, not a symbol of %r" % (key, r["symbol"], expr))
        vals = {n: (int(v["value"], 16) if v["scnum"] != "0" else 0) for n, v in syms[r["source"]].items()}
        val = evaluate(expr, vals)
        wid = FIELD_W[r["r_type"]]
        if (r["source"], r["text"]) in SATURATED:
            if r["field"] != "ffffffff":
                raise Fail("%s: expected saturation to ffffffff" % (key,))
        elif int(r["field"], 16) != val & ((1 << wid) - 1):
            raise Fail("%s: field %s != expression value %d mod 2^%d" % (key, r["field"], val, wid))
        if r["scnum"] != "0" and r["sclass"] not in ("2", "3"):
            raise Fail("%s: defined symbol class %s" % (key, r["sclass"]))
    for (src, text), word in SILENT.items():
        rows = [w for w in t["words"] if w["source"] == src and w["text"] == text]
        if len(rows) != 1:
            raise Fail("%s %r: not found" % (src, text))
        w = rows[0]
        if word is not None and (w["word"] != word or w["reloc"] != "-"):
            raise Fail("%s %r: expected unrelocated %s, got %s/%s" % (src, text, word, w["word"], w["reloc"]))
        if word is None and (int(w["word"], 16) >> 24) & 0xFFFF:
            raise Fail("%s %r: expected count field 0" % (src, text))
    x14 = {r["name"] for r in t["symbols"] if r["source"] == "x14_type9_pcrel"}
    if "input0" in x14 or "_priv" in x14 or "ret_sync" not in x14:
        raise Fail("unused externs present or used extern missing in x14 symbols")
    r04 = {r["name"]: r["value"] for r in t["symbols"] if r["source"] == "r04_dm_defined"}
    if r04["seg_sync"] != "00000008" or r04["sync"] != "00000008":
        raise Fail("r04: object-wide numbering (seg_sync/sync at word 8) not observed")
    if counts != {"2": 47, "3": 62, "4": 2, "6": 10}:
        raise Fail("relocation type counts %s" % counts)
    return "findings: %s" % ", ".join("type %s: %d" % kv for kv in sorted(counts.items()))


def reader(root):
    sys.path.insert(0, os.path.join(root, "research/g21k/build"))
    import reloc_coff
    fix = os.path.join(root, "research/g21k/fixtures")
    t = {n: load(fix, n) for n in TABLES}
    n = 0
    for src in sorted({r["source"] for r in t["words"]}):
        secs = []
        for r in t["words"]:
            if r["source"] == src:
                if not secs or secs[-1][0] != r["section"]:
                    secs.append((r["section"], r["space"], []))
                secs[-1][2].append(int(r["word"], 16))
        sy = [r for r in t["symbols"] if r["source"] == src]
        rel = [r for r in t["relocs"] if r["source"] == src]
        # one extra symbol with a name > 8 bytes, to exercise the string table
        names = [r["name"] for r in sy] + ["long_symbol_name_%s" % src]
        strtab, entries = b"", []
        for i, nm in enumerate(names):
            if len(nm) > 8:
                raw = struct.pack("<II", 0, 4 + len(strtab))
                strtab += nm.encode() + b"\0"
            else:
                raw = nm.encode().ljust(8, b"\0")
            val, scn, cls = (int(sy[i]["value"], 16), int(sy[i]["scnum"]), int(sy[i]["sclass"])) \
                if i < len(sy) else (0, 0, 2)
            entries.append(struct.pack("<8sihHbb", raw, val, scn, 0, cls, 0))
        symndx = {r["name"]: int(r["index"]) for r in reversed(sy)}
        hdr_end = 20 + 28 + 40 * len(secs)
        data, relb, shdr, off, vaddr = b"", b"", b"", hdr_end, 0
        raws = []
        for name, sp, ws in secs:
            wb = 6 if sp == "pm" else 5
            raws.append(b"".join(w.to_bytes(wb, "big") for w in ws))
        relptr = hdr_end + sum(len(x) for x in raws)
        for (name, sp, ws), raw in zip(secs, raws):
            rr = [r for r in rel if r["section"] == name]
            rb = b"".join(struct.pack("<iiH", vaddr + int(r["index"]), symndx[r["symbol"]], int(r["r_type"])) for r in rr)
            shdr += struct.pack("<8siiiiiiHHi", name.encode(), vaddr, vaddr, len(raw), off, relptr if rr else 0,
                                0, len(rr), 0, 1 if sp == "pm" else 2)
            off += len(raw)
            relptr += len(rb)
            relb += rb
            vaddr += len(ws)
        symptr = relptr
        # symbol indexes in the table count aux entries; pad with zero entries to keep them
        sym_bytes = b""
        count = 0
        for i, e in enumerate(entries):
            want = int(sy[i]["index"]) if i < len(sy) else count
            while count < want:
                sym_bytes += b"\0" * 18
                count += 1
            sym_bytes += e
            count += 1
        blob = struct.pack("<HHiiiHH", 0x521C, len(secs), 0, symptr, count, 28, 0) + b"\0" * 28 + shdr \
            + b"".join(raws) + relb + sym_bytes + struct.pack("<I", 4 + len(strtab)) + strtab
        with tempfile.NamedTemporaryFile(suffix=".obj", delete=False) as f:
            f.write(blob)
            p = f.name
        try:
            o = reloc_coff.read_coff(p)
        finally:
            os.unlink(p)
        if [(s["name"], s["space"], s["words"]) for s in o["secs"]] != secs:
            raise Fail("%s: sections/words not read back" % src)
        got = [(s["name"], v - s["vaddr"], o["syms"][k]["name"], ty) for s in o["secs"] for v, k, ty in s["relocs"]]
        want = [(r["section"], int(r["index"]), r["symbol"], int(r["r_type"])) for r in rel]
        if got != want:
            raise Fail("%s: relocations not read back" % src)
        if o["syms"][count - 1]["name"] != names[-1]:
            raise Fail("%s: string-table name not read back" % src)
        n += 1
    return "reader: %d synthetic objects read back" % n


def fixture(root):
    build = os.environ.get("LAB_G21K_BUILD", "")
    have = bool(build) and os.path.isfile(os.path.join(build, "binutils/asm/a21000")) and shutil.which("docker")
    if have:
        have = subprocess.run(["docker", "image", "inspect", "sharc-lab-g21k-multilib:1"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if not have:
        return "fixture: toolchain not available (LAB_G21K_BUILD unset or image missing); " + consistency(root)
    tmp = tempfile.mkdtemp(prefix="g21k-reloc-")
    try:
        out = os.path.join(tmp, "out")
        p = subprocess.run(["bash", os.path.join(root, "research/g21k/build", CFG["driver"]), build, out],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        same = [ln for ln in p.stdout.splitlines() if ln.startswith("same: ")]
        if p.returncode != 0 or len(same) != len(TABLES):
            raise Fail("%s rc=%d:\n%s" % (CFG["driver"], p.returncode, p.stdout))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "fixture: all %d tables byte-identical with the reader output; " % len(TABLES) + consistency(root)


def kmod_findings(root):
    msg = consistency(root)
    fix = os.path.join(root, "research/g21k/fixtures")
    t = {n: load(fix, n) for n in TABLES}
    for r in t["status"]:
        if (r["status"], r["warnings"], r["message"], r["link"]) != ("ok", "0", "-", "ok"):
            raise Fail("%s: not a clean assemble + link: %s" % (r["source"], r))
    if {(r["section"], r["space"]) for r in t["words"]} != {("seg_sync", "pm")}:
        raise Fail("a section other than seg_sync (PM)")
    ext = re.compile(r"^(ret_sync|_priv|input\d+|_out\d+)$")
    for src in sources(root):
        with open(os.path.join(root, CFG["src"], src + ".s"), encoding="utf-8") as f:
            text = re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)
        decl = set()
        for m in re.finditer(r"\.EXTERN\s+([^;]*);", text):
            decl |= {n.strip() for n in m.group(1).split(",") if n.strip()}
        sy = [r for r in t["symbols"] if r["source"] == src]
        undef = {r["name"] for r in sy if r["scnum"] == "0"}
        if undef != decl or not all(ext.match(n) for n in undef):
            raise Fail("%s: undefined symbols %s != .EXTERN %s" % (src, sorted(undef), sorted(decl)))
        entry = [r for r in sy if r["scnum"] == "1" and r["sclass"] == "2"]
        if len(entry) != 1 or entry[0]["value"] != "00000000":
            raise Fail("%s: entry symbols %s" % (src, entry))
    counts = {}
    for r in t["relocs"]:
        key = (r["source"], r["index"], r["text"])
        if r["link_check"] != "agree":
            raise Fail("%s: link_check %s" % (key, r["link_check"]))
        add = int(r["addend"])
        if r["scnum"] == "0":
            kind = "ext%s" % r["r_type"]
            lim = {"3": 1 << 31, "2": 1 << 23}.get(r["r_type"])
            if lim is None or not -lim <= add < lim or (r["r_type"] == "2" and r["symbol"] != "ret_sync"):
                raise Fail("%s: extern relocation type %s addend %d" % (key, r["r_type"], add))
        else:
            kind = "int%s" % r["r_type"]
            if r["r_type"] not in ("2", "6") or r["sclass"] != "3" or add != 0:
                raise Fail("%s: internal relocation type %s class %s addend %d" % (key, r["r_type"], r["sclass"], add))
        counts[kind] = counts.get(kind, 0) + 1
    return "kmod-findings: %s; %s" % (", ".join("%s %d" % kv for kv in sorted(counts.items())), msg)


MODES = {"fixture": ("g4", "fixture"), "consistency": ("g4", "consistency"), "findings": ("g4", "findings"),
         "reader": ("g4", "reader"), "kmod-fixture": ("kmod", "fixture"),
         "kmod-consistency": ("kmod", "consistency"), "kmod-findings": ("kmod", "kmod_findings")}


def main(argv):
    global CFG
    if len(argv) != 2 or argv[1] not in MODES:
        sys.stderr.write(__doc__)
        return 2
    sset, fn = MODES[argv[1]]
    CFG = SETS[sset]
    try:
        print(globals()[fn](argv[0]))
    except Fail as e:
        print("FAIL: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
