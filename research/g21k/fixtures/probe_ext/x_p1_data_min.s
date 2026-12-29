/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * Type 15 data -2^31 - 1.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(-2147483649,I6)=ASTAT;
.ENDSEG;
