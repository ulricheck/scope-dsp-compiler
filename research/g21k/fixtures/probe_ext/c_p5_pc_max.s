/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: DO (PC, 0x7FFFFF) UNTIL cond (24-bit bound).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO (PC, 0x7FFFFF) UNTIL LT;
.ENDSEG;
