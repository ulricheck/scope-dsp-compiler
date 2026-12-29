/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: IF cond JUMP (PC, n) (DB) / (LA), <compute>.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ JUMP (PC, 5) (DB), R1 = R2 + R3;
        IF NE JUMP (PC, 5) (LA), R1 = R2 + R3;
.ENDSEG;
