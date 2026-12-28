/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * TR forbids: PM with a DAG1 index register (Ic = I8..I15).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        PM(0xC106,I7)=MODE1;
.ENDSEG;
