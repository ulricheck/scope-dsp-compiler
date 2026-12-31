/* SHARC Lab g21k lane, original synthetic D-053 MODE1 probe (2026-12-31).
 * enc clr_ffffffff. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        BIT CLR MODE1 0xFFFFFFFF;
.ENDSEG;
