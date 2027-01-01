# Per-module overhead of the packaged lab kernels (graph lane, v0)

Base 61e9512 (v0.1.0). Tool `graph/tools/overhead.py`, kernel list `graph/kernels.tsv`, chains `graph/chains.tsv`.
Tests `graph.overhead.table` (the three tables below regenerate byte for byte) and `graph.overhead.sum`
(fixed + body = syncCycles for every kernel, plus hand-derived anchors). This is a study: nothing here changes a
kernel, the writer or the flow model, and nothing is fused.

**Every cycle number in this file is a flow-model number** (module/cycles/flow_model.py: one cycle per
instruction, UM p. 13-1, plus the listed stalls and branch costs; HYP-C1 entry margin, HYP-C2 trip bounds, HYP-C3
MODIFY, HYP-C4 short condition loops, **HYP-C5** one cycle and no stall for the contract 17 MODE1 forms; internal
memory, no block conflict). The card has not measured any of them: the driver counts the header syncCycles
(round 8: DSP 3 rose by exactly 149 for the rnd32 chain, the header sum; OBS of the bookkeeping, not of time).

## 1. Method

For each kernel the tool runs the kit's pipeline: `lab-asm --contract C --format obj`, then
`module/writer/write_kernel_module.py`, then reads the `.dsp` back with the independent reader
(`module/writer/read_module.py`). It checks that the packaged seg_sync words equal the object words outside the
relocated fields and that the header syncCycles equals `max(flow bound, seg_sync length)`. It then walks the flow
model's worst path again (the same recursion and the same tie rule as `flow_model.model_words`, asserted equal to
its bound for every kernel) and charges every cycle on that path to one category. A word's role comes only from
its instruction bits and its relocation:

| category | what is charged | kind |
|---|---|---|
| entry | the DAG stall charged at word 0 (HYP-C1: the word before the entry, the previous module's last delay slot, is assumed to write a DAG register). Only kernels whose first word is a DAG access (Type 3/4/15, e.g. an I7 load) pay it | boundary |
| exit | `JUMP ret_sync (DB)` and the NOPs in its two delay slots. A filled slot counts as what it holds | boundary |
| mode1 | contract 17: `DM(save) = MODE1`, `BIT SET MODE1 RND32`, `MODE1 = DM(save)`, and a settling NOP after a MODE1 write outside the exit slots (none occurs) | boundary |
| lzero | Type 17 `L<k> = 0`: sharc-kc restores the sync ABI preset L = 0 after a circular buffer | boundary |
| in | input loads: Type 15 `DM(input<i>, I7)` (sync_in, param) and Type 14 `Rn = DM(input<i>)` (async_in) | I/O |
| out | sync-output stores: Type 15 `DM(_out<j>, I7)` | I/O |
| dag | DAG setup: Type 17 loads of I/M/L/B (other than L = 0), Type 14 loads and stores of I/M/L/B (circ pointers, routed params), Type 14 stores into a G4-A4 routed-param scratch word, and the stalls whose writer is one of these | setup |
| body | everything else on the path: compute, state and spill traffic, branches (+2 non-delayed), loops, other stalls | body |
| floor | header − flow bound: the writer's length floor (syncCycles ≥ seg_sync length) | header only |

fixed = entry + exit + mode1 + lzero + in + out + dag; syncCycles = fixed + body + floor. Only the worst path is
split, so a store that sits in two branches counts once. The kernel list is every module text that packages at
61e9512: the 35 rows of module/kernels/modules.tsv, kasync, and the sharc-kc module goldens of V11–V18 (contract 16
for `.s`, contract 17 for `.s17`). **v18/ptable does not package** (writer: "the MODE1 save word _priv + 16 is not
the last word after the slot layout, scratch and spill words (scratch [16, 17])"; its one-word local area is reached
only by Type 14, so the writer takes it for a scratch word; reported in graph/HANDOFF.md).

## 2. Kernels

<!-- BEGIN overhead.py kernels -->
| kernel | c | words | syncCycles | entry | exit | in | out | mode1 | lzero | dag | **fixed** | body | floor | fixed % | pads in/out | DM |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| own/kscalar | 16 | 13 | 21 | 1 | 1 | 2 | 1 | 0 | 0 | 0 | **5** | 16 | 0 | 24 | 2/1 | 10 |
| own/karrays | 16 | 28 | 46 | 0 | 1 | 1 | 2 | 0 | 2 | 7 | **13** | 33 | 0 | 28 | 1/2 | 21 |
| own/kregloop | 16 | 12 | 269 | 1 | 2 | 2 | 1 | 0 | 0 | 0 | **6** | 263 | 0 | 2 | 2/1 | 9 |
| own/kroute | 16 | 22 | 25 | 0 | 1 | 4 | 1 | 0 | 1 | 11 | **18** | 7 | 0 | 72 | 4/1 | 23 |
| own/labmode1 | 16 | 4 | 5 | 1 | 3 | 0 | 1 | 0 | 0 | 0 | **5** | 0 | 0 | 100 | 0/1 | 7 |
| module/attenuverter | 16 | 5 | 6 | 1 | 1 | 2 | 1 | 0 | 0 | 0 | **5** | 1 | 0 | 83 | 2/1 | 9 |
| module/biquad | 16 | 23 | 24 | 1 | 1 | 6 | 1 | 0 | 0 | 0 | **9** | 15 | 0 | 38 | 6/1 | 17 |
| module/bitcrush | 16 | 19 | 20 | 1 | 1 | 2 | 6 | 0 | 0 | 0 | **10** | 10 | 0 | 50 | 2/6 | 14 |
| module/blockgain | 16 | 32 | 143 | 0 | 1 | 2 | 2 | 0 | 2 | 6 | **13** | 130 | 0 | 9 | 2/2 | 170 |
| module/clip_knee_abs | 16 | 19 | 19 | 1 | 2 | 4 | 1 | 0 | 0 | 0 | **8** | 10 | 1 | 42 | 5/1 | 12 |
| module/clip_knee | 16 | 18 | 18 | 1 | 2 | 4 | 1 | 0 | 0 | 0 | **8** | 9 | 1 | 44 | 5/1 | 12 |
| module/comb | 16 | 26 | 28 | 0 | 1 | 3 | 2 | 0 | 2 | 13 | **21** | 7 | 0 | 75 | 3/2 | 24 |
| module/comp_knee | 16 | 12 | 13 | 1 | 1 | 4 | 1 | 0 | 0 | 0 | **7** | 6 | 0 | 54 | 4/1 | 11 |
| module/decay_nest | 16 | 12 | 36 | 1 | 2 | 3 | 1 | 0 | 0 | 0 | **7** | 29 | 0 | 19 | 3/1 | 10 |
| module/delayv | 16 | 26 | 29 | 0 | 1 | 4 | 1 | 0 | 2 | 16 | **24** | 5 | 0 | 83 | 4/1 | 30 |
| module/field12 | 16 | 20 | 21 | 1 | 1 | 4 | 6 | 0 | 0 | 0 | **12** | 9 | 0 | 57 | 4/6 | 16 |
| module/fir8 | 16 | 22 | 65 | 0 | 1 | 1 | 1 | 0 | 3 | 8 | **14** | 51 | 0 | 22 | 1/1 | 33 |
| module/flagrot | 16 | 20 | 21 | 1 | 1 | 2 | 7 | 0 | 0 | 0 | **11** | 10 | 0 | 52 | 2/7 | 15 |
| module/gain_f32 | 16 | 5 | 6 | 1 | 1 | 2 | 1 | 0 | 0 | 0 | **5** | 1 | 0 | 83 | 2/1 | 9 |
| module/gain_q31 | 16 | 5 | 6 | 1 | 1 | 2 | 1 | 0 | 0 | 0 | **5** | 1 | 0 | 83 | 2/1 | 9 |
| module/iclamp | 16 | 28 | 29 | 1 | 1 | 6 | 6 | 0 | 0 | 0 | **14** | 15 | 0 | 48 | 5/6 | 17 |
| module/mixer2 | 16 | 7 | 8 | 1 | 1 | 3 | 1 | 0 | 0 | 0 | **6** | 2 | 0 | 75 | 3/1 | 10 |
| module/ms_width | 16 | 11 | 12 | 1 | 1 | 4 | 2 | 0 | 0 | 0 | **8** | 4 | 0 | 67 | 4/2 | 12 |
| module/muladd | 16 | 7 | 8 | 1 | 1 | 3 | 1 | 0 | 0 | 0 | **6** | 2 | 0 | 75 | 3/1 | 10 |
| module/onepole | 16 | 9 | 9 | 0 | 1 | 2 | 1 | 0 | 0 | 0 | **4** | 5 | 0 | 44 | 2/1 | 10 |
| module/phase64 | 16 | 15 | 15 | 0 | 1 | 4 | 2 | 0 | 0 | 0 | **7** | 8 | 0 | 47 | 4/2 | 14 |
| module/phase_acc | 16 | 10 | 10 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | **3** | 7 | 0 | 30 | 1/1 | 9 |
| module/phase_u32 | 16 | 6 | 6 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | **3** | 3 | 0 | 50 | 1/1 | 9 |
| module/pow_n | 16 | 13 | 65550 | 1 | 2 | 3 | 1 | 0 | 0 | 0 | **7** | 65543 | 0 | 0 | 3/1 | 10 |
| module/q31_pan | 16 | 22 | 23 | 1 | 1 | 4 | 3 | 0 | 0 | 0 | **9** | 14 | 0 | 39 | 4/3 | 13 |
| module/quant | 16 | 33 | 34 | 1 | 2 | 6 | 4 | 0 | 0 | 0 | **13** | 21 | 0 | 38 | 5/4 | 15 |
| module/rect_limit | 16 | 16 | 21 | 1 | 1 | 3 | 2 | 0 | 0 | 0 | **7** | 14 | 0 | 33 | 3/2 | 12 |
| module/shaper2 | 16 | 13 | 26 | 1 | 2 | 3 | 2 | 0 | 0 | 0 | **8** | 18 | 0 | 31 | 3/2 | 11 |
| module/smooth8 | 16 | 10 | 32 | 1 | 1 | 2 | 1 | 0 | 0 | 0 | **5** | 27 | 0 | 16 | 2/1 | 10 |
| module/xorshift | 16 | 15 | 15 | 0 | 1 | 0 | 3 | 0 | 0 | 0 | **4** | 11 | 0 | 27 | 0/3 | 10 |
| own/kasync | 16 | 9 | 10 | 1 | 1 | 4 | 3 | 0 | 0 | 0 | **9** | 1 | 0 | 90 | 4/3 | 13 |
| v11/clock_div | 16 | 77 | 79 | 1 | 1 | 4 | 4 | 0 | 0 | 0 | **10** | 69 | 0 | 13 | 4/4 | 17 |
| v11/gate_edge | 16 | 32 | 33 | 1 | 1 | 4 | 5 | 0 | 0 | 0 | **11** | 22 | 0 | 33 | 4/5 | 16 |
| v11/gate_hyst_f | 16 | 23 | 25 | 1 | 1 | 3 | 2 | 0 | 0 | 0 | **7** | 18 | 0 | 28 | 3/2 | 12 |
| v11/gate_hyst | 16 | 19 | 20 | 1 | 1 | 3 | 1 | 0 | 0 | 0 | **6** | 14 | 0 | 30 | 3/1 | 11 |
| v12/chooser | 16 | 50 | 51 | 1 | 1 | 18 | 6 | 0 | 0 | 0 | **26** | 25 | 0 | 51 | 9/6 | 22 |
| v12/mul_const | 16 | 53 | 54 | 1 | 1 | 3 | 6 | 0 | 0 | 0 | **11** | 43 | 0 | 20 | 3/6 | 16 |
| v12/step_seq | 16 | 78 | 78 | 1 | 1 | 3 | 6 | 0 | 0 | 0 | **11** | 64 | 3 | 14 | 3/6 | 17 |
| v13/arp8 | 16 | 325 | 326 | 1 | 1 | 6 | 7 | 0 | 0 | 16 | **31** | 295 | 0 | 10 | 6/7 | 42 |
| v13/chord4 | 16 | 209 | 210 | 1 | 1 | 21 | 12 | 0 | 0 | 12 | **47** | 163 | 0 | 22 | 21/12 | 49 |
| v13/shift16 | 16 | 260 | 262 | 1 | 1 | 2 | 19 | 0 | 0 | 11 | **34** | 228 | 0 | 13 | 3/19 | 55 |
| v13/stress13 | 16 | 147 | 392 | 1 | 1 | 19 | 8 | 0 | 0 | 18 | **47** | 345 | 0 | 12 | 19/8 | 41 |
| v14/bitgate | 16 | 45 | 46 | 1 | 1 | 6 | 6 | 0 | 0 | 0 | **14** | 32 | 0 | 30 | 6/6 | 19 |
| v14/bitrev | 16 | 63 | 169 | 1 | 2 | 4 | 4 | 0 | 0 | 0 | **11** | 158 | 0 | 7 | 4/4 | 16 |
| v14/clkdiv2n | 16 | 64 | 65 | 1 | 1 | 3 | 6 | 0 | 0 | 0 | **11** | 54 | 0 | 17 | 3/6 | 17 |
| v14/step_seq | 16 | 77 | 77 | 1 | 1 | 3 | 6 | 0 | 0 | 0 | **11** | 63 | 3 | 14 | 3/6 | 17 |
| v14/trigmask | 16 | 65 | 65 | 1 | 1 | 4 | 4 | 0 | 0 | 0 | **10** | 50 | 5 | 15 | 4/4 | 16 |
| v15/chordtab | 16 | 48 | 48 | 1 | 1 | 2 | 2 | 0 | 0 | 0 | **6** | 36 | 6 | 12 | 2/2 | 10 |
| v15/drumsw | 16 | 107 | 107 | 1 | 1 | 2 | 3 | 0 | 0 | 0 | **7** | 29 | 71 | 7 | 2/3 | 11 |
| v15/median5 | 16 | 40 | 212 | 0 | 1 | 6 | 2 | 0 | 2 | 10 | **21** | 191 | 0 | 10 | 6/2 | 22 |
| v15/modesel | 16 | 62 | 62 | 1 | 1 | 3 | 2 | 0 | 0 | 0 | **7** | 22 | 33 | 11 | 3/2 | 11 |
| v15/wavelut | 16 | 75 | 75 | 0 | 1 | 4 | 4 | 0 | 1 | 9 | **19** | 52 | 4 | 25 | 4/4 | 31 |
| v16/biquad | 17 | 26 | 26 | 0 | 1 | 6 | 1 | 3 | 0 | 0 | **11** | 15 | 0 | 42 | 6/1 | 18 |
| v16/clip_knee | 17 | 22 | 22 | 0 | 3 | 4 | 1 | 3 | 0 | 0 | **11** | 9 | 2 | 50 | 5/1 | 13 |
| v16/decay_nest | 17 | 16 | 39 | 0 | 3 | 3 | 1 | 3 | 0 | 0 | **10** | 29 | 0 | 26 | 3/1 | 11 |
| v16/drumsw | 17 | 110 | 110 | 0 | 1 | 2 | 3 | 3 | 0 | 0 | **9** | 29 | 72 | 8 | 2/3 | 12 |
| v16/fir8 | 17 | 25 | 68 | 0 | 1 | 1 | 1 | 3 | 3 | 8 | **17** | 51 | 0 | 25 | 1/1 | 34 |
| v16/gain_f32 | 17 | 10 | 10 | 0 | 3 | 2 | 1 | 3 | 0 | 0 | **9** | 1 | 0 | 90 | 2/1 | 10 |
| v16/modesel | 17 | 66 | 66 | 0 | 2 | 3 | 2 | 3 | 0 | 0 | **10** | 22 | 34 | 15 | 3/2 | 12 |
| v16/q31_pan | 17 | 27 | 27 | 0 | 3 | 4 | 3 | 3 | 0 | 0 | **13** | 14 | 0 | 48 | 4/3 | 14 |
| v16/shaper2 | 17 | 17 | 29 | 0 | 3 | 3 | 2 | 3 | 0 | 0 | **11** | 18 | 0 | 38 | 3/2 | 12 |
| v16/stress13 | 17 | 150 | 394 | 0 | 1 | 19 | 8 | 3 | 0 | 18 | **49** | 345 | 0 | 12 | 19/8 | 42 |
| v17/asyncgain | 17 | 17 | 17 | 0 | 3 | 5 | 2 | 3 | 0 | 0 | **13** | 4 | 0 | 76 | 4/2 | 13 |
| v17/midiclk | 17 | 32 | 32 | 0 | 1 | 2 | 2 | 0 | 0 | 0 | **5** | 24 | 3 | 16 | 2/2 | 12 |
| v18/chordstep | 17 | 37 | 40 | 0 | 2 | 3 | 4 | 0 | 0 | 10 | **19** | 21 | 0 | 48 | 3/4 | 27 |
| v18/seq3 | 17 | 37 | 41 | 0 | 1 | 3 | 2 | 0 | 0 | 9 | **15** | 26 | 0 | 37 | 3/2 | 31 |
| **all 71** | | 3078 | 70006 | 44 | 95 | 286 | 221 | 33 | 18 | 182 | **879** | 68889 | 238 | | | |
<!-- END overhead.py kernels -->

`c` = lab-asm contract, `DM` = seg_mod words (what the loader takes from the DSP heap; T1 OBS: labnoop −6 DM,
−3 PM), PM = `words`.

<!-- BEGIN overhead.py summary -->
| group | kernels | boundary (entry + exit + mode1 + lzero) | I/O (in + out) | fixed | fixed / syncCycles, median |
|---|---|---|---|---|---|
| no MODE1 sequence | 60 | 1–4 (median 2) | 1–33 (median 5) | 3–47 (median 9) | 31 % |
| contract 17 with the MODE1 sequence | 11 | 4–7 (median 6) | 2–27 (median 5) | 9–49 (median 11) | 38 % |
| all | 71 | 1–7 (median 2) | 1–33 (median 5) | 3–49 (median 10) | 31 % |
<!-- END overhead.py summary -->

### Findings (flow-model cycles)

- **The module boundary costs 1–4 cycles without and 4–7 with the MODE1 sequence.** Without it, it is the exit jump
  (1), up to 2 unfilled delay slots, the L = 0 restores, and the HYP-C1 entry stall (1) when the first word is an I7
  load. sharc-kc fills both exit slots in
  most kernels (a store and a compute), so the common case is 2 (jump + entry stall).
- **Contract 17 adds 2–4 boundary cycles per module:** the three MODE1 words, and in 6 of the 11 kernels two NOP exit slots,
  because nothing float may follow the restore and the store already precedes the jump. The HYP-C1 entry stall
  goes away, because word 0 is now the Type 14 MODE1 save. Boundary per module: gain_f32 2 → 6, clip_knee 3 → 6,
  biquad 2 → 4; syncCycles gain_f32 6 → 10, clip_knee 18 → 22, biquad 24 → 26.
- **I/O is the larger fixed part:** one cycle per input pad read and per output store, median 5 per kernel, up to
  33 (chord4: 21 inputs, 12 outputs). These are the words fusion removes on internal wires only.
- **DAG setup** (circular buffers, arrays, routed params) is 7–18 cycles where present. Fusion does not remove it
  in general (each kernel keeps its own buffers), only the L = 0 restores between kernels.
- **The length floor is a header cost, not a cycle cost**: 238 header cycles over all kernels, 33 and 34 in the two
  modesel builds and 71/72 in drumsw (switch tables: many words, short worst path). In the round 8 rnd32 chain the
  floor is 67 of the 149 header cycles, more than all boundary costs together. Dropping it needs the writer option
  of roadmap item 2 (the daemon budgets the header).
- **The fixed share is high for small kernels** (gain_f32 83 %, contract 17 90 %; median over all kernels 31 %) and
  small for loop kernels (pow_n's 65,535-pass loop: 0 %).

## 3. Fusion estimate for chains

<!-- BEGIN overhead.py chains -->
| chain | modules (run order) | Σ syncCycles (header) | Σ flow bound | saved, high | saved, low | high = exit + entry + mode1 + lzero + in + out | fused flow bound | fused header (length floor) | MODE1 words | DM words saved (≤) |
|---|---|---|---|---|---|---|---|---|---|---|
| rnd32 | g17=v16/gain_f32 → g16=module/gain_f32 → m17=v16/modesel → m16=v15/modesel → mode1=own/labmode1 | 149 | 82 | 11 | 4 | 7 + 3 + 1 + 0 + 0 + 0 | 71–78 | 139–143 | 6 → 5 | 24 |
| rnd32w | g17=v16/gain_f32 → g16=module/gain_f32 → m17=v16/modesel → m16=v15/modesel → mode1=own/labmode1 | 149 | 82 | 12 | 4 | 7 + 3 + 1 + 0 + 1 + 0 | 70–78 | 138–143 | 6 → 5 | 25 |
| att_mix | a1=module/attenuverter → a2=module/attenuverter → m=module/mixer2 | 20 | 20 | 8 | 4 | 2 + 2 + 0 + 0 + 2 + 2 | 12–16 | 12–16 | 0 → 0 | 16 |
| fx17 | f=v16/biquad → c=v16/clip_knee → v=v16/gain_f32 | 58 | 56 | 14 | 10 | 4 + 0 + 6 + 0 + 2 + 2 | 42–46 | 44–48 | 9 → 3 | 16 |
| clk16 | g=v11/gate_hyst → d=v11/clock_div → s=v12/step_seq | 177 | 174 | 8 | 4 | 2 + 2 + 0 + 0 + 2 + 2 | 166–170 | 168–170 | 0 → 0 | 16 |
<!-- END overhead.py chains -->

How the estimate is made (chain_estimate in the tool; instances in run order, one DSP, every wire forward):

- **High (upper bound on the saving):** the exit (jump + NOP slots) of every instance but the last; the entry stall
  of every instance but the first; the MODE1 words beyond one save plus a (set, restore) pair per run of
  contract 17 instances (an integer instance marked `any` may join a run; a contract 16 float instance and the MODE1
  read-back are `rnd0` and split runs, because bit-exactness needs their RND32 = 0 rounding); the L = 0 restores of
  every instance but the last; and per internal wire the reader's load and, unless the output is also read outside
  the chain, the writer's store.
- **Low:** high minus what the fused code may have to add back: each saved entry stall (the code before it may write
  a DAG register), each L = 0 restore (a later kernel may rely on L = 0), one settling NOP per MODE1 write of the
  fused code, and one register move per internal wire.
- **Fused flow bound** = Σ flow bound − saving. **Fused header** = max(fused flow bound, Σ words − words removed):
  the length floor still applies to a fused module.
- Not estimated: dead outputs of intermediate kernels (their stores and computation could go if nothing reads them;
  e.g. three of clock_div's four outputs in clk16), scheduling across kernel boundaries (filling delay slots, pairing
  multifunction ops), constant folding of shared parameters, register spills a larger kernel may need.
- **Check against a real fusion (TEST):** att_mix fused at LLVM level (research/llvm/GRAPH-COMPILATION.md §1,
  `expected/graph_att_mix.s`) is 11 words whose word 0 is an I7 load, i.e. 12 flow-model cycles with the HYP-C1 entry
  stall, equal to the high estimate's fused bound (12). That text is the older absolute form (the `level` param is a
  Type 14 load, not I7), so the agreement is indicative, not a proof.

### Findings

- **rnd32 (round 8, as run):** the modules share no wire and all 7 outputs go to the trace, so only the boundaries
  can go: 11 cycles high, 4 low, of a 82-cycle flow bound (13 % at best). MODE1 merging saves only one word,
  because the chain alternates contract 17 and contract 16 float kernels, whose roundings must both be kept. The
  header falls from 149 to 139–143 only, because of the length floors.
- **Chains with wires save 8–14 cycles** of 20–174: att_mix 8 of 20 (40 %), fx17 14 of 56 (25 %, mostly the two
  merged MODE1 sequences), clk16 8 of 174 (5 %; the kernels are branchy and their cost is body).
- **Rule of thumb (HYP, flow model):** fusing k kernels on one DSP saves about 2 cycles per boundary, 2 per internal
  wire, and 3 per additional contract 17 kernel inside one RND32 run (5 where its exit slots are NOPs). It saves 6 DM words per module (seg_mod header
  and spare) plus the wire words, no PM table, and no cross-DSP slot (same-DSP wires use none).
- Fusion pays most for many small kernels, contract 17 float chains and dense wiring. For loop- or branch-heavy
  kernels, scheduling and the length floor matter more.

## 4. What cannot be measured on the card today

- **The driver reports only header syncCycles.** pulsard's `dsp_load` sums `syncCycles & 0xFFFF` of the loaded
  modules (fork f13e583 tools/pulsard.py:122-133, :415-423; DOC-3P) against the budget
  `int(60e6 / rate × 0.75)`, 1020 at 44.1 kHz (:76-77; OBS round 8 preflight "DSP3: 0 modules, cycles 0 of 1020,
  PM free 5473, DM free 6794"). Nothing in the daemon measures time.
- **No lab module reads a time source,** so none of the numbers above, HYP-C5 included, has been measured.
- **A sound method exists in the OS (DOC-3P, untested):** the Pulsar II OS runs timer 0 as a free-running cycle
  counter (TPERIOD0 = TPWIDTH0 = TCOUNT0 = 0xFFFFFFFF, MODE2 |= TIMEN0|PWMOUT0 at init), the IRQ1 vector's delay
  slot writes `DM(0x2A) = M5` (TCOUNT0 = 0) at every sync interrupt, and `ret_sync` keeps
  `_tcount = min(−TCOUNT0, _tcount)` at DM 0xC40D, i.e. **minus the longest sync-chain time since it was last
  cleared**, in timer ticks (fork docs/dsp_boot_analysis.md:104, :260-263, :310, :556-560, :697). The UM says the
  timer counts the 2×CLKIN system clock (p. 3-53) and lists TCOUNT0 at IOP 0x2A (Table 11-3, p. 11-12); it also says
  TCOUNTx is read-only (p. 11-11), which the OS write contradicts. Proposed card checks, owner-run, DSP 3:
  - **M1 (read only):** peek DM 0xC40D a few times on the empty DSP and after loading labnoop. Pass: a negative
    word whose magnitude is stable and below one sample period (1360 ticks at 44.1 kHz). A garbage or
    non-negative word means the TCOUNT0 write does not act, and the method is dead.
  - **M2 (one write to an OS statistic word, needs permission):** set DM 0xC40D = 0, load a calibration module of N
    NOPs (cost N + 3 by the model), peek; repeat for the rnd32 chain and for gain_f32 at contract 16 and 17. The
    differences give worst-case module costs in ticks, which can be compared with syncCycles (HYP-C1, HYP-C5, the
    delay-slot and stall rules) to within the chain's own jitter.
  - **M3 (a probe-only form):** a module that stores `DM(0x2A)` (TCOUNT0) to a sync output at its entry and at its
    exit gives per-sample cycles between two points, not only the maximum. It needs a Type 14 load from IOP space
    in a probe contract (UM p. E-43 lists IOP register access latencies, so it must be calibrated with M2).

## 5. Reproduce

```
LAB_JOBS=24 cmake --build build --parallel 24 --target lab-asm
python3 -I graph/tools/overhead.py --root . --lab-asm build/assembler/lab-asm --work /tmp/ow table --write graph/OVERHEAD.md
python3 -I graph/tools/overhead.py --root . --lab-asm build/assembler/lab-asm --work /tmp/ow sum
python3 -I graph/tools/overhead.py --root . --lab-asm build/assembler/lab-asm --work /tmp/ow json
```
