/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P4 IF EQ conditional Type 3 loads and stores, DAG1, several R.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ R0 = DM(I0, M0);
        IF EQ DM(I0, M0) = R0;
        IF EQ R5 = DM(I1, M2);
        IF EQ DM(I1, M2) = R5;
        IF EQ R15 = DM(I7, M7);
        IF EQ DM(I7, M7) = R15;
        IF EQ R9 = DM(I3, M6);
        IF EQ DM(I3, M6) = R9;
.ENDSEG;
