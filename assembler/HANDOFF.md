# assembler lane HANDOFF (D-028)

- **Branch:** lab/assembler
- **Worktree:** <projects>/sharc-lab-workers/assembler
- **Base commit:** af5c506 (main, D-053, contract v0.17; `git merge --ff-only main` from 5a31084) for the D-053
  section; 4c7f2f2 (main, D-051, contract v0.16; `git merge --ff-only main` from 0b2ed4d) for the D-051
  section; 7b5583a (main, D-045, PROBE-EXT P1 extended; fast-forwarded from 4062c90) for the D-045
  section; 5627bc4 (main, contract v0.13, D-042; `git merge main` fast-forwarded from 76e2212) for the
  v0.13 section; a954055 (coord/t3r3, fast-forwarded for the probe-ext follow-up); the probe-ext
  section was on 27281e1 (main + PROBE-EXT.md, D-040), fast-forwarded from eabc907;
  the v0.11 section below was on 8801cce, earlier sections on 5d5b489

## D-053 (contract v0.17): MODE1 = DM(<addr32>), BIT SET / CLR MODE1

- **What changed:** `lab-asm --contract 17` (`Options::contract = 17`) accepts everything `--contract 16` does plus
  `MODE1 = DM(<addr32>)` (Type 14 load, also `DM(sym [+|- k])` with an abs32 / lab.obj.v1 type 3 relocation),
  `BIT SET MODE1 0x00010000` and `BIT CLR MODE1 0x00010000` (Type 18). New `encode(const lab::v17::Instruction&)`,
  `op_name(lab::v17::Op)`, `op_from_name_v17`, `Item::ins17`; `--contract 17 --encode` takes the three op names.
  Default and 13..16 output is unchanged, diagnostics included.
- **Words (DOC: TR p. A-63 Type 14, p. A-72 Type 18, p. A-19 BOP, pp. A-24..A-26 SREG/UREG):**
  `MODE1 = DM(0xC000);` 107b0000c000, `BIT SET MODE1 0x00010000;` 140b00010000, `BIT CLR MODE1 0x00010000;`
  142b00010000. Type 18: BOP 39-37, bit 36 blank (0) in the page render, SREG 35-32 = 1011 (MODE1's row in column
  0111 of Table A-9). TEST: the existing asm21k fixture rows `BIT SET MODE1 0x1000;` 140b00001000 and `BIT CLR MODE1
  0x1000;` 142b00001000 (research/g21k/fixtures/asm21k_words.tsv, f10_misc.asm) equal encode(v17) for mask 0x1000.
  The Type 14 load has no asm21k row yet; it differs from the asm21k-checked v0.11 store only in D (bit 40).
- **Decisions (please confirm):**
  - **Masks other than 0x00010000: lab-asm --contract 17 refuses them** (DOMAIN_V17 s.2 diagnostic). The encoder
    accepts every mask (encodable; the domain is the machine's check), so such words are still available through
    `--contract 17 --encode`. Refuse rather than warn: lab-asm has no warning channel, and every other
    out-of-contract form is an error.
  - TGL / TST / XOR, other SREGs, `IF c` on either form, MODE1 loads in Types 3 / 4 / 5 / 15 / 17 and PM, parallel
    clauses: refused at 17 with v0.17 diagnostics.
  - **Placement:** `assemble()` at 17 refuses a v0.17 form in delay slot 1 or 2 of a `(DB)` branch and at the end
    address of a DO loop (Type 12 label or (PC, n), Type 13), when both are in the same source. `assemble_statement`,
    slots reached from outside the source and loop ends outside it are left to the machine (unsupported).
  - The DOMAIN_V17 s.3 settling rule and the MODE1 load value rule are not checked by lab-asm (execution-dependent;
    machine).
- **Paths changed** (assembler/ only): `include/lab_assembler/{encode,assemble}.hpp`, `src/{encode,assemble,main}.cpp`,
  new `tests/v17.cpp`, `tests/v17.py`, `V17_MODE1_WORDS.tsv`, `CMakeLists.txt`, `tests/v16.cpp` and `tests/v16.py`
  (the "bad contract value" checks used 17, now 18), `ENCODING.md` (section "Contract v0.17"), `README.md`, this file.
- **Tests:** `assembler.v17.words` (129 checks: table = TR fields = lab-asm = encode(ins17), negatives with their
  diagnostics, the refused masks encodable, the three words above literally, names), `assembler.v17.refuse` (4662:
  every row refused at default / 13..16 / --probe-ext with the unchanged diagnostic; 2000 seeded masks refused in text
  and encodable; malformed forms; 11 placement refusals and 5 accepted placements; encoder bad_cond / bad_cop /
  bad_field / bad_op; contract values), `assembler.v17.roundtrip` (200067: 40000 seeded addresses text -> word -> TR
  fields -> encode; masks through the encoder and back; symbolic and relocatable MODE1 load; 19 v0.16 statements equal
  at 16 and 17; 40000 seeded encode(v17) == encode(v16), seed 1717), `assembler.v17.cli` (4 formats, the DOMAIN_V17
  s.4 save / set / restore object with type 3 relocations, --extern, negatives, placements, 6 refusing option sets,
  --encode, the asm21k BIT rows, usage), `assembler.v17.normal` (160 sources x 3 modes: --contract 17 == 16).
- **Build/test:** `LAB_JOBS=24 bash scripts/test.sh` (GCC 13, Debug): 100% passed, 748/748 (0 failed; 41 skipped, none an assembler test: module fork/upstream checkouts and sharc_dis, studio_kit rehearsals and t3r6.guards, research.g21k probeext/probeextirq/v16sz fixtures). The five assembler.v17.* tests pass. Release (gcc-13,
  `-DCMAKE_BUILD_TYPE=Release`, 24 jobs, every target, -Werror): 0 warnings, 0 errors; `ctest -R ^assembler\.` there
  36/36.
- **Evidence:** DOC (TR layouts and tables), TEST (asm21k Type 18 rows). Not OBS.
- **Uncertainty:** the SREG reading (4-bit row of column 0111) is an inference from the TR text "0-15 (see Universal
  Register Codes)"; the asm21k MODE1 rows confirm it for MODE1. No decoder-lane cross-check (lab::v17::decode was
  being written in parallel; not used).
- **Next check:** g21k lane: asm21k words for `MODE1 = DM(<addr32>)` and the RND32 BIT rows against
  V17_MODE1_WORDS.tsv; decoder lane: lab::v17::decode of the table words; sharc-kc: emit the s.4 sequence and call
  lab-asm with `--contract 17`.

## D-051 follow-up: Release build fix (lab-asm --encode)

- **Base:** main cc88109 (fast-forwarded). GCC 13 at -O2 reported `-Werror=maybe-uninitialized` on the
  `std::optional` cond in `encode_mode` after `reset()` (false positive). `src/main.cpp` now keeps a plain
  `lab::v16::Cond` plus a `cond_ok` flag; behaviour unchanged (sz / not_sz still need `--contract 16`).
- **Checks:** Release build (gcc-13, `-DCMAKE_BUILD_TYPE=Release`, 24 jobs) of every target: 0 warnings, 0 errors;
  `ctest -R assembler` there 31/31. `LAB_JOBS=24 bash scripts/test.sh` (Debug): 702/702 passed, 29 skipped
  (fork/upstream checkouts, studio-kit rehearsals and t3r6.guards, the g21k probe-ext and v16sz fixtures,
  module.encoder.sharc_dis); none of them is an assembler test.

## D-051 (contract v0.16): conditions SZ and NOT SZ

- **What changed:** with `--contract 16` (`Options::contract = 16`), lab-asm accepts `IF SZ` / `IF NOT SZ`
  (COND 8 / 24, UM Table 3-4 pp. 3-13/3-14, DOC) in every position where it accepts IF EQ..GT: Type 2 compute
  (ALU / shifter / ...), Type 6 immediate shift, Type 8 JUMP/CALL absolute and (PC, n) (with (DB)), Type 9
  (PC, n) with ELSE, Type 9 jump_pc6 + compute (B1), Type 11 RTS (with (DB) / ELSE), Type 3 dm_load_post /
  dm_store_post (B3). DO UNTIL SZ / NOT SZ stays refused (DOMAIN_V16 s.2, new diagnostic at 16 only). No other
  condition added (SV, TF, AC, ... unchanged).
- **How v16 is selected (decision, please confirm):** no contract-level option existed in lab-asm. Added
  `--contract 13|14|15|16` (the integration scripts already use `--contract 13|14|15` for g3v13.py, so the
  spelling matches). Default 15; 13/14/15 are identical (lab::v14/v15 reuse the v13 Instruction). Without 16
  every SZ statement is refused with the unchanged v0.10 diagnostic, so no caller output changes: the
  integration CMake targets, check.py, probe_ext.py, v11/v13 tests and the sharc-kc `.s` sources call lab-asm
  without the option (`assembler.v16.normal`: every repository source byte-identical across default and
  --contract 13..16). `--contract 16 --encode` accepts cond names `sz` / `not_sz` (option before `--encode`).
  sharc-kc (experimental/llvm-sharc) emits no SZ conditions today; when it does, its lab-asm calls need
  `--contract 16`.
- **Implementation:** parse with the stand-in EQ (same acceptance and diagnostics as IF EQ), then `finish()`
  sets COND 37-33 = 8 / 24 and cross-checks against the new `encode(const lab::v16::Instruction&)` (eq word
  with COND swapped after checking the eq/ne words differ only in COND 37-33; do_until + sz is bad_cond;
  always..gt identical to encode(v13)). New `Item::ins16` (lab::v16 view; for SZ items the only view, older
  views op 255/255/127/63), `cond_name(lab::v16::Cond)`, `cond_from_name_v16`, `assemble_statement(...,
  contract)`. Encoding derived from the existing encoder tables and the manual only; research/g21k and
  decoder sources were not used for the encoding.
- **Word table:** `assembler/V16_SZ_WORDS.tsv` (26 accepted rows, 2 negative: `DO end1 UNTIL SZ;`, `IF SV R5 =
  PASS R6;`). Each word is rebuilt from the TR type layouts in tests/v16.cpp. One TR example word (TR p. A-39
  `IF NOT SZ R3=FEXT R1 BY 8:4;` -> 023008100831) matches (DOC).
- **Paths changed** (assembler/ only): `include/lab_assembler/{assemble,encode}.hpp`,
  `src/{assemble,encode,main}.cpp`, new `tests/v16.cpp`, `tests/v16.py`, `V16_SZ_WORDS.tsv`, `CMakeLists.txt`,
  `ENCODING.md` (section "Contract v0.16"), `README.md`, this file.
- **Tests:** `assembler.v16.words` (234 checks: table = TR fields = lab-asm = encode(ins16), negatives, names),
  `assembler.v16.roundtrip` (120818 checks: every row vs its IF EQ..GT twins at 15 and 16, words equal except
  COND, ins16 = twin's ins13 with cond swapped; seeded 40000 encode(v16) vs encode(v13), seed 1616),
  `assembler.v16.refuse` (316 checks: default/13/14/15/--probe-ext refuse every row with the old diagnostic;
  DO UNTIL SZ/NOT SZ at 16; other conditions unchanged; forms refusing IF EQ refuse IF SZ; bad contract
  values), `assembler.v16.decode` (81 checks, built with the decoder lane's lab::v13::decode: EQ twins decode
  to ins13, SZ words do not decode in v0.13), `assembler.v16.cli` (4 output formats, refusals, --encode,
  usage), `assembler.v16.normal` (every repository source, 3 option sets x 4 contract values).
- **Build/test:** `LAB_JOBS=24 bash scripts/test.sh` (GCC 13, Debug): 100% passed, 679/679 (0 failed; 28 skipped as on main: module fork/upstream checkouts, studio_kit rehearsals, research.g21k.probeext{,irq}.fixture). The six assembler.v16.* tests pass, assembler.v16.decode ran (not skipped).
- **Evidence:** DOC (UM Table 3-4 codes, TR type layouts, one TR example). Not OBS: no asm21k or hardware check
  by this lane.
- **Uncertainty:** none on COND (the field and codes are unambiguous). The default level 15 is a choice; if
  the coordinator wants 16 as default later, it is one line (and the SZ refusal tests move).
- **Next check:** g21k lane: compare the V16_SZ_WORDS.tsv rows with asm21k (DOMAIN_V16 s.2 requires at least
  one form per condition field). The decoder lane's lab::v16::decode should then accept these words.

## D-045 (T3 round 5): PROBE-EXT P1 stores of IRPTL, IMASK, IMASKP

- **What changed:** with `--probe-ext`, P1 also accepts `DM(<addr32>) = S;` (Type 14) and `DM(<data32>, Ia) = S;`
  (Type 15, Ia = I0-I7) for S = IRPTL, IMASK, IMASKP, with symbolic operands relocated as for the other P1
  sources (abs32 fixup; lab.obj.v1 type 3). P1 is now ASTAT, STKY, CURLCNTR, LCNTR, IRPTL, IMASK, IMASKP.
  `ProbeUreg` gained `irptl`, `imask`, `imaskp` (`probe_ureg_code` / `probe_ureg_name`).
- **UREG codes (DOC, TR Table A-9 p. A-26, read from the table myself):** column 0111, rows 1001 / 1101 / 1111:
  IRPTL = 0x79, IMASK = 0x7D, IMASKP = 0x7F. Consistent with the neighbours already in use (MODE1 0x7B row 1011,
  ASTAT 0x7C row 1100, STKY 0x7E row 1110).
- **Words (DOC, Type 14 p. A-63, Type 15 p. A-66):** `DM(0xC106) = IRPTL;` 11790000c106, `DM(0xC106) = IMASK;`
  117d0000c106, `DM(0xC106) = IMASKP;` 117f0000c106, `DM(0x1, I7) = IRPTL;` af7900000001, `DM(0x1, I7) = IMASK;`
  af7d00000001, `DM(0x1, I7) = IMASKP;` af7f00000001. Derived without reading research/g21k outputs for these
  forms; the asm21k comparison (OBS) is the g21k lane's.
- **Still rejected:** without `--probe-ext`, every such store with the pre-D-040 message ("store of IMASK is not
  in the contract ..."; assembler.v11.text, assembler.probeext.reject, v13 text). With and without the option:
  every load (`IMASK = DM(...)` in Types 3/14/15), `Rk = IMASK`, `IMASK = Rk|<data>|MODE1`, `BIT SET|CLR` on them,
  `PM(...) = IMASK`, `IF c DM(...) = IRPTL`, `DM(Ia, Mb) = IMASKP`; every other system register (MODE2,
  USTAT1/2, PX/PX1/PX2, PC, PCSTK, PCSTKP, LADDR, FADDR, DADDR).
- **Contract unchanged:** the decoder is not touched; `assembler.probeext.decode` checks that every P1 word (all
  seven S, Types 14/15, I0-I7) is rejected by lab::v11::decode and, new, by lab::v13::decode (= lab::v14) when
  the decoder lane's v0.13 source is built (CMake detects it as for v0.11; `LAB_ASM_V13_DECODE`).
- **Paths changed** (assembler/ only): `include/lab_assembler/{probe_ext,assemble}.hpp`,
  `src/{probe_ext,assemble}.cpp`, `tests/{probe_ext.cpp,probe_ext.py,probe_ext_expected.tsv,v13.cpp,v13.py}`,
  `CMakeLists.txt`, `ENCODING.md`, `README.md`, this file.
- **Tests:** probe_ext.cpp: kUregs + 3 (every form x I0-I7 x 6 values, MODE1
  cross-check, seeded draws over 7 S), the six literal words above in encode and text, loads/writes/other
  registers rejected, `DM(_out0, I7) = IMASKP;` + two more in lab.obj.v1 (words, type 3 relocs, addends 0/2/-3)
  and with `--extern _out0=0xC010`. probe_ext.py: fixture 127 rows (+33: 3 x 11 TR rows + `DM(0x1, I7) = S`
  rows `p1x_*`), obj check for the three registers (and rejection without the option), 13 new reject texts.
  v13.py: pinned "p1 rejected" 44 -> 80, P1 diagnostic regex includes the three; v13.cpp: P1 stays probe-only for
  all seven.
- **Build/test:** `LAB_JOBS=4 bash scripts/test.sh` (GCC 13 via scripts/test.sh, Debug): 100% passed, 601/601
  (skips as before: module/studio rehearsals, research.g21k.probeext.fixture). probeext.encode 31102 checks,
  text 20026, decode 11132; v13.text 27108; v11.text 40090.
- **Uncertainty:** none on the fields (table and layouts are unambiguous). Not checked on hardware or asm21k by
  this lane. The research/g21k probe corpus pins in v13.py (`PINNED`) are unchanged; if the g21k lane adds
  sources with the new forms, those pins move (their counts, not these words).
- **Next check:** compare the six words with the independent asm21k fixture rows (g21k lane, OBS).


- **What changed:** lab-asm without `--probe-ext` accepts B1 = P2 `IF c JUMP (PC, n|label), <compute>;`, B2 = P3
  `MODIFY (Ia, Mb);`, B3 = P4 `IF c Rn = DM(Ia, Mb);` / `IF c DM(Ia, Mb) = Rn;`, B4 = P5 `DO label UNTIL c;`, with
  the same parse and the same words as the `--probe-ext` path. P1 (stores of ASTAT, STKY, CURLCNTR, LCNTR) still
  needs the option.
- **Encoder API:** new `encode(const lab::v13::Instruction&)`, `op_name(lab::v13::Op)`, `op_from_name_v13`
  (encode.hpp). Ops `modify` (ireg, mreg) and `do_until` (imm = raw RELADDR24, cond = termination), jump_pc6 with
  cond + cop and no ELSE / (DB), conditional dm_load_post / dm_store_post; every other v0.11-range instruction
  goes through `encode(lab::v11::Instruction)` unchanged. B2/B4 words come from `encode_probe` (P3/P5); B1/B3 are
  the TRUE-form word with COND 37-33 replaced. `finish()` cross-checks every v0.13 word against `encode_probe`.
  `Item::ins13` (new) holds the v0.13 instruction; for P2-P5 items `ins11/ins10/ins` hold op 255/127/63.
  `lab-asm --encode` now reads lab::v13 names (a superset; v0.11 lines unchanged).
- **Rejections (narrower than the hardware, each with a diagnostic):** B1 with `(DB)`, CALL, RTS or an absolute
  target; `IF c` with Type 3 premodify `DM(Mb, Ia)` (new message "conditional Type 3 premodify move ...
  DOMAIN_V13 B3") or Type 4; DO UNTIL outside EQ NE LT GE LE GT (LCE keeps the old "without an LCNTR load"
  message); **DO UNTIL with end label < DO address + 3** ("the loop body must hold at least 3 instructions (end
  label >= DO address + 3, DOMAIN_V13 B4); here end - DO = n"), in every frame (with `--object` the check uses
  the label distance, not the raw field).
- **Decision / departure (please confirm):** with `--probe-ext`, a DO UNTIL whose body is under 3 instructions
  (including self and backward ends) is still accepted, as a probe-only item (`Item::probe` set). Reason: the
  PROBE-EXT P5 spec has no body rule, and the g21k corpus (p5_eq.s ... p5_ne.s: end distances 1 and 2) and
  tests/probe_ext_expected.tsv (p5_eq, p5_ne, p5_self) compare those words with asm21k. So `--probe-ext` = v0.13
  + P1 + short DO UNTIL; every statement accepted without the option gives the same word with it. If the
  coordinator wants short bodies rejected with the option too, it is a one-line change in `finish()`.
- **Paths changed** (assembler/ only): `include/lab_assembler/{encode,assemble}.hpp`, `src/{encode,assemble,main}.cpp`,
  `tests/{check.py,unit.cpp,probe_ext.cpp,probe_ext.py}`, new `tests/v13.cpp`, `tests/v13.py`, `CMakeLists.txt`,
  `ENCODING.md` (new section "Contract v0.13"), `README.md`, this file.
- **Tests:**
  - new `assembler.v13.encode` (22527 checks, seed 1313, 20000 seeded): B1 7 compute classes x 6 conds x 5
    RELADDR, B2 64, B3 768, B4 48 against TR field builders and `encode_probe`; 40 rejections; name round trip;
    seeded differential: 19821 v0.11-range instructions give the same word, error and reason as
    `encode(v11)`, 179 B1/B3 cases give the TRUE word with COND.
  - new `assembler.v13.text` (27099 checks): every form without the option (word, `ins13`, no probe item, same word
    with the option), the rejections above for every condition, body lengths 0/1/2/-1/-5 rejected (and probe
    items with the option), 3/4/40 accepted, `--keep-going` slot, lab.obj.v1 (no relocations), `--object`, an
    extern end, P1 still rejected, `ins13` = `ins11` for older forms, 20000 seeded statements.
  - new `assembler.v13.fixture`: tests/probe_ext_expected.tsv without the option: 44 P2-P5 rows same word in 6
    output variants, 44 P1 and 3 short P5 rows rejected (pinned counts).
  - new `assembler.v13.corpus`: the g21k probe corpus without the option (placement as integration.probeext.asm):
    108 sources: 27 accepted, all equal to the asm21k linked words (281 words) and equal to the `--probe-ext`
    words; 17 rejected only for P1, 8 only for a short DO UNTIL, 56 rejected with and without the option
    (pinned; SKIP 77 without the corpus).
  - new `assembler.v13.cli`: `--encode` with modify, do_until, conditional dm_*_post, jump_pc6 + cop; 10 rejections.
  - `assembler.probeext.text`: P2-P5 checked with and without the option (same word, no probe item without it);
    P1 and short DO rejected without it; seeded property split the same way. `assembler.probeext.reject`: P1 and
    short-P5 fixture rows keep pinned diagnostics, the other 44 rows give the same word. `assembler.probeext.normal`
    (as asked): a source may differ with the flag only if it is declared probe-ext and every differing error line is
    a P1 or short-DO diagnostic. Result: 98 sources x 7 option sets = 686 runs; of the 14 declared t3r3 modules 8
    still need the flag (P1), **6 use only v0.13 forms** and assemble identically without it.
  - pins updated for the newly accepted asm21k rows, all bit-exact (OBS): `assembler.corpus` v1 118 -> 120
    (f05_memory.asm 30 `MODIFY (I0, M1);` 043e08000000, 33 `IF EQ R0 = DM(I0, M0);` 500000000000), v9 734 -> 742
    (f16_v9.asm 766-786 `IF <c> R4 = DM(I5, M2);`, 791/792 MODIFY); `assembler.reject` asm21k_reject_v6.tsv 3 -> 4
    (`IF EQ JUMP (PC, 2), R1 = R1 + R2;` 090010001112 = TR word). The 44 v8 and 30 v10 HV-par rows stay rejected
    (all have (DB), CALL or RTS). Two V9_REJECT probes and three unit probes that v0.13 lifts became accept checks;
    still-excluded neighbours replaced them.
- **Differential vs the base build (TEST, scratch):** lab-asm from 5627bc4 vs this build on 316 sources
  (assembler/tests, experimental, integration, module, research/g21k) x 8 option sets = 2528 runs: 512 differ, all
  only in statements of the affected families (MODIFY, DO, IF c RTS/CALL/JUMP, IF c ... DM(...)); none elsewhere.
- **Results:** `LAB_JOBS=4 bash scripts/test.sh` (gcc-13, Debug): 565 tests, 539 passed, 22 skipped (module
  upstream/fork, studio_kit rehearsals, research.g21k.probeext.fixture: environment), **4 failed, all coordinator
  integration tests** (below). 0 compiler warnings (-Werror). Every `assembler.*` test passes (25).
- **Integration breakage (expected, not edited; integration/ is coordinator-owned):** these tests check lab-asm
  against the frozen v9/v10/v11 decoders or a fixed comparable set, so lab-asm accepting the v0.13 forms is
  reported as a disagreement. In every case the lab-asm word equals the asm21k word.
  - `integration.v9.asm`, `integration.v10.asm`, `integration.v11.asm` (g3v9/g3v10/g3v11.py asm): minimal example
    `printf 'MODIFY (I0, M1);\n' | lab-asm --format words -` -> `043e08000000` (asm21k f05_memory.asm 30), which
    `lab::v11::decode` reports `unsupported`. 8 rows (v9) / 10 rows (v10, v11): the MODIFY and `IF c R4 = DM(I5,
    M2)` rows listed above. Fix on the coordinator side: compare those rows with `lab::v13::decode` (once the
    decoder lane has it), or exclude the v0.13 forms from the older-contract checks.
  - `integration.g4.reloc.synthetic` (g4_reloc.py): `x14_type9_pcrel` (`IF EQ JUMP (PC, t9l), R0 = R0 + R1;`) is
    now accepted; it is outside the COMPARABLE list. lab-asm `--format obj` words `090010001001 ...` and the linked
    words at 0x9000 equal reloc_g4_linked.tsv (asm21k), relocation `ret_sync` type 2 at word 3 equal. Fix: add
    `x14_type9_pcrel` to the comparable list in integration/CMakeLists.txt.
  - `integration.probeext.asm` and the t3r3 kit build still pass: plain and `--probe-ext` words are equal when
    both accept. `build_kit.py` keeps passing `--probe-ext` for the 6 modules that no longer need it; harmless.
- **Evidence classes:** words DOC (TR rev 2.0: Type 9 p. A-50, Type 7 p. A-42, Type 3 p. A-34, Type 13 p. A-60;
  UM Table 3-4 codes), TEST (three derivations agree: `encode(v13)`, `encode_probe`, the C++/Python field
  builders), OBS (asm21k: the 11 corpus rows above and the 27 g21k probe sources, bit-exact). The body-length
  rule and the rejection set are DOMAIN_V13 (DOC, contract). Hardware meaning: not claimed by this lane.
- **Uncertainty:** none on encodings. Open choice: short DO UNTIL with `--probe-ext` (above).
- **Blockers:** none in this lane; the 4 integration tests need the coordinator's update.
- **Next check:** round trip `lab-asm` -> `lab::v13::decode` -> `encode(v13)` once the decoder lane ships v0.13
  (an `assembler.v13.decode` test like `assembler.v11.decode`, built only when that source is present).

## Probe-only extension `lab-asm --probe-ext` (D-040, include/lab/PROBE-EXT.md)

### Follow-up: probe-ext module sources in `assembler.probeext.normal` (coordinator request, base a954055)

- **Why:** on coord/t3r3 (a954055) the T3 round 3 probe modules in integration/studio_kit/t3r3 are
  written for `--probe-ext`, so "identical with and without the flag" failed for them (e.g.
  `lab-asm --format words integration/studio_kit/t3r3/t3_shfl.s` rejects `DM(_out0, I7) = ASTAT;`).
- **Change (tests/probe_ext.py only):** a source is exempt from the identity check iff an
  `integration/studio_kit/*/modules.txt` lists it with the token `probe-ext` (`<module> [probe-ext]
  [trip=W=N]...`, source `<dir>/<module>.s`). Each exempt source must instead be rejected (exit 1) without
  the flag in all 7 option sets and be accepted with it in `--format obj`. These are lab.obj.v1 sources
  whose externs have no address, so the absolute formats can still fail with the flag. A listed probe-ext
  module without a source, or one outside the scanned directories, fails.
- **Result:** 84 contract sources identical + 14 declared probe-ext sources (t3r3) x 7 option sets = 686
  runs, PASS. Scratch check: a contract source listed as probe-ext (`NOP;`) and a missing source are
  both reported as failures.
- **Debug:** `LAB_JOBS=4 bash scripts/test.sh` on a954055 + this change: 556/556 passed (22 skipped: module upstream/fork, studio_kit rehearsals), 0 warnings.

- **Scope:** forms P1-P5 exactly, only with `--probe-ext` (`Options::probe_ext`), in every output format
  including `--format obj`. Not contract forms: `encode()` and the decoder still reject them; the words
  come from the new `encode_probe()`.
- **Words (DOC, TR rev 2.0; ENCODING.md "Probe-only extension" has every field and page):**
  - P1 `DM(0xC106) = ASTAT;` -> `117c0000c106` (Type 14 p. A-63); `DM(0x1, I7) = CURLCNTR;` -> `af6700000001`
    (Type 15 p. A-66). UREG (Table A-9 p. A-26): ASTAT 0x7C, STKY 0x7E, CURLCNTR 0x67, LCNTR 0x68.
  - P2 `IF EQ JUMP (PC, 3), R1 = R2 + R3;` -> `090018001123` (Type 9 PC-relative, p. A-50).
  - P3 `MODIFY (I1, M2);` -> `043e50000000` (Type 7, p. A-42: G 38 = 0, COND = TRUE, I 32-30, M 29-27).
  - P4 `IF NE R3 = DM(I1, M2);` -> `52a001800000`, `IF LT DM(I7, M7) = R15;` -> `5fc287800000` (Type 3, p. A-34).
  - P5 `DO e UNTIL GE; NOP; e: NOP;` -> `0e2200000002` (Type 13, p. A-60: TERM 37-33, RELADDR 23-0).
  - COND/TERM numbers: UM Table 3-4 (one table for conditions and loop terminations); TR Table A-2 has
    only the names, Table A-5 the 5-bit width.
- **Fixture for the asm21k comparison:** `assembler/tests/probe_ext_expected.tsv`, 91 rows (`id`, `text`,
  `word`): P1 12 Type 14 + 32 Type 15 (every S, every I0-I7, address/data extremes), P2 14 (every cond, 7
  compute classes, RELADDR -32..31, 2 label rows), P3 10, P4 16, P5 7. `word` is the word of the first
  statement of `text` at PM 0x9000 (lab-asm default frame); later statements only place labels (P2/P5
  label rows). For asm21k, the P5/P2 label rows need the linked word: in an unlinked asm21k object a
  Type 13 label field holds the raw label value (as for Type 12, `--object` convention), not RELADDR.
  The rows are generated by `rows()` in tests/probe_ext.py from the TR fields (a third derivation,
  in Python); `assembler.probeext.fixture` checks TSV == rows() == lab-asm.
- **Paths changed** (assembler/ only):
  - new `include/lab_assembler/probe_ext.hpp`, `src/probe_ext.cpp`: `ProbeInstruction`, `encode_probe`;
  - `include/lab_assembler/assemble.hpp`, `src/assemble.cpp`: `Options::probe_ext`, `Item::probe`,
    `assemble_statement(..., probe_ext)`; the P1-P5 parse, reached only when the option is set; `finish()`
    resolves a fixup into `ProbeInstruction::imm` for a probe item;
  - `src/main.cpp`: `--probe-ext`;
  - new `tests/probe_ext.cpp`, `tests/probe_ext.py`, `tests/probe_ext_expected.tsv`; `CMakeLists.txt`;
  - `ENCODING.md`, `README.md`, this file.
- **Decisions inside the spec ("exactly P1-P5, nothing more"):** P2 is JUMP only (no CALL, RTS, `(DB)`,
  absolute target); P3 has no IF (not even `IF TRUE`) and no compute; P4 takes `DM(Ia, Mb)` with R0-R15
  only (no F spelling, no `DM(Mb, Ia)`); P5 takes a label end only (no `(PC, n)`), resolved as for
  `do_lce` (a label, or an `--extern` address in an absolute frame; an extern is rejected in
  `--format obj`). Conditions EQ NE LT GE LE GT; `IF TRUE` Type 3 and the ELSE forms of Type 9 stay the
  unchanged contract forms. A probe `Item` has op 255 / 127 / 63 in `ins11` / `ins10` / `ins`.
- **Tests** (new, unique names `assembler.probeext.*`, all pass):
  - `encode` (30768 checks): every form x every register index x every cond x every S against words built
    in the test from the TR fields; P1 vs the MODE1 encoder (only UREG differs), P2 vs contract
    jump_pc6+cop and P4 vs dm_*_post (only COND differs); 26 field rejections (I8, M8, R16, imm 64 / 2^24,
    TRUE, bad cop, Type 6 compute, unused fields, form out of range); 5000 seeded field sets (seed 4040).
  - `text` (15346 checks): all forms and indices through `assemble()`, data32/addr32 extremes, symbolic
    P1 (abs32, `--extern` values, lab.obj.v1 type 3 relocations with addends 0/4/-1), P2 reladdr -32/31 by
    number and by label (and -33/32 rejected), P5 RELADDR +0x7FFFFF/-0x800000 accepted and
    +0x800000/-0x800001 rejected, the out-of-range and non-probe texts per form rejected with the option, every form rejected without it with the
    old message, contract views, 5000 seeded statements accepted with and rejected without the option.
  - `decode`: every probe word is still rejected by `lab::v11::decode` (= v12): runs, passes.
  - `fixture`: 91 rows x words/listing/tsv/`--object`/`--base 0`/`--format obj`.
  - `obj`: a 10-word lab.obj.v1 object with 5 type 3 relocations (4 probe, 1 MODE1), `--extern` words,
    relocs kinds, 5 rejections.
  - `reject`: the 91 fixture texts without the option (full pre-D-040 diagnostic pinned, exit 1, empty
    stdout) and 59 non-probe/out-of-range texts with and without it.
  - `normal`: 83 sources (assembler/tests, experimental, integration, module) x 7 option sets: stdout,
    stderr and exit status identical with and without `--probe-ext`.
- **Normal path unchanged vs the base build (TEST, scratch):** lab-asm built from 27281e1 against the new
  build without the option: the 83 sources + 150 probe/reject texts x 9 option sets + `--encode`:
  2098 runs, 0 differences (stdout, stderr, exit status). research/g21k sources were left out of this
  comparison on purpose (independence: this lane did not read research/g21k for D-040); they stay
  covered by assembler.corpus/reject/kernels with unchanged pins.
- **Mutation check** (scratch, private copies, 18 mutants of probe_ext.cpp/assemble.cpp: UREG codes, G/D/U/I/M
  positions, RELADDR position, Type 13 opcode, cond table, P2 range, CALL/F/flag/IF gates, P1 value):
  18/18 killed.
- **Results:** `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` (Debug): 544/544 passed (20 skipped:
  module.* upstream/fork and studio_kit rehearsals, environment), 0 compiler warnings (-Werror). Clean
  Release tree `build-release` (gcc-13, `cmake -DCMAKE_BUILD_TYPE=Release`, `ctest --parallel 4`): 544/544 passed (same 20 skipped), 0 warnings.
- **Evidence classes:** the words are DOC (TR rev 2.0 field layouts + UM Table 3-4 codes), checked by TEST
  (three derivations: encode_probe, the C++ test's field builders, the Python rows()). Agreement with
  asm21k is the g21k lane's OBS, pending; if they disagree, the coordinator stops (PROBE-EXT.md).
  The hardware meaning of P2 (compute with a conditional jump, HV-par) and P5 (arithmetic termination,
  HV-dot) is not claimed.
- **TR ambiguities:** none for the encoded fields. Notes, not blockers:
  - The TR gives no condition numbers (Table A-2 names only); the numbers are UM Table 3-4, which is one
    table for IF and DO UNTIL. Codes 15 (LCE / NOT LCE) and 31 (FOREVER / TRUE) differ by context; neither
    is in the probe set.
  - Type 13: the TR syntax allows `DO <addr24>` ("the assembler converts an absolute address to the
    relative one", p. A-61). As for Type 12, lab-asm takes only a label (P5 spec), so a numeric end is not
    encoded.
- **Uncertainty / blockers:** none. Not done on purpose: P1 loads, conditions outside EQ..GT, MODIFY with an
  immediate (Type 19), DATAEX words (PROBE-EXT.md "Not included").
- **Next check:** coordinator compares tests/probe_ext_expected.tsv with the g21k lane's asm21k words.

## v0.11: MODE1 stores (D-033, DOMAIN_V11 s.1, contract_v11.hpp)

- **Words (TR-derived, asm21k-consistent):**
  - `DM(0xC106)=MODE1;` -> `117b0000c106` (Type 14: 000 100, G 0, D 1, UREG 0x7B, ADDR 0000c106)
  - `DM(0xC106,I7)=MODE1;` -> `af7b0000c106` (Type 15: 101, G 0, I 111, D 1, UREG 0x7B, DATA 0000c106)
- **Sources:** TR rev 2.0 Type 14 p. A-63, Type 15 pp. A-65/A-66 (field layout), Table A-9 (MODE1 =
  column 0111, row 1011 = 0x7B). Note: in the TR render, Table A-9 is on p. A-26; p. A-25 holds Tables A-7/A-8.
  Same table, so no disagreement, only the page number.
- **Independent references (OBS, asm21k, research/g21k/fixtures):**
  - `DM(0xC100) = MODE1;` -> `117b0000c100` (asm21k_words_v9.tsv f16_v9.asm 814): lab-asm is bit-exact.
  - `MODE1 = DM(0x2, I2);` -> `a47b00000002` (asm21k_words.tsv): the UREG field is 0x7B.
  - The R-register analogues `DM(0xC104, I7) = R2` -> `af020000c104` and `DM(0xC200) = R1` -> `11010000c200`
    differ only in UREG.
- **Paths changed** (assembler/ only):
  - `include/lab_assembler/encode.hpp`, `src/encode.cpp`: `encode(const lab::v11::Instruction&)` and the
    v11 name functions. v10 ops go through the v10 encoder unchanged.
  - `include/lab_assembler/assemble.hpp`, `src/assemble.cpp`:
    - the parser now builds `lab::v11::Instruction`;
    - new `Item::ins11`; `Item::ins10` and `Item::ins` are projections, op 127 / 63 for a mode1 op;
    - the MODE1 store parse and the rejections.
  - `src/main.cpp`: `--encode` takes the lab::v11 names.
  - `tests/v11.cpp`, `tests/v11.py`, `tests/obj/v11_mode1.{s,json}`, `CMakeLists.txt`.
  - `tests/check.py`: pin v9 words/linked 733 -> 734, the asm21k MODE1 row above.
  - `ENCODING.md`, `README.md`, this file.
- **Symbolic operands:** the same `sym [+|- k]` abs32 path as `DM(..) = Rk`. `DM(_out0, I7) = MODE1;`
  -> word `af7b00000000` + `{"word":0,"type":3,"symbol":"_out0","addend":0}` in lab.obj.v1.
- **Rejected with a diagnostic:**
  - every load into MODE1 (Types 14/15/3/4/17/5, PM);
  - `Rk = MODE1`;
  - `PM(..) = MODE1`;
  - MODE1 with Type 3/4 addressing, including `IF TRUE DM(<n>, Ia)`;
  - IF on Types 14/15;
  - DAG2 I8-I15;
  - MODE1 with a parallel compute;
  - a DM store of any other system register (MODE2, ASTAT, STKY, IMASK, IRPTL, USTAT1, PX, LCNTR, ...);
  - `LCNTR = MODE1, DO ..` stays rejected.

  The old diagnostics keep the phrase "not in the contract".
- **Tests** (new, all pass):
  - `assembler.v11.encode`:
    - 8 hand words;
    - 33 field rejections and the mode1-as-cop cases;
    - names;
    - seed 1133: 20000 random mode1 instructions, fields re-read with TR masks written out in the test,
      plus injectivity;
    - 20000 random v10 field sets (1103 valid): `encode(v11)` == `encode(v10)` in error, word and reason.
  - `assembler.v11.text`: 12 forms (with symbols), the projections, 41 rejections, and 20000 random
    spellings (seed 1133).
  - `assembler.v11.fixtures`: 66 Type 14 (R and DAG1) + 38 Type 15 asm21k store rows rewritten to MODE1,
    expected word = asm21k word with UREG := 0x7B. That gives 30 distinct statements, checked in words,
    listing, tsv, relocs, `--object`, `--base`, `--keep-going`, `--format obj` and `--encode`. The 193 Type 3/4
    rows rewritten to MODE1 are all rejected.
  - `assembler.v11.obj`:
    - v11_mode1.s golden object (reviewed by hand against its comments) and the `_out0` type 3 check;
    - the link invariant x4;
    - 200 random programs (seed 1133, 1130 relocations), with the invariant against `--format words --extern`;
    - 16 obj rejections.
  - `assembler.v11.decode`: SKIP (77) until the decoder lane's v0.11 source is in the tree.
    - CMake turns it on when a `decoder/src/*.cpp` contains `namespace lab::v11` and is named in
      decoder/CMakeLists.txt.
    - Then it checks `decode(encode(i)) == i` for 20000 random mode1 stores, `decode(word) == Item::ins11`
      for the text forms, and that the same word with D = 0 (a MODE1 load) is not ok.
    - Rehearsed in scratch against a TR-derived stub decoder: it passes.
  - Seeds 1, 2 and 99 (500 obj programs, 100000 text statements each) also pass.
- **Mutation check** (scratch `<scratch>/mutate.py`, private copies):
  15 mutants.
  - 13 killed: UREG, D, I position, G, abs ireg, ireg > 7, op swap, Type 3/4 allowed, load reject, sysreg
    reject, fixup order, cond order, `--encode` names.
  - 1 equivalent and survived: ireg on the abs path, which `parse_dm` already leaves at 0.
  - 1 did not compile.
- **`--format words` and every other format are unchanged** on all 89 corpus/kernel/fixture sources x
  9 option sets, compared against a scratch build of 8801cce:
  - stdout differs only for `f16_v9.asm` (word 799 `DM(0xC100) = MODE1;`, now `117b0000c100`) and the new
    v11_mode1.s;
  - stderr differs only in the reworded MODE1/system-register diagnostics.
- **Results:** `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 471/473 passed with no compiler
  warnings. 15 skipped: the 14 module/studio_kit skips as on main, plus assembler.v11.decode.
  **2 failed, both coordinator-owned:** `integration.v9.asm` and `integration.v10.asm`.
- **Blocker / needed change (coordinator, integration/g3v9.py and g3v10.py):**
  - These checks compare lab-asm with the v0.9/v0.10 decoders on every asm21k row. lab-asm now accepts
    the v0.11 row, so they report a disagreement. Minimal failing example:
    `asm21k_linked_v9.tsv: 'DM(0xC100) = MODE1;' asm21k=117b0000c100 lab-asm=117b0000c100 decode=unsupported`
  - lab-asm equals asm21k, and the v9/v10 decoders are right to say unsupported. The row is a v0.11 form.
  - Suggested fix: treat rows where lab-asm's `Item::ins11.op` is a v0.11-only op (mode1_store*) as
    expected `decode=unsupported` under v9/v10, or check them with lab::v11::decode once it lands.
  - I did not add a "v0.10 mode" switch to lab-asm to hide this. Say if you want one.
- **Evidence:**
  - DOC (TR fields and UREG code);
  - OBS (asm21k: one MODE1 row bit-exact, the UREG code in a second, and the field layout through 104
    R/DAG store rows);
  - TEST (properties and mutation).
- **Uncertainty:** none on the encoding. The decoder round trip is not run yet (decoder lane pending).
- **Next check:**
  - when lab::v11::decode lands, `assembler.v11.decode` turns on by itself. Re-run it.
  - Compare with the g21k lane's asm21k fixtures for the two T2b lines; expected `117b0000c106` and `af7b0000c106`.

## G4-A1 follow-up (MODULE-PACKAGING.md s.6, coordinator answers)

- I rebased the unpushed lab.obj.v1 commit onto 5d5b489. No root or include files are touched.
- **Changed:**
  - `externs` now lists only the referenced declared names, sorted by byte value (Q-G4-8).
    forms_case.json loses `_unused`. obj.py checks that `externs` equals the sorted set of extern reloc
    symbols.
  - With `--format obj`, a `.SEGMENT` must be `/PM seg_sync`. Before, a bare `.SEGMENT seg_sync`
    was accepted. No `.SEGMENT` at all stays accepted (answer 4). `--format words` is unchanged.
- **Kept as confirmed:**
  - compact JSON on one line;
  - one `.GLOBAL` at offset 0;
  - signed addend ranges (type 3: -2^31..2^31-1, type 2: -2^23..2^23-1, now in Q-G4-7);
  - labels rejected in data fields;
  - no type 6.
- **New negative cases (Q-G4-4..6):** 17 probes, each with its diagnostic:
  - `MODIFY(I0, _priv)` and `MODIFY(I7, ret_sync)`;
  - `R0 = PM(_priv)`, `PM(_priv) = R1`, `R0 = PM(_priv, I8)` and `PM(_priv, I8) = R0`;
  - `.VAR x = _priv` in seg_sync, and in a `/DM seg_dmda` segment;
  - `LCNTR = lbl, DO ..` (`LCNTR = _priv` forms were already covered);
  - `DO (PC, ret_sync) UNTIL LCE` and Type 13 `DO ret_sync UNTIL LCE` (`LCNTR = 2, DO ret_sync` was
    already covered);
  - shifter `FDEP R1 BY _priv:4` and `BTST R1 BY ret_sync`;
  - the label differences `DM(lbl - r_sync)` and `I0 = lbl - r_sync`, and the extern difference
    `JUMP ret_sync - _priv`;
  - `.SEGMENT seg_sync` without /PM.

  None of these needed a code change: lab-asm already rejected them all.
- **Results:** `assembler.obj.reject`: 72 probes (was 55). forms and property pass. The property
  counts for seed 31 are now 1293 type 2 and 3478 type 3: fewer externs means fewer random draws, so
  the generated sequence shifted. `--format words` is still byte-identical to the 289b9e3 build on
  83 sources x 8 option sets. `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` on 5d5b489: 406/406 passed (3 `module.*` skipped as on main), no warnings.
- **Note (internal `ureg = lbl`):** asm21k relocates `ureg = lbl` as type 2 against the label (s.6).
  lab-asm rejects a label in a Type 17 field, as the coordinator confirmed (answer 6). A source that
  uses it will therefore be an asm21k/lab-asm difference at the gate.

## G4p: `lab-asm --format obj` (lab.obj.v1, D-031, include/lab/MODULE-PACKAGING.md s.3)

- **Paths changed** (assembler/ only): `include/lab_assembler/assemble.hpp`, `src/assemble.cpp`,
  `src/main.cpp`, `CMakeLists.txt`, `ENCODING.md` (new section "Symbolic operands and `--format obj`"),
  `README.md`, this file; new `tests/obj.py` and `tests/obj/forms_{all,case,range,plain}.{s,json}`.
- **What it does:**
  - Type 3 relocations: `.EXTERN` symbols, `sym`, `sym + k` or `sym - k`, in Type 14 `DM(..)`, Type 15
    `DM(.., Ia)` and Type 17 `Rn|Ia|Ma|La|Ba = ..`.
  - Type 2 relocations: Type 8 absolute JUMP/CALL targets. For an extern the addend is k. For a label
    the symbol is `sync` and the addend is the label offset + k.
  - PC-relative label references (Type 8/9 `(PC, l)`, Type 12 `DO l`) get no relocation.
  - The field holds the addend as two's complement in the field width.
  - JSON is one compact line, keys in the s.3 order, ending in `\n`.
  - The full rule list is in ENCODING.md.
- **Rejections (diagnostic, exit 1, empty stdout):**
  - a symbol in any other field: Type 4 DATA6 (also via `IF TRUE DM(sym, Ia)`), DO count, compute and
    shifter operands, `Fn = sym`, Type 16;
  - a label in a DM or data field;
  - an extern in a PC-relative field (that would need type 6, which is not emitted);
  - symbol sums and differences, `k + sym`, two constants, `sym + -k`;
  - undeclared names (frame externs are ignored with `--format obj`, so `ret_sync` must be `.EXTERN`);
  - addends outside the signed field width;
  - `--format obj` together with `--extern`, `--base` or `--object` (usage error, exit 2);
  - in `--format words`, a symbol without an address from a label or `--extern` (`ret_sync` keeps
    its D-011 default 0x8192).
- **Two relocations in one word:** no contract v0.10 form has two symbolic fields, so no source can
  reach this. assemble.cpp still checks it; the probe `LCNTR = _priv, DO ret_sync UNTIL LCE` is
  rejected because of its fields.
- **`--format words` unchanged (TEST):**
  - The baseline was lab-asm built from 289b9e3 in scratch. I compared it with the new build on all 83
    `.asm`/`.s` files under research/, experimental/, integration/, fixtures/ and assembler/, each with
    8 option sets (words, keep-going, `--object`, listing, relocs, tsv, `--object` relocs, `--base`/`--extern`).
  - stdout, stderr and exit status are byte-identical in every case.
  - The new syntax is only accepted where the old version rejected the statement.

### G4p results

- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 406/406 tests passed (3 `module.*` skipped as on main), no compiler warnings (-Werror). The existing assembler.unit/roundtrip/corpus/reject/kernels and integration tests pass with unchanged pins. Commands: `python3 -B -I assembler/tests/obj.py "$PWD" build/assembler/lab-asm forms|reject|property [seed count]`, `build/assembler/lab-asm --format obj assembler/tests/obj/forms_all.s`.
- `assembler.obj.forms`: 4 hand-written sources, 34 relocations covering every form: the Type 14
  R/F/DAG load and store, the Type 15 load and store, the Type 17 R/I/B/L/M load, the Type 8
  extern/internal, conditional and (DB) branches, and PC-relative branches with no relocation.
  Also covered: case-insensitive names, an unused extern, no `.SEGMENT`, and the addend extremes
  ±2^31 and ±2^23.
  - Each object equals its checked-in `.json` byte for byte. I reviewed the relocations by hand
    against the source comments.
  - Each object has the canonical shape and gives the same output on a second run.
  - Each object passes the link invariant with 4 seeded sets of extern values.
- `assembler.obj.reject`: 55 probes, each with the expected exit status and diagnostic text, and no
  stdout output.
- `assembler.obj.property` (seed 31, 300 programs; the seed is printed):
  - Link invariant: in the object, set each relocated field to (value + addend) mod 2^width, with
    value(sync) = BASE. The result must equal `--format words --base BASE --extern NAME=value` for
    random BASE and values.
  - Random symbolic programs: 1338 type 2 and 3534 type 3 relocations. Seeds 1, 2 and 99 with 1000
    programs each also pass.
  - All 45 existing sources that `--format obj` accepts also satisfy it, with 2 value sets each:
    - 41 corpus/kernel sources, among them the A8 and sharc-kc `.s` with `JUMP ret_sync (DB)`;
    - the 4 forms sources.
  - The remaining corpus sources are rejected, which is expected: no `.GLOBAL`, the `seg_ret` stub,
    or `JUMP (PC, ret_sync)` (type 6).
- **Mutation check** (scratch: `<scratch>/mutate.py`, private
  build dir, each file restored in try/finally): 14 mutants of the new code. 13 compiled and all 13
  were killed: addend arithmetic, addend sign, type 2/3 swap, `sync` naming, extern order, the type 6
  check, the `sym - k` sign, the IF TRUE/Type 4 check, the undeclared check, the Type 14 range flag,
  the extern spelling, the type 3 addend range and the entry offset check. The 14th (dropping the
  usage check) failed to compile under -Werror; the usage probes cover that line.

### G4p evidence, uncertainty, interface questions

- **Evidence:**
  - TEST (self-consistency): link invariant against `--format words`. `--format words` itself is
    bit-exact against asm21k on the corpora for Types 8/14/15/17.
  - DOC: field positions TR pp. A-46, A-63, A-65, A-69 (Type 8 ADDR 23:0; Type 14/15/17 31:0) and the
    loader relocation types in MODULE-PACKAGING.md s.1.
  - There is no asm21k COFF comparison yet. The g21k lane is producing it in parallel, and the
    coordinator compares.
- **Interface questions for MODULE-PACKAGING.md s.3** (my choices, all easy to change):
  1. JSON layout: s.3 shows the object over three lines. I write it as one compact line (no spaces,
     `\n` only at the end). Please confirm the bytes.
  2. `externs` order: superseded by G4-A1 Q-G4-8 (referenced names only, see the follow-up above).
  3. `entry`: I require exactly one `.GLOBAL`, which must be a label at offset 0, because s.4 enters
     at `sync` = 0. Otherwise the source is rejected. A label named `sync` must also be at 0.
  4. Section: I reject a `.SEGMENT` name other than `seg_sync`, and a second segment. A source with
     no `.SEGMENT` is accepted.
  5. Addend range: signed field width (type 2: -2^23..2^23-1, type 3: -2^31..2^31-1). The `addend`
     JSON value is the signed integer.
  6. A label (PM address) in a Type 14/15/17 field is rejected. s.3 relocates only externs there.
  7. `JUMP (PC, ret_sync)` (used by the existing V5-V10 kernels) is rejected in obj mode (no type 6).
     The `--module` emission must use `JUMP ret_sync (DB)` as s.1 says.
- **Blockers:** none.
- **Next check:** once the g21k lane has asm21k COFF relocation fixtures for the synthetic symbolic
  sources, compare the site, type, symbol and field of each relocation with lab.obj.v1 (G4p gate).
  Then run `--format obj` on the A8 `--module` `.s` when the llvm lane lands them.

## v0.10 follow-up: g21k v10 tables (lab/g21k af5e9e7)

- The tables are not on main yet (6ca812e). I tested against `git archive af5e9e7 research/g21k/fixtures`
  in a scratch root (`<scratch>/root`); no g21k files are
  committed here, so the tests on this branch still print SKIP for v10.
- **Reject rule changed** (coordinator request): for an `undefined` row whose `tr_word` is `-`, an accepted
  word must equal the asm21k `word` column. Rows with a TR word keep the TR-word rule. The two affected
  rows, `R1 = LSHIFT R2 BY +3` -> `023e00000312` and `R1 = FDEP R2 BY 0x08:010` -> `023e10118812`, equal
  asm21k. Checked the rule fires: altering that asm21k word in the scratch copy gives a FAIL.
- **Pinned** (applied when the tables are present):
  - `asm21k_words_v10` / `asm21k_linked_v10`: 1625 rows, 1525 accepted and bit-exact, 100 rejected. The
    rejected rows by diagnostic: 30 conditional branch + compute without ELSE (HV-par), 16 shifter + data
    access, 29 EXP/LEFTZ/LEFTO/FPACK/FUNPACK, 25 SV/SZ/NOT SV/NOT SZ conditions.
  - `asm21k_reject_v10`: 99 rows, 15 accepted (13 equal to the TR word, 2 `undefined` rows equal to
    asm21k), 84 rejected including all 76 expected rejections.
  - `v10_words`: 3 kernels, 54 words bit-exact from both the fixture .asm and V10-KERNELS.md
    (pin (3, 54); v9 pinned (3, 58) the same way).
  - `asm21k_relocs_v10.tsv` has a header only.
- Lab-asm itself is unchanged; only `tests/check.py` and this file changed.

## v0.10 update (D-030, shifter)

- **Paths changed** (assembler/ only): `include/lab_assembler/{encode,assemble}.hpp`,
  `src/{encode,assemble,main}.cpp`, `tests/{unit.cpp,roundtrip.cpp,check.py}`, `ENCODING.md`, this file.
- **Encoder** moved to `lab::v10::Instruction`.
  - New: the 15 shifter `*_r` ops as Type 2, CU = 10 (TR p. B-2), OPCODE from TR Table B-6 (pp. B-63/B-64,
    read from the page renders, PDF pp. 167/168). They are also allowed as the cop of rts/jump_pc6/call_pc6.
  - New: the 15 `*_i` ops as Type 6 without data access (TR p. A-40, page render PDF p. 60): COND 37-33,
    DATAEX 30-27, SHIFTOP 21-16 = OPCODE[7:2] (OBS, DOMAIN_V10 s.1), DATA 15-8, RN 7-4, RX 3-0.
    `imm` >= 4096 and, for the data8 ops, DATAEX != sext(DATA[7]) are `bad_range`. `*_i` as a cop is
    `bad_cop`. BTST needs RN = 0 (`bad_field`).
  - **v0.9 kept byte-identical:** `encode(const lab::v9::Instruction&)` and `encode(const
    lab::v8::Instruction&)` remain. A v9 cop value outside `lab::v9::Op` maps to an invalid op, so it
    cannot turn into a shifter cop. The v9-typed `op_from_name` / `cond_from_name` / `dag_from_name`
    keep the v0.9 range (new: `*_from_name_v10`). `Item::ins10` is the v0.10 instruction and `Item::ins`
    its v0.9 projection, so `integration/v9probe.cpp` builds unchanged.
  - **Differential check** against the 2c54f94 encoder, built in scratch: 300000 random 17-field
    `--encode` lines (2972 encodable, the rest error lines), with 0 differences in the word or the error
    text. Every corpus source (.asm/.s, linked and object, 138 runs) gives the same listings, apart
    from the shifter rows and the SV/SZ diagnostic text.
- **Text assembler:**
  - Accepts the spellings of TR Table B-6 / DOMAIN_V10 s.1 (see ENCODING.md): `BY Ry` gives Type 2 with
    IF c, also as a Type 9/11 compute with ELSE. `BY <data8>` and `BY <bit6>:<len6>` give Type 6 with IF c.
  - Rejects, each with a diagnostic: EXP, EXP (EX), LEFTZ, LEFTO, FPACK, FUNPACK; Type 6 with a move (and
    `BY Ry` + move); the SV/SZ/NOT SV/NOT SZ conditions; OR forms whose two Rn differ, and OR forms of ops
    other than LSHIFT/ASHIFT/FDEP; data8 outside -128..127; bit6 or len6 outside 0..63; a single
    immediate on FDEP/FEXT; bit6:len6 on the other ops; (SE) outside FDEP/FEXT; shifter multifunction;
    an immediate shifter op as a branch compute; `Rn = BTST`; F prefixes.
  - len6 = 0 and bit6 + len6 > 32 are accepted: they fit the field, and execute returns
    `unsupported_number` (DOMAIN_V10 s.3). Negative bit positions (`BSET R0 BY -1`) are accepted
    for the same reason.
- **Corpus (TEST, asm21k bit-exact):**
  - 7 more v1 rows are accepted: f04_fixed.asm 52-57 and 60 (LSHIFT, ASHIFT BY -3, ROT, BSET BY 5,
    BCLR BY 2, FEXT, BTST BY 3). v1 pins went from 111 to 118.
  - `asm21k_reject_v8.tsv`: 11 more accepted rows (9 Type 2 shifter rows, `LSHIFT BY 4`, `BCLR BY 3`),
    all equal to the TR word and the asm21k word. Pin 14 -> 25.
  - `asm21k_reject_v6.tsv`: `JUMP (PC, 3), R2 = LSHIFT R3 BY R4` is accepted (`093e18200234`). Pin 2 -> 3.
  - EXP/LEFTZ/FPACK/FUNPACK rows stay rejected.
- **g21k v10 tables:** `research/g21k/fixtures/v10_*.tsv` / `asm21k_*_v10.tsv` are not on main (5fe3799).
  check.py reads `asm21k_words_v10.tsv`, `asm21k_linked_v10.tsv`, `asm21k_relocs_v10.tsv`,
  `asm21k_reject_v10.tsv` and `v10_words.tsv` (with `v10/<kernel>.asm`) when they are present, and prints
  SKIP otherwise. These tables are not pinned yet, but every accepted row must still match bit for bit.
  The file names are a guess modelled on v9. If the g21k lane names them differently, the tests
  keep printing SKIP and the CORPUS_V9 / OPTIONAL_REJECT / kernels lists need the real names.
- **Kernels:** the 3 V10-KERNELS.md listings assemble (shifts 19, fields 17, bits 18 = 54 words). 15 words
  were worked out by hand from the TR fields and are pinned (e.g. `R8 = R8 OR FDEP R2 BY 4:12 (SE)` ->
  `023e181b0482`, `IF LT JUMP (PC, bits_neg), ELSE R6 = ASHIFT R0 BY R7` -> `090212204607`).

### v0.10 results

- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 360/360 tests passed (3 module.* tests skipped, as on main), with no compiler warnings (-Werror). integration.asm.roundtrip (v8 overload) and integration.v9.asm (v9probe, `Item::ins`) pass unchanged.
- `assembler.unit`: 446 checks (was 316). New: 30 encoder words (one per op; the expected values were
  computed outside encode.cpp from the TR fields), 4 more words (3 corpus, fext DATAEX), 2 cop words, 13 encoder rejections, a
  v0.9-compatibility block, 40 text spellings, 39 text rejections and the `Item::ins` projection.
- `assembler.roundtrip`: seed 21065, 200000 instructions over all 89 ops. New: Type 6 structural checks and
  an independent Table B-6 OPCODE/CU check. 176184 distinct words, 203029 text round trips, 200000
  unused-field mutants rejected (DATAEX and imm mutants included), 0 failures. Seeds 1, 2 and 99
  (100000 each) also pass.
- `assembler.corpus`: 4339 rows, 3817 accepted and bit-exact. v10 tables: SKIP.
- `assembler.reject`: v1-v9 tables pass, 39/39 V9 probes, 30/30 V10_REJECT probes and 14/14 V10_ACCEPT
  hand-derived TR words. `asm21k_reject_v10.tsv`: SKIP.
- `assembler.kernels`: V10 listings plus 9 v0.10 `--encode` lines. V10 against asm21k: SKIP.
- **Mutation check** (`<scratch>/mutate.py`, with a private
  build dir; each file is restored in try/finally): 28 mutants of the v0.10 code, all killed by test
  failures. They cover:
  - the opcodes, CU, SHIFTOP shift, DATAEX position and check, BTST RN, Type 6 code, imm width;
  - the v9 overload cop/op ranges and the v9 projection;
  - assembler DATAEX, data8 range, bit6:len6 order and range, OR same-register and OR-op rules, the
    or_fdep/SE index, the ROT index, the imm-cop/multifunction/move/(SE)/EXP/F-prefix rejections.

### v0.10 uncertainty and next check

- **SHIFTOP = OPCODE[7:2]** is OBS (asm21k), not DOC. HV-shiftop is open. Three corpus rows and the
  V10 hand words depend on it.
- **DATAEX for data8** is written as sext(DATA[7]), as asm21k does. Other DATAEX values are rejected
  by the encoder (HV-dataex).
- **Text forms not in the TR:** the TR example syntax `R2=R6 LSHIFT BY 30` (p. A-39) is rejected.
  `BY +n` is accepted, like the other integer literals.
- **Next check:** when the g21k lane lands the v10 tables, rerun corpus/reject/kernels, review the
  rejected rows, then pin the counts. Confirm the file names.


## v0.9 follow-up: g21k v9 tables (lab/g21k f70c830)

- **Base:** 4ef6fcc. The v9 tables were copied read-only into a scratch tree
  (`<scratch>/root`) and not into this worktree.
- **Fixed:** lab-asm now rejects a unary `+` on a DM modifier or address (`R4 = DM(I5, +2)`,
  `R4 = DM(+2, I5)`) with a diagnostic, as asm21k does.
- **Changed to match asm21k:** `IF TRUE Rn = DM(<n>, Ia)` and its store now select Type 4 premodify
  (`dm_*_pre6`) for n in -32..31; other n are rejected. Without IF, the choice stays Type 15. The
  128 f16_v9.asm rows 460-587 are now bit-exact.
- **Confirmed** (unit tests and V9_REJECT probes added): lab-asm rejects every one of these with a
  diagnostic:
  - data6 values 32..63;
  - 32-bit out-of-range values (Types 14, 15 and 17);
  - same-DAG transfers (`I1 = DM(M0, I0)`, `I1 = DM(2, I0)`, `B1 = DM(M3, I2)`, `L7 = DM(0, I7)`);
  - `IF TRUE` on Type 14.
- **Against the v9 tables (scratch tree):**
  - `asm21k_words_v9` and `asm21k_linked_v9`: 800 rows, 733 accepted and bit-exact, 67 rejected.
    The rejected rows are PM/DAG2, COND != TRUE, MODIFY, compute + move and non-DAG1 uregs, all
    reviewed.
  - `asm21k_reject_v9`: 89 rows, 11 accepted (all equal to the TR word), and all 66 expected
    rejections rejected.
  - `v9_words`: the 3 kernels, 58 words, are bit-exact from both the fixture .asm and
    V9-KERNELS.md.

  These counts are pinned in check.py and apply only when the tables are present. On this branch
  the tests SKIP them.
- **Tests:**
  - `assembler.unit`: 316 checks.
  - `assembler.roundtrip`: seed 21065, 204373 text round trips. `dm_*_pre6` is now round-tripped
    through `IF TRUE`.
  - V9_REJECT: 39 probes.
  - Mutation: 3 new mutants (the unary-plus check, the IF TRUE choice, the IF TRUE range), all
    killed.

## v0.9 update (D-029, commit 4ef6fcc)

- **Encoder** moved to `lab::v9::Instruction`. New forms: Type 3 `dm_load_post/pre`,
  `dm_store_post/pre` (TR A-33/A-34), Type 4 `dm_*_post6/pre6` (A-35/A-36), Type 17 `dag_load_imm`
  (A-69) and Type 14 `dag_load_abs/dag_store_abs` (A-63), with the DAG1 ureg codes from Table A-9
  (A-26). U/D/G come from Table A-5 (A-20 to A-22). The Type 3 and Type 4 fields were read from
  the page renders (PNG of PDF pp. 54 and 56). Tables A-5 and A-9 (PDF pp. 40-42 and 46) were
  read from the extracted text. The Type 14/17 layouts are the v0.8 ones; only the UREG value is new.
- **v0.8 kept byte-identical:** `encode(const lab::v8::Instruction&)` remains, as a field-for-field
  copy into v9. It keeps `integration.asm.roundtrip` building unchanged. All v1 to v8 corpus, kernel,
  A8, sharc-kc and reject results are unchanged, apart from the 9 new v1 rows below.
- **Text assembler:** accepts the DOMAIN_V9 s.6 spellings and rejects every DOMAIN_V9 exclusion with a
  diagnostic: COND != TRUE on Types 3/4 (A9-6), PM/DAG2, MODIFY/BITREV, compute + move, other uregs,
  Type 4 immediates outside -32..31, and Type 16.
- **Type 4/15 overlap:** the assembler chooses **Type 15** for `DM(<n>, Ia)`, also for small n, and
  never Type 4 premodify. The `research/g21k/fixtures/v9_*.tsv` tables were not on main (e6f28f0).
  The choice therefore rests on the TR plus asm21k words that are already in the fixtures (OBS):
  - `F0 = DM(0x4, I5)` -> `aa0000000004`
  - `DM(0x0, I3) = R8` -> `a70800000000`
  - cc `r5=dm(-2,i6)` -> `ac05fffffffe`

  asm21k emits Type 4 premodify only together with a compute, which is outside v0.9. See ENCODING.md.
  The corpus, reject and kernels tests pick up `asm21k_words_v9.tsv`, `asm21k_linked_v9.tsv`,
  `asm21k_reject_v9.tsv` and `v9_words.tsv` automatically when they land, and print `SKIP` until then.
- **`lab-asm --encode`** takes 17 fields: the 15 v0.8 fields plus `mreg dag`.
- **Evidence for the new fields:** 9 v1 corpus rows that v0.8 rejected are now accepted and match
  asm21k bit for bit (TEST):
  - f05_memory.asm 16-19: Type 3 pre/post, load/store;
  - f05_memory.asm 22, 23: Type 4 post +3 and -1;
  - f05_memory.asm 26: F0 via Type 3;
  - f01_moves.asm 14 and 16: `L7 = 0`, `I0 = 0x9000`.

  The Type 4 premodify, Type 14 DAG and B/M Type 17 words have no asm21k row yet. They are DOC only
  (TR fields) until `v9_*.tsv` lands.

### v0.9 results

`CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 338/338 tests passed (3 module.* tests skipped as on main) with no compiler warnings (-Werror). integration.asm.roundtrip (the v8 overload) also passes.

- `assembler.unit`: 294 checks, including 17 v0.9 encoder words, 18 v0.9 encoder rejections, 3 v8
  overload checks, 22 v0.9 text spellings and 38 v0.9 text rejections, all with page citations.
- `assembler.roundtrip`: seed 21065, 200000 instructions over all 59 ops. It has new Type 3/4/DAG
  structural checks and checks that the Type 4 premodify text selects Type 15. Results: 159833
  distinct words, 197711 text round trips, 200000 unused-field mutants rejected (`mreg`, `dag`, `rx`,
  `cond` on the v9 ops), 0 failures. Seeds 1, 2 and 3 (50000 each) also pass.
- `assembler.corpus`: 2739 rows, 2337 accepted and bit-exact. The v1 pins went from 102 to 111. v9
  tables: SKIP (not on main).
- `assembler.reject`: all v1 to v8 tables are unchanged, and 31/31 DOMAIN_V9 exclusion probes are
  rejected with the expected diagnostic. `asm21k_reject_v9.tsv`: SKIP.
- `assembler.kernels`: the 3 V9-KERNELS.md listings assemble (13 + 19 + 26 = 58 words), with 17
  TR-derived v0.9 words pinned. The v0.9 `--encode` path has 7 lines. The V4 to V8, A8, sharc-kc and
  pcrel results are unchanged. V9 against asm21k: SKIP (`v9_words.tsv` is not on main).
- **Mutation check** (scratch only: `<scratch>/mutate.py`,
  restored in try/finally): 21 hand-written mutants of the v0.9 code in `encode.cpp` and
  `assemble.cpp`. They cover:
  - Type 3/4 field shifts, the U/D swap, G and the opcode;
  - the DAG ureg nibble and Type 14 D;
  - the range and register checks, and the `mreg`/`dag` unused checks;
  - the v8 overload range;
  - the assembler DAG class, Type 4/15 choice, COND rule, Type 4 range, DAG-only-with-Type 14 rule,
    DAG2 index and pre/post swap.

  All 21 were killed.

### v0.9 uncertainty and next check

- **Type 4/15 choice:** if `v9_words.tsv` or `asm21k_words_v9.tsv` shows asm21k picking Type 4 for a
  standalone `DM(<small>, Ia)`, the corpus or kernel check fails on that row. Then change the rule in
  `parse_dm` / `set_dm` and the echo4 word-15 pin.
- **`IF TRUE` on Types 3/4:** accepted, because COND = TRUE. On Types 14/15/17, which have no COND
  field, it is still rejected as before.
- **Type 4 immediate:** read as a signed value as written. `DM(I0, 0x3F)` is rejected rather than
  taken as a raw -1, and asm21k's behaviour for this case is unknown.
- **Next check:** when the g21k v9 tables land, rerun `assembler.corpus`, `assembler.reject` and
  `assembler.kernels`, then pin their counts.

## Earlier (v0.3 to v0.8) handoff


## Paths changed (assembler/ only)

- `CMakeLists.txt`: builds the `lab_assembler` library, `lab-asm` and the tests (`-Wall -Wextra -Wpedantic
  -Wconversion -Wsign-conversion -Wshadow -Werror`).
- `include/lab_assembler/encode.hpp`, `src/encode.cpp`: `encode(const lab::v8::Instruction&)`,
  `encode_compute` and the op and condition names.
- `include/lab_assembler/assemble.hpp`, `src/assemble.cpp`: the text assembler, with labels, fixups,
  relocations and a listing.
- `src/main.cpp`: the `lab-asm` CLI.
- `tests/unit.cpp`, `tests/roundtrip.cpp`, `tests/check.py`.
- `ENCODING.md`: bit fields with TR page citations, the encoder domain, the accepted syntax and
  the cases where TR and asm21k differ.
- `README.md`.

No root, include/, integration/ or sibling files changed. No new dependencies: C++20, CMake and
Python 3.10+ stdlib only.

## Build / test

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    ctest --test-dir build -R '^assembler\.' --output-on-failure
    build/assembler/lab-asm --format listing research/g21k/fixtures/v8/<kernel>.asm
    python3 -B -I assembler/tests/check.py "$PWD" build/assembler/lab-asm corpus|reject|kernels [-v]

## Results

`scripts/test.sh`: 326/326 tests passed with no compiler warnings. The assembler tests are
`assembler.unit`, `assembler.roundtrip`, `assembler.corpus`, `assembler.reject` and
`assembler.kernels`.

- **assembler.kernels:**
  - V4 to V8 kernels, from both the fixture `.asm` files and the `V*-KERNELS.md` listings, are
    bit-exact against `v*_words.tsv` (linked at 0x9000):
    - V4: 8 kernels, 78 words
    - V5: 3 kernels, 29 words
    - V6: 4 kernels, 51 words
    - V7: 4 kernels, 47 words
    - V8: 4 kernels, 58 words
  - A8: 11 programs, 84 words. These match both `a8_words.tsv` (object) and `a8_check.tsv`
    (linked).
  - sharc-kc: 17 programs, 185 words, matching `experimental/llvm-sharc/expected/asm21k_words.tsv`.
  - Encoder path: the 185 logical instructions from the sharc-kc `*.v7.tsv` files, run through
    `encode()`, give the asm21k words.
  - `pcrel_probe`: 13 rows match in both object and linked mode. The other 6 rows (label
    arithmetic, Type 10 and Type 13) are rejected.
- **assembler.corpus:** 11 tables, 2739 rows. 2319 rows are accepted and bit-exact, with 0
  mismatches. Counts are pinned.

  | table | rows | accepted |
  |---|---|---|
  | v1 words | 268 | 102 |
  | v1 linked | 268 | 102 |
  | v4 words | 57 | 57 |
  | v5 words | 76 | 76 |
  | v5 linked | 76 | 76 |
  | v6 words | 126 | 126 |
  | v6 linked | 126 | 126 |
  | v7 words | 176 | 176 |
  | v7 linked | 176 | 176 |
  | v8 words | 695 | 651 |
  | v8 linked | 695 | 651 |

  I reviewed every rejected row:
  - The 166 v1 rejections are forms outside contract v0.8. Examples: Type 5 moves, parallel data
    moves, PM accesses, post-modify addressing, BIT, PUSH/POP, MODIFY, RTI, CJUMP, RFRAME,
    fixed multifunction, NOT BM/NOT LCE/MV conditions, ureg destinations, RND, average, and
    ABS(x +/- y).
  - The 44 v8 rejections are all conditional branch plus parallel compute with no ELSE (HV-par).

  The 63 in-contract asm21k relocation rows match by kind (r_type 2 = abs24, 6 = PC-relative
  24-bit) and by object word.
- **assembler.reject:** every row in `asm21k_reject*.tsv` that is expected to be rejected is
  rejected. The accepted rows equal the TR word. Pinned (rows, accepted):
  - reject: (12, 1)
  - v4: (66, 10)
  - v5: (45, 9)
  - v6: (60, 2)
  - v7: (56, 7)
  - v8: (85, 14)
- **assembler.unit:** 197 hand checks with TR page citations. They cover every op and condition
  code, the multifunction banks, every encoder rejection class, text spellings, the asm21k quirk
  rejections, the listing, relocations, object mode and frame overrides.
- **assembler.roundtrip:** seed 21065, 200000 random valid instructions. The test checks:
  - word structure, using TR field positions written out independently in the test
  - injectivity (162298 distinct words)
  - 197196 text round trips (print, then reassemble with random case and spacing)
  - 199999 unused-field mutants, all rejected

  The test uses no decoder. Seeds 1, 2 and 3 (50000 each) also pass.
- **Mutation check (scratch only, not committed):** the scratch script mutated a private copy of `src/encode.cpp`, one change per mutant,
  restoring it in try/finally. The mutations were shift amount + 1, hex constant ^ 1, `<` to
  `<=`, `==`/`!=` flip, removing a rejection check, and a CU bit flip. Each mutant was rebuilt and
  checked by the unit, roundtrip (20000), corpus, kernels and reject tests.

  Result: 254 mutants. 233 were killed, 17 did not compile and 4 survived. All 4 survivors are
  equivalent:
  - the `use == 0` check in `compute_bits`, which callers already guarantee
  - two `valid_op` early returns, where later paths still return `bad_op`
  - `<=` in the `op_from_name` loop, which is an out-of-bounds read only for unknown names

  An earlier run left 10 non-equivalent survivors: register > 15 and bank checks for
  rx/ry/ra/rs/rxa/rya, DO imm >= 2^24, and op 48. Unit tests were added for each.

## Evidence

Evidence classes are as defined in SPEC.md.

- DOC: the TR page renders (citations in ENCODING.md and in the encode.cpp comments).
- TEST: the asm21k corpora, recorded tool output in `research/g21k/fixtures` and
  `experimental/llvm-sharc/expected`, which this lane reproduces bit for bit.

The encodings were derived from the TR first, and no field was fitted to the corpus. decoder/
was not read.

## Decisions and uncertainty

See the ENCODING.md decision table.

- **LCNTR = 0:** the text assembler rejects it, but the encoder accepts `count = 0`, because
  DATA can hold any 16-bit value. If the coordinator wants the encoder to reject it too, that
  is a one-line change in `encode.cpp` `do_lce`.
- **Numeric absolute `DO <addr>`:** rejected as ambiguous. TR p. A-59 says the assembler converts
  the address, but asm21k stores the raw number.
- **`jump_pc6`/`call_pc6` with `cop = nop`:** encodable as Type 9 with COMPUTE 0. The text
  assembler never produces this, because `JUMP (PC, n)` without a compute gives Type 8.
  Round-trip text checks skip these cases.
- **Label arithmetic (`fwd + 1`, `back - fwd2`):** not supported. asm21k's `back - fwd2`
  result does not match plain arithmetic (pcrel_probe line 23).
- **Float literals:** they must be exactly representable in binary32. Integer literals into Fn
  are rejected.
- **Not covered:** `research/g21k/fixtures/cc/kernels.s` (compiler output that uses DAG
  addressing and indirect jumps outside the contract).

## Blockers

None.

## Next check

The coordinator runs encoder → lab decoder → machine round trips:
- `lab-asm --format words` on the V4 to V8 kernels and the sharc-kc programs, decoded by
  lab/decoder
- `encode()` over decoder `cases_*.tsv` logical fields

This lane did not do either, to stay independent of the decoder.
