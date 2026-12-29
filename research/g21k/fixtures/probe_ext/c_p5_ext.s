/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: DO <extern> UNTIL cond (relocation of a Type 13 end).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync;
.GLOBAL sync;
sync:
        DO ret_sync UNTIL EQ;
.ENDSEG;
