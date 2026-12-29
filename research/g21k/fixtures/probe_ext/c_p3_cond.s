/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: Type 7 with a COND.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ MODIFY (I0, M0);
        IF GT MODIFY (I7, M1);
.ENDSEG;
