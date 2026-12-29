/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P4 IF LE conditional Type 3 loads and stores, DAG1, several R.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF LE R0 = DM(I0, M0);
        IF LE DM(I0, M0) = R0;
        IF LE R5 = DM(I1, M2);
        IF LE DM(I1, M2) = R5;
        IF LE R15 = DM(I7, M7);
        IF LE DM(I7, M7) = R15;
        IF LE R9 = DM(I3, M6);
        IF LE DM(I3, M6) = R9;
.ENDSEG;
