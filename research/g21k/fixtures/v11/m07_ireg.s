/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * mode1_store, Type 15, every DAG1 index register I0..I7.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106,I0)=MODE1;
        DM(0xC106,I1)=MODE1;
        DM(0xC106,I2)=MODE1;
        DM(0xC106,I3)=MODE1;
        DM(0xC106,I4)=MODE1;
        DM(0xC106,I5)=MODE1;
        DM(0xC106,I6)=MODE1;
        DM(0xC106,I7)=MODE1;
.ENDSEG;
