/* SHARC Lab g21k lane, original synthetic D-051 SZ / NOT SZ probe (2026-12-30).
 * nbr nbr_t9_b1_ne. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF NE JUMP (PC, -3), R5 = LSHIFT R6 BY R7;
.ENDSEG;
