/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P3 MODIFY (I2, Mb) (Type 7, DAG1), b = 0..7.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODIFY (I2, M0);
        MODIFY (I2, M1);
        MODIFY (I2, M2);
        MODIFY (I2, M3);
        MODIFY (I2, M4);
        MODIFY (I2, M5);
        MODIFY (I2, M6);
        MODIFY (I2, M7);
.ENDSEG;
