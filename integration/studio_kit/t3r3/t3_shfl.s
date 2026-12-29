/* SHARC Lab T3 round 3 probe (original): shifter flags (HV-shsv, HV-shflags, HV-orsz, HV-shcount flags).
 * x = input0, n = input1, z = input2. ASTAT is stored after a priming PASS and after each shifter op.
 * Outputs: ASTAT after PASS, LSHIFT, ASHIFT, ROT, OR LSHIFT; then the four results. Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7, _out8;
.GLOBAL t3_shfl_sync;
t3_shfl_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R2 = DM(input2, I7);
        R14 = 1;
        R14 = PASS R14;                     /* ALU flags known: az an av ac as ai af = 0 */
        DM(_out0, I7) = ASTAT;
        R4 = LSHIFT R0 BY R1;
        DM(_out1, I7) = ASTAT;
        R5 = ASHIFT R0 BY R1;
        DM(_out2, I7) = ASTAT;
        R6 = ROT R0 BY R1;
        DM(_out3, I7) = ASTAT;
        R2 = R2 OR LSHIFT R0 BY R1;
        DM(_out4, I7) = ASTAT;
        DM(_out5, I7) = R4;
        DM(_out6, I7) = R5;
        JUMP ret_sync (DB);
        DM(_out7, I7) = R6;
        DM(_out8, I7) = R2;
.ENDSEG;
