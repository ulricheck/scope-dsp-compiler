/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: P4 without a condition (v0.9 Type 3).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        R1 = DM(I0, M0);
        DM(I0, M0) = R1;
.ENDSEG;
