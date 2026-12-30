/* SHARC Lab T3 probe (original): FLOAT and FIX at the 40-bit edge under the card's MODE1.
 * HV-fix40edge (value part), HV-float40. a = input0 (int32), b = input1 (float32).
 * F2 = FLOAT a; F3 = F2 + b. Outputs: FIX F3, TRUNC F3, F3 (stored), F2 * b, FIX F2, F2 (stored).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2, _out3, _out4, _out5;
.GLOBAL t3_fix_sync;
t3_fix_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        F2 = FLOAT R0;
        F3 = F2 + F1;
        R4 = FIX F3;
        R5 = TRUNC F3;
        F6 = F2 * F1;
        R7 = FIX F2;
        DM(_out0, I7) = R4;
        DM(_out1, I7) = R5;
        DM(_out2, I7) = R3;
        DM(_out3, I7) = R6;
        JUMP ret_sync (DB);
        DM(_out4, I7) = R7;
        DM(_out5, I7) = R2;
.ENDSEG;
