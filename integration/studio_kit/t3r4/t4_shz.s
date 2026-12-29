/* SHARC Lab T3 round 4 probe (original): register-count shifter flags left open by v0.13 (HV-ashsv0, F2):
 * ASHIFT and LSHIFT of 0 by n >= 32, and OR ASHIFT for n > 0 and n <= -32. x = input0, n = input1, z = input2.
 * Outputs: ASTAT after a priming PASS, ASHIFT, LSHIFT, OR ASHIFT; then the three results. Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, _out0, _out1, _out2, _out3, _out4, _out5, _out6;
.GLOBAL t4_shz_sync;
t4_shz_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R2 = DM(input2, I7);
        R14 = 1;
        R14 = PASS R14;
        DM(_out0, I7) = ASTAT;
        R4 = ASHIFT R0 BY R1;
        DM(_out1, I7) = ASTAT;
        R5 = LSHIFT R0 BY R1;
        DM(_out2, I7) = ASTAT;
        R2 = R2 OR ASHIFT R0 BY R1;
        DM(_out3, I7) = ASTAT;
        DM(_out4, I7) = R4;
        JUMP ret_sync (DB);
        DM(_out5, I7) = R5;
        DM(_out6, I7) = R2;
.ENDSEG;
