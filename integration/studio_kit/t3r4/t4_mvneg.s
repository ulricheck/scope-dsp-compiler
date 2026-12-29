/* SHARC Lab T3 round 4 probe (original): multiplier flags of a discarded overflowing product of either sign
 * (HV-mvneg, DOMAIN_V13 F10). F0, F4, F8, F12 = input0..3. F8 = F0 * F4, F8 = F8 + F12 (the product is
 * discarded), then F9 = F0 * F4, F10 = F8 + F12 (the product is written). Outputs: STKY at entry; ASTAT after the
 * first instruction; STKY between the two; ASTAT after the second; STKY at the end; F8, F9, F10.
 * Uses --probe-ext (P1). STKY attribution: README_T3R4.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, input3, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7;
.GLOBAL t4_mvneg_sync;
t4_mvneg_sync:
        R0 = DM(input0, I7);
        R4 = DM(input1, I7);
        R8 = DM(input2, I7);
        R12 = DM(input3, I7);
        DM(_out0, I7) = STKY;
        F8 = F0 * F4, F8 = F8 + F12;
        DM(_out1, I7) = ASTAT;
        DM(_out2, I7) = STKY;
        F9 = F0 * F4, F10 = F8 + F12;
        DM(_out3, I7) = ASTAT;
        DM(_out4, I7) = STKY;
        DM(_out5, I7) = R8;
        JUMP ret_sync (DB);
        DM(_out6, I7) = R9;
        DM(_out7, I7) = R10;
.ENDSEG;
