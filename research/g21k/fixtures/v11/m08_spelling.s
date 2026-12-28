/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * mode1_store / mode1_store_abs, spaces and lower case.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        dm( 0xC106 ) = mode1;
        dm( 0xC106 , i7 ) = mode1;
.ENDSEG;
