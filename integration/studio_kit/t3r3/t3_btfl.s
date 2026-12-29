/* SHARC Lab T3 round 3 probe (original): bit-op flags (HV-bitneg flags). x = input0, p = input1.
 * Outputs: ASTAT after PASS, BSET, BCLR, BTGL, BTST; then the three results. Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7;
.GLOBAL t3_btfl_sync;
t3_btfl_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R14 = 1;
        R14 = PASS R14;                     /* ALU flags known: az an av ac as ai af = 0 */
        DM(_out0, I7) = ASTAT;
        R2 = BSET R0 BY R1;
        DM(_out1, I7) = ASTAT;
        R3 = BCLR R0 BY R1;
        DM(_out2, I7) = ASTAT;
        R4 = BTGL R0 BY R1;
        DM(_out3, I7) = ASTAT;
        BTST R0 BY R1;
        DM(_out4, I7) = ASTAT;
        DM(_out5, I7) = R2;
        JUMP ret_sync (DB);
        DM(_out6, I7) = R3;
        DM(_out7, I7) = R4;
.ENDSEG;
