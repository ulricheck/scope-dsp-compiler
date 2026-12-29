/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: JUMP (PC, n), <compute> with COND TRUE (v0.6 jump_pc6).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        JUMP (PC, 5), R1 = R2 + R3;
        JUMP (PC, -32), F1 = F2 + F3;
.ENDSEG;
