/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P5 DO <label> UNTIL NE (Type 13), end distances 1, 2, 3, 8.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO e_ne_1 UNTIL NE;
e_ne_1:
        NOP;
        DO e_ne_2 UNTIL NE;
        NOP;
e_ne_2:
        NOP;
        DO e_ne_3 UNTIL NE;
        NOP;
        NOP;
e_ne_3:
        NOP;
        DO e_ne_8 UNTIL NE;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
e_ne_8:
        NOP;
.ENDSEG;
