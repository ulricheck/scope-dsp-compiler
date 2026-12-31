# SHARC Lab studio kit T3 round 7 — BTST + IF SZ on the card, and a DSP 3 → DSP 4 sync slot (DRAFT, D-052)

**Draft.** This kit is not released until an independent review has passed. Do not run it on the card before then.

Round 7 (D-052) runs two things:
- **Bit tests on the card (T3 step, DSP 3).** The first card run of the contract v0.16 conditions `IF SZ` /
  `IF NOT SZ` after `BTST`:
  - two sharc-kc modules (`sharc-kc --contract 16`, IR-SUBSET-V14), judged;
  - a hand-written probe for the register-count form, judged for counts 0..31, recorded for 32 and up and for
    negative counts.
- **A cross-DSP sync slot (xdsp step, DSP 3 and DSP 4).** An output of a module on DSP 3 read by a module on DSP 4
  through DSP 3's sync block (`module/SYNC-SLOTS.md`). The value is judged, and the latency in samples is measured
  from the card's own signal traces.

## T3 step: modules, one at a time on DSP 3, in alphabetical order

| module | what | rows |
|---|---|---|
| bitgate | `experimental/llvm-sharc/expected/v14/module/bitgate.s` (sharc-kc `--module --contract 16`), 8 BTST + IF SZ selects | 13, judged |
| t3_fix | control module (round 2, contract forms only) | 2, judged |
| t7_sz | `BTST R0 BY R1` then `IF SZ` and `IF NOT SZ`, plus `BTST R0 BY 31` / `BY 0` | 19: 12 judged, 7 recorded |
| trigmask | `experimental/llvm-sharc/expected/v14/module/trigmask.s`, BTST by a register, branches on bits | 8, judged |
| t7_tear | counts the samples in which its input changed; run after the others | 1, recorded (set tear) |

t7_cnt and t7_rd are loaded only by the xdsp step.

### `set` on a sync input can tear (driver issue)

The VCV developer reports (third party, 2026-12-31) that up to driver 57f785d the daemon's `set` writes the two
halves of a sync input in two messages. In their Pulses run 28 of 64 changes reached the part as new, old, new, one
sample each, so parts that look for edges or keep a state saw an extra edge, while a later read-back looked right.
They report a fix at f13e583 on their fork's `integration` branch (one message for both halves), and a run of it
on their Pulsar II on 31 Dec: 64 changes, none doubled (third-party data, not seen by the lab). The earlier pin
739a2a6 issues two writes as well (`pulsar_modules.py`, `set_in_pad`, DOC-3P). Round 6 ran on 57f785d.

**The kit pin is f13e583 (owner decision, 2026-12-31).** There a sync pad gets one "both" op (fork
`tools/pulsar_modules.py:900`, `:902`), which `Board.set_both` sends in one transfer (`tools/pulsar_loader.py:507`).
The studio PC still runs 57f785d, so the owner installs f13e583 first (see "Before the run").

What this kit does about it:
- **No judged row depends on how a `set` arrives.** bitgate and trigmask are judged on steady-state outputs only,
  the same from every start state of their private words (see below), and read after the settle time. A torn set
  can change trigmask's hit counter or bitgate's hold word, but not a judged output. t7_sz and t3_fix have no
  state. The xdsp step sets its constant once, before the wiring, and judges traces taken later.
- **The tear is recorded (t7_tear).** After the other modules, the kit loads t7_tear, sets its input to 32 new
  values with 50 ms between them, and reads the module's own change counter before and after. `excess` = changes −
  32: 0 if every set arrived whole, 2 for each set seen as new, old, new. Recorded only, never a failure.
- **Preflight names the issue.** It prints the installed driver tools commit next to the pin. It adds "known issue:
  set on a sync input writes the two halves in two messages" only for 57f785d and 739a2a6. For f13e583 it says that
  set writes both halves at once, and for any other commit it warns about nothing.
- **The same kit is right for a fixed driver.** No judged row depends on the tear, and t7_tear is recorded either
  way: excess 0 on a driver with the fix would be the lab's own observation of it.
- **Offline check:** the guards rehearse the whole kit with a mock that tears every set (MOCK_TEAR=1). Every judged
  row still passes, and t7_tear reports excess 64.

### How the rows are judged

- **Steady state (bitgate, trigmask).** Both modules have private words (bitgate a hold counter, trigmask the
  previous trigger word and a hit counter). The kit reads an output after the settle time, thousands of samples
  after the last pad change. The builder runs each row on lab::v16 at the card's MODE1 (0x000014FC) from the
  image's own private words and from 64 random private states, three 2-sample steps each. A row is kept only if
  the outputs are the same from every start and equal in both halves. They must also equal a formula written from
  the C sources (`t3r7_model.py`), independent of lab::v16 and sharc-kc.
  - For trigmask this means the hit outputs are 0: once the trigger word is constant, it has no rising edge. The
    BTST of the edge word therefore always takes the SZ side. The armed output (BTST of the mask by the channel
    register) and the mode branches take both sides.
- **sz unknown at entry.** Every lab::v16 run starts with sz unknown (the OS leaves whatever it had). A module that
  read SZ before its own BTST would stop the build (`unsupported_state`) instead of being judged on a guessed flag.
- **t7_sz.** Judged for register counts 0..31 (bits 0, 1, 15, 30 and 31 over five x words) against lab::v16 and the
  formula sz = (p > 31 or bit p of x clear). The counts 32, 63, 127, 128, −1 and −128 are recorded only. DOMAIN_V16
  ruling R16-1 predicts sz = 1 for them. The prediction is written into each row's source text, so the analysis can
  compare.
- **Both halves of every judged output word must equal the expected word.** In recorded rows the two halves must
  agree. For an output that stores ASTAT, the bits 0x0D00000D (AZ, AN, AC, CACC) are excluded from that rule, because
  code before the module leaves them, as round 6 showed. No module in this round stores ASTAT.

## xdsp step: DSP 3 → DSP 4

- **t7_cnt on DSP 3:** a sample counter in a private word (output 0) and a copy of its pad, which the kit sets to
  0x5A0F3C96 (output 1).
- **t7_rd on DSP 4:** copies its two inputs to its two outputs.
- **Wiring:** t7_cnt outputs 0 and 1 → t7_rd inputs 0 and 1. The driver gives each output a slot in DSP 3's sync
  block. Then t7_rd's outputs and t7_cnt's counter go to `trace` inputs 0, 1 and 2.
- **Recorded:** the local words and the slot addresses of t7_cnt's outputs, and DSP 3's sync block: 64 words at
  0xC140 under f13e583.
  At the pin a DSP's block starts at 0xC080 + sync_span·d (`tools/pulsar_modules.py:47`, `:405`), with sync_span
  0x40 on a Pulsar II (`tools/pulsar_boards.py:30`; 28 cross-DSP outputs per DSP), and a slot is base − 4 + 2·count
  with count 3 after boot (`:743`, `:406`). A fresh DSP 3 block therefore gives 0xC144 and 0xC146, which is where
  round 6 found its slots on 57f785d. The kit reads sync_span from the installed tools, prints the slots it expects
  next to the ones the driver gave, and records both. They are not judged.
- **Judged, over 0.2 s of trace (about 8800 samples):**
  - the counter adds 1 per traced sample, so the trace sees every sample once;
  - DSP 4's copy of the constant equals 0x5A0F3C96 in every sample;
  - one lag L in 0..16 gives copy[t] = counter[t] − L for every sample (the latency, constant);
  - read back by `peek`, both halves of the DSP 3 slot and of DSP 4's output equal the constant.
- **The latency itself is not predicted.** The fork's notes say the sync block is DMA'd out once per word clock and
  read with I7 (DOC-3P). That would suggest a lag of 1 or 2 samples (HYP-X1), but the kit only requires one constant
  lag and reports its value. The offline mock uses lag 2.

## Safety

These properties are reviewed independently before the kit is released.
- **DSP 3 and DSP 4 only** (owner authority, 2026-12-30). The T3 step uses DSP 3; the xdsp step uses DSP 3 and 4.
  Both refuse to start unless the DSPs they use are empty.
- **Reset the card before this run and again after it** (power-cycle; that resets DSP 3 and DSP 4).
- **Read-only system registers:** no module writes a system register or changes I7, M7, L7 or B7. No module stores
  ASTAT or STKY in this round.
- **Control flow:** trigmask has forward branches only. No module has a loop.
- **No audio:** nothing is wired to an audio output. Outputs go to the `trace` node and to t7_rd only.

Operator **sharc-lab-verification01**. The kit contains no snd-pulsar code, and nothing is compiled on the host by
the kit.

## Before the run: install driver f13e583 on the studio PC (owner)

The pin moves from 739a2a6 to f13e583, and the studio PC runs 57f785d. Between them the kernel module changed too
(`pulsar_pcm.c`, `pulsar.h`, `pulsar_uapi.h`: 64 bridge channels instead of 16), so the tools alone are not enough.
In the owner's snd-pulsar checkout on the studio PC:
1. `git fetch` and `git checkout f13e583` (branch `integration`); `git log -1` must show f13e583.
2. `sudo ./install.sh` (as before, with `--dsp-from PATH` if the DSP files are not in the default place). It
   rebuilds and installs the kernel module through DKMS and copies the tools to `/usr/lib/snd-pulsar/tools`.
3. Reboot, as `install.sh` asks, so the new kernel module and pulsard run. That also resets all DSPs.
4. Check: `dkms status snd-pulsar` lists the new version as installed, and `pulsarctl.py status` answers.
5. Run preflight with `--tools` pointing at the checkout's `tools/` (or `/usr/lib/snd-pulsar/tools`). It must say
   `kit pin f13e583: same` (or, from the installed copy without git, "matches the fork pin" for every pinned file).

If the PC cannot be moved to f13e583, do not run this kit: tell the lab, which will rebuild it for the installed
driver.

## Steps

As in the earlier T3 kits:
- check the files with `sha256sum -c SHA256SUMS`;
- keep the outputs muted and disconnect the monitors and speakers;
- run with `sudo`.

`TOOLS` is the snd-pulsar `tools/` directory, `DSPDIR` is `/var/lib/snd-pulsar/dsp`.

| step | command | touches the DSP? | confirmation |
|---|---|---|---|
| reset | power-cycle the card, wait for pulsard and `pulsarctl.py status` | yes (reset) | – |
| preflight | `sudo python3 studio_kit.py preflight --tools TOOLS --dsp-dir DSPDIR` | no | – |
| T0 | `sudo python3 studio_kit.py t0 --tools TOOLS --dsp-dir DSPDIR` | no (dry link) | – |
| T3 | `sudo python3 studio_kit.py t3 --tools TOOLS --dsp-dir DSPDIR` | yes: 5 modules, one at a time on DSP 3 | `sharc-lab-verification01 DSP3` |
| xdsp | `sudo python3 studio_kit.py xdsp --tools TOOLS --dsp-dir DSPDIR` | yes: t7_cnt on DSP 3, t7_rd on DSP 4 | `sharc-lab-verification01 DSP3 DSP4` |
| cleanup | `sudo python3 studio_kit.py cleanup --dsp-dir DSPDIR` | no | `sharc-lab-verification01 DSP3` |
| collect | `python3 studio_kit.py collect` | no | – |
| reset | power-cycle the card again, whatever the records show | yes (reset) | – |

- **Preflight** now prints the installed driver tools commit next to the kit pin (`same` or `DIFFERENT`), and a
  known issue of that driver (the set tear above). A difference is not a failure (round 6 ran on 57f785d with pin
  739a2a6), but the results must say which driver produced them.
- **T0** dry-links every module, t7_rd included, on DSP 3's OS image. It checks the relocation, not the placement
  on DSP 4.
- **Duration (an estimate, not measured):** T3 loads 5 modules, runs 42 rows with a 0.1 s settle each and 33 tear
  sets with 50 ms each; xdsp takes a few seconds. Expect well under 10 minutes.
- **Run order:** stop at the first `RESULT FAIL` from preflight or T0. Run T3 and xdsp to the end, then `cleanup`
  and `collect`.
- **Any judged row that differs is a finding.** Report it, do not rerun.
- **Bring back:** the `sharc-lab-studio-results-*.tar.gz` file.

## Abort criteria and restore

As in the T2 kit README (module/TRIAL-NOOP.md §5):
- stop on load or unload errors, wclk stopping, DSP 3 or DSP 4 not returning to its baseline, or any audible change;
- also stop if a `set`, `peek` or `trace` step does not return within its normal time (a hung DSP);
- restore with `sudo python3 studio_kit.py restore`, then reset the card.
