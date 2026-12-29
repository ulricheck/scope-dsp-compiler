#!/usr/bin/env python3
"""SHARC Lab corpus tooling (D-041): local, owner-held Scope module files -> instruction coverage survey.

Policy (D-041, amends D-010 for this tool only):
  * The tool lives in the repository; the corpus does not. Every byte read from or derived from vendor files is
    written below CORPUS (default $LAB_CORPUS, else ../sharc-lab-external/corpus next to the checkout), which must
    lie outside the repository. Nothing in the repository depends on a corpus being present.
  * Descrambling uses the owner-pinned upstream snd-pulsar tool (tools/sc_decode.py, GPL-2.0) as an external
    program, exactly as the snd-pulsar loader does at load time. No upstream code is copied here.
  * Modules with a seg_id section (licence-gated, research/runtime/REPORT.md §5) are deleted as soon as they are
    identified; only the fact "licensed, skipped" is kept. No licence key, serial number or unlock code is read,
    requested or used. pulsar_license.py is never run.
  * Installers are unpacked with innoextract (never executed). Archive member names are untrusted metadata: they
    are recorded as data and never used as paths (raw files are stored by sha256).

Steps (each reads only CORPUS and the named inputs):
  corpus.py ingest  --corpus DIR SOURCE...           zip, Inno Setup .exe, or directory -> DIR/raw/<sha256>
  corpus.py decode  --corpus DIR --sc-decode PATH    DIR/raw -> DIR/plain/<sha256>.coff (unlicensed only)
  corpus.py survey  --corpus DIR --decode-bin PATH   DIR/plain -> DIR/survey/{modules,words,summary}.tsv + summary.md
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "module" / "writer"))
from read_module import Reader  # noqa: E402  (lab's own COFF reader, module lane)

CODE_EXT = {".dsp", ".ol", ".21k", ".doj"}
SC_DECODE_SHA256 = {"de105941b2ee5105d59c0b99fa7ba250ad62691e06d500e8c4d99cee70f76102"}  # fork 739a2a6 / ff06f21
MAGIC = {0x521C: "plain", 0x4353: "SC", 0x4758: "XG"}  # u16 LE of b"SC" = 0x4353, b"XG" = 0x4758
EXEC_SECTIONS = ("seg_sync", "seg_asyn")  # code the DSP OS runs per sample / per async tick (runtime REPORT §2.5)


class CorpusError(Exception):
    pass


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def safe_text(s: str) -> str:
    """Untrusted metadata -> one printable TSV field."""
    return "".join(c if c.isprintable() and c not in "\t\r\n" else "?" for c in s)[:200]


def corpus_dir(arg: str | None) -> Path:
    p = Path(arg or os.environ.get("LAB_CORPUS") or ROOT.parent / "sharc-lab-external" / "corpus").resolve()
    try:
        p.relative_to(ROOT)
    except ValueError:
        return p
    raise CorpusError(f"corpus directory {p} lies inside the repository {ROOT} (D-041)")


def read_tsv(path: Path) -> list[list[str]]:
    if not path.exists():
        return []
    return [l.split("\t") for l in path.read_text().splitlines() if l and not l.startswith("#")]


def write_tsv(path: Path, header: list[str], rows) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("#" + "\t".join(header) + "\n" + "".join("\t".join(map(str, r)) + "\n" for r in rows))
    tmp.replace(path)


def classify(w: int) -> str:
    """Instruction type from the fixed opcode bits (TR rev 2.0 Appendix A opcode figures, pp. A-30..A-81)."""
    t = w >> 45
    top = w >> 40
    if t == 1:
        return "T1 compute+dual move"
    if t == 2:
        return "T3 compute+ureg<->mem(I,M)"
    if t == 3:
        return "T4 compute+dreg<->mem(I,imm6)" if not (w >> 44) & 1 else "T5 compute+ureg<->ureg"
    if t == 4:
        return "T6 shiftimm+dreg<->mem" if not (w >> 44) & 1 else "T16 mem(I,M)=data32"
    if t == 5:
        return "T15 ureg<->mem(data32,I)"
    if t == 6:
        return "T10 if-jump(I,M)+else compute+move"
    if t == 7:
        return "T10 if-jump(PC)+else compute+move"
    table = {
        0x01: "T2 compute", 0x02: "T6 shiftimm (no move)", 0x04: "T7 compute+modify",
        0x06: "T8 jump/call direct", 0x07: "T8 jump/call PC-rel", 0x08: "T9 jump/call (I,M)+compute",
        0x09: "T9 jump/call PC-rel+compute", 0x0A: "T11 RTS+compute", 0x0B: "T11 RTI+compute",
        0x0C: "T12 LCNTR=imm,DO", 0x0D: "T12 LCNTR=ureg,DO", 0x0E: "T13 DO UNTIL", 0x0F: "T17 ureg=data32",
        0x10: "T14 ureg<->DM(addr32)", 0x11: "T14 ureg<->DM(addr32)", 0x12: "T14 ureg<->PM(addr32)",
        0x13: "T14 ureg<->PM(addr32)", 0x14: "T18 sysreg bit op", 0x16: "T19 modify/bitrev imm",
        0x17: "T20 push/pop/flush", 0x18: "T24 CJUMP", 0x19: "T24 RFRAME",
    }
    if top in table:
        return table[top]
    if top == 0x00:
        if w == 0:
            return "T21 NOP"
        if (w >> 39) & 1:
            return "T22 IDLE" if not (w >> 37) & 3 else "T23 IDLE16"
        return "unclassified top 0x00 (nonzero, not NOP)"
    return f"reserved top 0x{top:02x}"


# ------------------------------------------------------------------------------------------------ ingest
def _store(raw: Path, data: bytes, origin: str, member: str, index: list) -> None:
    h = sha256(data)
    dst = raw / h
    if not dst.exists():
        dst.write_bytes(data)
    magic = int.from_bytes(data[:2], "little") if len(data) >= 2 else -1
    index.append([h, len(data), MAGIC.get(magic, "unknown"), safe_text(origin), safe_text(member)])


def ingest(corpus: Path, sources: list[str], innoextract: str) -> int:
    raw = corpus / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    idx_path = raw / "index.tsv"
    index = read_tsv(idx_path)
    seen = {(r[0], r[3], r[4]) for r in index}
    new: list = []
    for src in map(Path, sources):
        origin = src.name
        if src.is_dir():
            for p in sorted(src.rglob("*")):
                if p.is_file() and not p.is_symlink() and p.suffix.lower() in CODE_EXT:
                    _store(raw, p.read_bytes(), origin, str(p.relative_to(src)), new)
        elif zipfile.is_zipfile(src):
            with zipfile.ZipFile(src) as z:
                for m in z.infolist():
                    if m.is_dir() or Path(m.filename).suffix.lower() not in CODE_EXT:
                        continue
                    if m.file_size > 64 << 20:
                        raise CorpusError(f"{origin}: member larger than 64 MiB")
                    _store(raw, z.read(m), origin, m.filename, new)
        elif src.suffix.lower() == ".exe":
            exe = shutil.which(innoextract)
            if not exe:
                raise CorpusError("innoextract not found: install it (D-041) or pass --innoextract PATH")
            out = corpus / "inno" / sha256(src.read_bytes())[:16]
            if not out.exists():
                tmp = Path(tempfile.mkdtemp(prefix="inno.", dir=corpus))
                r = subprocess.run([exe, "--extract", "--silent", "--output-dir", str(tmp), str(src)],
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True)
                if r.returncode:
                    shutil.rmtree(tmp)
                    raise CorpusError(f"{origin}: innoextract failed ({r.returncode}): {safe_text(r.stderr)}")
                out.parent.mkdir(exist_ok=True)
                tmp.rename(out)
            for p in sorted(out.rglob("*")):
                if p.is_file() and not p.is_symlink() and p.suffix.lower() in CODE_EXT:
                    _store(raw, p.read_bytes(), origin, str(p.relative_to(out)), new)
        else:
            raise CorpusError(f"{origin}: neither a directory, a zip archive nor an Inno Setup .exe")
    added = [r for r in new if (r[0], r[3], r[4]) not in seen]
    write_tsv(idx_path, ["sha256", "size", "container", "origin", "member"], index + [list(map(str, r)) for r in added])
    print(f"ingest: {len(new)} code files seen, {len(added)} new index rows, "
          f"{len({r[0] for r in index + added})} distinct files in {raw}")
    return 0


# ------------------------------------------------------------------------------------------------ decode
def parse_plain(data: bytes) -> Reader:
    r = Reader(data)
    r.parse()
    return r


def decode(corpus: Path, sc_decode: str, allow_unpinned: bool) -> int:
    tool = Path(sc_decode).resolve()
    if not tool.is_file():
        raise CorpusError(f"{tool}: upstream sc_decode.py not found")
    if sha256(tool.read_bytes()) not in SC_DECODE_SHA256 and not allow_unpinned:
        raise CorpusError(f"{tool}: sha256 is not the pinned snd-pulsar sc_decode.py (D-041); "
                          "pass --allow-unpinned only after reviewing the new version")
    plain = corpus / "plain"
    plain.mkdir(parents=True, exist_ok=True)
    rows, counts = [], collections.Counter()
    for h in sorted({r[0] for r in read_tsv(corpus / "raw" / "index.tsv")}):
        src = corpus / "raw" / h
        data = src.read_bytes()
        kind = MAGIC.get(int.from_bytes(data[:2], "little"), "unknown")
        out = plain / f"{h}.coff"
        status, note = "plain", ""
        if kind == "unknown":
            status, note = "skipped", "unknown container"
        elif kind == "plain":
            out.write_bytes(data)
        else:
            with tempfile.TemporaryDirectory(dir=corpus) as td:
                r = subprocess.run([sys.executable, "-I", "-B", str(tool), str(src), str(Path(td) / "o")],
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=td)
                if r.returncode:
                    status, note = "error", "sc_decode: " + safe_text(r.stderr.strip().splitlines()[-1] if r.stderr else "")
                else:
                    (Path(td) / "o").replace(out)
                    status = "decoded"
        if out.exists():
            try:
                rd = parse_plain(out.read_bytes())
                names = {s["name"] for s in rd.secs}
                if "seg_id" in names:
                    out.unlink()
                    status, note = "licensed", "seg_id section: deleted, not surveyed (D-041)"
            except (ValueError, IndexError, UnicodeDecodeError) as e:
                out.unlink()
                status, note = "error", "reader: " + safe_text(str(e))
        counts[status] += 1
        rows.append([h, kind, status, note])
    write_tsv(plain / "index.tsv", ["sha256", "container", "status", "note"], rows)
    print("decode: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return 0


# ------------------------------------------------------------------------------------------------ survey
def module_name(rd: Reader) -> str:
    s = rd.sec("seg_name")
    if not s:
        return ""
    chars = [int.from_bytes(s["data"][i:i + 4], "big") & 0xFF for i in range(0, len(s["data"]) - 4, 5)]
    out = bytes(chars).split(b"\0")[0]
    return safe_text(out.decode("latin-1"))


def survey(corpus: Path, decode_bin: str) -> int:
    plain = corpus / "plain"
    files = [r[0] for r in read_tsv(plain / "index.tsv") if r[2] in ("plain", "decoded")]
    sv = corpus / "survey"
    sv.mkdir(exist_ok=True)
    mods, words = [], []
    for h in files:
        rd = parse_plain((plain / f"{h}.coff").read_bytes())
        name = module_name(rd)
        for s in rd.secs:
            if not s["flags"] & 1 or not s["size"]:
                continue
            reloc = {v for v, _, _ in s["relocs"]}
            for i in range(len(s["data"]) // 6):
                w = int.from_bytes(s["data"][6 * i:6 * i + 6], "big")
                words.append([h, s["name"], i, f"{w:012x}", classify(w), int(i in reloc)])
        mods.append([h, name, len(rd.secs), ",".join(safe_text(s["name"]) for s in rd.secs)])
    if words:
        r = subprocess.run([decode_bin], input="".join(w[3] + "\n" for w in words), capture_output=True, text=True,
                           check=True)
        res = r.stdout.split()
        if len(res) != len(words):
            raise CorpusError("decode helper returned a different number of lines")
        for w, e in zip(words, res):
            w.append(e)
    write_tsv(sv / "modules.tsv", ["sha256", "seg_name", "nsections", "sections"], mods)
    write_tsv(sv / "words.tsv", ["sha256", "section", "index", "word", "type", "reloc", "v12"], words)
    summary(corpus, mods, words)
    return 0


def summary(corpus: Path, mods: list, words: list) -> None:
    sv = corpus / "survey"
    ex = [w for w in words if w[1] in EXEC_SECTIONS]
    by_type = collections.Counter(w[4] for w in ex)
    ok_type = collections.Counter(w[4] for w in ex if w[6] == "ok")
    mod_ex = collections.defaultdict(list)
    for w in ex:
        mod_ex[w[0]].append(w[6] == "ok")
    full = sum(1 for v in mod_ex.values() if all(v))
    rows = [[t, n, ok_type[t], f"{100 * ok_type[t] / n:.1f}"] for t, n in by_type.most_common()]
    write_tsv(sv / "summary.tsv", ["type", "words", "v12_ok", "pct"], rows)
    sec = collections.Counter(w[1] for w in words)
    status = collections.Counter(r[2] for r in read_tsv(corpus / "plain" / "index.tsv"))
    tot, ok = len(ex), sum(ok_type.values())
    md = ["# Corpus coverage survey (D-041; local, not for the repository)", "",
          "Containers: " + ", ".join(f"{k} {v}" for k, v in sorted(status.items())), "",
          f"Modules surveyed: {len(mods)}; with executable code: {len(mod_ex)}; fully inside contract v0.12: {full}",
          f"Executable words ({'+'.join(EXEC_SECTIONS)}): {tot}; decoded by lab::v12: {ok}"
          + (f" ({100 * ok / tot:.1f} %)" if tot else ""),
          f"All PM words (every section): {len(words)}; decoded by lab::v12: {sum(1 for w in words if w[6] == 'ok')}", "",
          "| type | words | v12 ok | % |", "|---|---:|---:|---:|"]
    md += [f"| {t} | {n} | {o} | {p} |" for t, n, o, p in rows]
    md += ["", "PM words per section name (all sections): " + ", ".join(f"{k} {v}" for k, v in sec.most_common())]
    (sv / "summary.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--corpus", help="corpus directory outside the repository (default $LAB_CORPUS)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ingest")
    a.add_argument("sources", nargs="+")
    a.add_argument("--innoextract", default="innoextract")
    d = sub.add_parser("decode")
    d.add_argument("--sc-decode", required=True, help="pinned upstream snd-pulsar tools/sc_decode.py")
    d.add_argument("--allow-unpinned", action="store_true")
    s = sub.add_parser("survey")
    s.add_argument("--decode-bin", required=True, help="integration_corpus_decode executable")
    for p in (a, d, s):
        p.add_argument("--corpus", default=argparse.SUPPRESS)
    o = ap.parse_args(argv)
    try:
        c = corpus_dir(o.corpus)
        c.mkdir(parents=True, exist_ok=True)
        if o.cmd == "ingest":
            return ingest(c, o.sources, o.innoextract)
        if o.cmd == "decode":
            return decode(c, o.sc_decode, o.allow_unpinned)
        return survey(c, o.decode_bin)
    except CorpusError as e:
        print(f"corpus: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
