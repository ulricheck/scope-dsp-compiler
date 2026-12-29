/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P3 MODIFY (I3, Mb) (Type 7, DAG1), b = 0..7.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODIFY (I3, M0);
        MODIFY (I3, M1);
        MODIFY (I3, M2);
        MODIFY (I3, M3);
        MODIFY (I3, M4);
        MODIFY (I3, M5);
        MODIFY (I3, M6);
        MODIFY (I3, M7);
.ENDSEG;
