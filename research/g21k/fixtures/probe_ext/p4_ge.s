/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P4 IF GE conditional Type 3 loads and stores, DAG1, several R.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF GE R0 = DM(I0, M0);
        IF GE DM(I0, M0) = R0;
        IF GE R5 = DM(I1, M2);
        IF GE DM(I1, M2) = R5;
        IF GE R15 = DM(I7, M7);
        IF GE DM(I7, M7) = R15;
        IF GE R9 = DM(I3, M6);
        IF GE DM(I3, M6) = R9;
.ENDSEG;
