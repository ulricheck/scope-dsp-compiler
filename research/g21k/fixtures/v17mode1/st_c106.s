/* SHARC Lab g21k lane, original synthetic D-053 MODE1 probe (2026-12-31).
 * ref st_c106. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106) = MODE1;
.ENDSEG;
