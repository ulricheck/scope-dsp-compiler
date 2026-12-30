/* SHARC Lab g21k lane, original synthetic D-051 SZ / NOT SZ probe (2026-12-30).
 * nbr nbr_sv_not. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF NOT SV R5 = PASS R6;
.ENDSEG;
