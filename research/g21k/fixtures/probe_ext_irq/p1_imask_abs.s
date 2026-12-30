/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * P1 Type 14 DM(<addr32>) = IMASK: addresses, extremes and a symbol.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN _out0;
.GLOBAL sync;
sync:
        DM(0xC106)=IMASK;
        DM(0x0000C10E)=IMASK;
        DM(0)=IMASK;
        DM(0x1)=IMASK;
        DM(0xFFFFFFFF)=IMASK;
        DM(_out0)=IMASK;
        DM(_out0+1)=IMASK;
.ENDSEG;
