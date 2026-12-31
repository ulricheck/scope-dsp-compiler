/* SHARC Lab g21k lane, original synthetic D-053 MODE1 probe (2026-12-31).
 * pos clr_rnd32_short. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        BIT CLR MODE1 0x10000;
.ENDSEG;
