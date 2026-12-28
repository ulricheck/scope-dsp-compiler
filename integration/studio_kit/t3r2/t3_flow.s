/* SHARC Lab T3 round 2 probe (original): control flow. b = input0.
 * HV-pcrel: JUMP (PC, P+2) skips one marker (out0 = b + 2; a P+3 target gives b).
 * HV-call: CALL returns to P+1 (nondelayed, out1) and to P+3 after two delay slots (delayed, out2);
 *          both give b + 7, a delayed return to P+1 gives b + 10.
 * HV-short: counter loops with a 1-instruction body (out3..5, b + n) and a 2-instruction body
 *          (out6..8, b + 3n) for n = 1, 2, 3.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7, _out8;
.GLOBAL t3_flow_sync;
t3_flow_sync:
        R0 = DM(input0, I7);
        R3 = 1;
        R4 = 2;
        R5 = 4;
        R2 = PASS R0;
        JUMP (PC, t3f_p2);
        R2 = R2 + R3;
t3f_p2: R2 = R2 + R4;
        DM(_out0, I7) = R2;
        R6 = PASS R0;
        CALL (PC, t3f_sub);
        R6 = R6 + R3;
        R6 = R6 + R4;
        R6 = R6 + R5;
        DM(_out1, I7) = R6;
        R7 = PASS R0;
        CALL (PC, t3f_sub) (DB);
        R7 = R7 + R3;
        R7 = R7 + R4;
        R7 = R7 + R5;
        DM(_out2, I7) = R7;
        R8 = PASS R0;
        LCNTR = 1, DO t3f_a1 UNTIL LCE;
t3f_a1: R8 = R8 + R3;
        DM(_out3, I7) = R8;
        R8 = PASS R0;
        LCNTR = 2, DO t3f_a2 UNTIL LCE;
t3f_a2: R8 = R8 + R3;
        DM(_out4, I7) = R8;
        R8 = PASS R0;
        LCNTR = 3, DO t3f_a3 UNTIL LCE;
t3f_a3: R8 = R8 + R3;
        DM(_out5, I7) = R8;
        R9 = PASS R0;
        LCNTR = 1, DO t3f_b1 UNTIL LCE;
        R9 = R9 + R3;
t3f_b1: R9 = R9 + R4;
        DM(_out6, I7) = R9;
        R9 = PASS R0;
        LCNTR = 2, DO t3f_b2 UNTIL LCE;
        R9 = R9 + R3;
t3f_b2: R9 = R9 + R4;
        DM(_out7, I7) = R9;
        R9 = PASS R0;
        LCNTR = 3, DO t3f_b3 UNTIL LCE;
        R9 = R9 + R3;
t3f_b3: R9 = R9 + R4;
        JUMP ret_sync (DB);
        DM(_out8, I7) = R9;
        NOP;
t3f_sub:
        RTS;
.ENDSEG;
