# SHARC Lab studio kit T3 round 8: per-module RND32 on the card (DRAFT, D-053)

**Draft.** This kit is not released until an independent review has passed. Do not run it on the card before then.

Round 8 (D-053, contract v0.17) runs the first card test of the code sharc-kc emits with `--contract 17`.
The card runs modules with MODE1 0x000014FC, which has RND32 = 0 (finding R1, T2b). In that mode a float op
rounds to 40 bits and the store to 32-bit memory truncates. Such a module therefore:
1. saves MODE1 to a private word;
2. sets RND32 (`BIT SET MODE1 0x00010000`);
3. runs its body with IEEE single rounding;
4. restores MODE1 from the saved word before it returns.

Two steps, both on DSP 3 only:
- **T3 step (one module at a time).** It covers:
  - seven `--contract 17` float kernels, judged against the host IEEE single result;
  - two `--contract 16` controls of the same kernels on the same inputs, judged against the card's RND32 = 0
    rounding;
  - two contract 16 V15 kernels (switch, local array), exact.
- **rnd32 step (a chain on one DSP).** Five modules are loaded together, in order:
  1. a `--contract 17` module;
  2. a `--contract 16` float module;
  3. another `--contract 17` module;
  4. another `--contract 16` float module;
  5. the MODE1 read-back module of T2b.

  If a module did not restore MODE1, the modules after it would round differently and the read-back would show
  RND32 = 1. Each row's expected words and its "no restore" words differ, so a row tells the two cases apart.

## Where every expected word comes from

Each judged word has two independent sources, and the kit builder refuses the kit unless they agree:
- **`t3r8_model.py`.** Formulas written from the C sources (`experimental/llvm-sharc/kernels/<k>.c`) with exact
  rational arithmetic. It does not use lab::v17, sharc-kc or the module writer. It has two rounding models:
  - M24 (RND32 = 1): IEEE single, round to nearest even. This is the expected value for a `--contract 17` module.
  - M32 (RND32 = 0): a 32-bit significand, round to nearest even, and the store truncates to 24 bits. This is the
    expected value for a `--contract 16` float module. It is the model that reproduced all 32 float rows of the
    T2 card run (`rnd32_check.py`).
- **lab::v17.** The packaged `.dsp`, linked by the lab loader, run with the real decoder at MODE1 0x000014FC with
  sz unknown at entry:
  - each row runs from the module's own private words and from 16 random private states;
  - the outputs must be the same from every start and equal in both halves;
  - MODE1 must be 0x000014FC again after every sample, with nothing settling.

**Row labels.** `differ` means M24 and M32 give different words for that row, so the card's word shows which
rounding ran. `same` means they agree, as for an exact op or no float op.
- 49 of the 93 T3 rows are `differ`.
- Each control has at least 4 `differ` rows: gain 6 of 8, modesel 4 of 13.
- The rows are generated from a fixed seed by `t3r8_rows.py` (seed 21808), using the model only.

## T3 step: modules, one at a time on DSP 3, in alphabetical order

| module | source | rows | expected |
|---|---|---|---|
| r8_chordtab | `expected/v15/module/chordtab.s` (V15 switch, contract 16) | 8 | exact |
| r8_clip17 | `expected/v16/module/clip_knee.s17` | 6 differ | M24 |
| r8_decay17 | `expected/v16/module/decay_nest.s17` (two nested loops) | 6 differ | M24 |
| r8_drum17 | `expected/v16/module/drumsw.s17` (V15 switch) | 13 (5 differ) | M24 |
| r8_gain16 | `expected/module/gain_f32.s` (contract 16, the control) | 8 (6 differ) | M32 |
| r8_gain17 | `expected/v16/module/gain_f32.s17` | the same 8 rows | M24 |
| r8_median5 | `expected/v15/module/median5.s` (V15 local array, compares only) | 6 | exact |
| r8_modesel16 | `expected/v15/module/modesel.s` (contract 16, the control) | 13 (4 differ) | M32 |
| r8_modesel17 | `expected/v16/module/modesel.s17` | the same 13 rows | M24 |
| r8_shaper17 | `expected/v16/module/shaper2.s17` (a call) | 6 differ | M24 |
| r8_stress17 | `expected/v16/module/stress13.s17` (V13 spilling: 19 inputs, a 32-word spill area; RND32) | 6 differ | M24 |

Paths are under `experimental/llvm-sharc/`.
- **The direct contrast.** r8_gain16 and r8_gain17 (and the two modesel modules) get the same input words. On the
  card, a `differ` row should then show different words for the two builds of the same C. Each row's source text
  names the word the other rounding would give.
- **stress13's two state words** (acc, hash) are written but never reach an output. The builder checks this from
  16 random start states, so the row is judged.

## rnd32 step: the chain on DSP 3

pulsard runs the modules of a DSP in the order of its host list. A loaded module is inserted at the end, so the
load order is the run order (fork f13e583 `tools/pulsar_modules.py:402`, `:641`; DOC-3P). The step works as
follows:
1. It loads `r8_gain17, r8_gain16, r8_modesel17, r8_modesel16, r8_mode1` in this order, wires every output to the
   `trace` node (7 inputs), and checks that the outputs moved to distinct sync slots.
2. **Rows (4).** For each row it sets every module's pads and peeks every output, both halves. The expected words
   are the T3 rows' words, and r8_mode1 must read 0x000014FC. The kit also holds the words a missing restore would
   give:
   - the `--contract 16` modules rounding with RND32 = 1;
   - r8_mode1 reading 0x000114FC (0x000014FC with RND32, bit 16, set).

   An output equal to those is reported as such.
3. **Trace.** The outputs of the last row are traced for `--window` seconds (0.2 s by default, about 8800 samples).
   Every sample of every output must equal its expected word. This covers HV-rnd32-restore over many samples. An
   interrupt that nested inside a module body and left RND32 set would show up as the no-restore word (HV-rnd32-nest,
   DOMAIN_V17 §5).
4. **Offline check.** The builder runs the chain on lab::v17 the same way: sample by sample in load order, each
   module starting from the MODE1 the module before it left. The rehearsal's leak control (`--leak`) lets RND32
   stay set after a module that sets it. rnd32 must then name the no-restore words on exactly the modules they
   change, in every row.

## What this round does not test

- **The cost of `BIT SET MODE1` (HYP-C5, 1 cycle, no stall).** pulsard's `cycles` figure is the sum of the
  modules' declared syncCycles from the `.dsp` header (fork `tools/pulsard.py:124`, `:129`). It is not a
  measurement, so the kit's cycle check only shows that the header values reached the driver. A real timing
  measurement needs a time source that a module can read, which no contract has. This is deferred.
- **Stateful float kernels** (biquad, fir8). After the settle time their outputs depend on how many samples ran,
  so they cannot be judged from a peek. They are deferred to a round with a sequenced or traced protocol.
- **V12 chooser and mul_const, wavelut, and the spilled kernels arp8, chord4 and shift16.** Their outputs depend on
  state (held values, a seed, a phase, shift registers), or they have more outputs than the trace has inputs
  (shift16, 19). They are deferred.
- **DOMAIN_V16 §5 open items** (HV-ssfr-a, HV-ssfr-tie, HV-sz-other, HV-cb7/lbr/h1x) and the **syncCycles length
  floor** (a writer rule, `module/WRITER.md`). Neither is in this kit.
- **async pads.** These are for round 9.

## Safety

These properties are reviewed independently before the kit is released.
- **DSP 3 only** (owner authority, 2026-12-30: DSP 3 and DSP 4). Both steps refuse to start unless DSP 3 is empty.
- **Reset the card before this run and again after it** (power-cycle).
- **System registers.**
  - Only the `--contract 17` modules write a system register: MODE1, and only its RND32 bit. Each saves MODE1 to
    its own private word first and restores it from that word before its exit jump (DOMAIN_V17, IR-SUBSET-V16).
    The writer refuses any other access to that word.
  - r8_mode1 stores MODE1 to its output (read only).
  - No module changes I7, M7, L7 or B7, or stores ASTAT or STKY.
- **Control flow.** Forward branches, the switch compare chains, a call inside the module (shaper2's `shape`, as in
  the T2 run), and counted DO loops with constant trip counts (decay_nest and stress13; median5's bubble passes).
  decay_nest and shaper2 ran on the card at contract v0.10 in T2.
- **No audio.** Nothing is wired to an audio output; outputs go to the `trace` node only.

Operator **sharc-lab-verification01**. The kit contains no snd-pulsar code, and the kit compiles nothing on the host.

## Driver: f13e583, as in round 7

The kit pin stays at f13e583 (fork `integration` branch), the driver installed for round 7. Preflight, T3 and rnd32
check the running pulsard behind `/run/pulsard.sock`, exactly as in round 7 (`README` of round 7, "Preflight checks
the running driver"):
- SO_PEERCRED;
- a python3 `pulsard.py` process;
- the 8 pinned files equal f13e583;
- `set_both` present;
- started after the install;
- board `pulsar2`.

If the studio PC was rolled back to 57f785d after round 7, install f13e583 again as described in the round 7
README ("Before the run"), and reboot.

## Steps

As in the earlier T3 kits:
- check the files with `sha256sum -c SHA256SUMS`;
- keep the outputs muted and disconnect the monitors and speakers;
- run with `sudo`.

`TOOLS` is the installed tools directory `/usr/lib/snd-pulsar/tools`, and `DSPDIR` is `/var/lib/snd-pulsar/dsp`.

| step | command | touches the DSP? | confirmation |
|---|---|---|---|
| reset | power-cycle the card, wait for pulsard and `pulsarctl.py status` | yes (reset) | – |
| preflight | `sudo python3 studio_kit.py preflight --tools TOOLS --dsp-dir DSPDIR` | no | – |
| T0 | `sudo python3 studio_kit.py t0 --tools TOOLS --dsp-dir DSPDIR` | no (dry link) | – |
| T3 | `sudo python3 studio_kit.py t3 --tools TOOLS --dsp-dir DSPDIR` | yes: 11 modules, one at a time on DSP 3 | `sharc-lab-verification01 DSP3` |
| rnd32 | `sudo python3 studio_kit.py rnd32 --tools TOOLS --dsp-dir DSPDIR` | yes: 5 modules together on DSP 3 | `sharc-lab-verification01 DSP3` |
| cleanup | `sudo python3 studio_kit.py cleanup --dsp-dir DSPDIR` | no | `sharc-lab-verification01 DSP3` |
| collect | `python3 studio_kit.py collect` | no | – |
| reset | power-cycle the card again, whatever the records show | yes (reset) | – |

- **Run order.** Stop at the first `RESULT FAIL` from preflight or T0. Run T3 and rnd32 to the end, then `cleanup`
  and `collect`.
- **Duration** (an estimate, not measured). T3 loads 11 modules and runs 93 rows with a 0.1 s settle each. rnd32
  runs 4 rows and a 0.2 s trace. Expect well under 10 minutes.
- **Any judged row that differs is a finding.** Report it; do not rerun.
- **Bring back** the `sharc-lab-studio-results-*.tar.gz` file.

## Abort criteria and restore

As in the T2 kit README (module/TRIAL-NOOP.md §5):
- stop on load or unload errors, wclk stopping, DSP 3 not returning to its baseline, or any audible change;
- also stop if a `set`, `peek` or `trace` step does not return within its normal time (a hung DSP);
- restore with `sudo python3 studio_kit.py restore`, then reset the card. `restore` loads the saved baseline project
  (`load_project`), which touches every DSP: use it only to recover, never as a routine step.
