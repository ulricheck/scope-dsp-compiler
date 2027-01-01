# Sync output pairs: a reader before a multi-output writer (module lane)

Status: built and tested offline (TEST). Not run on the card. A DSP 3 check is proposed in s.6.

All line references are to the snd-pulsar fork at f13e583. The 6a1f116 files give the same results in
`module.loader.outpairs_graph_old`.

## 1. Mechanism in the pin (DOC-3P, and TEST below)

**I7 is one bit per sample.** Once per word clock, the IRQ1 sync handler does the following, in order
(docs/dsp_boot_analysis.md:536-540, OS 08183-08187):

1. It increments `wclk`.
2. It sets `I7 = wclk AND M6`.
3. It jumps to `_firstsync` (:549-550).

Every module in the chain then runs with the same I7, one module after the other. Each exit is patched to the
next module's entry (`PlutoDsp._activate`, tools/pulsar_modules.py:659-680). The chain order is the load order
unless `after=` is given (:637-641).

**The file fixes the local area.** The module's code writes output j as `DM(_out<j>, I7)`, a Type 15 store
with I7. The pin never rewrites the I-register field (pulsar_modules.py:508-509). The driver computes output
j's address from the seg_desc counts alone:

```
off_sync_out(j) = 5 + 2 nA + j      (pulsar_modules.py:296-297)
off_input(i)    = 6 + 2 nA + nS + i (:299-300)
```

Output j therefore writes seg_mod word `5 + j` when I7 = 0 and `5 + j + 1` when I7 = 1. Word `5 + j + 1` is
also output j + 1's I7 = 0 word. **Neighbouring outputs share a word.** The local area is nS + 1 words.

**Reader wiring.** A reader on the same DSP is linked to `src.seg_mod + off_sync_out(j)`, through
`_map_syncout`, unless the output already has a slot (`Rack.connect`, :818-820; `_map_syncout`, :516-522;
`link_input`, :765-776). The reader reads `DM(input, I7)` with the same I7.

- **Reader after the writer:** it reads word `5 + j + I7`, which output j has just written. Delay 0.
- **Reader before the writer, at sample n:** word `5 + j + I7(n)` was last written in sample n − 1, which had
  the other I7.
  - If I7(n) = 0, it was written by output j − 1.
  - If I7(n) = 1, it was written by output j + 1.
  - Only when that neighbour does not exist does the word still hold output j's own value from sample n − 2.
  - So every other sample the reader gets a neighbour's value. For the first and last output it alternates
    between the neighbour and its own 2-sample-old value. This is the VCV developer's MAXMIN observation and
    the graph lane's E4.

**Slots do not overlap.** A shared output (`alloc_sync_output`, :735-750) gets `slot = tcb_base − 4 + 2 count`,
a 2-word pair (:743). `_map_syncout` moves the output's code sites to it (:500-507). A same-DSP reader follows
it there (`share_sync_output`, :829-840). Slots never overlap, so only the local area has the problem. The
daemon gives a slot only when it is asked to: another DSP, the PC, or `connect(..., slot=True)` (:821-823).
`pulsard._link` never passes `slot` (pulsard.py:640).

**Conclusion.** The layout is decided by the .dsp: the declared nS and nA in seg_desc, plus `_out<j>`. The
driver only does arithmetic on those numbers. Our writer can therefore fix it without a daemon change.

## 2. The writer's layout (`write_kernel_module.py --output-pairs`, WRITER.md s.8.5)

For a kernel with nS ≥ 2 outputs:

- The module declares **2 nS** sync outputs.
- Output j is declared output **2j**. Its word is `_out<j> = seg_mod 5 + 2j`, and it writes the pair
  5 + 2j (I7 = 0) and 5 + 2j + 1 (I7 = 1).
- Declared output 2j + 1 is the pair's second word. Its pad is named `<name>_w2` and has the same pad type, and
  no code writes it as an output.
- Inputs start at 6 + 2 nS, and `_priv` starts at 6 + 2 nS + nIn.

The facts record `numSyncOut` = 2 nS, `output_pairs: true`, and `layout.outputs._out<j>.out_pad` = 2j (the pad
index to wire). No two outputs share a word. A reader in either order sees only its own output: delay 0 after
the writer, 2 before it.

- **Cross-DSP and PC slots.** Unchanged. Only the wired output 2j gets a slot (TEST), and slots are pairs.
  - Wiring or sharing a `_w2` pad gives the reader a word nobody writes as an output: silence, or half of the
    neighbour's pair. The host must not expose `_w2` pads.
- **Cost.**
  - seg_mod grows by nS words.
  - seg_desc grows by 3 nS words.
  - seg_name grows by the extra names.
  - kout3 grows from 1286 to 1751 bytes. Code and syncCycles are unchanged.
  - No sync-block slot and no bus word is used.
- **Default.** The default is off, so existing modules are byte-identical. A kernel with one output is
  byte-identical even with the flag.

**Recommendation.** Use the writer flag rather than a new contract minor. This is packaging: the ISA and the
kernel code do not change. After the card check in s.6, make it the default for kernels with 2 or more outputs,
and say so in a release note. Hosts then wire `out_pad`, not the slot index. The flag saves the VCV side its
MIX1 per output: 5 cycles each, up to 80 cycles for SEQ 3.

## 3. Tests (TEST)

- `module.writer.outpairs`, on kout2, kout3 and kread, with and without the flag:
  - facts: words, pads, `out_pad`, `_w2` names;
  - the reader with and without `--abi`;
  - kread, with one output, is byte-identical.
- `module.writer.outpairs.negative`: the reader refuses four edits:
  - a `_w2` name changed;
  - the `_w2` pad type differing;
  - a mixed stride (`_out2` at 5 + 3);
  - an .abi with the wrong output count.
- `module.loader.outpairs_graph[_old]`: 30 graphs of 12 samples each on lab::v17, built only with the pin's
  `Rack.load`, `set_in_pad` and `connect` (`upstream_harness.py chain`). Every reader value equals the
  predicted sequence. The graphs are:
  - kread before and after kout2 and kout3, wired to each output, in the default and the pair layout. Default,
    reader before: neighbour values on alternate samples, exactly as s.1 predicts. Pairs: own output only.
    Reader after: own output, delay 0.
  - the slot path on one DSP (`connect(slot=True)`), default layout: own output, delay 2;
  - cross-DSP, writer on DSP 3 with pairs and reader on DSP 4: only the wired output gets a slot, and the
    reader sees its own output only. The bus is modelled as a copy of the slot pair after each sample, so the
    delay of 2 here is that model's. The card's hop timing is not claimed.
- A hand mutation, the pair layout reverted to 5 + j, fails all four tests.

## 4. If the daemon were to fix it instead (no edit to the fork)

Either of these would work for every module, including factory parts like MAXMIN:

1. **Slot every such output.** In `pulsard._link`, pass `slot=True` to `Rack.connect` when the reader runs
   before the writer on the same DSP and the writer has 2 or more sync outputs. This already works in the pin
   (:821-823; TEST, slot path above). It costs one sync-block slot (28 per DSP at f13e583) and one bus word
   per output, and each later reorder must re-check it.
2. **A private 2-word cell per output.** Add `PlutoDsp.alloc_local_output(mod, j)`: `cell = self.dm.alloc(2)`,
   `mod.sync_slots[j] = cell`, and patch `mod.syncout_sites[j]` to it (as `alloc_sync_output` does, :735-750,
   but from the DM heap and without the sync block or the bus). Then:
   - `share_sync_output` must tell a cell from a bus slot (the `moved` test at :834 assumes −1 means local);
   - unload must free the cell.

Both are daemon changes on the developer's side. Our writer flag needs neither, but it only helps our own
modules.

## 5. Evidence and uncertainty

- DOC-3P: the OS I7 sequence and the driver arithmetic (s.1).
- TEST: the offline graphs (s.3).
- OBS (third party): MAXMIN on the card.
- HYP:
  - that Sim2k and the SCOPE UI accept declared outputs that are never written as outputs (the `_w2` pads);
  - that the card shows no alternation with pairs.

## 6. Card check proposal (later round, DSP 3 only, owner's OK)

Modules: kout3 (3 outputs, counter step d = 1) and kread (y = x). kread is loaded first on DSP 3 and kout3
second, so the reader runs before the writer. kread input 0 is wired to kout3 output 1 (pad 1 in the default
layout, pad 2 with pairs). kread's output goes to the PC window slot for capture, as in earlier rounds.

| run | kout3 build | expected capture of kread.y at sample n (c = n + 1, the counter after sample n) |
|---|---|---|
| A | default | alternates: c − 1 on I7 = 0 samples (output 0, sample n − 1), 3·(c − 1) on I7 = 1 samples (output 2, sample n − 1) |
| B | `--output-pairs` | 2·(c − 2): output 1 only, delay 2 |
| C | default, kread loaded after kout3 | 2·c, delay 0 (control) |

- Pass: run A alternates as stated, run B never does over 10^5 samples, and run C is exact.
- The kit stays in a draft directory until reviewed. Reset DSP 3 after the run.
