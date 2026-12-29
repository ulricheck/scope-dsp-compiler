/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P5 DO <label> UNTIL LT (Type 13), end distances 1, 2, 3, 8.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO e_lt_1 UNTIL LT;
e_lt_1:
        NOP;
        DO e_lt_2 UNTIL LT;
        NOP;
e_lt_2:
        NOP;
        DO e_lt_3 UNTIL LT;
        NOP;
        NOP;
e_lt_3:
        NOP;
        DO e_lt_8 UNTIL LT;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
e_lt_8:
        NOP;
.ENDSEG;
