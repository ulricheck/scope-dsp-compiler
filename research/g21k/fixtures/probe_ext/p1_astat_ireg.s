/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P1 Type 15 DM(<data32>, Ia) = ASTAT, Ia = I0..I7.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106,I0)=ASTAT;
        DM(0xC106,I1)=ASTAT;
        DM(0xC106,I2)=ASTAT;
        DM(0xC106,I3)=ASTAT;
        DM(0xC106,I4)=ASTAT;
        DM(0xC106,I5)=ASTAT;
        DM(0xC106,I6)=ASTAT;
        DM(0xC106,I7)=ASTAT;
.ENDSEG;
