# A8 — Memory model: host layout, kernel ABI, SHARC memory

The prototype keeps three layers apart. Only layer 2 connects the other two,
and it is explicit in a manifest. Nothing is inferred from host byte offsets.

## 1. Layer 1: host data layout (the .ll file)

- Kernel C is compiled for `x86_64-unknown-linux-gnu`. Its DataLayout is
  byte addressed (8-bit units), with `float` and `i32` of 4 bytes and
  4-byte alignment, and 64-bit pointers.
- LLVM has no non-8-bit byte. Clang hard-codes `getCharWidth() { return 8; }`
  (clang/include/clang/Basic/TargetInfo.h:487, llvmorg-18.1.3). DataLayout
  uses literal `*8` and `/8` (DataLayout.h L416, L436, L474, L657;
  DataLayout.cpp:836). The 2019 RFCs to change this did not land (DOC-ext,
  see REPORT.md §5).
- This layer is only the *source* of semantics: which slot is read or written,
  in which order, and with which value. Pointer values, sizes and offsets of
  the host layout are never translated.

## 2. Layer 2: restricted kernel ABI (`sharc-kc` manifest)

Each kernel argument is a pointer to **one scalar slot of one 32-bit SHARC
word**. The only legal access is `load`/`store` of `float` or `i32` at offset
0 through the argument itself. Any GEP, pointer arithmetic, pointer
comparison or pointer passed on is rejected (IR-SUBSET.md §4).

So the host's "4 bytes" and the SHARC's "1 word" never meet: one slot is one
word by definition. That sidesteps BITS_PER_UNIT = 32 (g21k
`21k.h:2062-2071`, where char = short = int = 1 unit) without patching LLVM.

### 2.1 Manifest format v1 (`experimental/llvm-sharc/abi/*.abi`)

```
kernel   <function name>
code_base <24-bit PM address of the first instruction>   (default 0x9000)
ret_sync <24-bit PM address of the OS ret_sync label>    (default 0x8192, synthetic)
max_regs <1..16>                                          (default 16)
slot <arg#> <name> <kind> <f32|i32> <DM word address>
```

| kind | SHARC storage | access form | IR rule |
|---|---|---|---|
| `sync_in` | double-buffered pair `addr`, `addr+1`; the half is chosen by I7 = wclk & 1 | `Rn = DM(addr, I7)` (TR Type 15, p. A-65) | loads only |
| `sync_out` | as above | `DM(addr, I7) = Rn` | exactly one store |
| `state` | one persistent word, not double-buffered, kept across samples | `Rn = DM(addr)` / `DM(addr) = Rn` (Type 14, p. A-63) | loads and at most one store |
| `param` | one word written by the host asynchronously (A6 §2.9: a 1-word async value slot) | `Rn = DM(addr)` | loads only |

- Arguments are numbered 0..N-1 without gaps.
- Word ranges may not overlap: sync slots take 2 words, the others 1.
- These rules are tested by `llvm_sharc.abi`.
- A parameter that must change sample-synchronously, like GAIN's `Vol`, is
  declared `sync_in`. The host then writes both halves, as the ALSA path does
  (A6 §2.9).

**Aliasing.** Distinct slots never overlap, which the manifest enforces. Loads
and stores are emitted in IR order. Correctness therefore does not depend on
LLVM alias analysis. Clang's `noalias`/`nocapture` attributes are ignored, and
TBAA metadata is ignored because metadata never changes semantics.

**Persistent state.** A `state` slot keeps its value from one sample to the
next. A kernel that reads it before writing it implements a one-sample delay
(`onepole`, `phase_acc`, graph `fb_comb`). The golden test runs stateful
kernels for 16 consecutive samples, carrying state.

## 3. Layer 3: SHARC memory (ADSP-21065L, A-1)

- **DM:** 32-bit data words, word addressed with 32-bit addresses (Type 14
  DATA field, TR p. A-63). Register transfers move the 32 most significant
  bits of the 40-bit register, and the low 8 bits are zero (A-8; TR Type 17
  p. A-69 for immediates).
- **PM:** 48-bit instruction words with 24-bit addresses (TR p. A-63). The
  kernel code lives in PM `seg_sync` at `code_base`. The prototype puts no data
  in PM.
- **Module memory** (A6 §2.5-2.6, DOC-UP): first-fit host placement in PM
  0x8000-0x97FF and DM 0xC400-0xDFFF. Sync inputs are relocated slot addresses
  (type-3 relocations on the 0xAE/0xAF Type 15 forms). Sync outputs are the
  module's own `syncOut` words in `seg_mod`, and state words also live there.
  The manifest's addresses stand in for those relocations (K-3).
- **Register context:** the secondary register set, I7 = wclk & 1, L7 = 0,
  preset M registers (A6 §2.8), no stack and no calls. This is why a kernel is
  straight-line code ending in `JUMP ret_sync (DB)`.

### 3.1 How a future full target would map memory

- AVR-style address spaces could carry the Harvard split (DOC-ext):
  - DataLayout `P1` means program memory is addrspace(1) (LangRef.rst:2925-2931;
    AVR `"e-P1-p:16:8-…"`, AVRTargetMachine.cpp:30-31; `__flash` = addrspace(1),
    clang/lib/Basic/Targets/AVR.cpp:487).
  - For SHARC: addrspace(0) = DM through DAG1 (I0-I7), addrspace(1) = PM data
    through DAG2 (I8-I15). This mirrors g21k's PMmode/DMmode pointer modes
    (21k.c:3346-3387, machmode.def:69-74).
- Word addressing for arrays: either patch LLVM to a 32-bit byte, as Embecosm
  did out of tree for a 16-bit-char DSP (REPORT.md §5), or keep 8-bit IR and
  divide every GEP offset by 4 during lowering. The second option needs i8/i16
  to be illegal: reject them, or promote them with explicit masking. For
  strategy B the plan is the second option with a strict "offset % 4 == 0"
  check (ROADMAP.md step 3).
- Circular buffers (delay lines) should be target intrinsics, as Hexagon
  does (`llvm.hexagon.circ.*`, IntrinsicsHexagon.td:69-76), backed by explicit
  I/M/L/B register allocation. They should not be inferred from `%`
  arithmetic. The sync ABI presets L registers to 0, so a module using
  circular addressing would have to save and restore B/L (A6 §2.10: "preserving
  the preset … L values"). That is an open ABI question.

## 4. Consequences found by the prototype

1. The sync ABI uses absolute addresses with `I7` as the only base. Type 15
   has no compute field, so **no compute can be packed with a sync-slot
   access** (a Type 1/4 multifunction needs I/M-register addressing or a 6-bit
   immediate modifier). Multifunction gains are limited to compute-compute
   pairs (Type 2 multifunction). See G21K-MAPPING.md §9.
2. State and parameters use Type 14 absolute addressing. Contract v0.2 does
   not contain Type 14, so stateful kernels cannot run on the lab emulator yet
   (REPORT.md §3).
3. One sample is one invocation. Block processing, as in VCV's `process()`
   per sample, matches A6's "sample-by-sample, not block-based" statement.
