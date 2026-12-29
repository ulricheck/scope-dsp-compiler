/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: Type 7 with a compute before MODIFY.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        R1 = R2 + R3, MODIFY (I1, M2);
.ENDSEG;
