/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P5 DO <label> UNTIL GE (Type 13), end distances 1, 2, 3, 8.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO e_ge_1 UNTIL GE;
e_ge_1:
        NOP;
        DO e_ge_2 UNTIL GE;
        NOP;
e_ge_2:
        NOP;
        DO e_ge_3 UNTIL GE;
        NOP;
        NOP;
e_ge_3:
        NOP;
        DO e_ge_8 UNTIL GE;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
e_ge_8:
        NOP;
.ENDSEG;
