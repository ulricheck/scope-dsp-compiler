/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: conditional Type 3 with a compute (compute first).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ R2 = R3 + R4, R1 = DM(I0, M0);
        IF LT F7 = F8 + F9, DM(I1, M1) = R6;
.ENDSEG;
