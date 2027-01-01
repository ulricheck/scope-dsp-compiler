# Host-writable param_array tables (module lane)

Status: built and tested offline (TEST). It has not run on the card (HYP there). The writer side is in
WRITER.md s.8.4. This file covers the host side, as the pin f13e583 models it. Line references are to the
snd-pulsar fork at f13e583 (`tools/`, `docs/`). The 6a1f116 loader files have the same `module_set_value` and
`_find_sym`, so `module.loader.tables_fork_old` gives the same result.

## 1. What the host calls

`Rack.module_set_value(mod, symname, value, index=0)`, at pulsar_modules.py:911-920. Its `self` is unused. It
returns one op, `("set", mod.dsp, addr, value, "<mod>.<sym>[<index>]")`.

1. **Lookup.** `_find_sym(mod.cls.obj, symname, True)` is at :199-204. It returns the first entry of the
   module's own COFF symbol table whose name is exactly `symname` and whose storage class is 2 (C_EXT). The match
   is case-sensitive. In the native code (docs/module_loading.md:70-71), a stored name of 8 characters or fewer
   is compared with `strncmp(8)`. The writer therefore refuses 8-character prefixes (WRITER.md s.8.4).
2. **Refusals.** The pin raises `LinkError` in these cases:
   - There is no such symbol, or it is not C_EXT. This includes `_priv`, `sync` and `_out<j>`, which are STAT.
   - The symbol is undefined (scnum ≤ 0). This includes the imports `input<i>` and `ret_sync` (:913-915).
   - The symbol is not in a DM section, or its section is not loaded (:916-918).
3. **Address.** `addr = mod.base[section] + sym.value − section.vaddr + index` (:919). The index counts DM
   words. It is not scaled by element size (every element is one 32-bit word) and not by 5 bytes. The section is
   the symbol's own section: seg_mod for our tables. `mod.base` is the placement chosen at this load, so the
   result is always relocated.
4. **No bounds check.** Any Python int is accepted as the index. The op then goes through `Board.set_value`
   (pulsar_loader.py:502-505), whose header is `((dsp | 0x10) << 21) | addr`. `send_msg` reads the DSP back from
   header bits 21-24 (:470-480). An address of 2^21 or more, or a negative one, therefore corrupts the DSP field
   of the message rather than failing.
5. **Reload.** The pin does not remember values. A new load uploads seg_mod from the file (the table's initial
   words are 0). The native code remembers each ModuleSetValue and replays it after a reload
   (docs/module_loading.md:207, :497). That is DOC-3P, not tested here.
6. **Namespace.** Module symbols are never linked across modules. Imports resolve against the OS and libraries
   only (pulsar_modules.py:443-463, docs/module_loading.md:114). A table symbol is therefore visible only through
   ModuleSetValue/GetValue and the pin's placed-symbol list (:410-419, used by disasm).

## 2. Measured on the pin (TEST, `module.loader.tables_fork`, `upstream_harness.py tables`)

| kernel | symbol | N | seg_mod word of e = 0 | index N lands on | index −1 lands on |
|---|---|---|---|---|---|
| seq3 | `seq3.pattern` | 8 | 11 | word 19 = `rows[0]` (kernel state) | word 10 = the input2 pointer word |
| ptable | `ptable.table` | 16 | 9 | word 25 = the MODE1 save word | word 8 = the input1 pointer word |

- The module was placed at seg_mod 0xC520 and at 0xD601. At both placements, every index 0..N−1 wrote exactly
  `seg_mod + priv_base + off + e`, equal to `reimpl_check.module_set_value`.
- Indices −1, N and N + 1 are accepted and give the next address in order.
- `_priv`, `input0`, `sync`, the upper-case name, the first 8 characters of the name, the name plus one character,
  and an unknown name were all refused.
- After unload, a 7-word DM allocation and a reload, the table moved with seg_mod (0xC520 to 0xC527). The pin
  replayed nothing, and the upload equalled the first one.

A write at index N or −1 corrupts kernel state, the MODE1 save word or an input pointer. An input pointer is the
address the sync code reads the pad from. **The daemon must check `0 <= index < N`.**

## 3. Execution (TEST, `module.loader.tables_exec[_fork]`)

- **Kernels.** ptable, seq3 and chordstep (the IR-SUBSET-V18 module texts, assembled with lab-asm
  `--contract 17`, written with tables/*.abi).
- **Setup.** Each kernel was linked at two placements. The table was written only through module_set_value:
  `link_image --table`, or with `--loader both` the pin's own load and `Rack.module_set_value`, whose images were
  identical. Each image was run on lab::v17 with MODE1 0x14FC, junk registers and I7 = 0 and 1.
- **Reimplementation path.** 96 runs per kernel (24 vectors).
- **Pin path.** 32 runs per kernel (8 vectors).
- **Result.** Outputs, state, rows and the table are bit-exact with the host C build (`module_table_host`,
  `-ffp-contract=off -fno-fast-math`). The step counts are the same across placements and I7.
- **Seed.** 21065.

## 4. Uncertainty and open items

- HYP: that the real Sim2k accepts a defined C_EXT symbol with a `.` in a module file. The docs name such
  symbols (`delayCorrection`, docs/module_loading.md:498), but not their character set. A fallback that keeps
  the rule unique is `<instance>__<slot>` with `__` banned inside identifiers. It would be a writer-only change.
- N is only in the .json. The pin has no symbol field that could carry it (aux entries are skipped,
  sc_decode.py:142-153).
- seq3's local area: with no MODE1 word and no Type 17 into the area, the writer counts the Type 14 transfer word
  as a scratch word. The module then has one spare word (WRITER.md s.8.4). Harmless. An exact rule would need the
  spill count from the `.abi`, or a header line from sharc-kc.
