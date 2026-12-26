# G3 target: original sync gain kernel (coordinator spec)

Owner decision R2 (2026-12-26) picked option B: an original kernel written by
the lab, using only documented 21065L forms and the sync-module conventions
described by upstream snd-pulsar (reuse allowed by D-010). It contains no
vendor code and no vendor binary. It implements the MM-001 hypothesis HYP-L1:
`Out = In · Vol` in 1.31 fractional arithmetic.

## Listing (`gain.tsv`, hand-assembled by the coordinator)

```
PM 0x9000  R0 = DM(0xC100, I7)     ; In  sync input pair (input0 slot)
PM 0x9001  R1 = DM(0xC102, I7)     ; Vol sync input pair (input1 slot)
PM 0x9002  JUMP 0x8192 (DB)        ; exit to ret_sync, two delay slots follow
PM 0x9003  R2 = R0 * R1 (SSFR)     ; delay slot 1: signed fractional, rounded
PM 0x9004  DM(0xC104, I7) = R2     ; delay slot 2: Out sync output pair
stop: pc == 0x8192 with no pending slots
```

The DM addresses are synthetic stand-ins for relocated slot addresses. In a
real module they would come from type-3 and type-4 relocations against
`inputN` and the module's own `syncOut` words (A5/A6), which are G4 concerns.
I7 = wclk & 1 selects the half of the double buffer (DOC-3P, upstream
module_loading.md), so the kernel is run with I7 = 0 and with I7 = 1. L7 = 0
(the OS preset for the sync chain), so there is no circular addressing.

## Coordinator encoding derivation (DOC)

TR = ADSP-21065L Technical Reference Rev 2.0 (sha256 2395faeb…). Bit layouts
were read from rendered pages, not only from pdftotext.

**Type 15** `ureg ↔ DM(<data32>, Ia)`, TR p. A-65/A-66 (PDF 85/86):

| Bits | Field |
|---|---|
| 47:45 | `101` |
| 44 | G (0 = DAG1/DM, TR Table A-5) |
| 43:41 | I |
| 40 | D (0 = read, 1 = write; TR Table A-5 DMD/"D") |
| 39:32 | UREG |
| 31:0 | DATA |

- UREG for R0–R15 is 0x00–0x0F (TR p. A-26ff, Table A-9 "Map 1, universal
  register codes", column 0000).
- The I register is premodified by DATA and not updated (TR p. A-65, function
  text).
- `R0 = DM(0xC100, I7)`: `101 0 111 0` = 0xAE, UREG 0x00, DATA 0x0000C100 →
  `ae000000c100`.
- `DM(0xC104, I7) = R2`: D = 1 → 0xAF, UREG 0x02 → `af020000c104`.

**Type 8** direct `JUMP <addr24>`, TR p. A-45/A-46 (PDF 65/66):

| Bits | Field |
|---|---|
| 47:45 | `000` |
| 44:40 | `00110` |
| 39 | B (0 = jump) |
| 38 | A (0 = no loop abort) |
| 37:33 | COND (TRUE = 31, UM Table 3-4) |
| 32:27 | blank |
| 26 | J (1 = delayed, Table A-5) |
| 25 | blank |
| 24 | CI (0) |
| 23:0 | ADDR |

- Arithmetic: 0x06<<40 | 31<<33 | 1<<26 | 0x008192 → `063e04008192`.

**Type 2** compute with `Rn = Rx * Ry mod2`:

- Opcode `01yx f00r` (TR p. B-51 Table B-3). (SSFR) = y=1, x=1, f=1, r=1 (TR
  p. B-52 Table B-4) → `0111 1001` = 0x79.
- Compute field: 0<<22 | CU 01<<20 | 0x79<<12 | RN 2<<8 | RX 0<<4 | RY 1 =
  0x179201 → `013e00179201`.

External cross-check (TEST, MAME `sharc_dasm.cpp` @ d9c2ae3, run from scratch,
not vendored):

```
AE000000C100  R0 = DM(0x0000C100, I7)
AE010000C102  R1 = DM(0x0000C102, I7)
063E04008192  JUMP (0x00008192) (DB)
013E00179201  R2 = R0 * R1          <- MAME does not print mod2 for single multiplies
AF020000C104  DM(0x0000C104, I7) = R2
```

**Limitation:** MAME's disassembler drops the mod2 suffix (source around line
300), so it cannot confirm (SSFR) against (SSI) and the other variants. That
field rests on the hand derivations (coordinator, and the decoder lane
independently) and on Table B-4.

## Semantics the lanes must establish from the manuals (not decided here)

- `Rn = Rx*Ry (SSFR)`: product format, the rounding rule for fractional
  results (including ties), which bits are transferred to Rn (TR B-54: bits
  63:32 for fractional), and the overflow case (−1)·(−1).
- Flags MN/MV/MU/MI and sticky MOS/MUS/MVS/MIS for both multiply forms.
- Type 15 address formation with L = 0, and the 32-bit DM data path into the
  40-bit register (which bits, what extension).
- The delayed-branch order of the two slots.

Any point that cannot be settled from DOC is excluded from the numeric or
state domain as `unsupported_number` / `unsupported_state`. It is never
guessed (AGENTS.md).

## G3 acceptance for this kernel

1. The decoder decodes all five words exactly as `gain.tsv` says. The
   coordinator listing is an independent derivation from the decoder lane's
   own cases.
2. `run()` from pc 0x9000 to stop 0x8192 executes exactly 5 steps.
   - DM changes only at 0xC104 + I7.
   - Only R0, R1, R2 and the multiplier status change.
   - Every other register, I/L register and DM word is untouched.
   - This holds for I7 ∈ {0, 1} over every oracle kernel vector and every
     rejected vector. On a numeric rejection, the state is the one before the
     failing step: R0 and R1 already loaded, PC at 0x9003, delay slot pending.
3. Out bits and flags equal the oracle's independent exact values.
4. Negative cases:
   - reading or writing outside the declared regions → bad_address;
   - L7 ≠ 0 → unsupported_state;
   - a jump in a delay slot → bad_sequence;
   - a missing PM word → bad_address;
   - a step bound that is too small → step_limit.
5. Debug and Release builds are clean, the G2 regression is still green, and
   the harness is mutation-checked.
