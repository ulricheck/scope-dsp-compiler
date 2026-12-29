/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P1 Type 15 DM(<data32>, Ia) = STKY: extremes and symbols.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN _out0;
.GLOBAL sync;
sync:
        DM(0,I0)=STKY;
        DM(0xFFFFFFFF,I7)=STKY;
        DM(_out0,I7)=STKY;
        DM(_out0+3,I1)=STKY;
        DM(5,I4)=STKY;
.ENDSEG;
