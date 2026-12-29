/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: IF cond JUMP (PC, n), ELSE <compute> (E = 1).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ JUMP (PC, 5), ELSE R1 = R2 + R3;
        IF GT JUMP (PC, 5), ELSE F1 = F2 + F3;
.ENDSEG;
