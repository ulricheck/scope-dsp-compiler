/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: conditional Type 3 on PM with DAG2.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ R1 = PM(I8, M8);
        IF NE PM(I9, M10) = R2;
.ENDSEG;
