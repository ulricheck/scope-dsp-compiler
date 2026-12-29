/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P4 IF GT conditional Type 3 loads and stores, DAG1, several R.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF GT R0 = DM(I0, M0);
        IF GT DM(I0, M0) = R0;
        IF GT R5 = DM(I1, M2);
        IF GT DM(I1, M2) = R5;
        IF GT R15 = DM(I7, M7);
        IF GT DM(I7, M7) = R15;
        IF GT R9 = DM(I3, M6);
        IF GT DM(I3, M6) = R9;
.ENDSEG;
