/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: Type 7 with a COND and a compute before MODIFY.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF NE F1 = F2 + F3, MODIFY (I3, M4);
.ENDSEG;
