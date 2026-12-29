/* SHARC Lab T3 round 4 probe (original): multiplier flags and MVS of a discarded overflowing product of either
 * sign (HV-mvneg, DOMAIN_V13 F10). F0, F4, F8, F12 = input0..3. F8 = F0 * F4, F8 = F8 + F12: the ALU result is
 * written, the product is discarded. Outputs: STKY at entry; ASTAT after the instruction; STKY at the end; F8.
 * Uses --probe-ext (P1). Attribution (README_T3R4): this module runs before t4_mvw and after modules without a
 * multiplier op; its first row does not overflow, so the first overflowing row's s_out shows MVS only if the
 * discarded product sets it.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, input3, _out0, _out1, _out2, _out3;
.GLOBAL t4_mvd_sync;
t4_mvd_sync:
        R0 = DM(input0, I7);
        R4 = DM(input1, I7);
        R8 = DM(input2, I7);
        R12 = DM(input3, I7);
        DM(_out0, I7) = STKY;
        F8 = F0 * F4, F8 = F8 + F12;
        DM(_out1, I7) = ASTAT;
        JUMP ret_sync (DB);
        DM(_out2, I7) = STKY;
        DM(_out3, I7) = R8;
.ENDSEG;
