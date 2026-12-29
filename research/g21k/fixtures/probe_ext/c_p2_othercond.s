/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: conditions outside the PROBE-EXT list.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF SV JUMP (PC, 5), R1 = R2 + R3;
        IF NOT SZ JUMP (PC, 5), R1 = R2 + R3;
        IF AC JUMP (PC, 5), R1 = R2 + R3;
.ENDSEG;
