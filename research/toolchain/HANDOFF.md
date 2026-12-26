# A4 toolchain research: HANDOFF

- **Base commit:** `aad6c51` (branch `lab/toolchain`)
- **Paths changed:** `research/toolchain/REPORT.md`, `research/toolchain/compatibility.csv`, `research/toolchain/HANDOFF.md`. Nothing outside `research/toolchain/` was touched.

## Commands

- Branch tests: `LAB_JOBS=4 bash scripts/test.sh`. Result: 2/2 passed (contract, vectors), using GCC 13.3.0.
- CSV check:

  ```
  python3 -I -c "import csv; r=list(csv.reader(open('research/toolchain/compatibility.csv',newline=''))); assert all(len(x)==13 for x in r)"
  ```

  Result: 13 data rows, 13 columns each, UTF-8 (ASCII subset), LF.
- Manual hashes: `sha256sum ~/sharc-manuals/*` matches `manuals.sha256`.
- Scratch clones (untrusted, outside the repo, not committed) are under `/tmp/claude-1000/s/467824994861/scratchpad/toolchain/`. Pinned commits are listed in REPORT.md section 8.
- MAME disassembler harness: scratch only, see REPORT.md section 3.1. Build command:

  ```
  /usr/bin/g++-13 -std=c++20 -O1 -w -I<shim> -I<mame sharc dir> sharc_dasm.cpp main.cpp
  ```

## Results and evidence

- **TEST, MAME decodes the reference word:** MAME `sharc_dasm.cpp` @ `d9c2ae3` decodes `013E00130012` as `F0 = F1 * F2`, matching the word derived by hand from TR A-32, B-2, B-62 and UM 3-15.
- **TEST, MAME gaps:** MAME prints IDLE16 `00A000000000` as `IDLE`, and CJUMP/RFRAME (`1804…`, `1844…`, `1900…`) as `?`.
- **TEST, asm21k build:** the g21k `asm21k` build fails under LP64 because of the `reloc.h` sizeof checks. It needs an ILP32 toolchain.
- **DOC, instruction types:** the 21065L TR defines instruction types 1–24. Type 23 is IDLE16 (`0x00A0…`, A-80) and type 24 is CJUMP/RFRAME (A-82).
- **DOC/OBS, type 5 conflict:** the type 5 layout in TR A-37 conflicts with the 214xx Ghidra module (`gen_sinc.py:1171`). 214xx tools are therefore not drop-in 21065L oracles.
- **Licences:** verified from LICENSE/COPYING files and file headers; see REPORT.md section 6.

## Top recommendations

1. MAME `sharc_dasm.cpp` (BSD-3-Clause file; MAME is GPL-2.0 as a whole), run as an out-of-tree decoder oracle with a divergence list.
2. ADI `asm21k` (GPL-2.0-or-later, mixed ADI headers), run as an independent encoder oracle in an ILP32 container.
3. aleph-void/ghidra-sharc (Apache-2.0), as a third opinion after filtering out 214xx-only forms.

For G3 and G4, write our own implementations.

## Uncertainty

- No tool here is validated against real 21065L silicon or a licensed simulator. All the sources trace back to ADI documents.
- Ghidra-Rare's "MAME bug" list is relative to the 214xx and has not been re-verified against the 21065L TR. The type 5 item is wrong for the 21065L.
- "No SHARC in binutils" and "no link ports on the 21065L" are HYP.

## Blockers

- **asm21k:** an ILP32 build needs `gcc-multilib`/`libc6-dev-i386` or an i386 container, which in turn needs approval to add a container or package. Not installed, because global packages may not be changed.
- **binutils tree:** sourceware blocked automated tree listing.

## Next check

1. The decoder and oracle lanes rebuild the MAME harness out of tree, then diff it against `decoder/cases.tsv` words.
2. Coordinator: decide whether an i386 container for asm21k is acceptable. If so, assemble `F0=F1*F2;` and expect `013E00130012`.
3. Verify each Ghidra-Rare MAME quirk against the TR figures.
