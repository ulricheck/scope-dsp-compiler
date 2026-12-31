/* SHARC Lab g21k lane, original synthetic D-053 MODE1 probe (2026-12-31).
 * neg neg_ld_t15. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODE1 = DM(0xC106, I7);
.ENDSEG;
