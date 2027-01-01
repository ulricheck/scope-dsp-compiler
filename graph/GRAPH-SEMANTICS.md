# What a graph of lab modules computes on a Pulsar II (proposal v0)

Graph lane, 2027-01-01, base 61e9512 (v0.1.0), main 3437ef0 merged; v0.1 of this file adds the VCV developer's
latency observations and requirements R1–R3 (§3.1). Status: **proposal**. Nothing here is binding until the coordinator
adopts it. It defines what a graph of sharc-kc modules computes, sample by sample, so that a later graph compiler
can fuse kernels and be checked against that definition. Fusion itself is not implemented (graph/OVERHEAD.md only
estimates it).

**Evidence classes** (SPEC.md, plus DOC-3P): **DOC** = ADSP-21065L User's Manual (UM) or Technical Reference (TR),
page given. **DOC-3P** = third-party source or document: the owner's snd-pulsar fork at f13e583
(`sharc-lab-external/studio/fork-f13e583`, read only, untrusted; `tools/pulsar_modules.py` sha256 `cc1a725e…`,
`tools/pulsard.py` `d7c23422…`, `docs/module_loading.md` `2ab276ed…`, `docs/dsp_boot_analysis.md` `01e3d422…`,
`tools/scope_device.py` `49f01008…`; the fork's own marks [C] = read from code, [L] = likely), or a third-party card
report. **OBS** = a lab card run (HARDWARE-VALIDATION.md, round named). **TEST** = a lab CTest at 61e9512. **HYP** =
an assumption or inference of this lane, with the check that would falsify it (§8). Paths without a prefix are in
this repository. "The fork" means f13e583.

## 1. Objects

| id | rule | evidence |
|---|---|---|
| N1 | A **node** is one loaded module instance: a sharc-kc kernel packaged by `module/writer/write_kernel_module.py`. It has one sync entry `sync` (seg_sync word 0) and one exit `JUMP ret_sync (DB)`. It has no fnInit, no seg_init and no async code (fnAsync = 0). | TEST (module.kmod.*, module.writer.*), WRITER.md §8 |
| N2 | **Pads** are the module's inputs, numbered in `.abi` slot order over `sync_in`, `param` and `async_in`, then the `sync_out` outputs. `sync_in` and `param` are sync pads (type `0x8001`/`0x8002`, read `DM(input<i>, I7)`); `async_in` is an async pad (type `0x0001`/`0x0002`/`0x000E`, read once per sample by Type 14 `Rn = DM(input<i>)`). `state`, `state_array`, `param_array`, `circ`, spill, local and MODE1-save words are private (`_priv`), not pads. | TEST; HYP-P1 (params are pads), ASYNC-PADS.md §6 |
| N3 | A node's **sync output j** lives in seg_mod at `L + j`, with `L = seg_mod + 5` (nA = 0), in an area of nS + 1 words; a write is `DM(L + j, I7)`. If the output is wired to another DSP (or `slot=True`), the daemon gives it a 2-word slot `base + 4 + 2k` in the DSP's sync block and re-addresses the write sites to it; same-DSP readers of that output follow it to the slot. | DOC-3P `pulsar_modules.py:516-521`, `:802-843`; module/SYNC-SLOTS.md |
| N4 | An **edge** is a driver wire from an output to an input: the daemon writes the source address into the reader's input word (`seg_mod + 6 + nS + i`) and patches every seg_sync relocation site of `input<i>` to it (sysmsg 6). Kinds: same DSP (the output's local word or its slot), cross DSP (the slot), host value (a DM cell of the daemon), unwired (`_null`). Nothing checks that a sync output feeds a sync input. | DOC-3P `:765-776`, `:802-827`; ASYNC-PADS.md §2.1 |
| N5 | A **graph** is the set of nodes per DSP with their **run order** (S1), the edges, the host values and the load-time state. Its meaning is the sequence of words on every observed output (a wire to another node, the trace, a peek), sample by sample. | definition |

## 2. One sample on one DSP

| id | rule | evidence |
|---|---|---|
| S1 | **Run order = host list order = load order.** The daemon's `load` never names a module to load after, so each loaded module is appended to the DSP's list; the first sync module becomes `_firstsync`, and each later one is linked after its predecessor by patching the predecessor's exit jump (`_activate`). An unload removes a module and relinks its neighbours; a reload goes to the end. So the run order is the order of the *last* loads, not a property of the graph. | DOC-3P `pulsard.py:528-540`, `pulsar_modules.py:402`, `:636-641`, `:669-680`, `:689-700`; **OBS round 8** (`_firstsync` moved to r8_gain17 at the first load and stayed; the chain ran in load order) |
| S2 | Every word clock the OS (IRQ1 → `os_sync`) waits for the DSP's bus token (MSGR5), starts the EPB1 DMA of the sync block half selected by the previous sample's I7, increments `wclk`, sets **I7 = wclk & 1** in the secondary register set (M5 = 0, M6 = 1, M7 = −1, M13 = 0, M14 = 1, L = 0), and jumps to `_firstsync`. Each module runs to its exit, which jumps to the next module's entry; the last one jumps to `ret_sync`. | DOC-3P `docs/module_loading.md` §2, `docs/dsp_boot_analysis.md:530-570`, `:600-615`; OBS T2 (the I7 double-buffer convention holds for 40/40 integer rows) |
| S3 | **Each module runs exactly once per sample, to completion, in S1 order.** Interrupts stay enabled (MODE1 IRPTEN = 1, NESTM = 0; IMASK inside the chain 0x00020003), so an unmasked interrupt could run between two instructions of a module (HV-rnd32-nest, recorded only). | OBS round 5 (MODE1, IMASK), round 8 (8896 clean trace samples); nesting HYP |
| S4 | **Machine state at a module's entry** is what the OS and the modules before it left: MODE1 = 0x000014FC (RND32 = 0), the secondary register set, I7 = wclk & 1, L7 = 0. ASTAT flags are inherited (they differed by sample parity in round 6), STKY sticky bits accumulate over all modules (AUS, AOS, MOS already set at entry in round 6), IRPTL latches masked exceptions (FLTOI, round 5). A module must not read any of these before writing it; sharc-kc treats sz as unknown at entry. | OBS T2b, round 5, round 6, round 8; DOMAIN_V16 §3 |
| S5 | **What a module must leave:** MODE1 as found (contract 17 modules restore it; a contract 16 module after a contract 17 one keeps the card's rounding, and MODE1 is 0x14FC after the chain), I7 and L7 unchanged, L = 0 for every L register it used (sharc-kc restores L0/L1 = 0 in its exit slots). Whether the OS or a later factory module relies on other registers is not known. | OBS round 8 (HV-rnd32-restore, HV-rnd32-switch); TEST (expected/module/comb.s, K-4); other registers HYP |
| S6 | **Cycles:** the daemon admits a module while Σ header syncCycles on the DSP ≤ `int(60e6 / rate × 0.75)` (1020 at 44.1 kHz, 937 at 48 kHz, 1406 at 32 kHz). It never measures time. The real per-sample time of a module is unmeasured (graph/OVERHEAD.md §4). | DOC-3P `pulsard.py:76-77`, `:122-133`, `:415-423`; OBS round 8 preflight "cycles 0 of 1020", rnd32 chain +149 = Σ syncCycles |

## 3. Wires and latency

Notation: `y_j[n]` = the word output j of node A writes in sample n (n counts word clocks; `p(n) = n & 1` is I7 in
sample n); `x_i[n]` = the word input i of node B reads in sample n. For a pad read more than once in one sample
(async_in excepted) the reads agree unless a host write lands between them (H3).

| id | rule | evidence |
|---|---|---|
| W1 | **Same DSP, A before B in run order (forward):** `x_i[n] = y_j[n]`, latency 0. A writes `P + p(n)` and B reads `P + p(n)` in the same sample, whether P is the local word or a slot. | DOC-3P `docs/module_loading.md` §4.3 ("within one word clock writer and reader use the same I7"); DOC-3P third-party card report (the VCV quantizer read by a following module on DSP 3: bit-exact, latency 0; HARDWARE-VALIDATION.md); **DOC-3P, third-party OBS (VCV developer, 2027-01-01): "0 samples of delay when the reader runs after the source"**; lab card: not yet (Q1) |
| W2 | **Same DSP, B before A, output with a slot (backward):** `x_i[n] = y_j[n − 2]`, latency **2**: B reads `P + p(n)`, last written by A in sample n − 2. For n < 2 it reads the load-time word (0). | HYP, derived from S2 and N3; **DOC-3P, third-party OBS (VCV developer, 2027-01-01): "2 when it runs before"**, agreeing with W2 and with W3 for nS = 1. Lab card: not yet (Q2) |
| W3 | **Same DSP, B before A, output in the local area (the default for a same-DSP wire):** the area has nS + 1 words, so output j's odd half is output j+1's even half. B then reads, in even samples, `y_{j−1}[n − 1]` if j ≥ 1 (else `y_0[n − 2]`), and in odd samples `y_{j+1}[n − 1]` if j + 1 < nS (else `y_j[n − 2]`, the spare word). **For nS ≥ 2 a backward local wire reads another output's value every other sample.** For nS = 1 it is W2 (latency 2). | HYP, derived from DOC-3P `docs/module_loading.md` §4.3 ("output j's second half is output j+1's first half") and `pulsar_modules.py:516-521`, `:817-819`; **DOC-3P, third-party OBS (VCV developer, 2027-01-01): a same-DSP reader computed before a factory part with several outputs (MAXMIN) "gets its own output and the neighbour's in turn"**, which is W3. They now put a MIX1 (5 cycles) behind every output that leaves one of their parts. The address of output j is fixed by the daemon (`off_sync_out(j) = 5 + 2nA + j`, `pulsar_modules.py:296-297`), so a writer-only fix must change the layout itself (the module lane is studying it; one option is an unused pad between outputs). Lab card: not yet (Q2) |
| W4 | **A module reading its own output** (a self-wire) is backward in the sense of W2/W3 if its code loads the input before it stores the output; sharc-kc loads all pads before it stores. | HYP (Q2) |
| W5 | **Cross DSP (A on d, B on d′ ≠ d):** `x_i[n] = y_j[n − 2]` on a common word clock: A writes slot half `p(n)`; at the start of sample n + 1 the OS DMAs that half to every DSP (same address, IMEP = 2); B reads that half in sample n + 2. The latency does not depend on where A and B sit in their chains. | **OBS round 7** (round trip DSP 3 → 4 → 3 = 4 samples on one clock, 2 per hop; forward lag 2, trace-relative); position independence HYP from DOC-3P `dsp_boot_analysis.md:600-615` (Q3) |
| W6 | **Slot values keep both halves:** after a steady input the two halves of a slot hold the same word. A reader never sees a half that was not written by the same output (slots are per output). | OBS T2 ("both slot halves always held the same word"), round 7 (8896 samples) |
| W7 | **A feedback loop** closes only through a backward wire (W2, latency 2 with a slot) or a cross-DSP wire (W5, ≥ 2 per hop) or a kernel's own state (latency 1, e.g. `fb_comb`'s delay split, research/llvm/GRAPH-COMPILATION.md §5). There is no 1-sample wire. The fork orders SCOPE devices producers first and cuts loops at the FMS2A/FMA2S pair for this reason. | DOC-3P `scope_device.py:1661-1699`, CHANGES.md row 28; TEST (llvm_sharc.graph fb_comb) |

**Agreement of the two sources.** The fork reading (W1–W3) and the VCV developer's measurements agree on every
case they both cover: latency 0 along the run order, 2 against it, and the output alternation of W3 for a part with
several outputs. The third-party numbers are reports, not lab observations; Q1 and Q2 remain the lab's own checks.

### 3.1 Requirements on a graph that is to be fused

These are rules for the *graph author* (the VCV planner or a lab test), agreed with the VCV developer (2027-01-01,
third party). A graph that breaks one is refused by the fusion tool (graph/FUSION-V0.md), never repaired silently.

| id | requirement | why |
|---|---|---|
| R1 | **Latency 0 along the run order.** Every internal wire of a fused module is a same-sample wire (W1). The run order of the members is a topological order of the non-delay wires. | W1; the VCV parts rely on no wire delay and on no cross-DSP hop |
| R2 | **An explicit delay in every loop.** A cycle of wires is legal only if it passes through a declared delay element of d ≥ 1 samples (a private state word per sample of delay). Nothing in a fused module may depend on W2/W3 for its delay. | W2, W3, W7 |
| R3 | **Parallel paths stay aligned.** For every pair of paths from the same source (an external input, or a node output) that meet again (at a node, or at two external outputs declared as a group, e.g. dry and wet), the sums of the declared delays along them must be equal. Otherwise the fusion tool refuses, unless the graph asks for `align: "pad"`, in which case it inserts matching delay words on the shorter paths and reports each inserted delay. A few samples between dry and wet are audible as a comb filter | VCV developer; §6 |


| id | rule | evidence |
|---|---|---|
| I1 | At load every seg_mod word is as written: 0, except the circ pointers (buffer start) and the relocated fnSync/input words. So state, arrays, locals, spill words, the MODE1 save word and every output word start 0. No preset words, no fnInit. | TEST (module.kmod.reader: "all 0 except `_priv` pointers"), WRITER.md §8, HYP-P2 |
| I2 | The first sample a module runs in is the first word clock after its predecessor's exit jump is patched (or `_firstsync` set). Its reader wires may be linked before or after that; until a wire is linked the input reads `_null`. | DOC-3P `pulsar_modules.py:669-680`, `docs/module_loading.md` §3.3 |
| I3 | **Unwired input:** the input word and its sites point at the OS pair `_null`, read as 0 in both halves. Nothing writes `_null`. | DOC-3P `pulsar_modules.py:443-451`, `:765-769`; ASYNC-PADS.md §3.1; "nothing writes it" HYP |
| I4 | **Host value (set_in_pad):** the first `set` of a pad allocates its own cell (2 words for a sync pad, 1 for an async pad), writes the value and then links the input to the cell, so no sample reads an unwritten cell. Each input gets its own cell; cells of different pads are not guaranteed adjacent. | DOC-3P `pulsar_modules.py:888-905`; vos-dev reply 2027-01-01 |
| I5 | **Disconnect:** the input goes back to `_null` (0), not to its last host value, until the next `set` re-links the existing cell. A wire replaces a host value; removing the wire does not restore it. | DOC-3P `pulsar_modules.py:845-847`, `:765-769`, `:898-905` |

## 5. Host writes

| id | rule | evidence |
|---|---|---|
| H1 | A host write is one bus message per word, written by the DSP's EPB0 DMA at an arbitrary point of a sample; the core runs no code for it. | DOC-3P `pulsar_loader.py:502-517`, ASYNC-PADS.md §2.2 |
| H2 | **Sync pad (`param`, host-set `sync_in`):** at f13e583 both halves go in one FIFO write (`both`). A kernel that reads the pad once sees the old or the new word in that sample, never a torn pair. | OBS round 7 (32 sets, excess 0, twice); "never" HYP (C1 of ASYNC-PADS.md §7) |
| H3 | **async_in:** one word (HYP-A2, no tear). sharc-kc loads it once per sample. | ASYNC-PADS.md §3.3; TEST (llvm_sharc.v17.*) |
| H4 | **Several pads or words:** a `set_many` sends one message per pad, so within one sample a module (or two modules) may see some pads old and some new. The same holds for the words of a param_array table written by the proposed per-slot EXT symbol path (`module_set_value`, vos-dev 2027-01-01); the VCV parts accept mixed elements. | DOC-3P `pulsar_modules.py:900-902`; vos-dev reply; not yet in the writer (Q6) |
| H5 | Host writes during a load are outside this definition: a graph is observed from the sample after its last link. | definition |

## 6. The semantic function

For one DSP with run order m₁ … m_K and a given edge set, host write schedule and load-time state (I1), the graph
computes, for every sample n ≥ 0 after the last link:

1. for k = 1 … K: node m_k reads each input by W1–W5, I3–I5 and H1–H4, updates its private words and writes each
   output `y[n] = f_{m_k}(inputs, private words)` as its kernel's C reference does (TEST per kernel: lab machine =
   host C, bit-exact; OBS for the kernels run on the card), under the rounding its contract fixes: **contract 17
   float kernels round as IEEE single (RND32 = 1), contract 16 float kernels as the card's RND32 = 0 (M32 model),
   integer kernels exactly** (OBS round 8: 49 of 49 rounding-distinguishing rows on the predicted side);
2. an output read on another DSP is seen there two samples later (W5).

Nothing else is part of the meaning: the cycle count, the ASTAT/STKY/IRPTL side effects (S4) and the time within a
sample at which a word is written are not observable through the pads and are excluded.

## 7. Equivalence for a fused module

A fused module F replaces a set U of nodes on **one DSP**. F is **bit-exact with the unfused graph** iff, for every
host write schedule whose writes land between samples, every input sequence on F's external inputs and every n ≥ 0,
every output of U that is observed outside U (wired to a node outside U, traced or peeked) carries in F the same
32-bit word in both halves as in the graph with U loaded fresh in the same run-order position. For host writes that
land inside a sample, F's words must be words the unfused graph could produce for some landing point of each write
(H1–H4).

F must therefore:

| id | requirement | why |
|---|---|---|
| E1 | cover a **contiguous segment** of the DSP's run order, or prove that no node between two members is wired to or from U | W1–W3: moving a member across an outside node changes that node's latencies |
| E2 | keep every **forward** internal wire at latency 0 (a register or a private word written before it is read in the same sample) | W1 |
| E3 | keep every **backward** internal wire with a slot at latency 2: two private words per wire, shifted each sample, or a 2-word ring indexed by I7 (the slot's own scheme) | W2 |
| E4 | **refuse** to fuse a backward local-area wire of a module with nS ≥ 2, or reproduce W3 exactly; this proposal prefers refusing, because W3 is an artefact of the area layout, not an intended delay | W3 |
| E5 | keep each kernel's **rounding**: RND32 = 1 around contract 17 float code, the entry MODE1 around contract 16 float code and around code that reads MODE1; integer code may run in either; restore MODE1 before the exit, with a settling-safe instruction after each MODE1 write | §6 item 1, DOMAIN_V17 §2-§3, S5 |
| E6 | read each host-fed pad of a member **at most once per sample** and feed that one value to every use (a pad that two members read from one source becomes one read) | H2–H4 |
| E7 | keep each member's private words separate (its own state, arrays, circ buffers), start them as I1 does, and give each param_array its own host-visible name (e.g. `<instance>_<slot>` as the per-slot EXT symbol) | I1, H4 |
| E8 | write every observed output every sample with `DM(_out<j>, I7)`; an output of a member that nothing outside U reads may be dropped, and becomes observable again only by rebuilding F | N5, W6 |
| E9 | never contain a cross-DSP wire: partition first, fuse per DSP, keep cut edges as slots (latency 2) | W5 |
| E10 | declare a header syncCycles that bounds F's worst path (flow model), with the same length floor rule | S6 |
| E11 | keep R1–R3: internal wires at latency 0, declared delays exactly, parallel paths equal (or matching delays inserted and reported) | §3.1 |

**Latency changes that are allowed only when the compiler says so:** reordering the segment so that a backward wire
becomes forward (latency 2 → 0), or replacing a 2-sample backward wire by a 1-sample state delay. Both change the
graph's meaning; the compiler must report them as a change of the graph, never apply them silently. **Not
preserved, by definition:** cycles, the time of writes within a sample, S4 side effects, and the nondeterministic
extra outcomes of W3 (which E4 refuses).

## 8. Limits

| id | limit | evidence |
|---|---|---|
| L1 | **Cycles per DSP:** 1020 header cycles at 44.1 kHz (937 at 48, 1406 at 32) for all sync modules together; the OS keeps 25 % of the 1360.5-cycle period (60 MHz core clock) for itself, the token wait and the async loop | DOC-3P `pulsard.py:76-77` ("pluto coreClock"), `:416`; OBS round 8 preflight; the 60 MHz clock itself is HYP (ASSUMPTIONS A-2); the UM gives the timer's 2×CLKIN clock as 16.67 ns (p. 3-53) |
| L2 | **PM/DM:** an empty DSP 3 has 5473 PM and 6794 DM words free. A module takes seg_sync words of PM and seg_mod words of DM (6 of DM are the header and spare); a host-set sync pad 2 more DM words, an async pad 1 | OBS round 8 preflight and T2; OBS T1 (labnoop −3 PM, −6 DM); DOC-3P `:888-905` |
| L3 | **Cross-DSP sync slots** (f13e583): 28 per DSP on DSPs 0–4, 156 on DSP 5 (more than 31 on DSP 5 unproven); the daemon also refuses a slot when the bus is full: `bus_words = int(30e6 / rate − 8·nDSP − 29 − 67)` (536 at 44.1 kHz, 481 at 48, 168 at 96 for 6 DSPs) minus 1, minus the PC window (up to 74), minus the slots in use. Same-DSP wires use no slot | module/SYNC-SLOTS.md (DOC-3P + TEST `module.syncslots.*`); OBS round 7 (slots inside the f13e583 block) |
| L4 | **Patch sites:** one sysmsg 6 patches at most 96 sites, so a module may have at most 96 seg_sync reads of one input (or writes of one output when it moves to a slot). A fused module that reads a shared pad in many members must stay below it | DOC-3P `pulsar_modules.py:49`, `:684-686` |
| L5 | **Pads:** neither the writer nor sharc-kc sets a pad limit; the catalogue's largest module has 384 inputs; a fused module with many pads is untested on the card | STATUS 2026-12-30 (OBS-cat, aggregate); Q7 |
| L6 | **Async wires** only on one DSP or from the host (the daemon keeps MIDI and control wires on one DSP; a cross-DSP async hang is unexplained) | ASYNC-PADS.md §2.1, OPEN-6 |

## 9. Open questions and the card check that would settle each

| id | question | check (owner-run; DSP 3, DSP 4 only where named; no audio path) |
|---|---|---|
| Q1 | W1 on a lab kit (so far the fork reading and two third-party reports) | A writes a per-sample counter, B (loaded after A on DSP 3) copies its input to an output; trace both; expect B = A in every sample |
| Q2 | W2, W3, W4: backward and self wires (third-party OBS agrees with W2/W3) | load B (copy, reads A.out1) before A (two outputs: counter c and constant K) on DSP 3. Local wire: expect B to alternate between `c[n−2]` and K-derived words as W3 predicts; then force a slot for A.out1 (wire it also to DSP 4) and expect `c[n−2]` in every sample; a self-wire of a 1-output counter: expect `c[n−2]` |
| Q3 | W5 position independence | repeat the round 7 round trip with the DSP 3 writer first and last in its chain, and with the DSP 4 reader first and last; expect 2 per hop in all four |
| Q4 | the real cycle cost of a module (HYP-C1, HYP-C5, delay slots) | graph/OVERHEAD.md §4 M1–M3: peek the OS high-water mark `_tcount` (DM 0xC40D), then reset it and load calibration modules |
| Q5 | S3: can an interrupt run inside a module (HV-rnd32-nest)? | read IRPTL/IMASK inside a long module and record any latch; not observable through MODE1 alone (RTI restores it) |
| Q6 | H4 for tables: the per-slot EXT symbol of a param_array resolves in seg_mod, and its size N is readable by the daemon | module lane: writer emits `<slot>` EXT at the table's first word; offline TEST against the fork's `module_set_value`; then a card row that writes element N − 1 and reads it back |
| Q7 | a module with many pads and outputs (the fused case) loads, links and runs | a lab module with 64 inputs and 32 outputs, all host-set, on DSP 3; read back every output |
| Q8 | S5: does the OS or a factory module rely on registers a lab module may change (M registers of the secondary set, B/I of DAG2)? | load a lab module that clobbers one more register class than today next to a factory module; compare the factory output with and without it. Until then fused code keeps sharc-kc's register rules |
| Q9 | I3: `_null` reads 0 in both halves for the whole session | a module with one unwired input copied to an output, traced over 8896 samples, expect 0 |

## 10. Relation to earlier lab notes

- research/llvm/GRAPH-COMPILATION.md §7 assumed "about 13 slots per DSP" and "each cross-DSP edge adds at least one
  sample": f13e583 gives 28 (L3), and round 7 measured 2 per hop (W5).
- The same note's budget 937 cycles is the 48 kHz value; the studio runs 44.1 kHz (1020, L1).
- ASYNC-PADS.md §3 covers the async-pad half of §4–§5 in more detail; this file only states the rules a fused
  module must keep.
