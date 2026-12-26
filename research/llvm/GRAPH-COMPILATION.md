# A8 — Graph compilation: combining VCV kernels at LLVM IR level

Experiment: `experimental/llvm-sharc/graph/` and `tools/graph.py`, CTest
`llvm_sharc.graph`. Toolchain: llvm-link and opt from LLVM 18.1.3.

```
llvm-link kernels/attenuverter.ll kernels/mixer2.ll [graph/lib.ll] graph/<g>.ll
opt -passes='internalize,cgscc(inline),function(sroa,instcombine,early-cse,dce),globaldce' \
    -internalize-public-api-list=<g>
sharc-kc <g>.opt.ll --abi graph/<g>.abi
```

A graph is a C function that calls library kernels. Graph-internal wires are
local variables. Module ports that remain external (graph inputs, outputs,
parameters, state) are pointer arguments, which become manifest slots.

## 1. Results (TEST: `ctest -R llvm_sharc.graph`, LLVM 18.1.3)

| Graph | Content | Result |
|---|---|---|
| `att_mix` | 2× attenuverter → mixer2 (runtime `level` param) | **11 instructions**, 4 registers. Separate modules: 5 + 5 + 7 = 17 instructions plus 4 extra sync slots (t1, t2 in and out). Wires t1/t2 became SSA values in registers |
| `att_mix_const` | same with `level` = constant 0.5 | the constant load is folded: the 0.5 is an immediate (`R = 0x3F000000`), no param slot. Same count (an immediate costs a Type 17 instruction like the load it replaces) |
| `fb_comb` | `y[n] = x[n] + g·y[n−1]` built from delay_read, attenuverter, mixer2(level 1.0), delay_write | **8 instructions**, 3 registers. `x·1.0` is folded away (instcombine; exact in IEEE except for sNaN quieting, which is outside the domain). The state read stays before the state write. The impulse response is exactly 1, 0.5, 0.25, … (12 samples) |

Expected assembly is committed as `expected/graph_*.s`.

## 2. Inlining

The library kernels are ordinary external functions. `internalize` makes
everything except the graph entry internal. `inline` then folds them (each has
one call site per use, or is small). `globaldce` removes the bodies. The
result is the single-function module the subset requires (IR-SUBSET.md §2).
Without linking, sharc-kc rejects the call (`call to @attenuverter is not
supported … Inline callees first`).

## 3. Constant propagation, DCE and register reuse

- `sroa` turns the wire allocas (`float t1, t2`) into SSA values.
  `instcombine` and `early-cse` then fold the constant parameters: the
  `static const` level, and `x·1.0`.
- No fast-math flags exist in the inputs. opt therefore performs no
  reassociation and no contraction, and the result stays within the subset
  (checked by sharc-kc, which rejects any flag).
- Register reuse falls out of the linear-scan allocator. `att_mix` needs 4
  registers for 10 body instructions.
- A risk for larger graphs is that instcombine introduces IR outside the
  subset, for example `fneg`, `select` with non-fcmp conditions, or
  `llvm.fabs`. sharc-kc then rejects the graph cleanly. Either the subset grows
  or the pass list is reduced (ROADMAP.md).

## 4. Persistent state allocation

- State must be an **ABI slot** (pointer argument). The optimiser cannot
  remove or reorder its loads and stores across one invocation, because
  the pointer escapes to the caller.
- A `static` C variable would become an internal global. The checker rejects
  it (`negative/global.c`). After `internalize` + `globaldce`, a global state
  in a fully inlined graph could even be promoted or deleted when its value
  appears dead within one call. That is wrong across samples. **Finding:**
  state has to live outside the optimisation unit, so ABI slots are the right
  model.
- Allocation: each stateful node instance gets its own state word in the
  module's `seg_mod` (A6 §2.10). A graph compiler sums the state words and
  assigns addresses at link time (type-3 relocations, G4).

## 5. Feedback-delay preservation

- A loop in the patch graph is legal only through a one-sample delay. The
  delay element is split into `delay_read` (sample start) and `delay_write`
  (sample end) so the loop body is one straight-line block.
- In SSA, the value read from the state slot at the start is the previous
  sample's value. The write at the end is the next sample's value. Since both
  are accesses through an escaping pointer, LLVM must keep load-then-store
  order, and it cannot forward the stored value to the earlier load.
- **TEST:** `fb_comb` impulse response 1, 2⁻¹, 2⁻², … through the optimised
  IR (interpreter). Asserted in `llvm_sharc.graph`, together with "state read
  precedes state write" in the emitted assembly.
- A delay-free cycle in the graph is not a valid C function. In the
  partitioner it is rejected ("cycle without a feedback (delay) edge",
  `partition.py --self-test`).

## 6. Runtime parameter updates

- Async parameters are `param` slots. They are pointer arguments, so a
  load remains in the code and can never be constant-folded. TEST:
  `att_mix` keeps `DM(0xC300)`.
- Folding happens only when the graph author writes a constant. That is the
  "fixed patch" decision, and it is visible in the C.
- A6 §2.9 reports that the host's SetValue writes are not atomic with
  respect to the word clock (HYP-8). A kernel reads each param exactly once
  per sample (one load per param, CSE'd by early-cse), so it sees either the
  old or the new value, never a mix within one sample. Writes to a
  double-buffered sync pair can still tear across the two halves; that is a
  host-side issue.
- Smoothing (de-zipper) is not done by the OS (HYP-9). A one-pole on the
  parameter (`onepole` kernel) is the compiled answer and costs 9 cycles.

## 7. Resource-aware partitioning across DSPs

Model in `tools/partition.py` (CTest `llvm_sharc.partition`):

- **Budget per DSP:** `floor(f / rate × 0.75)`. With f = 60 MHz (assumption
  **A-2**, HYP) and rate 48 kHz that is **937 cycles**. A6 observed 937 on
  all six DSPs. The clock is a parameter: 40 MHz gives 625 and 66 MHz gives
  1031 (ASSUMPTIONS.md).
- **DSP count:** 6 (Pulsar II) or 14 (Scope SP) (D-015, A-1/A-3).
- **Node cost:** the sharc-kc instruction count, one cycle per instruction
  in internal memory, no stalls (HYP). For example: attenuverter 5, mixer2 7,
  onepole 9, phase_acc 10, fused att_mix 11.
- **Cross-DSP edges** use a 2-word slot in the source DSP's EPB1 block. There
  are about 13 slots per DSP (A6 §2.6, DOC-UP). Each edge adds at least one
  sample of latency (A6 HYP-6).
- **Algorithm:** greedy. Fixed nodes go first (I/O modules are pinned, A6
  §2.6). Each other node goes to the DSP of its most-connected neighbour if it
  fits, else to the fullest DSP that fits (best fit). Over-budget nodes and
  slot overflows raise errors and are never placed silently.

Self-test findings:

- A small chain (osc → lp → vca → out) fits on the output's DSP.
- A 200-node one-pole chain (1800 cycles) splits over two DSPs with one cross
  edge.
- A 1000-cycle node is rejected at 937.
- A feedback edge through a delay keeps its loop local.

Implications:

- **Fusing** (graph compilation) both cuts cycles and removes intermediate
  sync slots. `att_mix` saves 6 of 17 cycles and 2 slot pairs.
- **Partition before fusion.** Fuse only nodes placed on the same DSP. A cut
  edge must stay a real sync slot with its extra sample of latency, and that
  changes feedback timing. A cross-DSP feedback loop has a delay ≥ 2 samples
  (one from the delay element, one from HYP-6). The compiler should warn when
  a cut lands inside a feedback loop.
- The 937-cycle figure is per sample for **all** sync modules on a DSP,
  including the OS hooks. A6 notes that declared `syncCycles` are trusted and
  not measured (HYP-4). The `cycle estimate` in each .s header is the value a
  module would declare. It is HYP until a measurement exists.

## 8. Open questions

- Does the SCOPE runtime allow one module with many inputs and outputs? A
  fused graph is one module. `seg_desc` limits on numIn/numSyncOut are unknown
  (A6 §2.10).
- Which state reset or init semantics apply? `fnInit` runs at insertion; a
  compiled graph needs an init routine that writes state slots (G4).
- Polyphony would mean N instances or vectorised code. That is out of scope.
