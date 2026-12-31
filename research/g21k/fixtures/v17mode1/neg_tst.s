/* SHARC Lab g21k lane, original synthetic D-053 MODE1 probe (2026-12-31).
 * neg neg_tst. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        BIT TST MODE1 0x00010000;
.ENDSEG;
