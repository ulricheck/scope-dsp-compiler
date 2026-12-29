/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P5 DO <label> UNTIL GT (Type 13), end distances 1, 2, 3, 8.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO e_gt_1 UNTIL GT;
e_gt_1:
        NOP;
        DO e_gt_2 UNTIL GT;
        NOP;
e_gt_2:
        NOP;
        DO e_gt_3 UNTIL GT;
        NOP;
        NOP;
e_gt_3:
        NOP;
        DO e_gt_8 UNTIL GT;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
        NOP;
e_gt_8:
        NOP;
.ENDSEG;
