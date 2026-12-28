/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * mode1_store_abs, Type 14, relocatable addr32 (extern), and an addend.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN _out0;
.GLOBAL sync;
sync:
        DM(_out0)=MODE1;
        DM(_out0+1,I7)=MODE1;
.ENDSEG;
