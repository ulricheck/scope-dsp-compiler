/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: IF cond JUMP (PC, n) without compute (Type 9 or Type 8?).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ JUMP (PC, 5);
        IF EQ JUMP (PC, 0x100);
.ENDSEG;
