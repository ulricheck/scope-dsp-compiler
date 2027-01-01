# SHARC Lab studio kit T3 round 9: async_in pads on the card (module/ASYNC-PADS.md phase 1)

**This kit uses DSP 3 only.** It never loads anything on another DSP and wires nothing between modules.

Round 9 is the first card test of `async_in` pads: one plain 32-bit word that a sync module reads once per sample
with a Type 14 load `Rn = DM(input<i>)`, never with I7 (experimental/llvm-sharc/IR-SUBSET-V17.md, module/WRITER.md
§8.3). The host writes such a pad with pulsard's `set`. For an async pad the pinned driver allocates a 1-word cell
and writes it with a single `set` op, where a sync pad gets a 2-word cell and one `both` op (fork f13e583
`tools/pulsar_modules.py:888-902`). The kit builder runs the pin's own `set_in_pad` on every module (through
`module/loader/link_image.py --loader both`) and records the result in `expected.json` (`value_ops`).

Two steps, both on DSP 3, one module at a time:
- **T3 step.** Static rows: the kit sets every pad, then peeks every output (both halves).
  - r9_kasync (8 rows): the module lane's test kernel. It has a sync input and three async_in inputs (i32, midi,
    f32); y = x + a, and the two other async words go straight to outputs.
  - r9_asyncgain (8 rows): sharc-kc's asyncgain. Its async_in f32 control g scales two sync inputs:
    oa = a·g + bias, ob = b·g − bias. It is built with `--contract 17` (RND32 set inside, as confirmed in round 8).
- **async step.** The checks C1 and C3 of module/ASYNC-PADS.md §7, described below.

## Where every expected word comes from

Each judged word has two independent sources, and the kit builder refuses the kit unless they agree:
- **`t3r9_model.py`.** Formulas written from the sources. kasync is integer moves and an add, exact. asyncgain uses
  IEEE single rounding, with t3r8_model's M24 as calibrated in round 8. midiclk is integer code and the constant
  1.0f, exact. It does not use lab::v17, sharc-kc or the module writer.
- **lab::v17.** The packaged `.dsp`, linked by the lab loader, run with the real decoder at MODE1 0x000014FC.
  - Each async_in pad gets a 1-word value. The word after it holds the value's complement, so a module that read
    the pad with I7 would see a wrong word on odd samples.
  - MODE1 must be 0x000014FC again after every sample, with nothing settling.
  - For midiclk the builder runs the whole host message sequence sample by sample, with each word held for two
    samples. It checks both outputs of every sample against the model, including that a pulse lasts one sample.

The rows and value sequences are generated from a fixed seed by `t3r9_rows.py` (seed 21909) into `t3r9/rows.tsv`
and `t3r9/async.tsv`, using the model only.

## async step

### C1: a host `set` of an async_in word reaches the module whole (HYP-A2 for the host path)

For r9_kasync, then r9_asyncgain:
1. The kit loads the module and wires every output to the `trace` node. It sets the fixed pads and the first word of
   every async pad, waits, and peeks the outputs.
2. It then sets each async pad to a sequence of words (kasync: 47 more per pad for a, m, g; asyncgain: 31 more for
   g). It sets them as fast as pulsard answers, in batches of 16 steps. The outputs are traced around every batch.
   The card records every sample; pulsard's ring holds about 0.65 s.
3. **Judged in every traced sample** (`async_walk_judge`):
   - Every sample must be a whole word of the sequence: y = x + a, mo = m, go = g, or asyncgain's oa and ob for
     that g. Any other word is a torn or foreign word.
   - The sequence must never go back (new, old, new).
   - When the trace covers the whole batch, it must start at the word before the batch.
   - It must end at the last word set.

   A set word that no sample showed is recorded, not judged.
4. **How the sequences make a tear visible.** Each set word differs from the one before in every byte (asyncgain's
   floats: in both 16-bit halves). The builder proves for every consecutive pair that no byte or half mix of the
   two words gives an expected output word, so a torn word can never pass as a whole one.
5. The outputs are peeked again after the last batch.

The trace covers both sample parities. C1 therefore also shows that the Type 14 read of a 1-word cell gives the
value in every sample, even and odd.

### C3: no host MIDI message is lost on its way to an async_in pad

r9_midiclk (sharc-kc's MIDI-clock divider) reads a `midi` async_in word, in which a changed bit 31 marks a new
message, and a `div` async_in i32.
1. **div = 0x7FFFFFFF.** The kit sets a start message (0xFA) and then 64 clock messages (0xF8), toggling bit 31
   each time, as fast as pulsard answers. `ticks` must be 0 after the start and 64 at the end (peeked: the exact
   count).
2. **div = 4.** A start and 32 clocks. `ticks` must end at 0, and the trace must show 8 one-sample pulses.
3. **Judged in every traced sample** (`midi_trace_judge`):
   - Every change of `ticks` must be one clock step.
   - A pulse (1.0) must appear exactly in the sample where the count wraps to 0, and nowhere else.
   - When the trace covers the whole batch, it must show one step per message set.

The summary prints the time per `set` (median and maximum). The result holds **at the rates tried**.

## What this round does not test, and why

- **C2, HYP-A1 (a sync-read `param` wired from an async source reads the value, then the export word).** This needs
  a module with an async output on DSP 3. async_out is phase 2 and is not covered by the compiler, the writer or the
  reader. The module lane's async source module is hand-built for an offline test only. Factory modules are not
  shipped. C2 is therefore narrowed to what C1 shows: the async_in build reads a host-written 1-word cell correctly
  in both sample parities. The param/async_in contrast waits for phase 2.
- **C3 with a MIDI source module on the same DSP.** There is no original MIDI source module. The MIDI words come
  from the host's `set`, so C3 says "no host message lost at the rates tried". It says nothing about a module's
  async output or the driver's MIDI input path.
- **C4, a cross-DSP async wire.** This is excluded. The owner has not given permission, and the fork's CHANGES.md
  records an unexplained hang.
- **C5, two words written together.** Optional in ASYNC-PADS.md and not in this kit.
- **The first set of an async pad.** It also relinks the input (pointing it at the new cell). The kit sets every
  pad once before it traces, so only value writes are traced.

## Safety

- **DSP 3 only.** This kit uses DSP 3 only. Both steps refuse to start unless DSP 3 is empty. One module is loaded
  at a time, and nothing is wired between modules.
- **Ctrl-C.** As in round 8: T3 and async hold Ctrl-C while a load, an unload or the cleanup is in progress, so the
  kit always knows which modules it loaded. On Ctrl-C or any error they unload every module on DSP 3 that was not
  there at the start. If DSP 3 is then not back at its baseline, they print `DSP3 not at baseline: run restore`.
  A Ctrl-C pressed during a cleanup stops the step as soon as that cleanup ends; a second Ctrl-C during cleanup is
  ignored until the cleanup ends. An interrupted run ends with `RESULT FAIL`, never `RESULT PASS`.
- **Reset the card before this run and again after it** (power-cycle).
- **System registers.** Only r9_asyncgain writes one: MODE1, and only its RND32 bit. It saves MODE1 to its own
  private word and restores it before its exit jump, as the round 8 modules did. No module changes I7, M7, L7 or B7,
  or stores ASTAT or STKY.
- **Control flow.** Forward branches only (midiclk); no loops, no calls.
- **No audio.** Nothing is wired to an audio output; outputs go to the `trace` node only.
- **Host load.** The async step sends about 280 `set` requests, one after the other, each answered before the next.

Operator **sharc-lab-verification01**. The kit contains no snd-pulsar code, and the kit compiles nothing on the host.

## Driver: f13e583, as in rounds 7 and 8

The kit pin stays at f13e583 (fork `integration` branch). Preflight, T3 and async check the running pulsard behind
`/run/pulsard.sock`, as in round 8. Read only: the kit reads the PID of the process behind the socket (SO_PEERCRED)
and closes without sending anything. It then fails unless:
- it is a python3 process running a `pulsard.py`;
- the 8 pinned files in that process's tools directory equal f13e583;
- `set_both` is present;
- the process started after those files were installed;
- the board is `pulsar2`.

T3 and async refuse before the confirmation phrase if any check fails.

### If the studio PC no longer runs f13e583

Skip this if preflight's running-driver line says the tools equal the kit pin f13e583. Otherwise, in the owner's
snd-pulsar checkout on the studio PC:
1. `git status --short` must print nothing. If it lists changes, stop and keep them; do not check out over them.
   Note the current commit (`git log -1 --format=%h`) for the rollback.
2. `git fetch`, then `git checkout f13e583` (branch `integration`). `git log -1` must show f13e583.
3. `sudo ./install.sh`, as for round 7 (with `--dsp-from PATH` if the DSP files are not in the default place).
4. Reboot. pulsard keeps running the tools it started with until it restarts, and the reboot also resets the DSPs.
5. pulsard restores the last rack at start. DSP 3 must be empty: remove any modules on it from the rack. The kit
   refuses otherwise.
6. Run preflight (next section). It must report the tools equal to the kit pin f13e583, and pulsard started after
   the install.

**Rollback** (after the run, or if any of these steps fails): in the same checkout, `git checkout` the commit noted
in step 1, `sudo ./install.sh`, reboot.

## Steps

As in the earlier T3 kits:
- check the files with `sha256sum -c SHA256SUMS`;
- keep the outputs muted and disconnect the monitors and speakers;
- run with `sudo`.

`DSPDIR` is `/var/lib/snd-pulsar/dsp`. For `TOOLS`, use the running pulsard's tools directory:
1. Run preflight once with any `--tools` (for example the checkout's `tools`).
2. Preflight prints `note: the running pulsard's tools are <dir>, --tools is <dir>` when they differ, and
   `running driver: ... tools <dir> equal the kit pin f13e583`. Take `<dir>` from that line; in rounds 7 and 8 it
   was `/usr/local/lib/vos-cards/tools`.
3. Use it as `TOOLS` for preflight again and for every later step.

| step | command | touches the DSP? | confirmation |
|---|---|---|---|
| reset | power-cycle the card, wait for pulsard and `pulsarctl.py status` | yes (reset) | – |
| preflight | `sudo python3 studio_kit.py preflight --tools TOOLS --dsp-dir DSPDIR` | no | – |
| T0 | `sudo python3 studio_kit.py t0 --tools TOOLS --dsp-dir DSPDIR` | no (dry link) | – |
| T3 | `sudo python3 studio_kit.py t3 --tools TOOLS --dsp-dir DSPDIR` | yes: 2 modules, one at a time on DSP 3 | `sharc-lab-verification01 DSP3` |
| async | `sudo python3 studio_kit.py async --tools TOOLS --dsp-dir DSPDIR` | yes: 3 modules, one at a time on DSP 3 | `sharc-lab-verification01 DSP3` |
| cleanup | `sudo python3 studio_kit.py cleanup --dsp-dir DSPDIR` | no | `sharc-lab-verification01 DSP3` |
| collect | `python3 studio_kit.py collect` | no | – |
| reset | power-cycle the card again, whatever the records show | yes (reset) | – |

- **Run order.** Stop at the first `RESULT FAIL` from preflight or T0. Run T3 and async to the end, then `cleanup`
  and `collect`.
- **Duration** (an estimate, not measured). T3 runs 16 rows with a 0.1 s settle each. async sends about 280 sets
  and reads 14 traces. Expect well under 10 minutes.
- **Any judged row or sample that differs is a finding.** Report it; do not rerun.
- **Bring back** the `sharc-lab-studio-results-*.tar.gz` file. The async step saves every trace in
  `async-trace.json`.

## Abort criteria and restore

As in the T2 kit README (module/TRIAL-NOOP.md §5):
- stop on load or unload errors, wclk stopping, DSP 3 not returning to its baseline, or any audible change;
- also stop if a `set`, `peek` or `trace` step does not return within its normal time (a hung DSP);
- **After Ctrl-C or any traceback, run `restore`, then reset the card.**
- restore with `sudo python3 studio_kit.py restore`, then reset the card. `restore` loads the saved baseline project
  (`load_project`), which touches every DSP: use it only to recover, never as a routine step.
