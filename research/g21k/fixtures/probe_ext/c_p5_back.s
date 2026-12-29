/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: DO <label> UNTIL cond with a backward or self label.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
bk0:
        NOP;
        DO bk0 UNTIL EQ;
self:
        DO self UNTIL NE;
.ENDSEG;
