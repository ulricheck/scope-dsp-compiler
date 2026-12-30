/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * P1 Type 15 DM(<data32>, Ia) = IMASKP, Ia = I0..I7, offsets 0x1 and 0xC106.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0x1,I0)=IMASKP;
        DM(0x1,I1)=IMASKP;
        DM(0x1,I2)=IMASKP;
        DM(0x1,I3)=IMASKP;
        DM(0x1,I4)=IMASKP;
        DM(0x1,I5)=IMASKP;
        DM(0x1,I6)=IMASKP;
        DM(0x1,I7)=IMASKP;
        DM(0xC106,I0)=IMASKP;
        DM(0xC106,I1)=IMASKP;
        DM(0xC106,I2)=IMASKP;
        DM(0xC106,I3)=IMASKP;
        DM(0xC106,I4)=IMASKP;
        DM(0xC106,I5)=IMASKP;
        DM(0xC106,I6)=IMASKP;
        DM(0xC106,I7)=IMASKP;
.ENDSEG;
