/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * TR forbids: DM with a DAG2 index register (Ia = I0..I7).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106,I8)=MODE1;
.ENDSEG;
