/* SHARC Lab T3 round 3 probe (original): conversion and float flags (HV-cvtaf, HV-fix40edge flags, HV-zsum,
 * HV-zero, -0 product MN). a = input0 (int32), b = input1 (float). F2 = FLOAT a; F3 = F2 + b; FIX/TRUNC F3; F6 = F2 * b.
 * Outputs: STKY at entry; ASTAT after FLOAT, add, FIX, TRUNC, multiply; STKY at the end; FIX, TRUNC, F3, F6.
 * Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7, _out8, _out9, _out10, _out11;
.GLOBAL t3_fixfl_sync;
t3_fixfl_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        DM(_out0, I7) = STKY;
        F2 = FLOAT R0;
        DM(_out1, I7) = ASTAT;
        F3 = F2 + F1;
        DM(_out2, I7) = ASTAT;
        R4 = FIX F3;
        DM(_out3, I7) = ASTAT;
        R5 = TRUNC F3;
        DM(_out4, I7) = ASTAT;
        F6 = F2 * F1;
        DM(_out5, I7) = ASTAT;
        DM(_out6, I7) = STKY;
        DM(_out7, I7) = R4;
        DM(_out8, I7) = R5;
        JUMP ret_sync (DB);
        DM(_out9, I7) = R3;
        DM(_out10, I7) = R6;
.ENDSEG;
