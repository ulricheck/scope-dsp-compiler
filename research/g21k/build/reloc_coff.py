#!/usr/bin/env python3
"""G4 relocation reference: an independent reader of g21k a21000 COFF objects and ld21k images.

SHARC Lab original code (2026-12-28). It copies no g21k code and shares no code with
tools/module-inspector, the module lane's reader or this lane's coff21k.py. Layout (COFF as
written raw by an ILP32 little-endian build; read from the g21k headers include/{filehdr,
scnhdr,reloc,syms}.h at sergev/g21k@4a1ac30, OBS, and cross-checked against g21k cdump, TEST):

  file header 20 B  <HHiiiHH  magic 0x521C, nscns, timdat, symptr, nsyms, opthdr, flags
  section     40 B  <8siiiiiiHHi name paddr vaddr size scnptr relptr lnnoptr nreloc nlnno flags
  reloc       10 B  <iiH        vaddr symndx type
  symbol      18 B  <8sihHbb    name|(0,offset) value scnum type sclass numaux; numaux aux
                                entries of 18 B follow; the string table (u32 length first)
                                follows the symbol table
  raw data    PM (flags & 1): 6 B per 48-bit word, MSB first
              DM (flags & 2): 5 B per 40-bit word, MSB first; a 32-bit datum is bits 39:8

OBS of a21000 (see REPORT.md "G4 relocation reference"): s_vaddr is the running word count
of the preceding sections of the object (both spaces); r_vaddr and defined symbol values are
in that same object-wide word numbering, so word index = r_vaddr - s_vaddr.

usage:
  reloc_coff.py table WORK_DIR OUT_DIR
      WORK_DIR holds status.raw and, per source K, K.obj, K.lst, K.cdump, optional K.exe
      (as written by build/reloc_table.sh). Writes OUT_DIR/reloc_words.tsv,
      reloc_relocs.tsv, reloc_symbols.tsv, reloc_status.tsv and, if any K.exe exists,
      reloc_linked.tsv.
      Every object is cross-checked against its cdump (words, relocations, symbols).
  reloc_coff.py dump OBJ    print sections, relocations and symbols of one file

Column layout (tab separated, one header line, rows in source / section / word order):
  reloc_status.tsv  source status warnings message link
      status ok | reject | hang | pp-error | cdump-error; warnings = a21000 Warning lines;
      message = a21000 diagnostics ('-' if none); link = ok | fail: <ld21k text> | -
  reloc_words.tsv   source section space index word reloc line text
      every word of every section; word = object word (PM 12 hex, DM 10 hex);
      reloc = r_type of the relocation on that word or '-'; line/text from the a21000
      listing (0-based .is line, comment-free text) or '-'
  reloc_relocs.tsv  source section index r_type r_name symbol sclass scnum sym_value
                    field_bits field field_s addend word linked_field link_check line text
      one row per relocation entry; symbol = name of the r_symndx entry; sclass = C_EXT 2 /
      C_STAT 3 / other number; scnum 0 = undefined; sym_value 8 hex (object word number);
      field_bits = the bits the type relocates (2, 6: 23:0; 3: 31:0; 4 (DM): 39:8;
      5: 32:27); field = their value (hex, field width); field_s = two's complement value;
      addend = field_s for scnum 0, else field_s - sym_value (wrapped to the field width):
      a derived column, the reading "field = addend (+ sym.value if defined)";
      linked_field = the same bits in K.exe ('-' without K.exe); link_check = agree if
      linked_field = T (types 2, 3, 4) or T - linked address of the word (types 5, 6), with
      T = linked value of the symbol (K.exe symbol table, first entry of that name) + addend,
      modulo the field width, and no other bit of the word changed; else differ /
      differ-bits; '-' without K.exe
  reloc_symbols.tsv source index name value scnum sclass
      every primary symbol table entry of K.obj (aux entries skipped); value 8 hex
  reloc_linked.tsv  source section index address word
      every word of K.exe (ld21k output) in the sections K.obj has (stub sections left
      out), at its linked address
"""
import os
import re
import struct
import sys

MAGIC = 0x521C
RNAME = {1: "R_ABS", 2: "R_ADDR24", 3: "R_ADDR32", 4: "R_ADDR_VAR", 5: "R_PCRSHORT",
         6: "R_PCRLONG", 7: "R_2100_ABS", 8: "R_2100_OFFSET"}
# r_type -> (lsb, width) of the relocated field in the section's word
PM_FIELD = {2: (0, 24), 6: (0, 24), 3: (0, 32), 5: (27, 6)}
DM_FIELD = {4: (8, 32), 3: (8, 32)}


class ReadError(Exception):
    pass


def u(fmt, data, off):
    if off < 0 or off + struct.calcsize(fmt) > len(data):
        raise ReadError("read past end at %d" % off)
    return struct.unpack_from(fmt, data, off)


def read_coff(path):
    with open(path, "rb") as f:
        data = f.read()
    magic, nscns, _tim, symptr, nsyms, opthdr, fflags = u("<HHiiiHH", data, 0)
    if magic != MAGIC:
        raise ReadError("%s: magic 0x%04x" % (path, magic))
    strtab = b""
    if symptr and nsyms:
        so = symptr + 18 * nsyms
        if so + 4 <= len(data):
            (slen,) = u("<I", data, so)
            strtab = data[so:so + slen]
    syms = {}
    i = 0
    while i < nsyms:
        raw, value, scnum, typ, sclass, numaux = u("<8sihHbb", data, symptr + 18 * i)
        if raw[:4] == b"\0\0\0\0":
            (soff,) = struct.unpack_from("<I", raw, 4)
            end = strtab.find(b"\0", soff)
            name = strtab[soff:end if end >= 0 else None].decode("ascii", "replace")
        else:
            name = raw.split(b"\0", 1)[0].decode("ascii", "replace")
        syms[i] = dict(name=name, value=value, scnum=scnum, type=typ, sclass=sclass)
        i += 1 + numaux
    secs = []
    off = 20 + opthdr
    for n in range(nscns):
        (name, paddr, vaddr, size, scnptr, relptr, _lnno, nreloc, _nlnno,
         sflags) = u("<8siiiiiiHHi", data, off)
        off += 40
        name = name.split(b"\0", 1)[0].decode("ascii", "replace")
        if sflags & 1:
            space, wb = "pm", 6
        elif sflags & 2:
            space, wb = "dm", 5
        else:
            raise ReadError("%s: section %s flags 0x%x" % (path, name, sflags))
        raw = data[scnptr:scnptr + size] if (size and scnptr) else b""
        if scnptr and len(raw) != size:
            raise ReadError("%s: %s raw data truncated" % (path, name))
        if size % wb:
            raise ReadError("%s: %s size %d not a multiple of %d" % (path, name, size, wb))
        words = [int.from_bytes(raw[k:k + wb], "big") for k in range(0, len(raw), wb)]
        relocs = [u("<iiH", data, relptr + 10 * r) for r in range(nreloc)]
        secs.append(dict(num=n + 1, name=name, space=space, vaddr=vaddr, paddr=paddr,
                         nwords=size // wb, words=words, relocs=relocs))
    return dict(secs=secs, syms=syms, flags=fflags)


LST_ROW = re.compile(r"^([0-9a-f]{6})  ([0-9a-f]{12}|[0-9a-f]{8})? *(\d+)  (.*)$")
LST_SEG = re.compile(r"\.SEGMENT\s*/\s*(PM|DM)\s+(\w+)", re.I)


def listing(path):
    """(section, index) -> (line, text) for instruction rows of an a21000 listing."""
    out = {}
    if not os.path.exists(path):
        return out
    seg = None
    with open(path, encoding="latin-1") as f:
        for ln in f:
            ln = ln.rstrip("\n")
            m = re.match(r"^\s*(?:[0-9a-f]{6}\s+\S*\s+)?(\d+)  (.*)$", ln)
            if m:
                s = LST_SEG.search(m.group(2))
                if s:
                    seg = s.group(2)
            m = LST_ROW.match(ln)
            if m and m.group(2) and len(m.group(2)) == 12 and seg:
                text = re.sub(r"\s+", " ", m.group(4).strip())
                out[(seg, int(m.group(1), 16))] = (int(m.group(3)), text)
    return out


def cdump_check(obj, path, name):
    """Cross-check our reading against g21k cdump text (words, relocations, symbols)."""
    with open(path, encoding="latin-1") as f:
        txt = f.read()
    sd = txt.split("Section Data", 1)[1].split("Relocation Information", 1)[0]
    blocks = re.split(r"section: '(\w+)'", sd)
    cwords = {blocks[k]: [int(t, 16) for t in blocks[k + 1].split()]
              for k in range(1, len(blocks), 2)}
    for s in obj["secs"]:
        if s["words"] and cwords.get(s["name"], []) != s["words"]:
            # cdump prints PM words as 12 hex; DM words as stored (10 hex)
            raise ReadError("%s: %s words differ from cdump" % (name, s["name"]))
    ri = txt.split("Relocation Information", 1)[1].split("Line Number Information", 1)[0]
    parts = re.split(r"section '(\w+)' has \d+ relocation entr\w+", ri)
    for k in range(1, len(parts), 2):
        rows = [tuple(int(t) for t in r.split()) for r in parts[k + 1].splitlines()
                if re.match(r"^\s*\d+\s+\d+\s+\d+\s*$", r)]
        sec = [s for s in obj["secs"] if s["name"] == parts[k]][0]
        if rows != [tuple(r) for r in sec["relocs"]]:
            raise ReadError("%s: %s relocations differ from cdump" % (name, parts[k]))
    st = txt.split("Symbol Table", 1)[1].split("String Table", 1)[0]
    for r in st.splitlines():
        m = re.match(r"^\s*(\d+)\s+(\S+)\s+0x([0-9a-fA-F]{8})\s+(-?\d+)\s+0x[0-9a-fA-F]{4}\s+(-?\d+)\s+\d+\s*$", r)
        if m:
            i = int(m.group(1))
            sy = obj["syms"].get(i)
            want = (m.group(2), int(m.group(3), 16), int(m.group(4)), int(m.group(5)))
            got = sy and (sy["name"], sy["value"] & 0xFFFFFFFF, sy["scnum"], sy["sclass"])
            if got != want:
                raise ReadError("%s: symbol %d %r != cdump %r" % (name, i, got, want))


def sx(v, w):
    v &= (1 << w) - 1
    return v - (1 << w) if v >> (w - 1) else v


def tsv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(header) + "\n")
        for r in rows:
            cells = [str(c) for c in r]
            for c in cells:
                if "\t" in c or "\n" in c:
                    raise ReadError("tab/newline in cell %r" % c)
            f.write("\t".join(cells) + "\n")


def table(work, out):
    status = []
    with open(os.path.join(work, "status.raw"), encoding="utf-8", errors="replace") as f:
        for ln in f:
            status.append(ln.rstrip("\n").split("\t"))
    words, relocs, linked, symbols = [], [], [], []
    for st in status:
        src, ok = st[0], st[1] == "ok"
        if not ok:
            continue
        obj = read_coff(os.path.join(work, src + ".obj"))
        cdump_check(obj, os.path.join(work, src + ".cdump"), src)
        lst = listing(os.path.join(work, src + ".lst"))
        exe = os.path.join(work, src + ".exe")
        img = read_coff(exe) if os.path.exists(exe) else None
        isym, isec = {}, {}
        if img:
            for _i, sy in sorted(img["syms"].items()):
                isym.setdefault(sy["name"], sy["value"])
            isec = {s["name"]: s for s in img["secs"]}
        for s in obj["secs"]:
            byidx = {}
            for vaddr, symndx, rtype in s["relocs"]:
                idx = vaddr - s["vaddr"]
                if not 0 <= idx < s["nwords"]:
                    raise ReadError("%s: %s r_vaddr %d outside section" % (src, s["name"], vaddr))
                if idx in byidx:
                    raise ReadError("%s: %s two relocations on word %d" % (src, s["name"], idx))
                byidx[idx] = (symndx, rtype)
            hexw = 12 if s["space"] == "pm" else 10
            for idx, w in enumerate(s["words"]):
                line, text = lst.get((s["name"], idx), ("-", "-"))
                rt = byidx[idx][1] if idx in byidx else "-"
                words.append((src, s["name"], s["space"], idx, "%0*x" % (hexw, w), rt, line, text))
            for idx in sorted(byidx):
                symndx, rtype = byidx[idx]
                sy = obj["syms"].get(symndx)
                if sy is None:
                    raise ReadError("%s: r_symndx %d not a symbol entry" % (src, symndx))
                fld = (PM_FIELD if s["space"] == "pm" else DM_FIELD).get(rtype)
                w = s["words"][idx]
                line, text = lst.get((s["name"], idx), ("-", "-"))
                if fld is None:
                    bits = field = fs = add = "-"
                else:
                    lsb, wid = fld
                    v = (w >> lsb) & ((1 << wid) - 1)
                    bits = "%d:%d" % (lsb + wid - 1, lsb)
                    field = "%0*x" % ((wid + 3) // 4, v)
                    fs = sx(v, wid)
                    add = fs if sy["scnum"] == 0 else sx(v - sy["value"], wid)
                lf, chk = "-", "-"
                if img and fld is not None:
                    ls = isec.get(s["name"])
                    if ls is None or idx >= ls["nwords"] or sy["name"] not in isym:
                        raise ReadError("%s: no linked word/symbol for %s word %d" % (src, s["name"], idx))
                    lw = ls["words"][idx]
                    mask = ((1 << wid) - 1) << lsb
                    lv = (lw >> lsb) & ((1 << wid) - 1)
                    lf = "%0*x" % ((wid + 3) // 4, lv)
                    target = isym[sy["name"]] + add
                    want = target - (ls["vaddr"] + idx) if rtype in (5, 6) else target
                    if (lw ^ w) & ~mask:
                        chk = "differ-bits"
                    else:
                        chk = "agree" if lv == want & ((1 << wid) - 1) else "differ"
                relocs.append((src, s["name"], idx, rtype, RNAME.get(rtype, "?"), sy["name"],
                               sy["sclass"], sy["scnum"], "%08x" % (sy["value"] & 0xFFFFFFFF),
                               bits, field, fs, add, "%0*x" % (hexw, w), lf, chk, line, text))
        for i, sy in sorted(obj["syms"].items()):
            symbols.append((src, i, sy["name"], "%08x" % (sy["value"] & 0xFFFFFFFF), sy["scnum"], sy["sclass"]))
        if img:
            own = {s["name"] for s in obj["secs"]}
            for s in img["secs"]:
                if s["name"] not in own:
                    continue
                hexw = 12 if s["space"] == "pm" else 10
                for idx, w in enumerate(s["words"]):
                    linked.append((src, s["name"], idx, "%06x" % (s["vaddr"] + idx), "%0*x" % (hexw, w)))
    tsv(os.path.join(out, "reloc_status.tsv"), ["source", "status", "warnings", "message", "link"], status)
    tsv(os.path.join(out, "reloc_words.tsv"),
        ["source", "section", "space", "index", "word", "reloc", "line", "text"], words)
    tsv(os.path.join(out, "reloc_relocs.tsv"),
        ["source", "section", "index", "r_type", "r_name", "symbol", "sclass", "scnum", "sym_value",
         "field_bits", "field", "field_s", "addend", "word", "linked_field", "link_check", "line", "text"],
        relocs)
    tsv(os.path.join(out, "reloc_symbols.tsv"), ["source", "index", "name", "value", "scnum", "sclass"], symbols)
    if linked:
        tsv(os.path.join(out, "reloc_linked.tsv"), ["source", "section", "index", "address", "word"], linked)
    print("sources=%d ok=%d words=%d relocs=%d linked_words=%d" % (
        len(status), sum(1 for s in status if s[1] == "ok"), len(words), len(relocs), len(linked)))


def dump(path):
    o = read_coff(path)
    for s in o["secs"]:
        print("section %d %s %s vaddr=%d words=%d relocs=%d" % (
            s["num"], s["name"], s["space"], s["vaddr"], s["nwords"], len(s["relocs"])))
        for r in s["relocs"]:
            print("  reloc vaddr=%d symndx=%d type=%d" % r)
    for i, sy in sorted(o["syms"].items()):
        print("sym %d %s value=0x%x scnum=%d sclass=%d" % (i, sy["name"], sy["value"], sy["scnum"], sy["sclass"]))


def main(argv):
    try:
        if len(argv) == 3 and argv[0] == "table":
            table(argv[1], argv[2])
        elif len(argv) == 2 and argv[0] == "dump":
            dump(argv[1])
        else:
            sys.stderr.write(__doc__)
            return 2
    except ReadError as e:
        sys.stderr.write("reloc_coff: %s\n" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
