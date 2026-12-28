/* SHARC Lab T3 probe (original): bit operations at off-scale positions, register forms.
 * HV-bitneg (value part), HV-shcount (count source). x = input0, y = input1 (position).
 * Outputs: BSET x BY y, BCLR x BY y, BTGL x BY y.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2;
.GLOBAL t3_bit_sync;
t3_bit_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R2 = BSET R0 BY R1;
        R3 = BCLR R0 BY R1;
        R4 = BTGL R0 BY R1;
        DM(_out0, I7) = R2;
        JUMP ret_sync (DB);
        DM(_out1, I7) = R3;
        DM(_out2, I7) = R4;
.ENDSEG;
