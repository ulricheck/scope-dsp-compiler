/* SHARC Lab T3 round 4 probe (original): exact zero sums (HV-zsum, DOMAIN_V13 F11 HYP cases). a = input0,
 * b = input1 (float). F2 = F0 + F1, F3 = F0 - F1, then the dual F5 = F0 + F1, F6 = F0 - F1.
 * Outputs: ASTAT after a priming PASS, the add, the subtract and the dual; then F2, F3, F5, F6. Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7;
.GLOBAL t4_zsum_sync;
t4_zsum_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R14 = 1;
        R14 = PASS R14;
        DM(_out0, I7) = ASTAT;
        F2 = F0 + F1;
        DM(_out1, I7) = ASTAT;
        F3 = F0 - F1;
        DM(_out2, I7) = ASTAT;
        F5 = F0 + F1, F6 = F0 - F1;
        DM(_out3, I7) = ASTAT;
        DM(_out4, I7) = R2;
        DM(_out5, I7) = R3;
        JUMP ret_sync (DB);
        DM(_out6, I7) = R5;
        DM(_out7, I7) = R6;
.ENDSEG;
