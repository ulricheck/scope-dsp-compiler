/* SHARC Lab g21k lane, original synthetic D-051 SZ / NOT SZ probe (2026-12-30).
 * nbr nbr_t8_jump_eq. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ JUMP 0x9010;
.ENDSEG;
