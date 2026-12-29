/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: MODIFY (Ic, Md) with DAG2 (G = 1).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODIFY (I8, M8);
        MODIFY (I15, M15);
        MODIFY (I12, M9);
.ENDSEG;
