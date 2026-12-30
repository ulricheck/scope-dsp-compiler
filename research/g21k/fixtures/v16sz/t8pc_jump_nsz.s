/* SHARC Lab g21k lane, original synthetic D-051 SZ / NOT SZ probe (2026-12-30).
 * pos t8pc_jump_nsz. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF NOT SZ JUMP (PC, 4);
.ENDSEG;
