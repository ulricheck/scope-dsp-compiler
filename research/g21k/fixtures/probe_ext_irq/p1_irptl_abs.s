/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * P1 Type 14 DM(<addr32>) = IRPTL: addresses, extremes and a symbol.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN _out0;
.GLOBAL sync;
sync:
        DM(0xC106)=IRPTL;
        DM(0x0000C10E)=IRPTL;
        DM(0)=IRPTL;
        DM(0x1)=IRPTL;
        DM(0xFFFFFFFF)=IRPTL;
        DM(_out0)=IRPTL;
        DM(_out0+1)=IRPTL;
.ENDSEG;
