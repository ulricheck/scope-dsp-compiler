/* SHARC Lab g21k lane, original synthetic D-053 MODE1 probe (2026-12-31).
 * pos ld_nospace. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODE1=DM(0xC106);
.ENDSEG;
