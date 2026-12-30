# SHARC Lab studio kit T3 round 6 — first compiler-made module, SSFR edges and BTST flags, on DSP 3

T3 round 6 (D-049) runs three things:
- **gate_hyst** is the first module made by sharc-kc (the LLVM IR translator) to run on the card. Its 25 rows
  form one stateful sequence and are **judged**.
- **SSFR edges** for the VCV-on-SCOPE request: `Rn = Rx * Ry (SSFR)` in the three regions contract v0.2 leaves
  out (DOMAIN_V2 step 3):
  - (a) −1 × −1;
  - (b) the exact rounding tie;
  - (c) products that round to 0 or ±1 LSB, where the manuals do not say whether MU is taken before or after
    rounding.
- **BTST** with ASTAT readouts, for `x & (1 << n) ? a : b`: SZ, SV and SS after the bit test, in both count forms.

Five modules run one at a time, in alphabetical order:

| module | what | rows |
|---|---|---|
| gate_hyst | `experimental/llvm-sharc/expected/module_v11/gate_hyst.s` (sharc-kc `--module`), i32 gate with hysteresis and one state word | 25, judged |
| t3_fix | control module (round 2, contract forms only) | 2, judged |
| t6_btst | `BTST R0 BY R1` and `BTST R0 BY n` (n = 0, 1, 15, 30, 31, 32, 63, 127), ASTAT after each (`--probe-ext`) | 17, recorded |
| t6_ssfr | STKY, then `R2 = R0 * R1 (SSFR)`, ASTAT, STKY and R2 (`--probe-ext`) | 22, recorded |
| t6_ssfrv | the same product without probe forms | 22: 8 judged (in the domain), 14 recorded |

## gate_hyst: a judged stateful sequence

- **The module:** pads `in`, `on` and `off` (i32), output `gate`. It gives 1 if in ≥ on, 0 if in < off, and
  otherwise keeps its state (`experimental/llvm-sharc/kernels/gate_hyst.c`).
- **Integer only:** the card's MODE1 (0x000014FC, RND32 = 0) does not change any word.
- **One sequence, in file order:** the module stays loaded through its 25 rows, so each row starts from the state
  the previous rows left. The kit checks `cycles` +20, the writer's syncCycles, at load, as in T2.
- **The sequence covers:**
  - holds inside the band in both directions;
  - in = on (opens) and in = off (holds);
  - negative thresholds;
  - 0x7FFFFFFF and 0x80000000 as input and as thresholds, where 0x80000000 = off never closes;
  - on < off, where in ≥ on wins;
  - a final re-close.
- **The expected words do not depend on how the pads change.** The kit sets the pads one at a time while the DSP
  keeps running, so any mix of old and new pad values can run for some samples between two rows. The builder
  (`build_kit.seq_rows`) runs every such mix from every state on lab::v11 at the card's MODE1 and on lab::v10. Both
  must equal the C formula (`t3r6_model.py`). A row is kept only if every order of the pad changes ends in the same
  state. The first row is decisive, so the state before the run does not matter.
- **Judging:** both halves of the output word must equal the expected word.

## SSFR (recorded, plus judged controls)

The product rules:
- **MR layout and rounding:** M = 2·x·y is the 1.63 result in MR (UM p. 2-28, Fig. 2-2). Rounding is to nearest at
  bit 32 (UM pp. 2-30/2-31).
- **R:** the upper word T = bits 63:32, plus rounding.
- **MU:** set when the upper 48 bits of MR are all 0s or all 1s and the lower 32 bits are not all 0s (UM pp.
  2-36/2-37, Table 2-11; TR p. B-54). The manuals do not say whether this is evaluated before or after rounding.
- **MV for a signed fraction:** the UM gives 17 upper bits (p. 2-35, Table 2-10), the TR gives 33 (p. B-54).
  D-014 adopted the UM.

What the regions mean:
- **(c) covers only products below one LSB in magnitude.** A product of exactly 0, for example a 0 V control
  voltage, is in the domain (row `ctl_zero`).

Rows, in run order (labels in rows.tsv; regions from `t3r6_model.ssfr_region`):
- **In-domain controls:** zero, ±½, round up and round down near −1 and −2 LSB.
- **(c):** 0.375, 0.75, 0.375 and 0.75 LSB of both signs, the products 2 and −2 of the smallest operands, and a
  small-CV product just below 1 LSB, followed by its in-domain neighbour.
- **(b):** ±2.5 and ±3.5 LSB, which separate ties-to-even from half-up and half-away.
- **(b)∩(c):** ±0.5 LSB.
- **0x80000000 × 0x80000001:** in the domain under the UM reading. Under the TR's 33-bit MV it would set MV.
- **(a) −1 × −1,** then ½ × ½ again.

## BTST (recorded)

DOMAIN_V10 §4 gives:
- sz = 1 iff p > 31 or x[p] = 0;
- sv = (p > 31) ("Bit ops: sv = (p > 31)");
- ss = 0.

The rows cover:
- **x values:** 0, 0xFFFFFFFF, 0x80000000, 1 and 0x9E3779B9;
- **register counts:** p = 0, 1, 15, 30, 31, 32, 63 and 127;
- **negative counts:** −1 and −128. These are outside the domain (HV-bitneg) and recorded only.

The conditions `IF SZ` / `IF NOT SZ` are **not** in this round. lab-asm refuses them, because they stay outside the
contract until the SV/SZ checks are settled (DOMAIN_V10), and no encoding is invented here. The ASTAT words give
SZ directly. All stores are existing P1 forms (ASTAT, STKY), so no new probe-ext encoding is needed.

## Not in this round

- **HV-cb7** (MODIFY / postmodify through I7): it changes the OS's I7 and needs its own round.
- **The cross-DSP sync-slot plan in `module/SYNC-SLOTS.md`:** it needs a second DSP. This kit's operator authority
  is DSP 3 only.

## Safety

These properties are reviewed independently before the kit is released.
- **Reset DSP 3 (power-cycle the card) before this run.** That gives t6_ssfr a clear STKY.
- **Reset DSP 3 again after the run, whatever the records show.** Row (a) and possibly others set multiplier
  sticky bits (MOS). The arithmetic interrupts follow STKY, and masked interrupts are still latched (UM pp.
  3-45/3-46).
- **Read-only system registers:** ASTAT and STKY are only stored *from*, to the module's own output words (P1). No
  module writes a system register or changes I7, M7, L7 or B7.
- **Control flow:** gate_hyst has one forward branch. No module has a loop.
- **No audio:** nothing is wired to an audio output. Outputs go to the `trace` node only.

## Reading the records (for the analysis)

- **STKY words are running totals.** A sticky bit is attributable only to the first row (in run order) that shows
  it. t6_ssfr runs after gate_hyst (no multiplier), t3_fix (float products that set no MUS in rounds 1–5) and
  t6_btst (shifter only).
- **MUS gate:** every row is read once, after the settle time, that is after thousands of samples of that row's
  own product. So `s_in` of a row already includes what earlier samples of the same row set. The controls come
  first, and the builder checks that no pad mix before the first (c) row (`c_neg_to0`) lies outside the domain and
  that this row changes only one pad. So `s_in`/`s_out` of `ctl_rnd_dn` (the last control) show whether MUS is
  clear before (c), and `s_out` of `c_neg_to0` attributes MUS to its own product.
- **MU and MN:** these come from `a_mul` (ASTAT after the product), row by row. They need no attribution.
- **Masking:** mask the flags the multiplier does not write (ALU, shifter, FLG0–3, BTF, CACC), as in rounds 3–5.
  The two halves of an ASTAT word may differ in CACC only.

Operator **sharc-lab-verification01**, target **DSP 3** only. The kit contains no snd-pulsar code, and nothing is
compiled on the host.

## Steps

As in the earlier T3 kits:
- check the files with `sha256sum -c SHA256SUMS`;
- keep the outputs muted and disconnect the monitors and speakers;
- run with `sudo`.

`TOOLS` is the snd-pulsar `tools/` directory, `DSPDIR` is `/var/lib/snd-pulsar/dsp`.

| step | command | touches the DSP? | confirmation |
|---|---|---|---|
| reset | power-cycle the card (resets DSP 3), wait for pulsard and `pulsarctl.py status` | yes (reset) | – |
| preflight | `sudo python3 studio_kit.py preflight --tools TOOLS --dsp-dir DSPDIR` | no | – |
| T0 | `sudo python3 studio_kit.py t0 --tools TOOLS --dsp-dir DSPDIR` | no (dry link) | – |
| T3 | `sudo python3 studio_kit.py t3 --tools TOOLS --dsp-dir DSPDIR` | yes: 5 modules, one at a time | phrase |
| cleanup | `sudo python3 studio_kit.py cleanup --dsp-dir DSPDIR` | no | phrase |
| collect | `python3 studio_kit.py collect` | no | – |
| reset | power-cycle the card again (resets DSP 3), whatever the records show | yes (reset) | – |

The confirmation phrase is `sharc-lab-verification01 DSP3`.

- **Duration (an estimate, not measured):** T3 loads 5 modules and runs 88 rows with a 0.1 s settle each, so
  expect a few minutes, well under 10.
- **Run order:** stop at the first `RESULT FAIL` from preflight or T0. Always run T3 to the end, then `cleanup` and
  `collect`.
- **Expect `RESULT FAIL (n)` from T3:** ASTAT halves that differ only in CACC are not faults. A gate_hyst,
  t3_fix or t6_ssfrv row that differs from its expected word is a finding. Report it, do not rerun.
- **Bring back:** the `sharc-lab-studio-results-*.tar.gz` file.

## Abort criteria and restore

As in the T2 kit README (module/TRIAL-NOOP.md §5):
- stop on load or unload errors, wclk stopping, DSP 3 not returning to its baseline, or any audible change;
- also stop if a module's `set` or readout step does not return within its normal time (a hung DSP);
- restore with `sudo python3 studio_kit.py restore`, then reset DSP 3.
