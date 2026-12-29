#!/usr/bin/env python3
"""integration.probeext.asm (D-040): lab-asm --probe-ext against the asm21k observations (g21k lane).

The two encoders were derived independently: the assembler lane from the TR (assembler/, never reading
research/g21k), the g21k lane from asm21k (research/g21k/fixtures/probe_ext_*.tsv, never reading assembler/).
For every original g21k probe source, lab-asm (placed like the g21k link stub: seg_sync at 0x9000,
_out0 = 0xC010, ret_sync = 0x8192) must
  * emit exactly the asm21k linked words when asm21k accepted, linked, and the TR agrees;
  * emit the TR word where asm21k's word departs from the TR (class VALUE-DIFFERS);
  * reject where the TR excludes the form or asm21k rejected, hung or failed to link;
  * otherwise either equal asm21k or reject ("narrower": lab-asm implements only P1-P5, PROBE-EXT.md).
A different accepted word is always a failure. Without --probe-ext, every source using a probe-ext form is
rejected; a source that lab-asm also assembles without the flag must give the same words both ways.
Usage: probeext_asm.py ROOT LAB_ASM
"""
from __future__ import annotations

import collections
import subprocess
import sys
from pathlib import Path

ROOT, LABASM = Path(sys.argv[1]), sys.argv[2]
FX = ROOT / "research/g21k/fixtures"
ARGS = ["--base", "0x9000", "--extern", "_out0=0xC010", "--extern", "ret_sync=0x8192", "--format", "words"]
REJECT_CLASSES = {"ACCEPTED-TR-EXCLUDES", "ACCEPTED-UNDEFINED", "LINK-FAIL", "HANG", "agree-reject"}


def tsv(name):
    lines = (FX / name).read_text().splitlines()
    head = lines[0].split("\t")
    return [dict(zip(head, l.split("\t"))) for l in lines[1:] if l]


def labasm(src: Path, ext: bool):
    r = subprocess.run([LABASM, *(["--probe-ext"] if ext else []), *ARGS, str(src)], capture_output=True, text=True)
    return (r.stdout.split() if r.returncode == 0 else None), r.stderr.strip()


def main() -> int:
    status = {r["source"]: r for r in tsv("probe_ext_status.tsv")}
    linked = collections.defaultdict(list)
    for r in tsv("probe_ext_linked.tsv"):
        if r["section"] == "seg_sync":
            linked[r["source"]].append((int(r["index"]), r["word"]))
    line_index = {(r["source"], r["line"]): int(r["index"]) for r in tsv("probe_ext_words.tsv") if r["section"] == "seg_sync"}
    dep = collections.defaultdict(list)
    for r in tsv("probe_ext_departures.tsv"):
        dep[r["source"]].append(r)
    count, fails, narrower = collections.Counter(), [], []
    srcs = sorted((FX / "probe_ext").glob("*.s"))
    for src in srcs:
        k = src.stem
        st = status.get(k)
        if st is None:
            fails.append(f"{k}: no asm21k status row")
            continue
        got, err = labasm(src, True)
        rows = dep.get(k, [])
        must_reject = (st["status"] != "ok" or st["link"] != "ok"
                       or any(r["class"] in REJECT_CLASSES or r["tr_status"] != "word" for r in rows))
        if must_reject:
            if got is None:
                count["reject (TR or asm21k)"] += 1
            else:
                fails.append(f"{k}: accepted by lab-asm, but the TR excludes it or asm21k did not link it")
            continue
        want = [w for _, w in sorted(linked[k])]
        for r in rows:
            if r["class"] == "VALUE-DIFFERS":
                want[line_index[(k, r["line"])]] = r["tr_word"]
                count["TR word over asm21k departure"] += 1
        if got is None:
            narrower.append(f"{k}: {err.splitlines()[0] if err else 'rejected'}")
            count["narrower (lab-asm rejects, asm21k valid)"] += 1
        elif got == want:
            count["equal"] += 1
            count["equal words"] += len(got)
        else:
            diff = next(i for i, (a, b) in enumerate(zip(got + ["-"] * len(want), want + ["-"] * len(got))) if a != b)
            fails.append(f"{k}: word {diff}: lab-asm {got[diff] if diff < len(got) else '-'} "
                         f"asm21k/TR {want[diff] if diff < len(want) else '-'}")
        plain, _ = labasm(src, False)
        if plain is not None and got is not None and plain != got:
            fails.append(f"{k}: words differ with and without --probe-ext")
        if plain is None:
            count["rejected without --probe-ext"] += 1
    for n in narrower:
        print("narrower " + n)
    for f in fails:
        print("FAIL " + f)
    print(f"integration.probeext.asm: {len(srcs)} sources; " + ", ".join(f"{k} {v}" for k, v in sorted(count.items())))
    if not count["equal"]:
        fails.append("no source compared equal")
    print("integration.probeext.asm: " + ("FAIL" if fails else "PASS"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
