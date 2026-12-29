/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: IF cond Rn = DM(Mb, Ia) (premodify, U = 0).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ R1 = DM(M0, I0);
        IF NE DM(M2, I1) = R5;
.ENDSEG;
