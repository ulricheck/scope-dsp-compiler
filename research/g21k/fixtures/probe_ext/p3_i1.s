/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P3 MODIFY (I1, Mb) (Type 7, DAG1), b = 0..7.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODIFY (I1, M0);
        MODIFY (I1, M1);
        MODIFY (I1, M2);
        MODIFY (I1, M3);
        MODIFY (I1, M4);
        MODIFY (I1, M5);
        MODIFY (I1, M6);
        MODIFY (I1, M7);
.ENDSEG;
