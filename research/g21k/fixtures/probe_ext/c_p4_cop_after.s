/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: conditional Type 3 with the compute after the transfer.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ R1 = DM(I0, M0), R2 = R3 + R4;
.ENDSEG;
