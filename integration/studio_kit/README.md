# SHARC Lab studio kit — trials T0, T1, T2 on DSP 3

Authorised by the owner (D-032) for operator **sharc-lab-verification01**, target **DSP 3** only.
Nothing in this kit is compiled on the host, and it contains no snd-pulsar code. It needs only
Python 3 (Debian 13: 3.13) and the snd-pulsar installation that is already on the studio PC.

## 0. Before you start

1. Copy `sharc-lab-studio-kit.tar.gz` to the studio PC by file exchange, then unpack it and check it:
   `tar xzf sharc-lab-studio-kit.tar.gz && cd sharc-lab-studio-kit && sha256sum -c SHA256SUMS`
2. Audio safety:
   - mute the outputs;
   - disconnect the monitors and speakers;
   - close any recording session.

   The kit never wires anything to an audio output: T2 wires kernel outputs only to the `trace` node.
3. You need:
   - the snd-pulsar `tools/` directory (`TOOLS`);
   - pulsard's DSP directory, the one holding `puls2os0.21k` … `puls2os5.21k` (`DSPDIR`);
   - membership of the `audio` group, for `/run/pulsard.sock`;
   - write access to `DSPDIR`. `load` only takes files from that directory, so the kit copies its `.dsp`
     files there and removes them in `cleanup`.
4. pulsard must be running with the card booted, and `pulsarctl.py status` must work.

All steps write into `results/`, and every request and reply is logged.

## 1. Steps

| step | command | touches the DSP? | confirmation |
|---|---|---|---|
| preflight | `python3 studio_kit.py preflight --tools TOOLS --dsp-dir DSPDIR` | no (status/peek reads) | – |
| T0 | `python3 studio_kit.py t0 --tools TOOLS --dsp-dir DSPDIR` | no (offline dry link with the installed loader) | – |
| T1 | `python3 studio_kit.py t1 --tools TOOLS --dsp-dir DSPDIR` | yes: `labnoop.dsp` loaded/unloaded 3× on DSP 3 | phrase |
| T2 | `python3 studio_kit.py t2 --tools TOOLS --dsp-dir DSPDIR` | yes: 17 kernel modules, one at a time, on DSP 3 | phrase |
| cleanup | `python3 studio_kit.py cleanup --dsp-dir DSPDIR` | no (removes the kit's files) | phrase |
| collect | `python3 studio_kit.py collect` | no | – |

The confirmation phrase is `sharc-lab-verification01 DSP3`.

Run the steps in order. **Stop at the first step that ends in `RESULT FAIL`**, then run `collect` and bring
the tarball back. The exception is T2 row mismatches: they are data, so T2 continues past them and reports them.

**What each step checks:**
- **preflight:**
  - the kit hashes;
  - the OS, Python and the installed tools (sha256 and git head) against the fork pin;
  - the sha256 of the OS images (hashes only, no copies);
  - DSP 3 is empty;
  - wclk advances;
  - the `trace` node is present.
- **T0:** each kit module is dry-linked on DSP 3 by the installed `pulsar_modules.py`. The kit then relocates
  the module with its own code and requires:
  - the uploaded code and seg_mod words to be identical;
  - no unresolved symbols;
  - only the exit jump patched to `ret_sync`;
  - `_firstsync` set to the entry;
  - placement inside the heaps.
- **T1:** the TRIAL-NOOP plan (module/TRIAL-NOOP.md):
  - baseline `status` plus `save_project`;
  - 3 cycles of load, then 10 s, then status (modules +1, cycles +3, PM −3, DM −6, `_firstsync` moved);
  - unload, then 10 s, then status (exactly the baseline, `_firstsync` back);
  - wclk advancing after every cycle.
- **T2:** for each kernel:
  - load on DSP 3, and check the cycle count;
  - wire each output to `trace`;
  - for each row, `set` the input pads to constants, wait 0.1 s, then `peek` both words of each output slot;
    both must equal the expected word;
  - disconnect, unload, and check DSP 3 is back to the baseline.

  Rows come from the lab's independent oracle where it exists, otherwise from the lab emulator
  ("lab-predicted"); each row says which.

## 2. Abort criteria (module/TRIAL-NOOP.md §5)

Stop, and do not retry, on any of:
- a load or unload error, or status timeouts;
- wclk stopping or changing rate;
- DSP 3 not returning to the baseline;
- any audible change;
- other DSPs changing.

## 3. Restore

- Default: the kit unloads what it loaded.
- If anything is left over: `python3 studio_kit.py restore`. That is `load_project` of the baseline the
  kit saved at the start of T1/T2.
- If pulsard does not answer: restart the daemon and re-boot the card as usual. pulsard restores its
  autosaved rack, so run `restore` afterwards.

Finally run `cleanup` and `collect`. Bring back the `sharc-lab-studio-results-*.tar.gz` file only.
