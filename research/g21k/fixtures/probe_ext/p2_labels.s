/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P2 IF cond JUMP (PC, <label>), <compute>: label distances +3, -2, +31, -32.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
back2:
        NOP;
        NOP;
        IF EQ JUMP (PC, back2), R1 = R2 + R3;
        IF NE JUMP (PC, fwd3), F1 = F2 + F3;
        NOP;
        NOP;
fwd3:
        NOP;
.ENDSEG;
