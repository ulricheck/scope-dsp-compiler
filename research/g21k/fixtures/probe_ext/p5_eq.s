/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P5 DO <label> UNTIL EQ (Type 13), end distances 1, 2, 3, 8.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO e_eq_1 UNTIL EQ;
e_eq_1:
        NOP;
        DO e_eq_2 UNTIL EQ;
        NOP;
e_eq_2:
        NOP;
        DO e_eq_3 UNTIL EQ;
        NOP;
        NOP;
e_eq_3:
        NOP;
        DO e_eq_8 UNTIL EQ;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
e_eq_8:
        NOP;
.ENDSEG;
