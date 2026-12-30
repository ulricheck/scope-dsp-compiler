/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * TR forbids: DM(Ia, <data32>) postmodify spelling.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(I2,0x1)=IMASKP;
.ENDSEG;
