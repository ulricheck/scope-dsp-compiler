/* SHARC Lab g21k lane, original synthetic D-051 SZ / NOT SZ probe (2026-12-30).
 * neg neg_do_until_sz. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO end1 UNTIL SZ;
.ENDSEG;
