#!/usr/bin/env python3
"""integration.corpus.tools (D-041): the corpus pipeline on synthetic, lab-made inputs only.

No vendor file, installer or upstream tool is read: the descrambler is replaced by a stub that the test writes, and
the modules are plain COFF objects built with the lab writer (module/writer/coff21k.py).
Usage: test_corpus.py CORPUS_DECODE_BIN WORKDIR
"""
from __future__ import annotations

import io
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "module" / "writer"))
import corpus  # noqa: E402
import coff21k  # noqa: E402

FAIL = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAIL.append(what)


def module(name: str, sync: list[int], extra: list | None = None) -> bytes:
    secs = [coff21k.Section("seg_sync", "PM", sync),
            coff21k.Section("seg_name", "DM", [ord(c) for c in name] + [0])] + (extra or [])
    return coff21k.build(secs, [])


def main() -> int:
    decode_bin = sys.argv[1]
    # The corpus must lie outside the repository (D-041), so the work directory is a fresh system temp directory
    # (argv[2], under the build tree, only receives a copy of the summary for inspection).
    work = Path(tempfile.mkdtemp(prefix="lab-corpus-test."))
    try:
        rc = run(decode_bin, work)
        out = Path(sys.argv[2])
        out.mkdir(parents=True, exist_ok=True)
        if (work / "corpus" / "survey" / "summary.md").exists():
            shutil.copy(work / "corpus" / "survey" / "summary.md", out / "summary.md")
        return rc
    finally:
        shutil.rmtree(work, ignore_errors=True)


def run(decode_bin: str, work: Path) -> int:
    c = work / "corpus"

    # 1. a corpus inside the repository is refused
    try:
        corpus.corpus_dir(str(ROOT / "corpus"))
        check(False, "corpus inside the repository refused")
    except corpus.CorpusError:
        check(True, "corpus inside the repository refused")

    # 2. classifier against the TR opcode prefixes (Appendix A figures)
    for w, t in ((0x013E00130259, "T2"), (0xAE020000C106, "T15"), (0x11020000C106, "T14"), (0x0F0000000000, "T17"),
                 (0x200000130259, "T1"), (0x000000000000, "T21"), (0x0E0000000000, "T13"), (0x180400000000, "T24"),
                 (0x700000000000, "T5"), (0x600000000000, "T4"), (0x900000000000, "T16"), (0x1F0000000000, "reserved")):
        check(corpus.classify(w).startswith(t), f"classify {w:012x} -> {t}")

    # 3. ingest: zip member names are data, never paths
    good = module("Good", [0xAE020000C106, 0x013E00130259, 0x200000130259])
    lic = module("Lic", [0x000000000000], [coff21k.Section("seg_id", "DM", [1, 2, 3, 4, 5, 6])])
    scr = b"SC" + module("Scr", [0x013E00130259])[2:]   # 'SC' magic; the stub below restores 0x521c
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../../evil.dsp", good)
        z.writestr("dir/lic.DSP", lic)
        z.writestr("dir/scr.dsp", scr)
        z.writestr("dir/junk.dsp", b"\x01\x02junk")
        z.writestr("dir/readme.txt", b"ignored")
    (work / "in.zip").write_bytes(buf.getvalue())
    check(corpus.main(["--corpus", str(c), "ingest", str(work / "in.zip")]) == 0, "ingest zip")
    check(not (work / "evil.dsp").exists() and not (work.parent / "evil.dsp").exists(), "no path traversal")
    idx = corpus.read_tsv(c / "raw" / "index.tsv")
    check(len(idx) == 4 and {r[2] for r in idx} == {"plain", "SC", "unknown"}, "index rows and container kinds")
    corpus.main(["--corpus", str(c), "ingest", str(work / "in.zip")])
    check(len(corpus.read_tsv(c / "raw" / "index.tsv")) == 4, "re-ingest adds no duplicate rows")

    # 4. decode: unpinned tool refused; the stub restores the plain magic (stands in for sc_decode.py)
    stub = work / "tools" / "sc_decode.py"
    stub.parent.mkdir()
    stub.write_text("import sys\nd = open(sys.argv[1], 'rb').read()\nopen(sys.argv[2], 'wb').write(b'\\x1c\\x52' + d[2:])\n")
    check(corpus.main(["--corpus", str(c), "decode", "--sc-decode", str(stub)]) == 2, "unpinned sc_decode refused")
    check(corpus.main(["--corpus", str(c), "decode", "--sc-decode", str(stub), "--allow-unpinned"]) == 0, "decode")
    st = {r[0]: r[2] for r in corpus.read_tsv(c / "plain" / "index.tsv")}
    want = {corpus.sha256(good): "plain", corpus.sha256(lic): "licensed", corpus.sha256(scr): "decoded"}
    check(all(st.get(h) == s for h, s in want.items()), "decode statuses plain / licensed / decoded")
    check("skipped" in st.values(), "unknown container skipped")
    check(not (c / "plain" / f"{corpus.sha256(lic)}.coff").exists(), "licensed module deleted")

    # 5. survey: per-word type and lab::v12 status
    check(corpus.main(["--corpus", str(c), "survey", "--decode-bin", decode_bin]) == 0, "survey")
    words = corpus.read_tsv(c / "survey" / "words.tsv")
    got = sorted((w[3], w[4].split()[0], w[6]) for w in words)
    check(got == sorted([("ae020000c106", "T15", "ok"), ("013e00130259", "T2", "ok"),
                         ("200000130259", "T1", "unsupported"), ("013e00130259", "T2", "ok")]), "survey words")
    mods = {r[1] for r in corpus.read_tsv(c / "survey" / "modules.tsv")}
    check(mods == {"Good", "Scr"}, "survey module names (licensed module absent)")
    md = (c / "survey" / "summary.md").read_text()
    check("fully inside contract v0.12: 1" in md and "decoded by lab::v12: 3 (75.0 %)" in md, "summary figures")
    print(f"integration.corpus.tools: {'FAIL' if FAIL else 'PASS'} ({len(FAIL)} failures)")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
