/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * no such condition.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF FOO JUMP (PC, 5), R1 = R2 + R3;
.ENDSEG;
