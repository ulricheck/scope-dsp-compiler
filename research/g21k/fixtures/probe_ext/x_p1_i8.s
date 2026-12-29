/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * TR forbids: DM with a DAG2 index.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106,I8)=ASTAT;
.ENDSEG;
