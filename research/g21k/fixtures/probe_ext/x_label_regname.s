/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * a label spelled like a register (B0) before a DO.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
b0:
        NOP;
        DO b0 UNTIL EQ;
.ENDSEG;
