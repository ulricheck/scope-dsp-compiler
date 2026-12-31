# Static cycle model

`cycles/cycle_model.py`. Input: an encoder or kernel listing. Output (JSON):
- the cost of each instruction, with its rule and evidence;
- entry and exit effects;
- the budget at a given clock;
- the syncCycles value the writer emits.

The model refuses unknown ops and anything that is not straight-line code with exactly one `JUMP (DB)` in third-from-last position.

## 1. Per-instruction cost

| form | cycles | rule | class |
|---|---|---|---|
| `Fn=Fx*Fy`, `Rn=Rx*Ry (SSFR)` | 1 | UM p. 13-1: "All instructions can execute in a single cycle". The extra-cycle conditions (pp. 13-1..13-5, Table 12-22 p. 12-66/67) list nothing for compute ops | DOC |
| `Rn = DM(x, I7)`, `DM(x, I7) = Rn` | 1 | same, under the 3 conditions below | DOC + conditions |
| `JUMP addr (DB)` | 1 | UM p. 13-1: a delayed branch executes the next two instructions instead of two aborted NOPs. A non-delayed branch would cost 2 extra cycles (Table 12-22). The two delay slots are the multiply and the store (useful work) | DOC |

Conditions for one-cycle DM access:
1. **Internal memory.** External accesses add wait states (UM p. 13-5, Table 12-22 "Memory n").
2. **No block conflict.** A DM-bus data access and a PM-bus instruction fetch in the same internal block cost
   1 extra cycle (UM p. 5-15, Table 12-22 "Memory 1"). Block 0 is 0x8000–0x9FFF and Block 1 is 0xC000–0xDFFF
   (UM p. 5-17/5-18).
   - The PM heap (0x8000–0x97FF) is in Block 0.
   - The DM heap (0xC400–0xDFFF), the sync-slot area (0xC080–0xC2FF) and `_null` are in Block 1 (DOC-3P
     addresses).
   - TEST: `module.loader.reimpl` checks every relocated and connected address of our module against this
     precondition (`check_placement`).
3. **No DAG register write just before** a DAG1 access that uses the same register: otherwise 1 NOP is inserted
   (UM p. 13-4, Table 12-22 "DAGs 1").
   - Inside the kernel: DOC. No instruction writes a DAG register.
   - At entry: HYP. If the predecessor's last executed instruction (a delay slot of its exit jump, or OS code
     before `_firstsync`) wrote I7, our first `DM(…, I7)` stalls 1 cycle.

## 2. Gain kernel result

- Documented cost: **5 cycles** (TEST `module.cycles.model`).
- `module.cycles.machine_steps` cross-checks that the lab machine runs the coordinator's 5 words in exactly
  5 steps for I7 = 0 and 1. That is consistency, not timing evidence.
- Entry: the jump that reaches us (the predecessor's patched `JUMP (DB)`, or os_sync via `_firstsync`) is
  counted in the predecessor or the OS (DOC-3P module_loading §0.4, §2).
- Exit: our own jump is counted above.
- **Emitted syncCycles = 6** = 5 (DOC) + 1 entry-stall margin (HYP). The margin is the only effect the model
  cannot exclude.
  - The upstream convention "syncCycles = seg_sync length" (DOC-3P) would give 5.
  - Upstream only sums the declared values and never checks them against the code (runtime REPORT §2.6), so
    over-declaring by 1 is harmless. Use `--entry-margin 0` for the convention value.

Budget with ASSUMPTIONS A-2 (60 MHz) and the pulsard reserve of 25 % (DOC-3P pulsard.py#L55-L56, a heuristic):

| clock | raw cycles/sample at 48 kHz | budget | gain module fraction |
|---|---|---|---|
| 40 MHz | 833.3 | 625 | 0.96 % |
| **60 MHz (A-2)** | **1250** | **937** | **0.64 %** (DOC part only: 0.53 %) |
| 66 MHz | 1375 | 1031 | 0.58 % |

At 44.1 kHz and 60 MHz the budget is 1020. syncCycles does not depend on the clock. Only the budget fraction changes.

## 3. Not modelled / open

- What the OS IRQ1 entry costs (os_sync, hooks) and the interrupt latency. These are chain overhead, not module
  cost (DOC-3P names the code but gives no cycle counts).
- What happens on overrun (OPEN-QUESTIONS Q4). Only an operator measurement settles it.
- Whether catalog cycles mean exactly seg_sync length (A5 H2). LINVOL reports 7 (OBS-cat). Its code is unknown
  and not needed.
- Cross-DSP slot timing (Q5) affects latency, not cycles.

## 4. No-op module

`JUMP ret_sync (DB); NOP; NOP`: 3 × 1 cycle (UM p. 13-1; NOP is TR Type 21, p. A-77, "only increments the fetch
address"). There is no DAG access, so no entry margin applies. **syncCycles = 3**, which is 0.32 % of 937 at 60 MHz.

## 5. Kernel modules with branches, calls and loops (`cycles/flow_model.py`)

The G4 kernel modules (MODULE-PACKAGING.md §4) need a bound for code with branches, calls and DO UNTIL loops.
`flow_model.model_words(words, relocs, trips)` classifies each word by its TR type (fields as in
assembler/ENCODING.md, TR pp. A-32..A-77) and takes the worst path through the control-flow graph:

| rule | cycles | evidence |
|---|---|---|
| every instruction | 1 | UM p. 13-1 (DOC) |
| non-delayed JUMP/CALL/RTS, taken | +2 (the two aborted fetches) | UM p. 13-1, Table 12-22 (DOC) |
| delayed branch | its two delay slots are counted as ordinary instructions | UM p. 13-1 (DOC) |
| DAG-addressing word (Types 3, 4, 15) that may follow a write of any DAG register (Type 17, Type 14/15 load into I/M/L/B) | +1 | UM p. 13-4 (DOC). Conservative: any DAG register, not only the one used; predecessors = previous word, last delay slot of every delayed transfer to it, loop end for a loop start, every RTS delay slot for a return point |
| entry word | treated as following a DAG write | HYP-C1 (the entry margin of §1, unchanged meaning) |
| counted loop | 1 (DO) + N × worst single pass; +2 for a 1-word loop with N ≤ 2 or a 2-word loop with N = 1 | UM pp. 3-28/3-29, 13-4 (DOC) |
| N | immediate LCNTR (Type 12 DATA 39-24), or for `LCNTR = ureg` an upper bound from the kernel list, keyed by the word index of the DO; the minimum is then taken as 1 for the short-loop overhead | HYP-C2 |
| call | call cost + worst subroutine path to its RTS + continuation | DOC rules above |

Refused (exit 1, no module): backward jumps (loops only through DO), jumps into or out of a loop body, calls into a
loop body, a branch in the last three words of a loop or in a delay slot (UM p. 3-27), nested loops ending on the same
word, recursion or any other cycle, a conditional or non-delayed exit, PM data accesses (cache effects, UM p. 13-2),
RTS (LR), Type 1/5/10/16/18-20 words, Type 7 other than `MODIFY (Ia, Mb)`, Type 13 with a termination code
outside EQ NE LT GE LE GT, `LCNTR = 0` and paths that fall off the end of the code (Types 7 and 13: §6).
All costs keep the memory preconditions of §1 (internal memory, no block conflict, checked at link time).

`syncCycles = max(bound, seg_sync length)` (WRITER.md §8). Unit checks (`module.kmod.cycles`, programs assembled by
lab-asm, hand-counted): straight line 6, 1-word loop N = 2: 9 and N = 3: 8, 2-word loop N = 1: 9 and N = 2: 9,
non-delayed conditional jump 8, DAG write then use 7, CALL/RTS 10, register loop with bound 5: 17, nested loops 28,
and 8 refusals plus raw-word refusals (Type 1, PM accesses, LCNTR = 0, falling off the end).

**Routed params (G4-A4).** The routing `Rk = DM(input<i>, I7); DM(_priv + s) = Rk; <dag> = DM(_priv + s);` needs no new
rule: the third word is a Type 14 load into I/M/L/B, which the model already counts as a DAG register write, so the
next DAG-addressing word (Type 3/4/15) pays +1 (UM p. 13-4). The Type 14 store and load of the same internal word
cost 1 each (no memory stall, §1 preconditions). Unit checks: routed load into M0 followed by `DM(I0, M0)` 9
(entry +1, use +1), the same with the load into a data register 8. kroute: 22 words, stalls at words 3 (after the
I0 load), 6 and 11 (after the routed M0 and M1 loads), 25 cycles (hand-counted).

**MODE1 store (v0.11, labmode1).** `DM(_out0, I7) = MODE1` is a Type 15 DM write via I7: 1 cycle, like any Type 15
store of a register (UM p. 13-1, the §1 rule); it writes no DAG register, so no stall follows. The model has no
separate rule for a system-register read; that a MODE1 read costs nothing extra is not re-checked against the UM
here (HYP; if wrong, at most a stall cycle per read). labmode1: 4 words + entry margin (HYP-C1) = **syncCycles 5**.

**Trip bound (HYP-C2).** The .abi carries no loop bound. `kernels/modules.tsv` gives it per kernel:
- `pow_n` `8=65535`: the guard skips the loop for n ≤ 0 and for n − 65536 ≥ 0 (`IF LE`/`IF GE` before the DO), so
  1 ≤ n ≤ 65535; the oracle rows use counts up to 65535 (oracle/A8-KERNELS-SCHEMA.md).
  **syncCycles = 65550**, far above the budget of 937 at 60 MHz (A-2): this kernel cannot run at audio rate with
  large n on one DSP. Falsifier: a smaller guard in the kernel, or a measured bound.
- `kregloop` `7=255` (own test source, guard 1..255).

Per-kernel result (TEST, this commit; model bound / emitted syncCycles / seg_sync words):

| kernel | model | syncCycles | words | | kernel | model | syncCycles | words |
|---|---|---|---|---|---|---|---|---|
| attenuverter | 6 | 6 | 5 | | iclamp | 29 | 29 | 28 |
| biquad | 24 | 24 | 23 | | mixer2 | 8 | 8 | 7 |
| bitcrush | 20 | 20 | 19 | | ms_width | 12 | 12 | 11 |
| blockgain | 143 | 143 | 32 | | muladd | 8 | 8 | 7 |
| clip_knee | 17 | 18 | 18 | | onepole | 9 | 9 | 9 |
| clip_knee_abs | 18 | 19 | 19 | | phase64 | 15 | 15 | 15 |
| comb | 28 | 28 | 26 | | phase_acc | 10 | 10 | 10 |
| comp_knee | 13 | 13 | 12 | | phase_u32 | 6 | 6 | 6 |
| decay_nest | 36 | 36 | 12 | | pow_n | 65550 | 65550 | 13 |
| field12 | 21 | 21 | 20 | | q31_pan | 23 | 23 | 22 |
| fir8 | 65 | 65 | 22 | | quant | 34 | 34 | 33 |
| flagrot | 21 | 21 | 20 | | rect_limit | 21 | 21 | 16 |
| gain_f32 | 6 | 6 | 5 | | shaper2 | 26 | 26 | 13 |
| gain_q31 | 6 | 6 | 5 | | smooth8 | 32 | 32 | 10 |
| | | | | | xorshift | 15 | 15 | 15 |

Not checked here: the coordinator's G4p rule "syncCycles ≥ the maximum step count of the oracle rows" (§5 of the
interface). Every executed instruction costs at least 1 in the model, so the bound is at least the instruction count
of any path the model accepts; the lab machine run is the coordinator's check.

## 6. Probe-only forms P1–P5 (D-040, include/lab/PROBE-EXT.md)

The T3 round 3 probe modules use five forms that only `lab-asm --probe-ext` emits. `flow_model.py` now classifies
them; everything not listed here is unchanged (every pinned kernel and module keeps its syncCycles).

| form | words | cycles | DAG use / write | evidence |
|---|---|---|---|---|
| P1 `DM(addr32) = S`, `DM(data32, Ia) = S`, S ∈ ASTAT STKY CURLCNTR LCNTR | Type 14 (top 0x11), Type 15 store (top 0xA1…0xAF odd) | 1 | Type 15: use; neither writes a DAG register | UM p. 13-1; read latency 0 for all four (UM Tables 3-2/3-3, pp. 3-8/3-9) (DOC). Already handled before; now tested |
| P2 `IF c JUMP (PC, n), compute` (non-delayed, no ELSE) | Type 9 (top 0x09) | worse of taken 1 + 2 + target path and not taken 1 + fall-through | — | UM p. 13-1, Table 12-22 (DOC). Already handled before; now tested on both outcomes |
| P3 `MODIFY (Ia, Mb)` | Type 7 (top 0x04), DAG1, COND TRUE, compute 0, blank bits 0 | 1 | use (a "modify instruction", UM pp. 4-16, 13-4: DOC) **and** write (HYP-C3) | DOC + HYP-C3 |
| P4 `IF c Rn = DM(Ia, Mb)`, `IF c DM(Ia, Mb) = Rn` | Type 3 with COND ≠ TRUE | 1 on both outcomes | use; a Type 3 load into I/M/L/B is now also a write (UM p. 4-16; P4 itself only allows R registers) | DOC |
| P5 `DO <label> UNTIL c`, c ∈ EQ NE LT GE LE GT | Type 13 (top 0x0E), TERM 37-33, RELADDR 23-0, blank bits 0 | 1 (DO) + N × worst pass, + 2 for a 1- or 2-word loop | as Type 12: loop end is a predecessor of the loop start | UM pp. 3-25/3-26 (Tables 3-9/3-10: a ≥ 3-word loop exits with no aborted fetch) (DOC); N = caller bound (HYP-C2); +2 (HYP-C4) |

- **HYP-C3 (MODIFY counted as a DAG write).** The UM inserts the NOP when the first instruction *loads* a DAG register
  (UM p. 4-16) or "writes" one (p. 13-4, example `L2 = 8`); it does not say whether the I update of MODIFY counts. The
  model counts it, so a DAG-addressing word or MODIFY right after a MODIFY pays +1. Upper bound: at most 1 cycle too
  many per such pair. A postmodify access (Type 3 `DM(Ia, Mb)`) is still not counted as a write (unchanged rule).
- **HYP-C2 for condition loops.** A condition loop has no static count. `trips` / `--trip WORD=N` (word index of the
  DO) must bound the **passes** the body executes; without it the model refuses. The pass count must already include
  the extra passes the UM describes for short condition loops (p. 3-30: a 1-word loop runs 3 more times after the
  condition becomes true, a 2-word loop 1 or 2 more). The declared bound is the worst case over 1…N passes: n × pass
  + overhead grows with n, so it is taken at n = N.
- **HYP-C4 (short condition loops).** For counter loops the UM gives the 2-cycle exit overhead (pp. 3-28/3-29, 13-4);
  for 1- and 2-word condition loops it describes the extra passes (p. 3-30) but no exit cycle count. The model adds
  +2 for every N (the counter-loop maximum). Loops of ≥ 3 words get no overhead (Table 3-10, p. 3-26).
- **HYP-C5 (contract v0.17 MODE1 forms).** `BIT SET/CLR MODE1 data32` (Type 18, top 0x14, BOP 000/001, SREG 0xB) and
  the Type 14 `MODE1 = DM(addr)` / `DM(addr) = MODE1` cost 1 cycle each with no stall and are not DAG writes. The UM
  gives MODE1 an effect latency of one cycle (Table 3-3, p. 3-9). sharc-kc follows every MODE1 write with a
  settling-safe instruction (DOMAIN_V17 s.3), so no extra cycle is counted. Other Type 18 words are refused.
- **Nesting (DOC).** An outer condition loop must end at least two words after any inner loop (UM p. 3-30); otherwise
  refused. The other loop restrictions (no branch in the last three words, no shared end word) apply unchanged.
- **Refused:** Type 7 with a condition, a compute, DAG2 or a non-zero blank bit; Type 13 with LCE, FOREVER or any code
  outside the six; a condition loop without a bound, a bound < 1, a bound on a word that is no such loop.

Unit checks (`module.cycles.probeext.{modify,forms,dot,reject,mutation}`, programs assembled by `lab-asm --probe-ext`,
hand-counted): MODIFY then DAG use 7, MODIFY then compute 6, DAG write then MODIFY 7, MODIFY then `DM(_out0, I7) =
STKY` 7; P1 four Type 14 stores 8, four Type 15 stores 8, Type 15 at entry 5; P2 taken longer 8, fall-through longer 8;
P4 7; a raw Type 3 load into I2 then DAG use 7 (6 with R1); condition loops: 3 words N = 1/4/7: 8/17/26 (+3 per pass for
N = 1…8), 2 words N = 2: 11, 1 word N = 5: 12, MODIFY at e with DAG use at b, N = 3: 16, outer condition loop around
a counted loop 22, counted loop around a condition loop 26; 5 source refusals and 7 raw-word refusals. The mutation
check rebuilds the model with each of 8 wrong rules (MODIFY not a write / not a use / 2 cycles, condition loop counted
once, no short overhead, conditional jump taken path only, non-delayed jump without +2, Type 3 DAG load not a write) and
requires that each breaks at least one hand count.

**T3 round 3 probes** (coordinator-owned, not edited; sources of coord/t3r3 `e2fc00e`, taken with `git show` into a
scratch dir; `lab-asm --probe-ext --format obj`, then `writer/write_kernel_module.py OBJ ABI OUT.dsp [--trip]`; TEST):

| probe | words | `--trip` | stalls (words) | loop | syncCycles |
|---|---|---|---|---|---|
| t3_lcnt | 63 | `25=3` (`LCNTR = R0`, R0 clamped to 1..3) | 26 (loop start after the MODIFY at e, every pass) | 3 words, pass 4 | 72 |
| t3_modw | 32 | — | 17 (MODIFY after the I1 load) | — | 33 |
| t3_dot | 34 | `20=8` (DO UNTIL EQ, at most k + 3 = 6 passes) | — | 3 words, pass 3 | 55 |
| t3_dote1 | 34 | `20=8` | — | 3 words, pass 3 | 55 |
| t3_dot4 | 35 | `20=8` | — | 4 words, pass 4 | 63 |
| t3_dag7 | 15 | — | — | — | 15 |

The bound 8 for the dot probes is the coordinator's (above the 6 passes the probe can run); with `20=6` each would
declare 6 (t3_dot, t3_dote1) or 8 (t3_dot4) cycles less. At the base `9a2e675` (before the review) t3_cb7 gave 22,
t3_modw 33, t3_lcnt 61 (`19=3`), t3_dot 32 (`10=4`), and all 13 listed modules built.
