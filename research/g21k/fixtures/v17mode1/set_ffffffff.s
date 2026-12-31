/* SHARC Lab g21k lane, original synthetic D-053 MODE1 probe (2026-12-31).
 * enc set_ffffffff. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        BIT SET MODE1 0xFFFFFFFF;
.ENDSEG;
