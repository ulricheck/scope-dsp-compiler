/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * Type 15 data -1 (mod 2^32 modifier).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(-1,I5)=CURLCNTR;
.ENDSEG;
