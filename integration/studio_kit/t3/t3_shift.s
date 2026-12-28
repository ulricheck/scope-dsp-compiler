/* SHARC Lab T3 probe (original): shifter counts, fill and rotation, register-count forms.
 * HV-shcount, HV-shfill, HV-rot, HV-orsz (value part). x = input0, y = input1 (count), z = input2.
 * Outputs: LSHIFT x BY y, ASHIFT x BY y, ROT x BY y, z OR LSHIFT x BY y, z OR ASHIFT x BY y.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, _out0, _out1, _out2, _out3, _out4;
.GLOBAL t3_shift_sync;
t3_shift_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R3 = DM(input2, I7);
        R4 = PASS R3;
        R2 = LSHIFT R0 BY R1;
        R5 = ASHIFT R0 BY R1;
        R6 = ROT R0 BY R1;
        R3 = R3 OR LSHIFT R0 BY R1;
        R4 = R4 OR ASHIFT R0 BY R1;
        DM(_out0, I7) = R2;
        DM(_out1, I7) = R5;
        DM(_out2, I7) = R6;
        JUMP ret_sync (DB);
        DM(_out3, I7) = R3;
        DM(_out4, I7) = R4;
.ENDSEG;
