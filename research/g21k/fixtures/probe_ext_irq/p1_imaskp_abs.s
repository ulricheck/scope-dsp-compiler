/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * P1 Type 14 DM(<addr32>) = IMASKP: addresses, extremes and a symbol.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN _out0;
.GLOBAL sync;
sync:
        DM(0xC106)=IMASKP;
        DM(0x0000C10E)=IMASKP;
        DM(0)=IMASKP;
        DM(0x1)=IMASKP;
        DM(0xFFFFFFFF)=IMASKP;
        DM(_out0)=IMASKP;
        DM(_out0+1)=IMASKP;
.ENDSEG;
