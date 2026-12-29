/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: conditional Type 3 with F registers and a ureg.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF GE F1 = DM(I0, M0);
        IF LE DM(I2, M3) = F14;
        IF GT DM(I4, M5) = ASTAT;
.ENDSEG;
