/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P4 IF NE conditional Type 3 loads and stores, DAG1, several R.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF NE R0 = DM(I0, M0);
        IF NE DM(I0, M0) = R0;
        IF NE R5 = DM(I1, M2);
        IF NE DM(I1, M2) = R5;
        IF NE R15 = DM(I7, M7);
        IF NE DM(I7, M7) = R15;
        IF NE R9 = DM(I3, M6);
        IF NE DM(I3, M6) = R9;
.ENDSEG;
