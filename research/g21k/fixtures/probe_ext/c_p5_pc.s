/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: DO (PC, n) UNTIL cond.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO (PC, 1) UNTIL EQ;
        DO (PC, 8) UNTIL NE;
.ENDSEG;
