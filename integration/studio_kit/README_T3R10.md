# SHARC Lab studio kit T3 round 10: output pairs on the card (module/OUTPUT-PAIRS.md §6, D-055)

**This kit uses DSP 3 only.** It loads nothing on another DSP. Its only wires between modules are on DSP 3.

Round 10 checks on the card what module/OUTPUT-PAIRS.md §1 derives from the pin.

**The default layout.** Output j of a module with several sync outputs writes word 5 + j + I7 of its own segment.
So output j's I7 = 1 word is output j + 1's I7 = 0 word, and neighbouring outputs share a word. A module on the same
DSP that reads such an output directly, and runs before the writer, sees in alternate samples:
- the neighbour's word from the sample before, in one sample;
- the other neighbour's word from the sample before, in the next.

**With `--output-pairs`.** The module writer (`module/writer/write_kernel_module.py --output-pairs`) gives output j
the words 5 + 2j and 5 + 2j + 1, declared pad 2j. Pad 2j + 1 is a named `<name>_w2` placeholder that nothing may
wire. The reader then sees only its own output.

## Modules

- **r10_kout3 and r10_kout3p** are the module lane's kout3 (`module/kernels/kmod/kout3.s`), built twice:
  - r10_kout3 with the default layout: pads y0, y1, y2;
  - r10_kout3p with `--output-pairs`: pads y0, y0_w2, y1, y1_w2, y2, y2_w2.

  Each has a param d (pad 0) and a counter c in its own private word, which starts at 0. Each sample it adds d to c
  and stores y0 = c, y1 = 2c, y2 = 3c.
- **r10_kread_before and r10_kread_after** are two copies of kread (y = x), one to load before kout3 and one after.

The builder records each module's declared output pad names, its `output_pairs` flag and its `out_pad` in
`expected.json`. It refuses a kit in which a pair-layout module's odd pads are not `<name>_w2`, or in which a
default-layout module has one.

## pairs step

Two runs, one after the other, both on DSP 3: **run A** with r10_kout3 and **run B** with r10_kout3p. Each run:

1. **Load.** Loads r10_kread_before, the writer, then r10_kread_after, in that order.
   - pulsard loads without `after` (fork f13e583 `tools/pulsard.py:539-540`). Each module therefore goes to the end
     of the host list and runs in load order.
   - `_firstsync` must change at the first load and keep that entry, as in round 8. That shows the reader-before
     runs first.
   - DSP 3's cycles must rise by the three modules' syncCycles.
2. **Set d.** Sets the writer's d to 1.
3. **Wire.** Wires the writer's output y1 to input 0 of both readers: pad 1 in run A, pad 2 in run B. It then wires
   only the readers' outputs to the `trace` node. The writer is never wired to the trace, so it gets no sync slot.
   - The kit refuses to wire any writer pad other than the plan's, and never a `_w2` pad (`pair_pad`).
4. **Check the graph.** Both readers' input 0 must point at the writer's own local output word (peek `pad in`), and
   the writer's output must still be local after the wiring. Otherwise the run is not the graph of §6 and it is not
   judged.
5. **Trace.** Traces 100000 consecutive samples of both readers (`--pairs-samples`), reading pulsard's ring every
   0.3 s. The ring holds 0x7000 samples, so a gap is seen. Only samples after a gap are judged, and a run with fewer
   than 100000 contiguous samples is partly judged, which fails.
6. **Clean up.** Disconnects and unloads everything the run loaded, also after a failed check, an error or Ctrl-C.
   Run B starts only if DSP 3 is back at its baseline after run A. Otherwise the step prints `DSP3 not at baseline:
   run restore`, stops before run B and ends with `RESULT FAIL`.

### Judged in every traced sample (`pairs_judge`)

Each sample n below has c the writer's counter after that sample, and d = 1.

| reader | run A (default) | run B (`--output-pairs`) |
|---|---|---|
| after the writer (run C, control) | 2c, advancing by 2 each sample | the same |
| before the writer | the neighbours' words from the sample before: c − 1 and 3(c − 1), in alternate samples | only its own output, two samples old: 2(c − 2) |

- **The reader after.** It must advance by exactly 2d in every sample. That shows every sample was traced, and
  that its delay is constant.
- **The reader before.** It is judged against the reader-after's word of the same sample (c = after / 2).
  - Run A must fit one parity over the whole trace. Which trace parity is I7 = 0 is recorded (`parity`) and not
    judged, because the trace position does not give I7.
  - Run B must equal after − 4 in every sample.

Each run prints how many samples look like the other layout. Any failing sample is a finding, named with its
position and words.

**Departure from §6 (run C).** §6 runs C as a third load, a default-layout kout3 with kread loaded after it. Here
the reader-after runs in both A and B, in the same graph, and so serves as run C twice. The trace shows that it is
2c with a constant delay. That the delay is 0 relative to the writer's sample is DOC-3P/TEST (the load order and the
model), not observed: the trace has no other clock.

## Where every expected word comes from

The builder refuses the kit unless two sources agree for 40 samples of each run:
- **`t3r10_model.py`.** Written from §1 and the kernels' sources. It does not use lab::v17, the writer or the pin.
- **The pin's Rack on lab::v17.**
  1. `module/loader/upstream_harness.py chain` loads the three packaged `.dsp` files with the pin's own
     `Rack.load`, `set_in_pad` and `connect` (fork f13e583). The graph must be as planned: both readers' input at
     the writer's output, no sync slot, chain order equal to the load order.
  2. lab::v17 runs the whole DSP 3 image once per sample (I7 = n & 1, MODE1 0x000014FC). The readers' output words
     are read after each sample.

The builder also checks that `pairs_judge` passes each layout's sequence and refuses it as the other layout.

The model's first words (d = 1, counting from the first sample with d set and the wires in place):
- run A, reader before: 0, 3, 2, 9, 4, 15, 6, 21, …
- run B, reader before: 0, 0, 2, 4, 6, 8, …
- reader after, both runs: 2, 4, 6, 8, …

## M2: not in this kit (blocked)

D-055's M2 would clear DSP 3 DM 0xC40D (`_tcount`) with one word write, then re-read it. **This kit writes no DSP
address.** The pinned pulsard (fork f13e583) has no command that writes one DM word. Its request dispatch
(`tools/pulsard.py:1992-2052`) offers the following:
- `set` and `set_many` (`:2007-2012`, through `set_value` at `:841`) write only a module's input value cell, at an
  address the daemon picks.
- `set_param` writes device parameters.
- `load_project` and `reset` touch every DSP.
- The pin's loader library has a `Board.set_value(dsp, addr, val)` (`tools/pulsar_loader.py:502`, a SetValue
  message). It is reachable only by opening the card outside the daemon. The loader's command line (`:1160`) has no
  write command. The lab does not use it.

The lab does not invent a path. M1 (the read-only peek of round 9) is not repeated here. **M2 is planned for round
11 (D-055).** It will use the VCV developer's coming `poke` command, which takes only DM 0xC40D and the value 0, after
round 10 is done on f13e583.

## What this round does not test

- **The same graph across DSPs.** The writer's outputs then go to sync slots, where the layout does not matter.
- **Other output counts.** kout3 has three outputs: it shows the neighbour overlap on both sides and the pair
  layout. It does not test a module with one output (no overlap) or with more than three.
- **Factory modules, or a reader that is not kread.**

## Safety

- **DSP 3 only.** The pairs step refuses to start unless DSP 3 is empty. Its wires are on DSP 3 only:
  - writer to reader, on the plan's pad only;
  - readers' outputs to the trace.

  The rehearsal checks every request the step sends (`t3r10_guards_lib.request_problems`). The only `set` is the
  writer's d. No other writing command is sent, no module is loaded on another DSP, and no DSP address is written.
- **Ctrl-C.** As in rounds 8 and 9: loads and cleanups hold Ctrl-C, and on Ctrl-C or any error the step unloads
  every module it loaded. It prints `DSP3 not at baseline: run restore` if DSP 3 is not back, and ends with
  `RESULT FAIL`.
- **Reset the card before this run and again after it** (power-cycle).
- **System registers.** No module writes MODE1, I7, M7, L7 or B7, or stores ASTAT or STKY.
- **Control flow.** Straight-line code, then the delayed exit jump to `ret_sync`: no branches, loops or calls.
- **No audio.** Nothing is wired to an audio output.

Operator **sharc-lab-verification01**. The kit contains no snd-pulsar code and compiles nothing on the host.

## Driver: f13e583, as in rounds 7 to 9

Preflight and the pairs step check the running pulsard behind `/run/pulsard.sock`, as in round 9 (see the round 9
README for the checks and for moving the studio PC back to f13e583):
- the 8 pinned files;
- `set_both` present;
- started after the install;
- board `pulsar2`.

## Steps

As in the earlier T3 kits:
- check the files with `sha256sum -c SHA256SUMS`;
- keep the outputs muted;
- run with `sudo`.

`DSPDIR` is `/var/lib/snd-pulsar/dsp`. `TOOLS` is the running pulsard's tools directory, taken from preflight's
`running driver:` line; in rounds 7 to 9 it was `/usr/local/lib/vos-cards/tools`.

| step | command | touches the DSP? | confirmation |
|---|---|---|---|
| reset | power-cycle the card, wait for pulsard and `pulsarctl.py status` | yes (reset) | – |
| preflight | `sudo python3 studio_kit.py preflight --tools TOOLS --dsp-dir DSPDIR` | no | – |
| T0 | `sudo python3 studio_kit.py t0 --tools TOOLS --dsp-dir DSPDIR` | no (dry link) | – |
| pairs | `sudo python3 studio_kit.py pairs --tools TOOLS --dsp-dir DSPDIR` | yes: 3 modules on DSP 3, twice | `sharc-lab-verification01 DSP3` |
| cleanup | `sudo python3 studio_kit.py cleanup --dsp-dir DSPDIR` | no | `sharc-lab-verification01 DSP3` |
| collect | `python3 studio_kit.py collect` | no | – |
| reset | power-cycle the card again, whatever the records show | yes (reset) | – |

- **Run order.** Stop at the first `RESULT FAIL` from preflight or T0. Run pairs to the end, then `cleanup` and
  `collect`.
- **Duration** (an estimate, not measured): about 2.3 s of trace per run, plus the loads. Well under a minute.
- **Any judged sample that differs is a finding.** Report it; do not rerun.
- **Bring back** the `sharc-lab-studio-results-*.tar.gz` file. `pairs-trace.json` holds the first 4096 samples of
  each run. `log.jsonl` holds the judge facts.

## Abort criteria and restore

As in the round 9 README:
- stop on load or unload errors, wclk stopping, DSP 3 not returning to its baseline, a request that does not
  return, or any audible change;
- after Ctrl-C or a traceback, run `sudo python3 studio_kit.py restore`, then reset the card. `restore` loads the
  saved baseline project and touches every DSP: use it only to recover.
