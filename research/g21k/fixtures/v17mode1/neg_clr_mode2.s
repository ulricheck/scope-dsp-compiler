/* SHARC Lab g21k lane, original synthetic D-053 MODE1 probe (2026-12-31).
 * neg neg_clr_mode2. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        BIT CLR MODE2 0x00010000;
.ENDSEG;
