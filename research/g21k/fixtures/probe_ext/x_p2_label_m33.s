/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * TR forbids: IF cond JUMP (PC, <label>) at distance -33.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
lo33:
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        IF NE JUMP (PC, lo33), R1 = R2 + R3;
.ENDSEG;
