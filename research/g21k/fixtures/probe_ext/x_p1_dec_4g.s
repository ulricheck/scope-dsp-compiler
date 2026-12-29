/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * Type 15 decimal data32 2^32-1 (in TR range).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(4294967295,I0)=ASTAT;
.ENDSEG;
