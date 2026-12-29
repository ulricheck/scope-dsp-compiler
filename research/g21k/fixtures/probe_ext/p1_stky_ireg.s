/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P1 Type 15 DM(<data32>, Ia) = STKY, Ia = I0..I7.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106,I0)=STKY;
        DM(0xC106,I1)=STKY;
        DM(0xC106,I2)=STKY;
        DM(0xC106,I3)=STKY;
        DM(0xC106,I4)=STKY;
        DM(0xC106,I5)=STKY;
        DM(0xC106,I6)=STKY;
        DM(0xC106,I7)=STKY;
.ENDSEG;
