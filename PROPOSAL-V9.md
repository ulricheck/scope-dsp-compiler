# Contract v0.9 proposal: DAG1 data addressing and circular buffers (D-029, PROPOSED)

**Status:** proposal for owner approval. No lane starts until it is approved.

Sources: ADSP-21065L Technical Reference rev 2.0 (TR) and User's Manual rev
2.0 (UM). Bit layouts were read from the page renders (coordinator research,
scratchpad/dag9). Every claim below is DOC unless it is marked HYP.

## 1. Why

Delay lines, FIR tap loops and filter state need indexed and circular
addressing. Today the lab has only:
- absolute DM (Type 14);
- `DM(<data32>, Ia)` premodify with no update, with L ≠ 0 rejected
  (Type 15);
- 32-bit immediates into R0–R15 (Type 17).

## 2. Proposed scope (all DAG1 = DM, G = 0)

| # | Form | TR type / page | Notes |
|---|---|---|---|
| F1 | `Rn = DM(Ia, Mb)` / `DM(Ia, Mb) = Rn` (postmodify, U = 1) | Type 3, A-33/A-34 | circular when L[a] ≠ 0 |
| F2 | `Rn = DM(Mb, Ia)` / `DM(Mb, Ia) = Rn` (premodify, U = 0) | Type 3 | always linear; L is ignored (UM 4-6) |
| F3 | `Rn = DM(Ia, <data6>)` / store (postmodify, U = 1) | Type 4, A-35/A-36 | **linear only: L[a] ≠ 0 → unsupported_state** (see A9-2) |
| F4 | `Rn = DM(<data6>, Ia)` / store (premodify, U = 0) | Type 4 | linear |
| F5 | `Ia / Mb / La / Ba = <data32>` | Type 17, A-69 | writing B also writes I (UM 4-11) |
| F6 | `Ia / Mb / La / Ba = DM(<addr32>)` / `DM(<addr32>) = …` | Type 14, A-63 | save and restore pointers between kernel calls |
| F7 | Type 15 `DM(<data32>, Ia)` | existing | the v0.2 rule "L ≠ 0 → unsupported_state" is relaxed: premodify ignores L |

- In F1–F4 the data register is R0–R15 only, with any COND and COMPUTE = 0.
- **Machine state:** `m[8]` and `b[8]` are added. All I/M/L/B values are
  explicit input state, because the manual documents no reset values (UM
  4-7).

**Circular rule (UM 4-10), postmodify by an M register:**
- M ≥ 0: I' = I + M if I + M < B + L, otherwise I + M − L.
- M < 0: I' = I + M if I + M ≥ B, otherwise I + M + L.

**Domain (otherwise unsupported_state):**
- 0 < L ≤ 2^31 − 1;
- |M| < L (UM 4-11);
- B ≤ I < B + L on entry;
- B + L ≤ 2^32.

With L = 0, postmodify is linear mod 2^32 (as in v0.2).

## 3. Exclusions

| Excluded | Reason |
|---|---|
| DAG2 / PM data; Types 1, 6, 10, 16 | needs PM-data and 24-bit semantics; Type 1 cannot omit a move (AMBIGUOUS, TR A-30) |
| COMPUTE inside a move instruction | later version |
| MODIFY (Types 7, 19) | whether MODIFY wraps is not documented (AMBIGUOUS, TR A-42/A-73) |
| Postmodify or MODIFY through **I7** | CB7I/STKY CB7S behaviour with L7 = 0 is AMBIGUOUS (UM 4-12/4-13); keeps the sync ABI (I7 ∈ {0, 1}, premodify) untouched |
| Same-DAG UREG transfers; DAG register load with update through the same DAG | documented wrong results (UM 4-16/4-17; TR A-33, A-65) |
| Bit reverse (BR0) and BITREV; alternate DAG registers (SRD1H/L) | MODE1 = 0 assumed |
| Short-word space 0x10000–0x1FFFF; 40/48-bit data | addresses there are out of domain |
| Stall and cycle modelling | the automatic 1-cycle stall after a DAG write changes no results (UM 4-16) |

Unused or blank fields must be 0 for the decoder (unsupported otherwise),
following the v0.6 precedent. That the TR leaves these fields blank is HYP.

## 4. Ambiguities, kept out of scope rather than guessed (A9-*)

- **A9-1:** premodify on "some older silicon revisions" may be restricted
  (UM 4-6). Page 5-16 says nothing about it. This is **HV-premod**.
- **A9-2:** does a Type 4 immediate postmodify wrap?
  - UM 4-10/4-11 say yes.
  - UM 4-9 says circular buffers "must use M registers".
  - So it is excluded when L ≠ 0. This is **HV-imm6wrap**.
- **A9-3:** does MODIFY wrap? Excluded. This is **HV-modwrap**.
- **A9-4:** is CB7S set by a postmodify through I7 when L7 = 0? Excluded.
  This is **HV-cb7**.
- **A9-5:** does writing L change I or B? This is not documented.
  - HYP: no.
  - Recommended program order is B, then L, then I.
  - The contract models only B → I. This is **HV-lwrite**.

## 5. Kernels and A8 consequences

- **V9 kernels** (coordinator, as before), at least:
  - a delay line: circular buffer, read then write, with the index saved and
    restored through F6;
  - an FIR with a DO loop and F1 taps;
  - a biquad whose history is in a circular buffer.
- **A8 (sharc-kc):** maps `getelementptr` and pointer increments in loops to
  F1–F4. Circular buffers come only from an explicit builtin or attribute,
  because C has no modulo-pointer semantics.
- **ABI open point:** in ADI's C runtime, I7 is the stack pointer and I6 the
  frame pointer (VisualDSP++ cc21k manual, pp. 1-327/1-328; context only).
  - The lab's sync ABI uses I7 as the double-buffer select.
  - Sync kernels are not affected.
  - It must be settled before any calling sequence like ADI's is emitted.

## 6. Lanes and gate (same pattern as G3b–G3g)

| Lane | Work |
|---|---|
| decoder | Types 3, 4, 14 (DAG uregs), 17 (DAG uregs) |
| machine | DAG state and the wrap rule |
| oracle | exact rows, including wrap edges: I = B + L − 1, M = ±(L − 1), L = 1 |
| g21k | asm21k corpus and probes, especially the A9-2 and A9-3 spellings |
| assembler | encode the new forms (D-028); it must reproduce the asm21k words |

Gate: `scripts/g3v9.sh` (G3h), as before.
