/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P1 Type 14 DM(<addr32>) = LCNTR: extremes and a symbol.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN _out0;
.GLOBAL sync;
sync:
        DM(0xC106)=LCNTR;
        DM(0)=LCNTR;
        DM(0xFFFFFFFF)=LCNTR;
        DM(_out0)=LCNTR;
        DM(_out0+1)=LCNTR;
.ENDSEG;
