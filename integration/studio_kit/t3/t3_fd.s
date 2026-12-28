/* SHARC Lab T3 probe (original): field deposit and extract with off-scale fields, register forms.
 * HV-fd. x = input0, y = input1 (bit6 = y[5:0], len6 = y[11:6]), z = input2.
 * Outputs: FDEP, FDEP (SE), FEXT, FEXT (SE), z OR FDEP, z OR FDEP (SE).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, _out0, _out1, _out2, _out3, _out4, _out5;
.GLOBAL t3_fd_sync;
t3_fd_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R3 = DM(input2, I7);
        R7 = PASS R3;
        R2 = FDEP R0 BY R1;
        R4 = FDEP R0 BY R1 (SE);
        R5 = FEXT R0 BY R1;
        R6 = FEXT R0 BY R1 (SE);
        R3 = R3 OR FDEP R0 BY R1;
        R7 = R7 OR FDEP R0 BY R1 (SE);
        DM(_out0, I7) = R2;
        DM(_out1, I7) = R4;
        DM(_out2, I7) = R5;
        DM(_out3, I7) = R6;
        JUMP ret_sync (DB);
        DM(_out4, I7) = R3;
        DM(_out5, I7) = R7;
.ENDSEG;
