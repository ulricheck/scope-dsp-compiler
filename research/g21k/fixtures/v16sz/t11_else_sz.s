/* SHARC Lab g21k lane, original synthetic D-051 SZ / NOT SZ probe (2026-12-30).
 * pos t11_else_sz. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF SZ RTS, ELSE R0 = LSHIFT R1 BY R15;
.ENDSEG;
