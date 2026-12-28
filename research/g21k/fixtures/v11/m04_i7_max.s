/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * mode1_store, Type 15, I7, data32 = 2^32 - 1.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xFFFFFFFF,I7)=MODE1;
.ENDSEG;
