/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * TR forbids: immediate shifter op in a compute field.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF GE JUMP (PC, 5), R1 = LSHIFT R2 BY 3;
.ENDSEG;
