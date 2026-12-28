/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * mode1_store with a data6-sized modifier 5 (still Type 15: Type 4 is dreg only).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(5,I7)=MODE1;
.ENDSEG;
