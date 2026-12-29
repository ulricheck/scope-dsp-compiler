/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * TR forbids: ELSE without a condition.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        JUMP (PC, 5), ELSE R1 = R2 + R3;
.ENDSEG;
