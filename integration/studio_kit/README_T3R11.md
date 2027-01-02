# SHARC Lab studio kit T3 round 11: M2, clearing and reading `_tcount` on DSP 3 (D-055)

**This kit uses DSP 3 only, and it makes one kind of write: `poke dsp=3 addr=0xC40D value=0`.** It loads nothing on
another DSP, wires nothing, and sets no input.

## What M2 measures

The OS word `_tcount` (DSP 3 DM 0xC40D) is, per the pin's notes (fork `docs/dsp_boot_analysis.md:553-560`, `:697`)
and the VCV developer, `MIN(-TCOUNT0, _tcount)`, stored by `ret_sync` at the end of every sample's sync chain. It is
minus the longest chain time since it was last zero. Round 9 (M1) read it: −76, then −86, then −88, and it stayed
there, because nothing clears it after boot.

The pinned daemon (fork 53ea7cdb, the VCV developer's `poke`) clears it. `poke` refuses every other address and every
other value. It accepts every DSP of the card; **the kit itself refuses to send any poke other than DSP 3, 0xC40D, 0**
(`studio_kit.request_guard`, checked before anything is sent).

That the word measures the chain time, and in which unit, is HYP (D-055). **The values are recorded only.**
`integration/studio_kit/t3r11_fit.py` (repository, not in the kit) fits them afterwards.

## Modules

All of them are straight-line code with no inputs and no outputs (`t3r11_gen.py`). The header syncCycles of each is
its instruction count (one cycle per instruction, HYP-C1), and the builder checks it against the module writer.

| module | header cycles | what |
|---|---|---|
| labnoop | 3 | the pinned no-op (TRIAL-NOOP) |
| r11_nop20, r11_nop100, r11_nop200, r11_nop400 | 20, 100, 200, 400 | NOPs and the exit: the calibration line |
| r11_rnd0 | 99 | 96 NOPs and the exit |
| r11_rnd1 | 103 | the same NOPs inside sharc-kc's RND32 sequence: MODE1 saved, BIT SET, restored, settling NOP |
| r11_nset64 | 134 | MODE1 saved, 64 × (NOP; NOP), restored |
| r11_bset64 | 134 | MODE1 saved, 64 × (BIT SET MODE1 0x00010000; NOP), restored |

- **rnd1 − rnd0** is the cost of the RND32 sequence. The flow model says 4 cycles.
- **bset64 − nset64** is 64 × (the cost of BIT SET − 1 cycle). HYP-C5 (BIT SET costs 1 cycle) says 0.
- The builder runs every module on lab::v17 at the card's MODE1 (0x000014FC): each runs to `ret_sync`, leaves MODE1
  at 0x000014FC with nothing settling, and writes no DM word but its own MODE1 save word.

## m2 step

States, in this order (descending header cycles, so that each clear has a longer state before it):
base0 (DSP 3 empty), nop400, nop200, nset64, bset64, rnd1, nop100, rnd0, nop20, noop (labnoop), base1 (empty).

For each state:
1. **Load** the state's module alone on DSP 3 (none for base0 and base1). DSP 3's cycles must rise by its header
   cycles.
2. **Wait** 0.1 s (`--settle`), then read `_tcount` once: the word before the clear.
3. **Clear** (the one poke), wait 0.05 s, then read it 6 times, 25 ms apart. If the first read has not moved towards
   0 from the word before the clear, clear again, at most 3 more times (a clear that lands between `ret_sync`'s read
   and its write is lost; VCV developer's note).
4. **Unload.** The next state starts only if DSP 3 is back at its baseline. Otherwise the step prints
   `DSP3 not at baseline: run restore`, stops, and ends with `RESULT FAIL`.

### Judged (mechanics only)

- every clear is accepted (a refused poke fails);
- in the **judged states** (nop200, nset64, nop20: the state before has at least 50 more header cycles), the word
  must move towards 0 after the clear, within the retries;
- at least one state's word moves after its clear;
- DSP 3's cycles in each state, and DSP 3 back at its baseline after each.

Everything else is recorded: the raw words, their signed values, how many clears each state needed, and the change
from base0. In the other states the word may stay where it was: the state before was as long or only a little
longer.

## Safety

- **DSP 3 only.** The step refuses to start unless DSP 3 is empty. It loads one module at a time on DSP 3.
- **One write.** The only write to a DSP word is the poke above. The kit's guard refuses any other poke (another DSP,
  address or value, a bool, float or string, an extra key) before sending it, and refuses every poke from a kit
  without an m2 plan. The rehearsal checks every request the step sends (`t3r11_guards_lib.request_problems`): only
  status, save_project, peeks (DM 0xC40D on DSP 3, `wclk` by symbol), loads of the kit's modules on DSP 3, their
  unloads, and the poke.
- **What the poke changes.** An OS statistics word that `ret_sync` overwrites every sample. Clearing it changes no
  module, no wire and no project.
- **Ctrl-C.** As in rounds 8 to 10: loads and cleanups hold Ctrl-C, and on Ctrl-C or any error the step unloads what
  it loaded, prints `DSP3 not at baseline: run restore` if DSP 3 is not back, and ends with `RESULT FAIL`.
- **Reset the card before this run and again after it** (power-cycle).
- **MODE1.** r11_rnd1, r11_nset64 and r11_bset64 save MODE1, change only RND32 and restore it, as sharc-kc's modules
  did in round 8. No module writes I7, M7, L7 or B7, or stores ASTAT or STKY. No branches, loops or calls.
- **No audio.** Nothing is wired.

Operator **sharc-lab-verification01**. The kit contains no snd-pulsar code and compiles nothing on the host.

## Driver: 53ea7cdb (new pin)

53ea7cdb is f13e583 plus `poke` (fork `origin/integration`, "Merge feature/clear-high-water"). Only
`tools/pulsard.py` differs among the 8 pinned files (D-055 addendum). **The studio PC must run it**: installed, and
pulsard restarted after the install (normally the reboot `install.sh` asks for). Preflight and the m2 step check the
running pulsard behind `/run/pulsard.sock`:
- the 8 pinned files, with the 53ea7cdb hashes;
- `set_both` present; started after the install; board `pulsar2`;
- `status` offers `"poke": [0xC40D]` (else m2 refuses).

## Steps

As in the earlier T3 kits: check the files with `sha256sum -c SHA256SUMS`, keep the outputs muted, run with `sudo`.
`DSPDIR` is `/var/lib/snd-pulsar/dsp`. `TOOLS` is the running pulsard's tools directory, from preflight's
`running driver:` line (in rounds 7 to 10, `/usr/local/lib/vos-cards/tools`).

| step | command | touches the DSP? | confirmation |
|---|---|---|---|
| reset | power-cycle the card, wait for pulsard and `pulsarctl.py status` | yes (reset) | – |
| preflight | `sudo python3 studio_kit.py preflight --tools TOOLS --dsp-dir DSPDIR` | no | – |
| T0 | `sudo python3 studio_kit.py t0 --tools TOOLS --dsp-dir DSPDIR` | no (dry link) | – |
| m2 | `sudo python3 studio_kit.py m2 --tools TOOLS --dsp-dir DSPDIR` | yes: 9 modules on DSP 3, one at a time; clears DM 0xC40D | `sharc-lab-verification01 DSP3` |
| cleanup | `sudo python3 studio_kit.py cleanup --dsp-dir DSPDIR` | no | `sharc-lab-verification01 DSP3` |
| collect | `python3 studio_kit.py collect` | no | – |
| reset | power-cycle the card again, whatever the records show | yes (reset) | – |

- **Run order.** Stop at the first `RESULT FAIL` from preflight or T0. Run m2 to the end, then `cleanup` and `collect`.
- **Duration** (an estimate): about 0.5 s per state plus the loads, under a minute.
- **A judged state that does not move is a finding.** Report it; do not rerun.
- **Bring back** the `sharc-lab-studio-results-*.tar.gz` file. `m2.json` and `log.jsonl` hold every word read.

## Abort criteria and restore

Stop on load or unload errors, wclk stopping, DSP 3 not returning to its baseline, a request that does not return,
or any audible change. After Ctrl-C or a traceback, run `sudo python3 studio_kit.py restore`, then reset the card.
`restore` loads the saved baseline project and touches every DSP: use it only to recover.
