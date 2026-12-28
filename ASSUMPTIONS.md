# Working assumptions (coordinator, 2026-12-26)

The owner cannot provide board photos for about 24 h and asked us to proceed on
reasonable assumptions. Every assumption here is **HYP** until its evidence
arrives. Work that depends on one cites its ID (A-n). When an assumption is
confirmed or refuted, update this file, STATUS.md and the affected lanes.

| ID | Assumption | Basis | If it is wrong, adapt this |
|---|---|---|---|
| A-1 | All 6 DSPs on the Pulsar II are ADSP-21065L | Owner's chip marking (D-012). Upstream infers `pluto` = 21065L | ISA scope (decoder, machine, g21k matrix), IOP/system register map, A8 target. A 21060/21062 would need a 21060 TR review, different memory sizes and no SDRAM controller |
| A-2 | Core clock 60 MHz (CLKIN 30 MHz ×2) | The KS-240 grade allows at most 60 MHz (EZ post); upstream says 60 MHz | Cycle budget: budget = f/48 kHz × 0.75. At 60 MHz that is **937 cycles**; at 40 MHz 625, at 66 MHz 1031. Change the A8 partitioning constant, the G4 syncCycles and MM-001 timing notes. The ISA is unaffected |
| A-3 | The Scope SP's 14 DSPs are also 21065L, same clock | Same product family and era | Same items as A-1 and A-2, for the Scope SP only. It stays out of scope until the Linux loader supports it (A6 Q12) |
| A-4 | Silicon revision "-0.3" behaves per TR/UM Rev 2.0, including the premodify note on UM p. 4-6 | No revision-specific errata available offline | Add errata handling to the machine lane and emitted-code restrictions to A8 and g21k |
| A-5 | Target board for G4 and operator work is the Pulsar II at 04:01.0, board ID 6 | 24 Dec snapshot; upstream loader | Board ID, DSP count and module placement in G4 docs and MM-001 manifests |
| A-6 | SSFR MV width follows UM Table 2-10, 17 bits (D-014) | Internal consistency | DOMAIN_V2 status rule, oracle and machine MV/MOS logic, plus a regression row |
| A-7 | Type 15 D = 0 is load, D = 1 is store | TR Table A-5 DMD analogy, MAME and upstream notes | Decoder `type15()` op swap and cases_v2.tsv. The kernel words would be relabelled |
| A-8 | DM data words are 32 bits, RND32 = 1, BR0 = 0 | Sync-module conventions (GAIN.md) | Machine memory model; the A8 and g21k ABI notes |
|  | **2026-12-28 (OBS, studio T2):** RND32 = 1 is contradicted for float results on the Pulsar II OS; HYP-R1 says RND32 = 0 (HARDWARE-VALIDATION.md, `integration.studio.t2.rnd32`). Contract v0.11 (D-033) models MODE1 and RND32 = 0; studio T2 replays 136/136 under it. **2026-12-28 (OBS, studio T2b):** MODE1 read on the card = 0x000014FC (RND32 = 0); 136/136 fresh rows predicted at RND32 = 0 equal. A-8's RND32 = 1 is contradicted for the Pulsar II OS. **D-034:** contract v0.11's default MODE1 is now the measured 0x000014FC; A-8 holds only for the frozen contracts v0.1-v0.10. | | |

Things that do **not** depend on the photos: all offline ISA work, the
decoder, machine and oracle lanes, g21k, A8 code generation, and the MM-001
tooling. The photos only confirm or adjust timing budgets and the chip
variant.
