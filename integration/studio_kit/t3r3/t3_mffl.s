/* SHARC Lab T3 round 3 probe (original): multifunction flags (HV-mfor, HV-prec flags). F0, F4, F8, F12 =
 * input0..3. F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12; then F8 = F0 * F4, F8 = F8 + F12.
 * Outputs: STKY at entry; ASTAT after each instruction; STKY at the end; F1, F2, F3, F8. Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, input3, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7;
.GLOBAL t3_mffl_sync;
t3_mffl_sync:
        R0 = DM(input0, I7);
        R4 = DM(input1, I7);
        R8 = DM(input2, I7);
        R12 = DM(input3, I7);
        DM(_out0, I7) = STKY;
        F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12;
        DM(_out1, I7) = ASTAT;
        F8 = F0 * F4, F8 = F8 + F12;
        DM(_out2, I7) = ASTAT;
        DM(_out3, I7) = STKY;
        DM(_out4, I7) = R1;
        DM(_out5, I7) = R2;
        JUMP ret_sync (DB);
        DM(_out6, I7) = R3;
        DM(_out7, I7) = R8;
.ENDSEG;
