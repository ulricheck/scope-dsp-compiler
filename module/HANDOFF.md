# HANDOFF: module lane (G4 offline preparation, D-017)

- Branch `lab/module`.
- Base: main `0f0f78c` for the follow-up (no-op module, licence note, TRIAL-NOOP).
- The first delivery 8b8dc33 was on 9c2bc4c. It was fast-forwarded from c13e7a7 to pick up D-018 and
  `research/g21k/fixtures/asm21k_words.tsv`.
- Paths changed: `module/` only. No other directory and no sibling worktree was edited.
- External clone (untracked, outside all checkouts):
  `/home/ecku/projects/sharc-lab-external/module/snd-pulsar` at `ff06f2154de5a1fd07518792c2a24ff0b2a7b4bd`.

## Build and test

```
LAB_JOBS=4 bash scripts/test.sh                                   # Debug, build/ (upstream tests skip: 77)
LAB_SNDPULSAR_DIR=/home/ecku/projects/sharc-lab-external/module/snd-pulsar \
  CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-rel -DCMAKE_BUILD_TYPE=Release
cmake --build build-rel --parallel 4 && ctest --test-dir build-rel --parallel 4
```

Results (TEST, 2026-12-26, Ubuntu 24.04, GCC 13, Python 3):
- `scripts/test.sh`: 88/88 pass. `module.loader.upstream` and `module.encoder.sharc_dis` are skipped there
  because no checkout is configured.
- Clean Release build with `LAB_SNDPULSAR_DIR`: **88/88 pass, 0 skipped, 0 compiler warnings** (`-Werror`).
- There are 21 `module.*` tests.
- Mutation check (by hand, reverted): flipping the Type 15 D bit or changing COND fails 11 module tests,
  including every external check.

## Results

**Encoder** (ENCODER.md):
- External agreements:
  - coordinator words 8/8 (gain.tsv 5, review_cases ok rows 3);
  - asm21k 29/29 in-scope rows (D-018 fixture);
  - upstream sharc_dis (MAME tables) 11,272/11,272.
- Round trip with `lab::v2::decode`: 16,868,864 instructions, 0 mismatches. This is consistency only.

**Module** (WRITER.md): `labgain.dsp`, 885 bytes, sha256 `60ea5a232edbe37dfcbd55ff3a2de66a8ef0a6f646656455ec04259763773af0`.
- Plain 0x521c with sections seg_sync, seg_mod, seg_desc, seg_name. Imports: `input0`, `input1`, `ret_sync`.
- The inspector (tools/module-inspector, unchanged) parses it cleanly: both layout checks true, all fields as
  expected. The independent reader reports no errors.

**Cycles** (CYCLES.md):
- 5 cycles (DOC, UM ch. 13) + 1 entry margin (HYP) gives **syncCycles = 6**.
- At 60 MHz (A-2): budget 937, so 0.64 % (0.53 % for the DOC part alone).

**Loader.** Method and outcome:
1. *Upstream, host-only* (`module.loader.upstream`). The pinned upstream `pulsar_modules.PlutoDsp` runs
   `load`, `link_input`, `alloc_sync_output` and `unload` on our module, against a synthetic OS stub built by our
   writer. Safety measures:
   - upstream's `pulsar_modules` is op-generating by design and never touches hardware (pulsar_modules.py:7-12);
   - `sc_decode.load` is replaced by a plain-only loader that uses only `CoffObject`, and the descrambler is
     replaced by a function that raises;
   - an audit hook blocks socket, subprocess, ctypes, mmap and /dev, /sys, /proc, /run opens;
   - `execute()`, `pulsar_loader`, Board and SimBar are never used.

   Outcome:
   - The module links with no unresolved symbol and no `.ol` library.
   - Ops: UploadData seg_mod 9 words @0xC520, UploadCode seg_sync 5 @0x8200, patch 0x8202 := ret_sync,
     SetValue `_firstsync` = 0x8200.
   - `check_code` finds 1 branch target, all valid.
   - Connecting gives patches at 0x8200, 0x8201 and 0x8204 (Out goes to sync slot 0xC0A4).
   - Unload restores `_firstsync` → ret_sync, and both heaps return exactly to baseline.
   - Every result is identical to (2).
2. *Re-implementation* (`module.loader.reimpl`, `reimpl_negative`). The upstream checks are re-implemented from
   the source with file:line citations, without upstream code.
   - It rejects: no seg_desc, seg_mod2, a `.ol` import, inputN ≥ numIn, a missing ret_sync site, absolute
     symbols, scrambled magic, relocation type 7.
3. *Execution* (`module.loader.exec`). The relocated and connected seg_sync runs in the lab machine
   (lab::v2::run): 5 steps, Out = In·Vol in 1.31 written to slot + I7, the other half untouched, I7 ∈ {0, 1}.

## Follow-up: no-op module (operator trial step 1)

- `write_module.py --kind noop` builds `labnoop.dsp`: 509 bytes, sha256
  `62fa515901b1f130625b2f0fdfd29d13a79d46840c388eb360fe9dc47bd85b38`.
  - seg_sync is `JUMP ret_sync (DB); NOP; NOP`, there are no pads, syncCycles is 3 and the only import is
    `ret_sync`.
  - Details are in WRITER.md §6.
- NOP is the documented literal `000000000000` (TR p. A-77, Type 21).
  - All 5 asm21k `NOP;` rows agree, and upstream sharc_dis prints `NOP`.
  - The encoder still rejects NOP, because it is not a v0.2 form.
- 8 new tests, `module.noop.*`: build (sha pinned), nop_literal, inspector, reader, cycles, reimpl, upstream,
  exec. All pass.
- Execution: pure lab_machine returns `unsupported` at the first NOP. That is a contract gap, recorded and
  tested as such. The test harness then supplies only the TR NOP semantics with the contract bookkeeping: 3 steps,
  stop at ret_sync after both delay slots.
- The upstream GPL obligations are recorded in WRITER.md §7: runtime import only, nothing distributed, so none
  are triggered. The open item is a harness licence decision before any publication.
- The precise trial plan is now `TRIAL-NOOP.md`. It is **owner-gated, not authorised, do not run**.

## Request to the A5 / inspector owner (tools/ not edited)

- **Show the symbol index per relocation.** `modinspect.py` currently reports only a count of relocation types
  per section (`reloc_types`). Request: a bounded list of `{vaddr, symndx, symbol name, type}` per section, capped
  like the symbol list.
  - Minimal example: in `labgain.dsp`, section `seg_sync`, the inspector shows `{"2": 1, "3": 3}`. It cannot show
    that word 2 carries type 2 → symbol 2 `ret_sync` and words 0, 1, 4 carry type 3 → `input0`, `input1`, `_out`.
  - That mapping is what the loader patches (exit and input sites). Today only `module/writer/read_module.py`
    checks it.
- A symndx check that flags indices pointing at aux entries or past nsyms would also help.

## Evidence and uncertainty

| item | class | depends on | if wrong |
|---|---|---|---|
| bit layouts and opcodes | DOC (TR/UM pages in ENCODER.md) | A-1 (21065L) | a 21060/62 has the same type 2/8/15 layouts (HYP), but re-check the TR |
| Type 15 D sense | HYP A-7 (asm21k agrees) | A-7 | encoder D bit, all 0xAE/0xAF words and the module sha change |
| container, seg_* layout, relocation semantics | DOC-3P (FORMAT.md, upstream @ ff06f21) | — | **not verified against any real module bytes.** Compare with an authorized plain module (A5 A1) |
| loader acceptance | TEST on the upstream host code only | — | says nothing about the DSP OS (Q2) |
| cycle costs | DOC with conditions; entry stall HYP | A-1, A-4 (no errata) | errata could add stalls. Placement outside Block 1 would add cycles |
| budget | HYP | A-2 (60 MHz), pulsard 25 % reserve | 40 MHz gives 625, 66 MHz gives 1031. syncCycles is unchanged |
| target board/DSP | HYP | A-5 (Pulsar II, board 6), stub uses DSP1 | only the sync-slot base changes (0xC080 + 0x20·d) |
| OS symbol values in the stub | DOC-3P puls2os0 values (D-010); reserved ranges synthetic | — | real placement addresses differ. The module never embeds them (D3) |

Assumptions used: A-1, A-2, A-4, A-5, A-7, A-8 (DM 32-bit data in the machine exec test).

## Blockers / for the coordinator

- None for offline work.
- Inspector request: see the section above.
- Nothing in contracts v0.1/v0.2 needs to change.

## Next checks

1. Compare the writer's seg_mod/seg_desc conventions against an authorized plain module or SDK example
   (A5 ARTIFACT-REQUESTS A1). This is the largest remaining unknown.
2. A5 H2: confirm whether catalog cycles equal seg_desc[3], using such a module.
3. If v0.3 grows: extend the encoder form by form, each with asm21k rows as the external check.

## Operator no-op trial plan (owner-gated: PLAN ONLY, nothing executed; precise version: TRIAL-NOOP.md)

Preconditions:
- owner approval (A6 Q2, G5 rules);
- board identity confirmed (photos R3; A-1, A-2, A-5);
- isolated muted setup, monitoring disconnected;
- known restore procedure (pulsard reset, card re-boot);
- dated `status` captured before.

1. **Step 0, dry run on the operator machine.** `pulsar_modules.py link labgain.dsp --dsp N --ops` with the
   user's real OS image. Check:
   - zero unresolved symbols;
   - no library pulled in;
   - ops of the same shape as above (2 uploads, 1 patch, 1 SetValue);
   - addresses inside the PM/DM heaps.
   Compare with `reimpl_check.py` (D5). No DSP access in this step.
2. **Step 1, no-op module.** `labnoop.dsp` (`--kind noop`). The full procedure is in TRIAL-NOOP.md. Load and unload it on an empty DSP (3–5). Pass: `status` heap counts and the chain
   return exactly to baseline, audio path unaffected.
3. **Step 2, gain module unconnected.** Load it on an empty DSP. Its inputs read `_null`, so it writes zero to its
   own output word. Pass: the DSP keeps running (wclk advancing), `status` budget increases by 6, unload restores
   the baseline.
4. **Step 3 (separate review, G5).** Connect it to a test signal at conservative levels. Compare against the
   oracle and machine. Thresholds must be set beforehand.

Abort on any hang: reset through pulsard and record the logs. Exchange files only. Agents run none of these steps.
