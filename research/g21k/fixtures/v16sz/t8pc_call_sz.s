/* SHARC Lab g21k lane, original synthetic D-051 SZ / NOT SZ probe (2026-12-30).
 * pos t8pc_call_sz. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF SZ CALL (PC, 0x10);
.ENDSEG;
