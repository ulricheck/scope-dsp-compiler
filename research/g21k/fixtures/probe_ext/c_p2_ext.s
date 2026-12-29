/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: IF cond JUMP (PC, <extern>), <compute>.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync;
.GLOBAL sync;
sync:
        IF EQ JUMP (PC, ret_sync), R1 = R2 + R3;
.ENDSEG;
