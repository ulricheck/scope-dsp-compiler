/* SHARC Lab g21k lane, original synthetic D-051 SZ / NOT SZ probe (2026-12-30).
 * pos t9_else_sz. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF SZ JUMP (PC, 4), ELSE R12 = BSET R13 BY R14;
.ENDSEG;
