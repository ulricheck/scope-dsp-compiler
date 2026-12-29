/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P5 DO <label> UNTIL LE (Type 13), end distances 1, 2, 3, 8.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO e_le_1 UNTIL LE;
e_le_1:
        NOP;
        DO e_le_2 UNTIL LE;
        NOP;
e_le_2:
        NOP;
        DO e_le_3 UNTIL LE;
        NOP;
        NOP;
e_le_3:
        NOP;
        DO e_le_8 UNTIL LE;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
e_le_8:
        NOP;
.ENDSEG;
