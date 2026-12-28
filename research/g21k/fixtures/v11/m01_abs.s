/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * mode1_store_abs, Type 14 (TR A-63).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106)=MODE1;
.ENDSEG;
