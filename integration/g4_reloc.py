"""integration.g4.reloc (coordinator): lab.obj.v1 against asm21k COFF (MODULE-PACKAGING §5, G4-A1).

For each source, given the asm21k tables written by research/g21k/build/reloc_table.sh
(reloc_g4_{status,words,relocs,symbols,linked}.tsv or reloc_{...}.tsv in TABLE_DIR):
- lab-asm --format obj must accept the source exactly when it is listed as comparable;
- the word counts are equal;
- relocations against externs: (word, type, symbol, field) equal;
- internal references compared at the linked level: both objects, with the loader rule of
  MODULE-PACKAGING §1 applied, give identical words at two seg_sync bases with the same extern
  values; at the ld21k base the asm21k image must also equal ld21k's linked words.
Every source not listed as comparable must be rejected by lab-asm.
A negative control reruns the comparison with one bit flipped in the first relocated field of every
lab object (and, separately, in the first non-relocated word); every comparable source must fail.
Usage: g4_reloc.py LAB_ASM SRC_DIR TABLE_DIR PREFIX COMPARABLE[,..]
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

labasm, src, tables, prefix, comparable = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], set(sys.argv[5].split(","))
BASES = (0x9000, 0x8A37)
W24, W32 = (1 << 24) - 1, (1 << 32) - 1


def table(name: str) -> list:
    with open(tables / f"{prefix}_{name}.tsv", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def field(word: int, t: int) -> int:
    return word & (W32 if t == 3 else W24)


def put(word: int, t: int, v: int) -> int:
    m = W32 if t == 3 else W24
    return (word & ~m) | (v & m)


def apply(words: list, relocs: list, base: int, ext: dict) -> list:
    """relocs: (index, type, symbol, defined). Loader rule (§1): field = addend for externs,
    sym.value + addend for defined symbols (single section at offset 0)."""
    out = list(words)
    for i, t, s, defined in relocs:
        f = field(words[i], t)
        if f >> (31 if t == 3 else 23) & 1:
            f -= (1 << 32) if t == 3 else (1 << 24)
        v = (base + f) if defined else (ext[s] + f)
        if t == 6:
            v -= base + i
        out[i] = put(words[i], t, v)
    return out


def main(mutate: str = "") -> int:
    words = table("words")
    relocs = table("relocs")
    syms = table("symbols")
    linked = table("linked")
    status = {r["source"]: r for r in table("status")}
    bad = 0
    n_ext = n_int = 0
    for s in sorted(p.stem for p in src.glob("*.s")):
        p = subprocess.run([labasm, "--format", "obj", str(src / f"{s}.s")], capture_output=True, text=True)
        if s not in comparable:
            if p.returncode == 0:
                print(f"FAIL {s}: lab-asm accepted a source outside the comparable set")
                bad += 1
            continue
        if p.returncode or status.get(s, {}).get("status") != "ok":
            print(f"FAIL {s}: lab-asm rc={p.returncode} {p.stderr[:160]} asm21k={status.get(s, {}).get('status')}")
            bad += 1
            continue
        obj = json.loads(p.stdout)
        lw = [int(w, 16) for w in obj["words"]]
        if mutate == "reloc" and obj["relocs"]:
            lw[obj["relocs"][0]["word"]] ^= 1
        elif mutate == "word":
            free = [i for i in range(len(lw)) if i not in {x["word"] for x in obj["relocs"]}]
            if free:
                lw[free[0]] ^= 1 << 40
        aw_rows = [r for r in words if r["source"] == s]
        if {r["section"] for r in aw_rows} != {"seg_sync"}:
            print(f"FAIL {s}: asm21k sections {sorted({r['section'] for r in aw_rows})}")
            bad += 1
            continue
        aw = [int(r["word"], 16) for r in sorted(aw_rows, key=lambda r: int(r["index"]))]
        if len(aw) != len(lw):
            print(f"FAIL {s}: {len(aw)} asm21k words vs {len(lw)}")
            bad += 1
            continue
        ar = [r for r in relocs if r["source"] == s]
        a_ext = {(int(r["index"]), int(r["r_type"]), r["symbol"].lower(), r["field"].lower()) for r in ar if r["scnum"] == "0"}
        l_ext = {(x["word"], x["type"], x["symbol"].lower(), f"{field(lw[x['word']], x['type']):0{8 if x['type'] == 3 else 6}x}")
                 for x in obj["relocs"] if x["symbol"] != "sync"}
        # asm21k writes a 24-bit field as 8 hex digits? normalise to the field width
        a_ext = {(i, t, sy, f"{int(f, 16) & (W32 if t == 3 else W24):0{8 if t == 3 else 6}x}") for i, t, sy, f in a_ext}
        if a_ext != l_ext:
            print(f"FAIL {s}: extern relocations differ: asm21k-only {sorted(a_ext - l_ext)} lab-only {sorted(l_ext - a_ext)}")
            bad += 1
        n_ext += len(l_ext)
        n_int += sum(1 for r in ar if r["scnum"] != "0")
        # extern values from the ld21k link, else synthetic
        ext = {}
        for r in ar:
            if r["scnum"] == "0" and r["linked_field"] not in ("", "-"):
                t = int(r["r_type"])
                ext[r["symbol"].lower()] = (int(r["linked_field"], 16) - int(r["field"], 16)) & (W32 if t == 3 else W24)
        for k, x in enumerate(sorted({x["symbol"].lower() for x in obj["relocs"]} - {"sync"} - set(ext))):
            ext[x] = 0xC000 + 0x10 * k
        a_rel = [(int(r["index"]), int(r["r_type"]), r["symbol"].lower(), r["scnum"] != "0") for r in ar]
        l_rel = [(x["word"], x["type"], x["symbol"].lower(), x["symbol"] == "sync") for x in obj["relocs"]]
        for b in BASES:
            ai, li = apply(aw, a_rel, b, ext), apply(lw, l_rel, b, ext)
            if ai != li:
                d = [(i, f"{a:012x}", f"{l:012x}") for i, (a, l) in enumerate(zip(ai, li)) if a != l]
                print(f"FAIL {s} base {b:x}: linked words differ (index, asm21k, lab) {d[:4]}")
                bad += 1
        lk = sorted((r for r in linked if r["source"] == s), key=lambda r: int(r["index"]))
        if lk:
            b = int(lk[0]["address"], 16)
            ai = apply(aw, a_rel, b, ext)
            if [int(r["word"], 16) for r in lk] != ai:
                print(f"FAIL {s}: the loader rule does not reproduce ld21k at {b:x}")
                bad += 1
        print(f"{s}: {len(lw)} words, {len(l_ext)} extern relocations equal; linked equal at {', '.join(f'{b:x}' for b in BASES)}"
              + (" and ld21k" if lk else ""))
    print("PASS" if not bad else f"FAIL ({bad})")
    print(f"total extern relocations {n_ext}, asm21k internal relocations {n_int}")
    return 1 if bad else 0


if __name__ == "__main__":
    rc = main()
    for m in ("reloc", "word"):
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            main(m)
        caught = len({l.split()[1].rstrip(":") for l in buf.getvalue().splitlines()
                      if l.startswith("FAIL ") and not l.startswith("FAIL (")} & comparable)
        print(f"negative control {m}: {caught} failing sources")
        if caught < len(comparable):
            print(f"FAIL negative control {m}: expected every comparable source to fail")
            rc = 1
    sys.exit(rc)
