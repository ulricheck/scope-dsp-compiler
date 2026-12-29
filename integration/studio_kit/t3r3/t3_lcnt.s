/* SHARC Lab T3 round 3 probe (original): CURLCNTR inside a counter loop (HV-lcnt). k = input0, clamped to 1..3
 * in the code (an unconnected or wrong input can never make a long loop). Baseline: LCNTR and CURLCNTR before the DO.
 * Body: e-2 stores CURLCNTR to B + pass, e-1 stores it to B + 4 + pass, e advances I1 (MODIFY, no memory access).
 * Outputs: the six stored words (unused words 0), LCNTR and CURLCNTR after the loop, passes, baseline LCNTR and
 * CURLCNTR. Uses --probe-ext (P1, P3).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7, _out8, _out9, _out10, _priv;
.GLOBAL t3_lcnt_sync;
t3_lcnt_sync:
        DM(_priv + 8) = I1;
        DM(_priv + 9) = M1;
        DM(_priv + 10) = L1;
        DM(_priv + 11) = B1;
        R0 = DM(input0, I7);
        R12 = 1;
        R13 = 3;
        R0 = MAX(R0, R12);
        R0 = MIN(R0, R13);                /* clamp to 1..3 */
        R6 = 0;
        DM(_priv + 0) = R6;
        DM(_priv + 1) = R6;
        DM(_priv + 2) = R6;
        DM(_priv + 3) = R6;
        DM(_priv + 4) = R6;
        DM(_priv + 5) = R6;
        DM(_priv + 6) = R6;
        DM(_priv + 7) = R6;
        DM(_priv + 15) = LCNTR;
        DM(_priv + 16) = CURLCNTR;
        L1 = 0;
        B1 = _priv + 0;                     /* also sets I1 */
        DM(_priv + 19) = B1;
        R3 = DM(_priv + 19);                /* B */
        M1 = 1;
        LCNTR = R0, DO t3l_e UNTIL LCE;
        DM(0, I1) = CURLCNTR;               /* B + pass */
        DM(4, I1) = CURLCNTR;               /* B + 4 + pass */
t3l_e:
        MODIFY (I1, M1);
        DM(_priv + 12) = LCNTR;
        DM(_priv + 13) = CURLCNTR;
        DM(_priv + 19) = I1;
        R2 = DM(_priv + 19);
        R2 = R2 - R3;
        DM(_priv + 14) = R2;
        B1 = DM(_priv + 11);                /* B first: writing B also sets I */
        I1 = DM(_priv + 8);
        M1 = DM(_priv + 9);
        L1 = DM(_priv + 10);
        R1 = DM(_priv + 0);
        DM(_out0, I7) = R1;
        R1 = DM(_priv + 1);
        DM(_out1, I7) = R1;
        R1 = DM(_priv + 2);
        DM(_out2, I7) = R1;
        R1 = DM(_priv + 4);
        DM(_out3, I7) = R1;
        R1 = DM(_priv + 5);
        DM(_out4, I7) = R1;
        R1 = DM(_priv + 6);
        DM(_out5, I7) = R1;
        R1 = DM(_priv + 12);
        DM(_out6, I7) = R1;
        R1 = DM(_priv + 13);
        DM(_out7, I7) = R1;
        R1 = DM(_priv + 14);
        DM(_out8, I7) = R1;
        R1 = DM(_priv + 15);
        DM(_out9, I7) = R1;
        R1 = DM(_priv + 16);
        JUMP ret_sync (DB);
        DM(_out10, I7) = R1;
        NOP;
.ENDSEG;
