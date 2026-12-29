/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * undeclared label.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ JUMP (PC, nowhere), R1 = R2 + R3;
.ENDSEG;
