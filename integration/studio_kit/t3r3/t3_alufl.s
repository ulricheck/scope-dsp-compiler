/* SHARC Lab T3 round 3 probe (original): fixed-point ALU flags (HV-sub). a = input0, b = input1.
 * Outputs: STKY at entry; ASTAT after a - b, a + b, a - b + CI - 1 (carry from a + b), COMP(a, b); STKY at the end;
 * the three results. Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7, _out8;
.GLOBAL t3_alufl_sync;
t3_alufl_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        DM(_out0, I7) = STKY;
        R2 = R0 - R1;
        DM(_out1, I7) = ASTAT;
        R3 = R0 + R1;
        DM(_out2, I7) = ASTAT;
        R4 = R0 - R1 + CI - 1;
        DM(_out3, I7) = ASTAT;
        COMP(R0, R1);
        DM(_out4, I7) = ASTAT;
        DM(_out5, I7) = STKY;
        DM(_out6, I7) = R2;
        JUMP ret_sync (DB);
        DM(_out7, I7) = R3;
        DM(_out8, I7) = R4;
.ENDSEG;
