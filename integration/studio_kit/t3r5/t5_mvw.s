/* SHARC Lab T3 round 5 probe (original): MVS of a written overflowing product (D-045). The instruction and rows
 * are t4_mvw's: F0, F4, F8, F12 = input0..3; F9 = F0 * F4, F10 = F8 + F12 (the product is written to F9).
 * Outputs: STKY and IRPTL at entry; ASTAT after the instruction; STKY and IRPTL at the end; F9, F10.
 * Uses --probe-ext (P1). Attribution (README_T3R5): this is the first round 5 module with a multiplier op that can
 * overflow (t3_fix multiplies without overflow; t5_irq has no compute); its first row does not overflow, so the
 * first overflowing row's s_out shows MVS only if the written product sets it.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, input3, _out0, _out1, _out2, _out3, _out4, _out5, _out6;
.GLOBAL t5_mvw_sync;
t5_mvw_sync:
        R0 = DM(input0, I7);
        R4 = DM(input1, I7);
        R8 = DM(input2, I7);
        R12 = DM(input3, I7);
        DM(_out0, I7) = STKY;
        DM(_out1, I7) = IRPTL;
        F9 = F0 * F4, F10 = F8 + F12;
        DM(_out2, I7) = ASTAT;
        DM(_out3, I7) = STKY;
        DM(_out4, I7) = IRPTL;
        JUMP ret_sync (DB);
        DM(_out5, I7) = R9;
        DM(_out6, I7) = R10;
.ENDSEG;
