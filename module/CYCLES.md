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
