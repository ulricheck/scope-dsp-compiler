/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * no such termination condition.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO (PC, 1) UNTIL FOO;
.ENDSEG;
