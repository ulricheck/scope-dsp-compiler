/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * P1 Type 15 DM(<data32>, Ia) = IMASKP: offsets, extremes and symbols.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN _out0;
.GLOBAL sync;
sync:
        DM(0,I0)=IMASKP;
        DM(0xFFFFFFFF,I7)=IMASKP;
        DM(0x0000C10E,I3)=IMASKP;
        DM(5,I4)=IMASKP;
        DM(_out0,I7)=IMASKP;
        DM(_out0+3,I1)=IMASKP;
.ENDSEG;
