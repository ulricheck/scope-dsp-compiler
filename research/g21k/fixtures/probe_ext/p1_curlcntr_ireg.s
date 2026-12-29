/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P1 Type 15 DM(<data32>, Ia) = CURLCNTR, Ia = I0..I7.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106,I0)=CURLCNTR;
        DM(0xC106,I1)=CURLCNTR;
        DM(0xC106,I2)=CURLCNTR;
        DM(0xC106,I3)=CURLCNTR;
        DM(0xC106,I4)=CURLCNTR;
        DM(0xC106,I5)=CURLCNTR;
        DM(0xC106,I6)=CURLCNTR;
        DM(0xC106,I7)=CURLCNTR;
.ENDSEG;
