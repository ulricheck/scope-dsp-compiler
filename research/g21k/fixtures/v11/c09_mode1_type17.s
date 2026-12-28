/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * neighbour: Type 17 immediate load of MODE1 (out of scope).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODE1=0x00010000;
.ENDSEG;
