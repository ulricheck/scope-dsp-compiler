/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P3 MODIFY (I5, Mb) (Type 7, DAG1), b = 0..7.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODIFY (I5, M0);
        MODIFY (I5, M1);
        MODIFY (I5, M2);
        MODIFY (I5, M3);
        MODIFY (I5, M4);
        MODIFY (I5, M5);
        MODIFY (I5, M6);
        MODIFY (I5, M7);
.ENDSEG;
