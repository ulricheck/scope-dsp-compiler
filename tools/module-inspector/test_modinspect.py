#!/usr/bin/env python3
"""Deterministic offline tests for modinspect.py.

Usage: python3 -I test_modinspect.py CASE
Each CASE maps to one CTest named module_inspector.CASE. Exit 0 = pass.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True  # keep the source tree clean
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import make_synthetic  # noqa: E402
import modinspect  # noqa: E402

FIX = HERE / "fixtures"


def fail(msg: str) -> None:
    print(f"FAIL: {msg}")
    sys.exit(1)


def check(cond: bool, msg: str) -> None:
    if not cond:
        fail(msg)


def run(name: str, **kw) -> dict:
    return modinspect.inspect_file(str(FIX / name), **kw)


# --------------------------------------------------------------------------


def case_fixtures_reproducible() -> None:
    """Committed fixtures equal the deterministic generator output byte for byte."""
    gen = make_synthetic.fixtures()
    on_disk = sorted(p.name for p in FIX.iterdir())
    check(on_disk == sorted(gen), f"fixture set differs: {on_disk}")
    for name, data in gen.items():
        check(all(n.startswith("synthetic-") and n.endswith(".bin") for n in on_disk),
              "fixture naming")
        disk = (FIX / name).read_bytes()
        check(disk == data, f"{name}: committed bytes differ from generator "
              f"(sha {hashlib.sha256(disk).hexdigest()[:12]} vs "
              f"{hashlib.sha256(data).hexdigest()[:12]})")


def case_cli_json() -> None:
    """CLI emits one JSON object with the schema tag and exit 0."""
    p = subprocess.run([sys.executable, "-I", str(HERE / "modinspect.py"),
                        str(FIX / "synthetic-coff21k.bin")],
                       capture_output=True, text=True, timeout=60, check=False)
    check(p.returncode == 0, f"rc={p.returncode} stderr={p.stderr}")
    d = json.loads(p.stdout)
    check(d["schema"] == "lab.modinspect.v1", "schema")
    check(d["size"] == 301, f"size {d['size']}")
    # output must be stable across runs
    p2 = subprocess.run([sys.executable, "-I", str(HERE / "modinspect.py"),
                         str(FIX / "synthetic-coff21k.bin")],
                        capture_output=True, text=True, timeout=60, check=False)
    check(p.stdout == p2.stdout, "non-deterministic output")


def case_coff_plain() -> None:
    d = run("synthetic-coff21k.bin")
    c = d["coff"]
    check(c is not None and c["errors"] == [], f"coff errors {c and c['errors']}")
    check(c["header"]["nscns"] == 3, "nscns")
    names = [s["name"] for s in c["sections"]]
    check(names == ["syn_pm", "syn_dm", "syn_nam"], f"names {names}")
    pm, dm, nm = c["sections"]
    check(pm["space"] == "PM" and pm["word_bytes"] == 6 and pm["words"] == 4, "pm")
    check(dm["space"] == "DM" and dm["word_bytes"] == 5 and dm["words"] == 3, "dm")
    check(nm["words"] == 5, "name words")
    check(pm["reloc_types"] == {"2": 1, "3": 1}, f"relocs {pm.get('reloc_types')}")
    check(c["checks"] == {"headers_end_at_first_section": True,
                          "strtab_ends_at_eof": True}, f"checks {c['checks']}")
    syms = c["symbols"]
    check(syms["count"] == 3 and syms["undefined"] == 1, "symbol counts")
    check([s["name"] for s in syms["first"]] == ["syn_a", "a_long_symbol_name", "ext_imp"],
          "symbol names incl. string-table name")
    ss = d["strided_strings"]["items"]
    check(any(s["text"] == "SYNTH" and s["stride"] == 5 and s["char_offset"] == 182
              for s in ss), f"strided string not found: {ss}")


def case_coff_truncated() -> None:
    d = run("synthetic-coff21k-truncated.bin")
    check(d["coff"]["errors"] == ["section headers extend past end of data"],
          f"{d['coff']['errors']}")
    check("sections" not in d["coff"], "must stop before sections")


def case_coff_badcounts() -> None:
    d = run("synthetic-coff21k-badcounts.bin")
    check(any("exceeds cap" in e for e in d["coff"]["errors"]), f"{d['coff']}")


def case_scrambled_not_decoded() -> None:
    """'SC' magic is identified only; no COFF parse, protection note present."""
    d = run("synthetic-sc-magic.bin")
    check([m["label"] for m in d["magic"]] == ["scope-sc-scrambled"], f"{d['magic']}")
    check(d["coff"] is None, "must not parse scrambled container")
    check("not circumvented" in d.get("protection", ""), "protection note")
    src = (HERE / "modinspect.py").read_text()
    # guard: the tool must not contain a keystream/XOR descrambler
    for needle in ("^ ks", "keystream(", "descramble("):
        check(needle not in src, f"forbidden construct {needle!r} in tool")


def case_entropy() -> None:
    r = run("synthetic-random.bin")
    check(r["entropy"] > 7.9, f"random entropy {r['entropy']}")
    check(len(r["block_entropy"]) == 16, "blocks")
    e = run("synthetic-empty.bin")
    check(e["size"] == 0 and e["entropy"] == 0.0 and e["block_entropy"] == [], "empty")
    check(e["errors"] == [], f"empty errors {e['errors']}")
    check(modinspect.entropy(bytes(range(256))) == 8.0, "uniform 8 bits")
    check(modinspect.entropy(b"\0" * 99) == 0.0, "constant 0 bits")


def case_word_alignment() -> None:
    d = run("synthetic-words48.bin")
    by = {w["stride"]: w for w in d["word_alignment"]}
    s6 = by[6]
    check(s6["column_entropy"][2] == 0.0 and s6["column_entropy"][3] == 0.0,
          f"zero columns {s6['column_entropy']}")
    check(s6["column_entropy_spread"] > by[5]["column_entropy_spread"] + 5,
          "6-byte stride must stand out against 5-byte stride")
    check(s6["trailing_bytes_phase0"] == 0, "3072 bytes = 512 words")


def case_chunks() -> None:
    d = run("synthetic-tlv.bin")
    le = next(c for c in d["chunk_chains"] if c["layout"] == "tag4_len_u32le")
    check(le["chunks"] == 6 and le["exact_eof"], f"{le}")


def case_limits() -> None:
    d = run("synthetic-random.bin", max_bytes=1000, block=100, max_strings=0, window=64)
    check(d["bytes_read"] == 1000 and d["truncated"] and d["size"] == 4096, "max_bytes")
    check(len(d["block_entropy"]) == 10, "block count")
    check(d["strings"]["items"] == [], "string cap")
    check(d["heuristic_window"] == 64, "window")


def case_readonly_and_refusals() -> None:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "copy.bin"
        p.write_bytes((FIX / "synthetic-coff21k.bin").read_bytes())
        os.chmod(p, 0o444)
        st0 = os.stat(p)
        h0 = hashlib.sha256(p.read_bytes()).hexdigest()
        modinspect.inspect_file(str(p))
        st1 = os.stat(p)
        check(h0 == hashlib.sha256(p.read_bytes()).hexdigest(), "content changed")
        check(st0.st_mtime_ns == st1.st_mtime_ns and st0.st_mode == st1.st_mode,
              "metadata changed")
        d = modinspect.inspect_file(td)
        check(d["errors"] == ["not a regular file; refused"], "dir refused")
        d = modinspect.inspect_file(str(Path(td) / "missing"))
        check(d["errors"] and "stat failed" in d["errors"][0], "missing file")
    if os.path.exists("/dev/zero"):
        d = modinspect.inspect_file("/dev/zero")
        check(d["errors"] == ["not a regular file; refused"], "device refused")


def case_fuzz() -> None:
    """Seeded mutation fuzz: never raise, stay within a time bound per input."""
    rng = random.Random(21065)
    bases = [v for v in make_synthetic.fixtures().values() if v]
    worst = 0.0
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "m.bin"
        for i in range(400):
            b = bytearray(rng.choice(bases))
            op = rng.randrange(4)
            if op == 0:
                for _ in range(rng.randrange(1, 8)):
                    j = rng.randrange(len(b))
                    b[j] ^= 1 << rng.randrange(8)
            elif op == 1:
                b = b[:rng.randrange(len(b) + 1)]
            elif op == 2:
                j = rng.randrange(len(b) + 1)
                b[j:j] = rng.randbytes(rng.randrange(1, 64))
            else:  # plant plain COFF magic and random counts
                b[0:2] = b"\x1c\x52"
                if len(b) >= 20:
                    b[2:20] = rng.randbytes(18)
            p.write_bytes(bytes(b))
            t = time.perf_counter()
            try:
                d = modinspect.inspect_file(str(p))
                json.dumps(d)
            except Exception as e:  # pragma: no cover - failure path
                fail(f"seed 21065 mutation {i} op {op} raised {e!r}; "
                     f"input sha {hashlib.sha256(bytes(b)).hexdigest()}")
            worst = max(worst, time.perf_counter() - t)
    check(worst < 5.0, f"slowest mutation {worst:.2f}s")
    print(f"fuzz ok, 400 mutations, worst {worst * 1000:.1f} ms")


CASES = {k[5:]: v for k, v in dict(globals()).items() if k.startswith("case_")}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CASES:
        print("cases:", " ".join(sorted(CASES)))
        sys.exit(2)
    CASES[sys.argv[1]]()
    print(f"PASS {sys.argv[1]}")
