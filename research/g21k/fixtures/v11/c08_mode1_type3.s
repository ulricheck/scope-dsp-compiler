/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * neighbour: Type 3 DM(Ia,Mb) store of MODE1 (TR valid, out of scope).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(I7,M7)=MODE1;
.ENDSEG;
