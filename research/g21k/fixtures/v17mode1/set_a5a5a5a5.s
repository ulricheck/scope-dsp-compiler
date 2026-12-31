/* SHARC Lab g21k lane, original synthetic D-053 MODE1 probe (2026-12-31).
 * enc set_a5a5a5a5. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        BIT SET MODE1 0xA5A5A5A5;
.ENDSEG;
