/* SHARC Lab g21k lane, original synthetic D-051 SZ / NOT SZ probe (2026-12-30).
 * pos t11_else_nsz. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF NOT SZ RTS, ELSE R5 = PASS R6;
.ENDSEG;
