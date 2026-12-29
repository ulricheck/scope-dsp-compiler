/* SHARC Lab T3 round 3 probe (original): field-op flags (HV-fd flags). x = input0, y = input1, z = input2.
 * Outputs: ASTAT after PASS, FDEP, FDEP (SE), FEXT, FEXT (SE), z OR FDEP; then the five results. Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7, _out8, _out9, _out10;
.GLOBAL t3_fdfl_sync;
t3_fdfl_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R7 = DM(input2, I7);
        R14 = 1;
        R14 = PASS R14;                     /* ALU flags known: az an av ac as ai af = 0 */
        DM(_out0, I7) = ASTAT;
        R2 = FDEP R0 BY R1;
        DM(_out1, I7) = ASTAT;
        R3 = FDEP R0 BY R1 (SE);
        DM(_out2, I7) = ASTAT;
        R4 = FEXT R0 BY R1;
        DM(_out3, I7) = ASTAT;
        R5 = FEXT R0 BY R1 (SE);
        DM(_out4, I7) = ASTAT;
        R7 = R7 OR FDEP R0 BY R1;
        DM(_out5, I7) = ASTAT;
        DM(_out6, I7) = R2;
        DM(_out7, I7) = R3;
        DM(_out8, I7) = R4;
        JUMP ret_sync (DB);
        DM(_out9, I7) = R5;
        DM(_out10, I7) = R7;
.ENDSEG;
