/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * TR forbids: compute on Type 15.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0x1,I2)=IRPTL, R1=R2+R3;
.ENDSEG;
