/* SHARC Lab T3 round 4 probe (original): multiplier flags of a written overflowing product of either sign, in the
 * multifunction form (HV-mvneg, recorded only). F0, F4, F8, F12 = input0..3. F9 = F0 * F4, F10 = F8 + F12.
 * Outputs: STKY at entry; ASTAT after the instruction; STKY at the end; F9, F10. Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, input3, _out0, _out1, _out2, _out3, _out4;
.GLOBAL t4_mvw_sync;
t4_mvw_sync:
        R0 = DM(input0, I7);
        R4 = DM(input1, I7);
        R8 = DM(input2, I7);
        R12 = DM(input3, I7);
        DM(_out0, I7) = STKY;
        F9 = F0 * F4, F10 = F8 + F12;
        DM(_out1, I7) = ASTAT;
        DM(_out2, I7) = STKY;
        JUMP ret_sync (DB);
        DM(_out3, I7) = R9;
        DM(_out4, I7) = R10;
.ENDSEG;
