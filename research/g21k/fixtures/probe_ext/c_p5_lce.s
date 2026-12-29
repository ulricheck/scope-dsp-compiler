/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: DO <label> UNTIL LCE / FOREVER / SV (Type 13 terms outside the list).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO e1 UNTIL LCE;
e1:
        NOP;
        DO e2 UNTIL FOREVER;
e2:
        NOP;
        DO e3 UNTIL SV;
e3:
        NOP;
        DO e4 UNTIL NOT AC;
e4:
        NOP;
.ENDSEG;
