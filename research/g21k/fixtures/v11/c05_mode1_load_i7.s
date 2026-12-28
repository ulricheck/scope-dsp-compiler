/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * neighbour: Type 15 load into MODE1 (out of v0.11 scope).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODE1=DM(0xC106,I7);
.ENDSEG;
